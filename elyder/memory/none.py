"""Sem memória: o que o assistente usa quando nenhuma conexão está configurada (ADR 0005, item 1)."""

from __future__ import annotations

from ..core.contracts import MemoryHit, MemoryItem, MemoryUnavailable, RememberResult


class NoMemory:
    state = "not_configured"

    def all(self) -> list[MemoryItem]:
        return []

    def search(self, query: str, k: int = 4) -> list[MemoryHit]:
        raise MemoryUnavailable("not_configured")

    def describe(self, hits: list[MemoryHit]) -> str:
        return ""

    def remember(self, content: str, kind: str, *, conversation_id: str, turn_id: str) -> RememberResult:
        return RememberResult("not_saved", "not_configured")

    def correct(self, memory_id: str, content: str, *, conversation_id: str, turn_id: str) -> RememberResult:
        return RememberResult("not_saved", "not_configured")

    def forget(self, memory_id: str, content: str) -> RememberResult:
        return RememberResult("not_saved", "not_configured")
