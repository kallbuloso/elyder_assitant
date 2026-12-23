"""Sofias Memory (Cognitive Memory v1) — conexão e memória do Elyder (Slice 08, ADR 0005).

Duas peças, porque a conexão é compartilhada e o vínculo é de cada dono (ADR 0005, item 10):
- `SofiasClient`: transporte seguro, chave protegida e conferência do contrato.
- `SofiasMemory(client, binding)`: busca e grava no escopo do dono (o Assistente usa `global`).

Regras de segurança (ADR 0005, itens 4 a 7):
- endereço remoto só `https`; `http` só em localhost; sem usuário/senha, query ou fragmento;
- nenhum redirecionamento é seguido (a chave nunca vai para outro endereço);
- resposta com limite de tamanho e formato conferido;
- prazo total por chamada, inclusive a resolução de nomes;
- erros de tipos fechados com texto nosso: nada do servidor, da exceção ou da chave.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from ..core.contracts import MemoryHit, MemoryItem, MemoryUnavailable, RememberResult

log = logging.getLogger("elyder.memory.sofias")

MAX_BYTES = 1_000_000          # resposta maior que isso é recusada
SEARCH_DEADLINE = 4.0          # s, prazo total da busca (inclui DNS)
WRITE_DEADLINE = 4.0           # s, por tentativa de gravação (2 tentativas no máximo)
INFO_DEADLINE = 8.0
PAUSE_AFTER_FAILURE = 30.0     # s sem chamar o servidor depois de uma falha
MIN_RELEVANCE = 0.3            # cosseno; calibrado na validação humana do Slice 08
TOP_K = 4
CONTENT_MAX = 2000             # um fato é curto; o servidor aceita até 16384
KINDS = ("profile", "semantic")
CONTRACT = "1"
NEEDED = ("cognitive_memory.write", "cognitive_memory.recall")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

# motivo → texto para a tela. Sempre nosso: nunca vem do servidor nem da exceção.
REASONS = {
    "invalid_url": "endereço inválido: use https:// (http:// só em localhost), sem usuário, senha ou parâmetros",
    "redirected": "o servidor tentou redirecionar; informe o endereço final do Sofias Memory",
    "unavailable": "o Sofias Memory não respondeu",
    "rejected": "a chave foi recusada pelo Sofias Memory",
    "unsupported": "este servidor não oferece a Cognitive Memory v1",
    "invalid_request": "o Sofias Memory recusou o pedido",
    "conflict": "o Sofias Memory recusou: conflito de idempotência",
}


class Secret:
    """Guarda a chave sem mostrá-la: `repr`, `str` e f-strings nunca revelam o valor."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __bool__(self) -> bool:
        return bool(self._value)

    def __repr__(self) -> str:
        return "Secret(***)"

    __str__ = __repr__


class SofiasError(Exception):
    """`reason`: chave de REASONS. `sent`: False quando com certeza não chegou ao servidor;
    `retry`: vale tentar de novo com a mesma Idempotency-Key. `detail`: o motivo técnico, só
    para o log, escrito por nós (código HTTP, "corpo não é JSON"…), nunca conteúdo de terceiros."""

    def __init__(self, reason: str, *, sent: bool = True, retry: bool = False, detail: str = "",
                 code: str = "", status: int = 0) -> None:
        super().__init__(reason)
        self.reason, self.sent, self.retry, self.detail = reason, sent, retry, detail
        self.code = code   # `error.code` do envelope (ex.: SESSION_ARCHIVED), conjunto fechado
        self.status = status   # o HTTP, quando houve resposta

    @property
    def message(self) -> str:
        return REASONS.get(self.reason, REASONS["unavailable"])


def validate_url(url: str) -> str:
    """Devolve o endereço base sem barra no fim, ou levanta SofiasError("invalid_url")."""
    url = (url or "").strip()
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        _ = parts.port   # porta inválida levanta ValueError
    except ValueError:
        raise SofiasError("invalid_url", sent=False) from None
    if not host or parts.username or parts.password or parts.query or parts.fragment or "@" in parts.netloc:
        raise SofiasError("invalid_url", sent=False)
    if parts.scheme == "http":
        local = host in LOCAL_HOSTS
        if not local:
            try:
                local = ipaddress.ip_address(host).is_loopback
            except ValueError:
                local = False
        if not local:
            raise SofiasError("invalid_url", sent=False)
    elif parts.scheme != "https":
        raise SofiasError("invalid_url", sent=False)
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Um 3xx vira erro: a chave nunca é reenviada para outro endereço (nem de https para http)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


