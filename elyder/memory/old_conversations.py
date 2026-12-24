"""Reler e apagar conversas antigas do Sofias Memory (Slice 12, ADR 0006).

Só leitura e exclusão, a pedido da tela: nada daqui vai para o assistente, para o arquivo local ou
para o log. O app só lê e apaga Sessions do Elyder que ele mesmo listou nesta execução, e nunca a
da conversa atual. Usa a conexão, o contrato e o estado de memória do Slice 09.
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .session_sync import DEADLINE, PAGE, PREFIX, SessionSync, _gone, _local_time, _message, _q, _valid_uuid
from .sofias import SofiasError, SofiasMemory

log = logging.getLogger("elyder.memory.antigas")

TITLES = 20        # conversas por pedido de título
TITLE_SCAN = 10    # quantas mensagens do começo olhar atrás da primeira do usuário
TITLE_MAX = 90
WORKERS = 4


class OldConversations:
    def __init__(self, sync: SessionSync) -> None:
        self._sync = sync
        self._lock = threading.Lock()
        self._client: Any = None            # a conexão em que a lista foi lida
        self._listed: dict[str, str] = {}   # session_uuid → conversation_id

    # ---- tela ----
    def list(self) -> dict[str, Any]:
        """Todas, da mais nova para a mais velha, sem a atual. Título e total vêm em `titles`."""
        mem = self._sync._mem()
        if mem is None:
            return {"ok": False, "reason": "not_configured"}
        try:
            supported, can_delete = self._sync._check(mem)
            if not supported:
                return {"ok": False, "reason": "unsupported"}
            sessions = self._sync._list_sessions(mem, status=None)
        except SofiasError as e:
            return {"ok": False, "reason": mem.report(e, "lista de conversas")}
        mem.report_ok()
        found = {_valid_uuid(s["session_uuid"]): s for s in sessions}
        listed = {sid: str(s["session_id"])[len(PREFIX):] for sid, s in found.items()}
        listed = {sid: conv for sid, conv in listed.items() if not self._is_current(sid, conv)}
        with self._lock:
            self._client, self._listed = mem.client, listed
        ids = sorted(listed, key=lambda sid: str(found[sid].get("created_at", "")), reverse=True)
        return {"ok": True, "can_delete": can_delete,
                "items": [{"id": sid, "started": _local_time(found[sid].get("created_at"))} for sid in ids]}

    def titles(self, ids: Any) -> dict[str, Any]:
        """{id: {title, total}}. O que falhar fica de fora: a tela mostra só a data."""
        mem = self._sync._mem()
        wanted = [i for i in ids if isinstance(i, str) and self._known(mem, i)][:TITLES] if isinstance(ids, list) else []
        if mem is None or not wanted:
            return {"ok": True, "items": {}}
        down = threading.Event()   # fora do ar: não espera o prazo de cada uma

        def one(sid: str) -> tuple[str, dict[str, Any]] | None:
            if down.is_set():
                return None
            try:
                items, total = self._entries(mem, sid, limit=TITLE_SCAN, order="asc")
            except SofiasError as e:
                if e.reason in ("unavailable", "rejected"):
                    down.set()
                log.info("título de uma conversa não veio: %s", e.detail or e.reason)
                return None
            msgs = [m for m in map(_message, items) if m]
            first = next((m for m in msgs if m["role"] == "user"), msgs[0] if msgs else None)
            text = " ".join(first["text"].split()) if first else ""
            return sid, {"title": text if len(text) <= TITLE_MAX else text[:TITLE_MAX - 1].rstrip() + "…", "total": total}

        with ThreadPoolExecutor(WORKERS, thread_name_prefix="sofias-titulos") as pool:
            return {"ok": True, "items": dict(r for r in pool.map(one, wanted) if r)}

    def read(self, session_uuid: str, offset: Any = 0) -> dict[str, Any]:
        """Uma página, em ordem de leitura. `offset` conta do fim; `next` é o da página anterior."""
        mem = self._sync._mem()
        if mem is None:
            return {"ok": False, "reason": "not_configured"}
        if not self._known(mem, session_uuid):
            return {"ok": False, "reason": "not_listed"}
        start = offset if isinstance(offset, int) and offset > 0 else 0
        try:
            items, total = self._entries(mem, session_uuid, limit=PAGE, offset=start, order="desc")
        except SofiasError as e:
            if _gone(e):
                self._drop(session_uuid)
                return {"ok": False, "reason": "gone"}
            return {"ok": False, "reason": mem.report(e, "leitura de conversa")}
        mem.report_ok()
        seen = start + len(items)
        return {"ok": True, "total": total, "next": seen if items and seen < total else None,
                "messages": [{"id": m["id"], "role": m["role"], "text": m["text"], "ts": m["ts"], "via": m.get("via", "")}
                             for m in map(_message, reversed(items)) if m]}

    def delete(self, session_uuid: str) -> dict[str, Any]:
        mem = self._sync._mem()
        if mem is None:
            return {"ok": False, "reason": "not_configured"}
        if not self._known(mem, session_uuid):
            return {"ok": False, "reason": "not_listed"}
        try:
            _, can_delete = self._sync._check(mem)
            if not can_delete:
                return {"ok": False, "reason": "unsupported"}
        except SofiasError as e:
            return {"ok": False, "reason": mem.report(e, "apagar conversa")}
        try:
            mem.client.request("DELETE", f"/api/v1/sessions/{session_uuid}", deadline=DEADLINE)
        except SofiasError as e:
            if not _gone(e):   # já apagada por fora conta como apagada
                state = mem.report(e, "apagar conversa")
                return {"ok": False, "reason": "unknown" if state == "unavailable" and e.sent else state}
        mem.report_ok()
        self._drop(session_uuid)
        log.info("uma conversa antiga foi apagada do Sofias Memory")
        return {"ok": True}

    # ---- internos ----
    def _is_current(self, session_uuid: str, conversation_id: str) -> bool:
        store = self._sync.store
        return conversation_id == store.conversation_id or session_uuid == store.session_uuid

    def _known(self, mem: SofiasMemory | None, session_uuid: str) -> bool:
        with self._lock:
            conv = self._listed.get(session_uuid)
            same = mem is not None and mem.client is self._client
        return same and conv is not None and not self._is_current(session_uuid, conv)

    def _drop(self, session_uuid: str) -> None:
        with self._lock:
            self._listed.pop(session_uuid, None)
        self._sync.store.unqueue_archive(session_uuid)

    @staticmethod
    def _entries(mem: SofiasMemory, sid: str, **page: Any) -> tuple[list[Any], int]:
        data = mem.client.request("GET", f"/api/v1/sessions/{sid}/entries?" + _q(**page), deadline=DEADLINE)
        items, total = data.get("items"), data.get("total")
        if not isinstance(items, list) or not isinstance(total, int):
            raise SofiasError("unsupported", detail="lista de entradas fora do formato")
        return items, total
