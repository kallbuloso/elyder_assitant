"""Busca memórias do usuário e acende no HUD as que foram usadas."""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger("elyder.actions.recall_memory")


def recall_memory(parameters: dict[str, Any], memory: Any, hud: Any) -> dict[str, Any]:
    hits = memory.search(str(parameters.get("query", "")))
    hud.show_recall(hits)
    log.info("recall %r → %s", parameters, [h.item.id for h in hits])
    return {"memories": memory.describe(hits) or "nenhuma memória encontrada"}


TOOL = {
    "name": "recall_memory",
    "description": "Busca memórias do usuário (rotina, projetos, pessoas, conhecimento).",
    "parameters": {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "o que procurar"}},
        "required": ["query"],
    },
    "handler": recall_memory,
}
