"""Troca um fato da memória pelo novo (Slice 10, ADR 0007). Com pedido claro na fala do usuário e um
só fato combinando, age na hora e devolve o antes e o depois. Com mais de um, o usuário escolhe.
Sem pedido claro, pergunta antes.
"""

from __future__ import annotations

import logging
from typing import Any

from elyder.core.contracts import FactEdit, MemoryUnavailable, TurnInfo
from elyder.core.fact_edit import SEARCH_K, about_it, asked_to_correct, candidates, confirmed, options_text, picked

log = logging.getLogger("elyder.actions.correct_fact")

KEPT = "NADA foi corrigido: "
MESSAGES = {
    "corrected": "corrigido; diga em poucas palavras o antes (`before`) e o depois (`after`)",
    "confirm": KEPT + "o pedido não ficou claro. Leia `before` e `after` e pergunte se pode trocar",
    "choose": KEPT + "mais de um fato combina; leia as opções e pergunte qual, depois chame de novo com `option`",
    "needs_request": KEPT + "não há pedido do usuário nesta fala. Não diga que corrigiu",
    "not_found": KEPT + ("não encontrei um fato sobre isso; diga isso e pergunte se ele quer que você guarde como "
                         "fato novo"),
    "same": KEPT + "o fato guardado já diz isso",
    "gone": KEPT + "esse fato mudou ou não existe mais; busque de novo",
    "already_written": KEPT + "já mexi na memória neste turno; peça para o usuário repetir o pedido",
    "unknown": "não sei se corrigiu (a memória não respondeu a tempo); diga isso ao usuário",
    "not_configured": KEPT + "a memória não está configurada; diga isso ao usuário",
    "not_supported": KEPT + "este Sofias Memory não permite corrigir fatos; diga isso ao usuário",
    "unavailable": KEPT + "a memória está indisponível agora; diga isso ao usuário",
    "not_saved": KEPT + "a memória recusou; diga que não conseguiu corrigir",
}


def _out(status: str, **extra: Any) -> dict[str, Any]:
    log.info("correct_fact → %s", status)   # os fatos não vão para o log
    return {"status": status, "message": MESSAGES.get(status, MESSAGES["not_saved"]), **extra}


def correct_fact(parameters: dict[str, Any], memory: Any, turn: TurnInfo) -> dict[str, Any]:
    new = " ".join(str(parameters.get("new_fact", "")).split())
    if not turn.user_started or not turn.turn_id:
        return _out("needs_request")
    if turn.wrote:
        return _out("already_written")

    edit = turn.edit if turn.edit and turn.edit.op == "correct" else None
    option = parameters.get("option")
    if edit and edit.confirm and confirmed(turn.user_text, edit.options[0].item.content, edit.new_fact):
        return _apply(edit.options[0], edit.new_fact, memory, turn)   # o que foi lido, não o que veio agora
    if edit and not edit.confirm and isinstance(option, (int, float)) and picked(turn.user_text, edit.options, int(option)):
        return _apply(edit.options[int(option) - 1], edit.new_fact, memory, turn)

    if not new:
        return _out("needs_request")
    try:
        about = str(parameters.get("about", "")) or new
        hits = memory.search(about, SEARCH_K)
        found = candidates(about_it(hits, about, turn.user_text))
        log.info("correct_fact: %d achado(s), %d sobre o assunto", len(hits), len(found))
    except MemoryUnavailable as e:
        return _out(e.reason if e.reason in MESSAGES else "unavailable")
    if not found:
        return _out("not_found")
    asked = asked_to_correct(turn.user_text)
    if len(found) == 1 and asked:
        return _apply(found[0], new, memory, turn)
    if turn.on_edit:
        turn.on_edit(FactEdit("correct", found, new_fact=new, confirm=len(found) == 1))
    if len(found) > 1:
        return _out("choose", options=options_text(found))
    return _out("confirm", before=found[0].item.content, after=new)


def _apply(hit: Any, new: str, memory: Any, turn: TurnInfo) -> dict[str, Any]:
    old = hit.item
    if old.content.casefold().rstrip(".") == new.casefold().rstrip("."):
        return _out("same")
    result = memory.correct(old.id, new, conversation_id=turn.conversation_id, turn_id=turn.turn_id)
    if result.status in ("saved", "unknown"):
        turn.on_written and turn.on_written()
        if result.status == "saved" and turn.on_gone:
            turn.on_gone(old.id)   # o texto antigo sai das listas da tela
        return _out("corrected", before=old.content, after=new) if result.status == "saved" else _out("unknown")
    return _out(result.reason if result.reason in MESSAGES else "not_saved")


TOOL = {
    "name": "correct_fact",
    "description": (
        "Troca um fato já guardado na memória pelo novo, quando o usuário corrige ou atualiza algo sobre ele "
        "(\"na verdade…\", \"agora prefiro…\", \"não moro mais…\"). Não use para fatos novos."),
    "parameters": {
        "type": "object",
        "properties": {
            "about": {"type": "string", "description": "o assunto do fato antigo, sem o nome do usuário (ex.: café)"},
            "new_fact": {"type": "string",
                         "description": ('o fato correto, completo, numa frase curta que comece com "O usuário", sem o '
                                         'nome dele')},
            "option": {"type": "integer", "description": "o número escolhido pelo usuário, só depois de uma lista"},
        },
        "required": ["about", "new_fact"],
    },
    "handler": correct_fact,
}