def _run_with_deadline(fn: Callable[[], Any], deadline: float) -> Any:
    """Prazo total, inclusive a resolução de nomes (que o timeout do socket não cobre). Uma
    thread presa na rede fica para trás como daemon: não segura a resposta nem o fechamento."""
    box: dict[str, Any] = {}

    def target() -> None:
        try:
            box["ok"] = fn()
        except BaseException as e:   # noqa: BLE001 — repassado abaixo
            box["err"] = e

    t = threading.Thread(target=target, daemon=True, name="sofias-call")
    t.start()
    t.join(deadline)
    if t.is_alive():
        raise SofiasError("unavailable", retry=True, detail="tempo esgotado")   # pode ter chegado
    if "err" in box:
        raise box["err"]
    return box["ok"]


class SofiasClient:
    """Conexão: endereço, chave e transporte. Compartilhada entre os donos (Assistente, agentes)."""

    def __init__(self, url: str, key: str) -> None:
        self.url = validate_url(url)
        self._key = Secret((key or "").strip())
        self.capabilities: frozenset[str] | None = None   # do /info; None: ainda não conferido
        self._opener = urllib.request.build_opener(_NoRedirect())

    def __repr__(self) -> str:
        return f"SofiasClient({self.url!r}, key=***)"

    # ---- transporte ----
    def request(self, method: str, path: str, body: Any = None, *, deadline: float,
                idempotency_key: str = "") -> dict[str, Any]:
        """Devolve o `data` do envelope. Erros sempre como SofiasError, sem texto de terceiros."""
        headers = {"X-API-Key": self._key.reveal(), "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=headers)
        return _run_with_deadline(lambda: self._send(req, deadline), deadline)

    def _send(self, req: urllib.request.Request, timeout: float) -> dict[str, Any]:
        try:
            with self._opener.open(req, timeout=timeout) as resp:
                raw = resp.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as e:
            code = e.code
            err_code = _error_code(e)
            e.close()
            err = _http_error(code, err_code)
            err.status = code
            raise err from None
        except urllib.error.URLError as e:
            # recusa de conexão, DNS, TLS: não chegou ao servidor
            sent = isinstance(getattr(e, "reason", None), TimeoutError)
            kind = type(getattr(e, "reason", e)).__name__
            raise SofiasError("unavailable", sent=sent, retry=True, detail=f"inacessível ({kind})") from None
        except (TimeoutError, OSError) as e:
            raise SofiasError("unavailable", retry=True, detail=f"sem resposta ({type(e).__name__})") from None
        if len(raw) > MAX_BYTES:
            raise SofiasError("unsupported", detail="resposta grande demais")
        if req.get_method() == "DELETE" and not raw.strip():
            return {}   # 204: apagado, sem corpo
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise SofiasError("unsupported", detail="corpo não é JSON") from None
        if req.get_method() == "DELETE" and isinstance(payload, dict) and "data" in payload:
            return payload["data"] if isinstance(payload["data"], dict) else {}
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
            raise SofiasError("unsupported", detail="resposta sem o envelope data")
        return payload["data"]

    # ---- contrato ----
    def info_data(self) -> dict[str, Any]:
        """O `data` de `/api/v1/info`, para cada recurso conferir o seu contrato."""
        return self.request("GET", "/api/v1/info", deadline=INFO_DEADLINE)

    def info(self) -> None:
        """Confere `contracts.cognitive_memory == "1"` e as capacidades (ADR 0005, item 3).
        Nunca pela versão do serviço."""
        data = self.info_data()
        contracts, caps = data.get("contracts"), data.get("capabilities")
        if not isinstance(contracts, dict) or contracts.get("cognitive_memory") != CONTRACT:
            raise SofiasError("unsupported", detail="sem contracts.cognitive_memory 1")
        if not isinstance(caps, list) or not all(c in caps for c in NEEDED):
            raise SofiasError("unsupported", detail="faltam capacidades de escrita ou busca")
        self.capabilities = frozenset(c for c in caps if isinstance(c, str))


def _error_code(e: urllib.error.HTTPError) -> str:
    """Só o `error.code` do envelope (conjunto fechado do contrato), nunca a mensagem."""
    try:
        body = json.loads(e.read(16_384).decode("utf-8"))
        code = body.get("error", {}).get("code", "")
        return code if isinstance(code, str) and code.isupper() and len(code) <= 64 else ""
    except Exception:
        return ""


def _http_error(code: int, err_code: str) -> SofiasError:
    detail = f"http {code}" + (f" {err_code}" if err_code else "")
    if 300 <= code < 400:
        return SofiasError("redirected", detail=detail, code=err_code)
    if code in (401, 403):
        return SofiasError("rejected", detail=detail, code=err_code)
    if code == 409:
        return SofiasError("conflict", detail=detail, code=err_code)
    if code == 503:   # dependência fora: nada foi criado
        return SofiasError("unavailable", sent=False, retry=True, detail=detail, code=err_code)
    if code >= 500:   # pode ter gravado: resultado desconhecido
        return SofiasError("unavailable", detail=detail, code=err_code)
    if code in (404, 405):
        return SofiasError("unsupported", detail=detail, code=err_code)
    return SofiasError("invalid_request", detail=detail, code=err_code)


@dataclass(frozen=True)
class MemoryBinding:
    """O vínculo de um dono com a memória. Agentes terão o seu, com `project:<chave>`."""
    scopes: tuple[str, ...] = ("global",)
    write_scope: str = "global"
    source_system: str = "elyder-assistant"


def idempotency_key(turn_id: str, content: str) -> str:
    """Determinística: a mesma gravação no mesmo turno é a mesma operação no servidor.
    Leva só um hash curto do conteúdo, nunca o texto (o servidor guarda a chave como veio)."""
    digest = hashlib.sha256(_norm(content).encode("utf-8")).hexdigest()[:16]
    return f"elyder-{turn_id}-{digest}"


def _norm(text: str) -> str:
    return " ".join((text or "").split())


class SofiasMemory:
    """`MemoryProvider` + `MemoryWriter` sobre o Sofias Memory, no escopo de um dono.

    Fora do ar: depois de uma falha, fica `PAUSE_AFTER_FAILURE` segundos sem chamar o servidor
    (responde "indisponível" na hora). `on_change(state)` avisa só quando o estado muda.
    """

    def __init__(self, client: SofiasClient, binding: MemoryBinding = MemoryBinding(), *,
                 on_change: Callable[[str], None] | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.client, self.binding = client, binding
        self._on_change, self._clock = on_change, clock
        self._lock = threading.Lock()
        self._state = "ok"
        self._paused_until = 0.0

    def __repr__(self) -> str:
        return f"SofiasMemory({self.client!r}, {self.binding!r})"

    @property
    def state(self) -> str:
        return self._state

    # ---- estado ----
    def _set_state(self, state: str) -> None:
        with self._lock:
            changed, self._state = self._state != state, state
            if state == "ok":
                self._paused_until = 0.0
            else:
                self._paused_until = self._clock() + PAUSE_AFTER_FAILURE
        if changed:
            log.info("Sofias Memory: %s", state)
            if self._on_change:
                try:
                    self._on_change(state)
                except Exception:
                    log.exception("aviso de estado da memória falhou")

    def _paused(self) -> bool:
        with self._lock:
            return self._state != "ok" and self._clock() < self._paused_until

    def report(self, e: SofiasError, op: str) -> str:
        """Para quem usa o mesmo cliente (a conversa, Slice 09): um estado de memória só."""
        return self._fail(e, op)

    def report_ok(self) -> None:
        self._set_state("ok")

    def paused(self) -> bool:
        return self._paused()

    def _fail(self, e: SofiasError, op: str) -> str:
        """Durante o uso, uma resposta fora do formato (404, página de proxy, corpo que não é
        JSON) conta como fora do ar: o contrato já foi aceito, então é o caminho até o servidor
        que mudou. "Sem suporte" só sai da conferência do contrato (`check`, ao salvar)."""
        if e.reason == "rejected":
            state = "rejected"
        elif e.reason == "unsupported" and op == "contrato":
            state = "unsupported"
        else:
            state = "unavailable"
        log.warning("Sofias Memory: %s falhou: %s → %s", op, e.detail or e.reason, state)
        self._set_state(state)
        return state

    def check(self) -> None:
        """Confere o contrato (ao abrir o app, em segundo plano). Atualiza o estado."""
        try:
            self.client.info()
        except SofiasError as e:
            self._fail(e, "contrato")
            return
        self._set_state("ok")

    # ---- MemoryProvider ----
    def all(self) -> list[MemoryItem]:
        return []   # a API não lista memórias

    def search(self, query: str, k: int = TOP_K) -> list[MemoryHit]:
        query = _norm(query)[:8192]
        if not query:
            return []
        if self._paused():
            raise MemoryUnavailable(self._state)
        # sem min_relevance no pedido: o corte é feito aqui, para o log mostrar também o que
        # ficou de fora e o MIN_RELEVANCE poder ser calibrado (só números, nunca o conteúdo)
        body = {"query": query, "scopes": list(self.binding.scopes), "top_k": max(1, min(int(k), 50))}
        try:
            data = self.client.request("POST", "/api/v1/memories/recall", body, deadline=SEARCH_DEADLINE)
            hits = _hits(data)
        except SofiasError as e:
            raise MemoryUnavailable(self._fail(e, "busca")) from None
        self._set_state("ok")
        return hits

    def describe(self, hits: list[MemoryHit]) -> str:
        return "\n".join(f"- {h.item.content}" for h in hits)

    # ---- MemoryWriter ----
    def remember(self, content: str, kind: str, *, conversation_id: str, turn_id: str) -> RememberResult:
        content = _norm(content)
        if not content or len(content) > CONTENT_MAX:
            return RememberResult("not_saved", "invalid_request")
        if self._paused():
            return RememberResult("not_saved", self._state)
        body = {
            "memory_type": kind if kind in KINDS else "semantic",
            "scope": self.binding.write_scope,
            "content": content,
            "provenance": {"origin_kind": "user_asserted", "source_system": self.binding.source_system,
                           "conversation_uuid": conversation_id, "turn_uuid": turn_id},
        }
        return self._write("/api/v1/memories", body, idempotency_key(turn_id, content), "gravação",
                           lambda d: d.get("memory_id"))

    def correct(self, memory_id: str, content: str, *, conversation_id: str, turn_id: str) -> RememberResult:
        """Troca o fato pelo novo, de uma vez só no servidor (Slice 10). O antigo vira histórico."""
        content = _norm(content)
        if not content or len(content) > CONTENT_MAX:
            return RememberResult("not_saved", "invalid_request")
        refused = self._refuse_edit("cognitive_memory.supersede")
        if refused:
            return refused
        body = {"content": content,
                "provenance": {"origin_kind": "user_asserted", "source_system": self.binding.source_system,
                               "conversation_uuid": conversation_id, "turn_uuid": turn_id}}
        return self._write(f"/api/v1/memories/{memory_id}/supersede", body,
                           idempotency_key(turn_id, f"{memory_id} {content}"), "correção",
                           lambda d: isinstance(d.get("replacement"), dict) and d["replacement"].get("memory_id"))

    def forget(self, memory_id: str, content: str) -> RememberResult:
        """Apaga o fato e as versões antigas dele (ADR 0007, item 4). As antigas vão primeiro: se
        falhar no meio, o fato atual continua achável e o pedido pode ser repetido."""
        refused = self._refuse_edit("cognitive_memory.forget")
        if refused:
            return refused
        try:
            older = self._older_versions(memory_id, content)
        except SofiasError as e:
            return RememberResult("not_saved", self._fail(e, "busca das versões antigas"))
        for old_id in older:
            r = self._forget_one(old_id)
            if r.status != "saved" and r.reason != "gone":
                return RememberResult("not_saved", "not_saved")   # o fato atual não foi tocado
        log.info("esquecer: %d versão(ões) antiga(s) apagada(s)", len(older))
        return self._forget_one(memory_id)

    def _forget_one(self, memory_id: str) -> RememberResult:
        return self._write(f"/api/v1/memories/{memory_id}/forget", None, f"elyder-forget-{memory_id}", "apagar",
                           lambda d: d.get("lifecycle") == "forgotten" and d.get("memory_id"))

    def _older_versions(self, memory_id: str, content: str) -> list[str]:
        """O servidor não lista a cadeia: a busca com histórico traz `superseded_by` de cada item."""
        body = {"query": _norm(content)[:8192], "scopes": list(self.binding.scopes), "top_k": 50,
                "include_superseded": True}
        items = self.client.request("POST", "/api/v1/memories/recall", body, deadline=SEARCH_DEADLINE).get("items")
        if not isinstance(items, list):
            raise SofiasError("unsupported", detail="resposta sem items")
        replaced_by = {m["memory_id"]: m.get("superseded_by") for it in items if isinstance(it, dict)
                       and isinstance(m := it.get("memory"), dict) and isinstance(m.get("memory_id"), str)}
        chain, found = [memory_id], True
        while found:
            found = [i for i, by in replaced_by.items() if by in chain and i not in chain]
            chain += found
        return chain[:0:-1]   # da mais antiga para a mais nova, sem o fato atual

    def _refuse_edit(self, capability: str) -> RememberResult | None:
        if self._paused():
            return RememberResult("not_saved", self._state)
        if self.client.capabilities is None:   # a conferência da abertura ainda não terminou
            try:
                self.client.info()
            except SofiasError as e:
                return RememberResult("not_saved", self._fail(e, "contrato"))
        if capability not in (self.client.capabilities or ()):
            return RememberResult("not_saved", "not_supported")
        return None

    def _write(self, path: str, body: Any, key: str, op: str, done: Callable[[dict[str, Any]], Any]) -> RememberResult:
        """Uma escrita com a mesma chave em até 2 tentativas. `done(data)` devolve o id gravado."""
        last: SofiasError | None = None
        for _attempt in range(2):   # uma nova tentativa, com a mesma chave, só se valer
            try:
                data = self.client.request("POST", path, body, deadline=WRITE_DEADLINE, idempotency_key=key)
            except SofiasError as e:
                last = e
                if e.retry:
                    continue
                break
            memory_id = done(data)
            if not isinstance(memory_id, str) or not memory_id:   # respondeu 2xx: pode ter gravado
                self._fail(SofiasError("unsupported", detail="resposta sem memory_id"), op)
                return RememberResult("unknown", "unavailable")
            self._set_state("ok")
            return RememberResult("saved", memory_id=memory_id)
        assert last is not None
        if last.code in ("MEMORY_NOT_FOUND", "MEMORY_STATE_CONFLICT"):   # apagado ou trocado por fora
            log.info("Sofias Memory: %s: o fato não está mais ativo (%s)", op, last.detail)
            return RememberResult("not_saved", "gone")
        if last.reason in ("invalid_request", "conflict"):   # o servidor recusou o pedido
            log.info("Sofias Memory: %s recusada: %s", op, last.detail or last.reason)
            return RememberResult("not_saved", last.reason)
        state = self._fail(last, op)
        if last.reason != "unavailable":   # respondeu sem gravar (chave, 404, página de proxy)
            return RememberResult("not_saved", state)
        # fora do ar: se pode ter chegado (tempo esgotado, 5xx), o resultado é desconhecido
        return RememberResult("unknown" if last.sent else "not_saved", "unavailable")


def _hits(data: dict[str, Any]) -> list[MemoryHit]:
    items = data.get("items")
    if not isinstance(items, list):
        raise SofiasError("unsupported", detail="resposta sem items")
    hits: list[MemoryHit] = []
    dropped: list[float] = []
    for it in items:
        if not isinstance(it, dict) or not isinstance(it.get("memory"), dict):
            raise SofiasError("unsupported", detail="item fora do formato")
        m, rel = it["memory"], it.get("relevance")
        if not isinstance(rel, (int, float)) or isinstance(rel, bool):
            raise SofiasError("unsupported", detail="relevance fora do formato")
        content, mid = m.get("content"), m.get("memory_id")
        if not isinstance(content, str) or not content or not isinstance(mid, str):
            continue   # lápide ou item sem conteúdo
        if rel < MIN_RELEVANCE or it.get("is_current_truth") is False:
            dropped.append(float(rel))
            continue
        label = content if len(content) <= 40 else content[:39] + "…"
        hits.append(MemoryHit(MemoryItem(id=mid, label=label, orbit="", content=content), float(rel)))
    log.info("recall: usadas %s, descartadas %s (mínimo %.2f)",
             [round(h.relevance, 3) for h in hits], [round(r, 3) for r in dropped], MIN_RELEVANCE)
    return hits   # ordem do servidor: relevância desc
