"""A memória em uso. O Assistente e as ações apontam sempre para este mesmo objeto, que troca o
provider de dentro (Slice 08). Assim, salvar ou remover a conexão vale na hora, para todos, sem
reconectar ao Gemini. Uma chamada já em andamento termina no provider antigo.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from ..core.contracts import MemoryHit, MemoryItem, RememberResult
from .none import NoMemory

log = logging.getLogger("elyder.memory")


class MemoryRouter:
    def __init__(self, provider: Any = None) -> None:
        self._lock = threading.Lock()
        self._provider: Any = provider if provider is not None else NoMemory()

    @property
    def current(self) -> Any:
        with self._lock:
            return self._provider

    def swap(self, provider: Any) -> Any:
        """Troca o provider e devolve o anterior (para o chamador fechar, se precisar)."""
        new = provider if provider is not None else NoMemory()
        with self._lock:
            old, self._provider = self._provider, new
        log.info("memória em uso: %s", type(new).__name__)
        return old

    @property
    def state(self) -> str:
        return str(getattr(self.current, "state", "ok"))

    # ---- MemoryProvider ----
    def all(self) -> list[MemoryItem]:
        return self.current.all()

    def search(self, query: str, k: int = 4) -> list[MemoryHit]:
        return self.current.search(query, k)

    def describe(self, hits: list[MemoryHit]) -> str:
        return self.current.describe(hits)

    # ---- MemoryWriter ----
    def remember(self, content: str, kind: str, *, conversation_id: str, turn_id: str) -> RememberResult:
        provider = self.current
        writer = getattr(provider, "remember", None)
        if writer is None:
            return RememberResult("not_saved", "not_supported")
        return writer(content, kind, conversation_id=conversation_id, turn_id=turn_id)
