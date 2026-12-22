"""Conversa persistente: turnos e handle de retomada em data/conversation.json.

Portado do ChatStore do Jarvis, com uma conversa só. Quando vierem várias, o arquivo
vira uma lista com `id` e o resto do fluxo não muda.

Identidades (ADR 0005, item 9): a conversa tem um `conversation_id` estável, independente do
handle de retomada do Gemini, e cada mensagem tem um `id`. A pergunta do usuário e a resposta
compartilham o `turn_id`. Esses ids viram `conversation_uuid`/`turn_uuid` no Sofias Memory e o
Slice 09 reaproveita os mesmos. Limpar a conversa gera um `conversation_id` novo.

Slice 09 (ADR 0006): com a conversa no Sofias Memory, este arquivo é cópia e fila de envio.
Cada mensagem guarda `synced`; a conversa guarda o `session_uuid` e os arquivamentos pendentes.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from datetime import datetime
from collections.abc import Callable
from pathlib import Path
from typing import Any

log = logging.getLogger("elyder.conversation")

MAX_TURNS = 500   # o arquivo não cresce sem limite; o prompt usa só os últimos
VERSION = 3       # 3: synced, session_uuid e arquivamentos pendentes (1 e 2 são lidos e completados)


def new_id() -> str:
    return str(uuid.uuid4())


def _valid_id(value: Any) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError):
        return ""


class ConversationStore:
    def __init__(self, path: Path, *, on_add: Callable[[], None] | None = None) -> None:
        self.path = path
        self.on_add = on_add            # há o que enviar: mensagem salva ou conversa limpa (Slice 09)
        # com o envio ligado, o que ainda não subiu nunca é descartado pelo limite de mensagens
        self.keep_unsent: Callable[[], bool] = lambda: False
        self._lock = threading.Lock()
        self._turns: list[dict[str, Any]] = []
        self._handle: str | None = None
        self._conversation_id = ""
        self._session_uuid = ""
        self._archives: list[str] = []   # Sessions a arquivar no servidor (fila)
        self._restore = False            # o usuário ligou de novo: a Session arquivada pode voltar
        upgrade = self._load()
        if not self._conversation_id:
            self._conversation_id = new_id()
        if upgrade:   # arquivo novo ou formato 1: grava já, para o id valer entre aberturas
            with self._lock:
                self._save()

    # ---- leitura ----
    def turns(self, limit: int | None = None) -> list[dict[str, Any]]:
        """As mensagens para a tela e o prompt, sem a marca interna de envio."""
        with self._lock:
            items = self._turns[-limit:] if limit else self._turns
            return [{k: v for k, v in t.items() if k != "synced"} for t in items]

    @property
    def resume_handle(self) -> str | None:
        return self._handle

    @property
    def conversation_id(self) -> str:
        return self._conversation_id

    @property
    def session_uuid(self) -> str:
        return self._session_uuid

    def snapshot(self) -> tuple[str, str, list[dict[str, Any]], bool]:
        """(conversa, Session, mensagens não enviadas, vazia?) do mesmo instante: a voz e o
        "Limpar conversa" mexem na conversa enquanto a sincronização fala com o servidor."""
        with self._lock:
            return (self._conversation_id, self._session_uuid,
                    [dict(t) for t in self._turns if not t.get("synced")], not self._turns)

    @property
    def restore_pending(self) -> bool:
        return self._restore

    def unsynced(self) -> list[dict[str, Any]]:
        """As mensagens que ainda não subiram, na ordem da conversa."""
        with self._lock:
            return [dict(t) for t in self._turns if not t.get("synced")]

    def pending_archives(self) -> list[str]:
        with self._lock:
            return list(self._archives)

    # ---- escrita ----
    def add(self, role: str, text: str, via: str = "", turn_id: str = "") -> None:
        """`via`: "voice" ou "text" — como o turno aconteceu (vazio em turnos antigos).
        `turn_id`: liga a pergunta à resposta; sem ele, a mensagem é o próprio turno."""
        text = text.strip()
        if not text:
            return
        msg_id = new_id()
        turn: dict[str, Any] = {"role": role, "text": text, "ts": datetime.now().isoformat(timespec="seconds"),
                                "id": msg_id, "turn_id": _valid_id(turn_id) or msg_id}
        if via:
            turn["via"] = via
        turn["synced"] = False
        with self._lock:
            self._turns.append(turn)
            self._trim()
            self._save()
        self._changed()

    def _changed(self) -> None:
        if self.on_add:
            try:
                self.on_add()
            except Exception:
                log.exception("aviso de mudança na conversa falhou")

    def _trim(self) -> None:
        """Limita o arquivo a MAX_TURNS, das mais antigas para as novas (com a trava presa)."""
        excess = len(self._turns) - MAX_TURNS
        if excess <= 0:
            return
        if not self.keep_unsent():
            del self._turns[:excess]
            return
        kept = []
        for t in self._turns:
            if excess > 0 and t.get("synced"):
                excess -= 1
            else:
                kept.append(t)
        self._turns = kept

    # ---- Slice 09: envio ao Sofias Memory ----
    def set_session(self, conversation_id: str, session_uuid: str) -> bool:
        """Grava a Session da conversa. Se a conversa foi limpa enquanto a Session era criada,
        ela vai para a fila de arquivamento e a resposta é False."""
        with self._lock:
            if conversation_id != self._conversation_id:
                if session_uuid and session_uuid not in self._archives:
                    self._archives.append(session_uuid)
                    self._save()
                return False
            if session_uuid != self._session_uuid:
                self._session_uuid = session_uuid
                self._save()
            return True

    def reset_session(self, conversation_id: str) -> None:
        """A Session desta conversa não existe mais no servidor: tudo volta a "não enviado"."""
        with self._lock:
            if conversation_id != self._conversation_id:
                return
            self._session_uuid = ""
            for t in self._turns:
                t["synced"] = False
            self._save()

    def set_restore(self, pending: bool) -> None:
        with self._lock:
            if pending != self._restore:
                self._restore = pending
                self._save()

    def mark_synced(self, conversation_id: str, ids: list[str]) -> None:
        with self._lock:
            if conversation_id != self._conversation_id:
                return   # a conversa foi limpa durante o envio
            want = set(ids)
            for t in self._turns:
                if t["id"] in want:
                    t["synced"] = True
            self._trim()
            self._save()

    def forget_server(self) -> None:
        """As Sessions foram apagadas no servidor: tudo volta a "não enviado", sem Session."""
        with self._lock:
            self._session_uuid, self._archives = "", []
            for t in self._turns:
                t["synced"] = False
            self._save()

    def archive_current(self) -> None:
        """Põe a Session atual na fila de arquivamento (a chave foi desligada). A conversa
        continua a mesma; ao ligar de novo, a Session é restaurada."""
        with self._lock:
            if self._session_uuid and self._session_uuid not in self._archives:
                self._archives.append(self._session_uuid)
                self._save()

    def unqueue_archive(self, session_uuid: str) -> None:
        with self._lock:
            if session_uuid in self._archives:
                self._archives.remove(session_uuid)
                self._save()

    def replace_from_server(self, conversation_id: str, session_uuid: str,
                            messages: list[dict[str, Any]], *, expected: str) -> bool:
        """O servidor vence: a conversa passa a ser `messages` (já enviadas), seguidas das
        mensagens locais que ainda não subiram, inclusive as ditas durante a leitura.
        `expected`: a conversa local quando a leitura começou; se ela foi limpa no meio, nada
        muda. Devolve se algo mudou."""
        with self._lock:
            if self._conversation_id != expected:
                return False
            same = conversation_id == self._conversation_id
            before = [(t["id"], t["role"], t["text"]) for t in self._turns]
            local_ts = {t["id"]: t["ts"] for t in self._turns if t.get("ts")}   # a hora em que foi dita
            tail = [t for t in self._turns if not t.get("synced")]
            server_ids = {m["id"] for m in messages}
            new = ([{**m, "ts": local_ts.get(m["id"], m["ts"]), "synced": True} for m in messages]
                   + [t for t in tail if t["id"] not in server_ids])
            if not same:
                self._handle = None   # a sessão do Gemini era de outra conversa
            self._conversation_id, self._session_uuid, self._turns = conversation_id, session_uuid, new
            self._trim()
            self._save()
            return not same or before != [(t["id"], t["role"], t["text"]) for t in self._turns]

    def set_resume_handle(self, handle: str | None) -> None:
        with self._lock:
            if handle == self._handle:
                return
            self._handle = handle or None
            self._save()

    def clear(self) -> None:
        """Começa do zero: apaga as mensagens e o handle de retomada e abre outra conversa
        (`conversation_id` novo). A memória não é tocada. A Session da conversa antiga, se
        existir, entra na fila de arquivamento (Slice 09)."""
        with self._lock:
            if self._session_uuid and self._session_uuid not in self._archives:
                self._archives.append(self._session_uuid)
            self._turns, self._handle = [], None
            self._conversation_id, self._session_uuid, self._restore = new_id(), "", False
            self._save()
        self._changed()

    # ---- arquivo ----
    def _load(self) -> bool:
        """Devolve True se o arquivo precisa ser gravado já (não existe ou está no formato 1).
        Arquivo ilegível não é sobrescrito na abertura: só na próxima mensagem, como antes."""
        if not self.path.exists():
            return True
        try:
            raw: Any = json.loads(self.path.read_text(encoding="utf-8"))
            turns = [t for t in raw.get("turns", []) if t.get("role") in ("user", "assistant") and t.get("text")]
            self._turns = []
            for t in turns:
                msg_id = _valid_id(t.get("id")) or new_id()
                self._turns.append({"role": str(t["role"]), "text": str(t["text"]), "ts": str(t.get("ts", "")),
                                    "id": msg_id, "turn_id": _valid_id(t.get("turn_id")) or msg_id,
                                    **({"via": str(t["via"])} if t.get("via") else {}),
                                    "synced": t.get("synced") is True})
            self._handle = str(raw.get("resume_handle") or "") or None
            self._conversation_id = _valid_id(raw.get("conversation_id"))
            self._session_uuid = _valid_id(raw.get("session_uuid"))
            self._restore = raw.get("restore_pending") is True
            self._archives = [u for u in (_valid_id(a) for a in raw.get("pending_archives") or []) if u]
            return raw.get("version") != VERSION or not self._conversation_id
        except Exception as e:  # arquivo corrompido não pode derrubar o app
            log.warning("conversa ilegível em %s (%s); começando vazia", self.path, e)
            self._turns, self._handle = [], None
            return False

    def _save(self) -> None:
        data = {"version": VERSION, "conversation_id": self._conversation_id,
                "session_uuid": self._session_uuid, "pending_archives": self._archives,
                "restore_pending": self._restore,
                "resume_handle": self._handle or "", "turns": self._turns}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)   # atômico: queda no meio não corrompe o arquivo
