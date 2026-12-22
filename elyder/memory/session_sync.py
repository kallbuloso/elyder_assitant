"""A conversa no Sofias Memory, como Session (Slice 09, ADR 0006).

Com a chave "Guardar a conversa" ligada, o servidor é a fonte do histórico e
`data/conversation.json` é cópia e fila: cada mensagem sobe uma vez, na ordem, como
SessionEntry com `external_id` = id da mensagem (reenviar não duplica). Fora do ar, o envio
para na primeira falha e tenta de novo depois. Ao abrir, a cópia local vale na hora e o
servidor é conferido em segundo plano; com a cópia vazia, a conversa volta do servidor.

Usa o mesmo cliente e o mesmo estado de memória do Slice 08. O texto das mensagens nunca vai
para o log.
"""

from __future__ import annotations

import logging
import threading
import urllib.parse
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from .conversation import MAX_TURNS
from .sofias import PAUSE_AFTER_FAILURE, SofiasError, SofiasMemory

log = logging.getLogger("elyder.memory.conversa")

SETTING = "memory_conversation"            # "1": ligada (data/elyder.db)
CONTRACT = "1"
NEEDED = ("sessions.write", "sessions.read", "sessions.archive")
DELETE_CAP = "sessions.delete"
APP = "elyder-assistant"
PREFIX = "elyder:"
PAGE = 100
MAX_PAGES = 20                            # até 2000 entradas/Sessions por leitura
DEADLINE = 6.0
CONTENT_MAX = 65_536


class _Archived(Exception):
    """A Session foi arquivada fora do Elyder: o envio desta conversa (o argumento) para."""


class _Cleared(Exception):
    """A conversa foi limpa durante a rodada: o resto fica para a próxima."""


def _gone(e: SofiasError) -> bool:
    """A Session não existe mais. Na 0.8 só o DELETE diz SESSION_NOT_FOUND; as outras rotas
    respondem 404 INVALID_REQUEST. Sem o código do envelope é outra coisa (página de proxy)."""
    return e.status == 404 and bool(e.code)


def _valid_uuid(value: Any) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError):
        return ""


def _q(**params: Any) -> str:
    return urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})


