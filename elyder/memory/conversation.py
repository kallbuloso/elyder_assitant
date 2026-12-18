"""Conversa persistente: turnos e handle de retomada em data/conversation.json.

Portado do ChatStore do Jarvis, com uma conversa só. Quando vierem várias, o arquivo
vira uma lista com `id` e o resto do fluxo não muda.

Identidades (ADR 0005, item 9): a conversa tem um `conversation_id` estável, independente do
handle de retomada do Gemini, e cada mensagem tem um `id`. A pergunta do usuário e a resposta
compartilham o `turn_id`. Esses ids viram `conversation_uuid`/`turn_uuid` no Sofias Memory e o
Slice 09 reaproveita os mesmos. Limpar a conversa gera um `conversation_id` novo.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

log = logging.getLogger("elyder.conversation")

MAX_TURNS = 500   # o arquivo não cresce sem limite; o prompt usa só os últimos
VERSION = 2       # 2: conversation_id e ids por mensagem (o formato 1 é lido e completado)


def new_id() -> str:
    return str(uuid.uuid4())


def _valid_id(value: Any) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError):
        return ""


class ConversationStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._turns: list[dict[str, str]] = []
        self._handle: str | None = None
        self._conversation_id = ""
        upgrade = self._load()
        if not self._conversation_id:
            self._conversation_id = new_id()
        if upgrade:   # arquivo novo ou formato 1: grava já, para o id valer entre aberturas
            with self._lock:
                self._save()

    # ---- leitura ----
    def turns(self, limit: int | None = None) -> list[dict[str, str]]:
        with self._lock:
            items = self._turns[-limit:] if limit else self._turns
            return [dict(t) for t in items]

    @property
    def resume_handle(self) -> str | None:
        return self._handle

    @property
    def conversation_id(self) -> str:
        return self._conversation_id

    # ---- escrita ----
    def add(self, role: str, text: str, via: str = "", turn_id: str = "") -> None:
        """`via`: "voice" ou "text" — como o turno aconteceu (vazio em turnos antigos).
        `turn_id`: liga a pergunta à resposta; sem ele, a mensagem é o próprio turno."""
        text = text.strip()
        if not text:
            return
        msg_id = new_id()
        turn = {"role": role, "text": text, "ts": datetime.now().isoformat(timespec="seconds"),
                "id": msg_id, "turn_id": _valid_id(turn_id) or msg_id}
        if via:
            turn["via"] = via
        with self._lock:
            self._turns.append(turn)
            del self._turns[:-MAX_TURNS]
            self._save()

    def set_resume_handle(self, handle: str | None) -> None:
        with self._lock:
            if handle == self._handle:
                return
            self._handle = handle or None
            self._save()

    def clear(self) -> None:
        """Começa do zero: apaga as mensagens e o handle de retomada e abre outra conversa
        (`conversation_id` novo). A memória não é tocada."""
        with self._lock:
            self._turns, self._handle = [], None
            self._conversation_id = new_id()
            self._save()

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
                                    **({"via": str(t["via"])} if t.get("via") else {})})
            self._handle = str(raw.get("resume_handle") or "") or None
            self._conversation_id = _valid_id(raw.get("conversation_id"))
            return raw.get("version") != VERSION or not self._conversation_id
        except Exception as e:  # arquivo corrompido não pode derrubar o app
            log.warning("conversa ilegível em %s (%s); começando vazia", self.path, e)
            self._turns, self._handle = [], None
            return False

    def _save(self) -> None:
        data = {"version": VERSION, "conversation_id": self._conversation_id,
                "resume_handle": self._handle or "", "turns": self._turns}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)   # atômico: queda no meio não corrompe o arquivo
