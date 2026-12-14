"""Memória fake: carrega data/memories.json (local, fora do git) e faz busca por
sobreposição de termos. Sem o arquivo, começa vazia.

Mesmo contrato que o adapter do Sofias Memory vai cumprir (MemoryProvider).
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from ..core.contracts import MemoryHit, MemoryItem

_STOP = set("a o e de da do das dos pra para com que no na nos nas um uma meu minha".split())


def _tokens(text: str) -> set[str]:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+", t) if len(w) > 2 and w not in _STOP}


class FakeMemory:
    def __init__(self, path: Path) -> None:
        raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        self._items = [MemoryItem(**{**r, "related": tuple(r.get("related", ()))}) for r in raw]
        self._by_id = {m.id: m for m in self._items}
        self._tok = {m.id: _tokens(f"{m.label} {m.content}") for m in self._items}

    def all(self) -> list[MemoryItem]:
        return list(self._items)

    def search(self, query: str, k: int = 4) -> list[MemoryHit]:
        q = _tokens(query)
        if not q:
            return []
        scored = []
        for m in self._items:
            overlap = len(q & self._tok[m.id])
            if overlap:
                scored.append((overlap / len(q), m))
        scored.sort(key=lambda x: x[0], reverse=True)
        if not scored:
            return []
        best_score, best = scored[0]
        hits = [MemoryHit(best, min(0.99, 0.6 + best_score * 0.39))]
        # vizinhos no grafo entram com score derivado: é isso que o HUD desenha
        for rid in best.related:
            if rid in self._by_id and len(hits) < k:
                own = next((s for s, m in scored if m.id == rid), 0.0)
                hits.append(MemoryHit(self._by_id[rid], min(0.95, 0.55 + own * 0.4)))
        return hits

    def describe(self, hits: list[MemoryHit]) -> str:
        return "\n".join(f"- {h.item.label}: {h.item.content}" for h in hits)