class SessionSync:
    def __init__(self, store: Any, router: Any, db: Any, *,
                 on_restored: Callable[[], None] | None = None,
                 on_status: Callable[[dict[str, Any]], None] | None = None,
                 background: bool = True, retry_after: float = PAUSE_AFTER_FAILURE + 1) -> None:
        self.store, self.router, self.db = store, router, db
        self.on_restored = on_restored
        self.on_status = on_status
        self._background = background
        self._retry_after = retry_after
        self._run_lock = threading.Lock()      # uma execução por vez (envio, apagar)
        self._kick_lock = threading.Lock()
        self._running = self._dirty = False
        self._timer: threading.Timer | None = None
        self._client: Any = None               # o cliente da última conferência
        self._support: tuple[bool, bool] | None = None
        self._reconciled = False
        self._halt = threading.Event()         # desligar ou apagar: o envio em andamento para
        self._paused = ""                       # "" | "archived" | "unsupported"
        self._paused_conv = ""                  # a conversa da pausa "archived"

    # ---- estado ----
    def enabled(self) -> bool:
        return self.db.values().get(SETTING, "0") == "1"

    def _mem(self) -> SofiasMemory | None:
        cur = self.router.current
        if not isinstance(cur, SofiasMemory):
            return None
        if cur.client is not self._client:     # outra conexão: confere tudo de novo
            self._client, self._support, self._reconciled = cur.client, None, False
        return cur

    def _pause_state(self) -> str:
        """A pausa "archived" é de uma conversa: a conversa nova, depois de limpar, não a herda."""
        if self._paused == "archived" and self._paused_conv != self.store.conversation_id:
            self._paused = ""
        return self._paused

    def status(self) -> dict[str, Any]:
        mem = self._mem()
        supported, can_delete = self._support or (False, False)
        return {"enabled": self.enabled(), "available": mem is not None,
                "checked": mem is not None and self._support is not None,
                "supported": supported if mem else False, "can_delete": can_delete if mem else False,
                "pending": len(self.store.unsynced()) if self.enabled() else 0,
                "paused": self._pause_state()}

    def _notify(self) -> None:
        if self.on_status:
            try:
                self.on_status(self.status())
            except Exception:
                log.exception("aviso do estado da conversa falhou")

    def _check(self, mem: SofiasMemory, *, refresh: bool = False) -> tuple[bool, bool]:
        """ADR 0006, item 5: `contracts.sessions == "1"` e as capacidades. Falha de rede não fica
        guardada (sobe como SofiasError); a resposta do contrato fica, até trocar a conexão."""
        if self._support is None or refresh:
            data = mem.client.info_data()
            contracts, caps = data.get("contracts"), data.get("capabilities")
            ok = (isinstance(contracts, dict) and contracts.get("sessions") == CONTRACT
                  and isinstance(caps, list) and all(c in caps for c in NEEDED))
            self._support = (ok, ok and isinstance(caps, list) and DELETE_CAP in caps)
            if not ok:
                log.info("Sofias Memory sem o contrato de Sessions: a conversa não sobe")
        return self._support

    # ---- tela ----
    def enable(self) -> dict[str, Any]:
        with self._run_lock:
            mem = self._mem()
            if mem is None:
                return {"ok": False, "reason": "not_configured", **self.status()}
            try:
                supported, _ = self._check(mem, refresh=True)
            except SofiasError as e:
                return {"ok": False, "reason": mem.report(e, "contrato da conversa"), **self.status()}
            if not supported:
                return {"ok": False, "reason": "unsupported", **self.status()}
            self.db.save({SETTING: "1"})
            if self.store.session_uuid:
                self.store.unqueue_archive(self.store.session_uuid)   # desligou e ligou de novo
            self.store.set_restore(True)   # fica no arquivo: vale mesmo se o app fechar antes
            self._paused = ""
            log.info("conversa no Sofias Memory: ligada")
        self.kick()
        return {"ok": True, **self.status()}

    def disable(self) -> dict[str, Any]:
        self._halt.set()
        with self._run_lock:
            self._halt.clear()
            self.db.save({SETTING: "0"})
            self.store.set_restore(False)
            self.store.archive_current()   # ADR 0006, item 1: desligar arquiva
            self._paused = ""
            log.info("conversa no Sofias Memory: desligada (Session arquivada)")
        self.kick()
        return {"ok": True, **self.status()}

    def delete_all(self) -> dict[str, Any]:
        """Apaga de verdade todas as Sessions do Elyder (ativas e arquivadas), desliga a chave
        e mantém a cópia local. Não entra na fila: o que falhar é informado."""
        self._halt.set()
        with self._run_lock:
            self._halt.clear()
            mem = self._mem()
            if mem is None:
                return {"ok": False, "reason": "not_configured", **self.status()}
            try:
                _, can_delete = self._check(mem, refresh=True)
                if not can_delete:
                    return {"ok": False, "reason": "unsupported", **self.status()}
                ours = [s["session_uuid"] for s in self._list_sessions(mem, status=None)]
            except SofiasError as e:
                return {"ok": False, "reason": mem.report(e, "apagar conversas"), **self.status()}
            deleted = failed = 0
            for sid in ours:
                try:
                    mem.client.request("DELETE", f"/api/v1/sessions/{sid}", deadline=DEADLINE)
                    deleted += 1
                except SofiasError as e:
                    if _gone(e):
                        deleted += 1
                        continue
                    failed += 1
                    log.warning("não deu para apagar uma conversa: %s", e.detail or e.reason)
            self.db.save({SETTING: "0"})
            self.store.forget_server()
            self._paused, self._reconciled = "", False
            log.info("conversas apagadas do Sofias Memory: %d, falharam %d", deleted, failed)
        self._notify()
        return {"ok": failed == 0, "deleted": deleted, "failed": failed, **self.status()}

    # ---- envio em segundo plano ----
    def kick(self) -> None:
        """Pede uma rodada (mensagem nova, abertura, memória de volta). Nunca bloqueia."""
        if not self._background:
            self.run_once()
            return
        with self._kick_lock:
            self._dirty = True
            if self._running:
                return
            self._running = True
        threading.Thread(target=self._worker, name="sofias-conversa", daemon=True).start()

    def _worker(self) -> None:
        while True:
            with self._kick_lock:
                if not self._dirty:
                    self._running = False
                    return
                self._dirty = False
            try:
                self.run_once()
            except Exception:
                log.exception("envio da conversa falhou")

    def _schedule_retry(self) -> None:
        if not self._background or (self._timer and self._timer.is_alive()):
            return
        self._timer = threading.Timer(self._retry_after, self.kick)
        self._timer.daemon = True
        self._timer.start()

    def run_once(self) -> None:
        with self._run_lock:
            self._round()
        self._notify()

    def _round(self) -> None:
        mem = self._mem()
        if mem is None:
            return
        if mem.paused():
            if self.enabled() and self.store.unsynced() or self.store.pending_archives():
                self._schedule_retry()
            return
        try:
            self._flush_archives(mem)
            supported, _ = self._check(mem)   # também desligada: a tela sabe se pode apagar
            if not self.enabled():
                return
            if not supported:
                self._paused = "unsupported"
                return
            if self._pause_state() == "archived":
                return
            self._paused = ""
            conv, sid, _, _ = self.store.snapshot()
            if sid and self.store.restore_pending:
                self._restore(mem, conv, sid)
            if not self._reconciled:
                self._reconcile(mem)
                self._reconciled = True
            self._push(mem)
            mem.report_ok()
        except _Cleared:
            pass   # limpar já pediu outra rodada
        except _Archived as e:
            self._paused, self._paused_conv = "archived", str(e)
            log.warning("a Session desta conversa foi arquivada no servidor; envio pausado")
        except SofiasError as e:
            mem.report(e, "conversa")
            self._schedule_retry()

    # ---- partes ----
    def _flush_archives(self, mem: SofiasMemory) -> None:
        for sid in self.store.pending_archives():
            try:
                mem.client.request("POST", f"/api/v1/sessions/{sid}/archive", {}, deadline=DEADLINE)
            except SofiasError as e:
                if not _gone(e):
                    raise
            self.store.unqueue_archive(sid)

    def _list_sessions(self, mem: SofiasMemory, *, status: str | None) -> list[dict[str, Any]]:
        """As Sessions do Elyder: `session_id` com o prefixo e `metadata.app`."""
        out: list[dict[str, Any]] = []
        for page in range(MAX_PAGES):
            data = mem.client.request("GET", "/api/v1/sessions?" + _q(limit=PAGE, offset=page * PAGE, status=status),
                                      deadline=DEADLINE)
            items = data.get("items")
            if not isinstance(items, list):
                raise SofiasError("unsupported", detail="lista de Sessions fora do formato")
            for s in items:
                if (isinstance(s, dict) and str(s.get("session_id", "")).startswith(PREFIX)
                        and isinstance(s.get("metadata"), dict) and s["metadata"].get("app") == APP
                        and _valid_uuid(s.get("session_uuid"))):
                    out.append(s)
            if len(items) < PAGE:
                break
        return out

    def _find(self, mem: SofiasMemory, conversation_id: str) -> dict[str, Any] | None:
        data = mem.client.request("GET", "/api/v1/sessions?" + _q(session_id=PREFIX + conversation_id, limit=1),
                                  deadline=DEADLINE)
        items = data.get("items")
        if not isinstance(items, list):
            raise SofiasError("unsupported", detail="lista de Sessions fora do formato")
        for s in items:
            if isinstance(s, dict) and _valid_uuid(s.get("session_uuid")):
                return s
        return None

    def _restore(self, mem: SofiasMemory, conv: str, sid: str) -> None:
        """O usuário ligou a chave de novo: a Session arquivada volta a receber mensagens."""
        try:
            mem.client.request("POST", f"/api/v1/sessions/{sid}/restore", {}, deadline=DEADLINE)
            log.info("Session da conversa restaurada (a chave foi ligada de novo)")
        except SofiasError as e:
            if not _gone(e):
                raise
            self.store.reset_session(conv)
        self.store.set_restore(False)

    def _ensure_session(self, mem: SofiasMemory, conv: str) -> str:
        found = self._find(mem, conv)
        if found is None:
            body = {"session_id": PREFIX + conv, "name": "Elyder",
                    "metadata": {"app": APP, "conversation_id": conv}}
            try:
                found = mem.client.request("POST", "/api/v1/sessions", body, deadline=DEADLINE)
            except SofiasError as e:
                if e.reason != "conflict":   # criada no meio: procura de novo
                    raise
                found = self._find(mem, conv)
                if found is None:
                    raise
        sid = _valid_uuid(found.get("session_uuid"))
        if not sid:
            raise SofiasError("unsupported", detail="Session sem session_uuid")
        if found.get("status") == "archived":
            if not self.store.restore_pending:
                raise _Archived(conv)
            self._restore(mem, conv, sid)
        if not self.store.set_session(conv, sid):
            raise _Cleared()
        return sid

    def _entries(self, mem: SofiasMemory, sid: str) -> list[dict[str, Any]]:
        """As MAX_TURNS mensagens mais recentes, em ordem. Lê do fim: uma conversa longa nunca
        volta sem as últimas mensagens."""
        msgs: list[dict[str, Any]] = []
        for page in range(MAX_PAGES):
            data = mem.client.request(
                "GET", f"/api/v1/sessions/{sid}/entries?" + _q(limit=PAGE, offset=page * PAGE, order="desc"),
                deadline=DEADLINE)
            items = data.get("items")
            if not isinstance(items, list):
                raise SofiasError("unsupported", detail="lista de entradas fora do formato")
            msgs += [m for m in map(_message, items) if m]
            if len(items) < PAGE or len(msgs) >= MAX_TURNS:
                break
        return msgs[:MAX_TURNS][::-1]

    def _reconcile(self, mem: SofiasMemory) -> None:
        """Ao abrir: o servidor vence. Cópia vazia → restaura a conversa ativa mais recente."""
        changed = False
        local, sid, _, empty = self.store.snapshot()
        if empty:
            sessions = self._list_sessions(mem, status="active")
            if sessions:
                s = max(sessions, key=lambda x: str(x.get("updated_at", "")))
                sid = _valid_uuid(s["session_uuid"])
                conv = (_valid_uuid(str(s["session_id"])[len(PREFIX):])
                        or _valid_uuid(s["metadata"].get("conversation_id")))
                if conv:
                    changed = self.store.replace_from_server(conv, sid, self._entries(mem, sid), expected=local)
                    if changed:
                        log.info("conversa restaurada do Sofias Memory (%d mensagens)", len(self.store.turns()))
        elif sid:
            try:
                msgs = self._entries(mem, sid)
            except SofiasError as e:
                if not _gone(e):
                    raise
                log.info("a Session desta conversa não existe mais no servidor; enviando de novo")
                self.store.reset_session(local)
                return
            changed = self.store.replace_from_server(local, sid, msgs, expected=local)
        if changed and self.on_restored:
            try:
                self.on_restored()
            except Exception:
                log.exception("aviso de conversa restaurada falhou")

    def _push(self, mem: SofiasMemory) -> None:
        conv, sid, pending, _ = self.store.snapshot()
        if not pending:
            return
        try:
            self._send(mem, conv, sid, pending)
        except SofiasError as e:
            if not _gone(e):
                raise
            # apagada fora do Elyder: cria outra e sobe a conversa inteira, não só o que faltava
            log.info("a Session desta conversa não existe mais no servidor; enviando de novo")
            self.store.reset_session(conv)
            now, _, pending, _ = self.store.snapshot()
            if now != conv:
                raise _Cleared() from None
            self._send(mem, conv, "", pending)

    def _send(self, mem: SofiasMemory, conv: str, sid: str, pending: list[dict[str, Any]]) -> None:
        sid = sid or self._ensure_session(mem, conv)
        sent = 0
        for msg in pending:
            if self._halt.is_set():
                break   # desligar ou apagar está esperando
            if conv != self.store.conversation_id:
                raise _Cleared()
            meta = {"turn_id": msg.get("turn_id", "")}
            if msg.get("via"):
                meta["via"] = msg["via"]
            body = {"external_id": msg["id"], "role": msg["role"], "content": msg["text"][:CONTENT_MAX],
                    "metadata": meta}
            try:
                mem.client.request("POST", f"/api/v1/sessions/{sid}/entries", body, deadline=DEADLINE)
            except SofiasError as e:
                if e.code == "SESSION_ARCHIVED":
                    raise _Archived(conv) from None
                if e.code != "IDEMPOTENCY_CONFLICT":
                    raise
                log.warning("uma mensagem já existe no servidor com outro conteúdo; mantida a do servidor")
            self.store.mark_synced(conv, [msg["id"]])
            sent += 1
        self.store.set_restore(False)
        log.info("conversa: %d mensagem(ns) enviada(s)", sent)


def _local_time(value: Any) -> str:
    """`created_at` vem em UTC; o arquivo e a tela usam a hora local, sem fuso."""
    try:
        d = datetime.fromisoformat(str(value))
    except ValueError:
        return ""
    return (d.astimezone().replace(tzinfo=None) if d.tzinfo else d).isoformat(timespec="seconds")


def _message(entry: Any) -> dict[str, Any] | None:
    """Uma SessionEntry do servidor (dado não confiável) como mensagem da conversa."""
    if not isinstance(entry, dict):
        return None
    role, content = entry.get("role"), entry.get("content")
    if role not in ("user", "assistant") or not isinstance(content, str) or not content.strip():
        return None
    msg_id = _valid_uuid(entry.get("external_id")) or _valid_uuid(entry.get("entry_id"))
    if not msg_id:
        return None
    meta = entry.get("metadata")
    if not isinstance(meta, dict):
        meta = {}
    out: dict[str, Any] = {"role": role, "text": content.strip(), "ts": _local_time(entry.get("created_at")),
                           "id": msg_id, "turn_id": _valid_uuid(meta.get("turn_id")) or msg_id}
    if meta.get("via") in ("voice", "text"):
        out["via"] = meta["via"]
    return out
