"""Conversa persistente: turnos e handle de retomada em data/conversation.json.

Portado do ChatStore do Jarvis, com uma conversa só. Quando vierem várias, o arquivo
vira uma lista com `id` e o resto do fluxo não muda.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

log = logging.getLogger("elyder.conversation")

MAX_TURNS = 500   # o arquivo não cresce sem limite; o prompt usa só os últimos


class ConversationStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._turns: list[dict[str, str]] = []
        self._handle: str | None = None
        self._load()

    # ---- leitura ----
    def turns(self, limit: int | None = None) -> list[dict[str, str]]:
        with self._lock:
            items = self._turns[-limit:] if limit else self._turns
            return [dict(t) for t in items]

    @property
    def resume_handle(self) -> str | None:
        return self._handle

    # ---- escrita ----
    def add(self, role: str, text: str, via: str = "") -> None:
        """`via`: "voice" ou "text" — como o turno aconteceu (vazio em turnos antigos)."""
        text = text.strip()
        if not text:
            return
        turn = {"role": role, "text": text, "ts": datetime.now().isoformat(timespec="seconds")}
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
        """Começa do zero: apaga as mensagens e o handle de retomada (a memória não é tocada)."""
        with self._lock:
            self._turns, self._handle = [], None
            self._save()

    # ---- arquivo ----
    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw: Any = json.loads(self.path.read_text(encoding="utf-8"))
            turns = raw.get("turns", [])
            self._turns = [{"role": str(t["role"]), "text": str(t["text"]), "ts": str(t.get("ts", "")),
                            **({"via": str(t["via"])} if t.get("via") else {})}
                           for t in turns if t.get("role") in ("user", "assistant") and t.get("text")]
            self._handle = str(raw.get("resume_handle") or "") or None
        except Exception as e:  # arquivo corrompido não pode derrubar o app
            log.warning("conversa ilegível em %s (%s); começando vazia", self.path, e)
            self._turns, self._handle = [], None

    def _save(self) -> None:
        data = {"version": 1, "resume_handle": self._handle or "", "turns": self._turns}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)   # atômico: queda no meio não corrompe o arquivo
