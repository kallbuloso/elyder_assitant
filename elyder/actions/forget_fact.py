"""Apaga um fato da memória, sempre em dois turnos: achar e ler; depois do "sim", apagar
(Slice 10, ADR 0007). Apagar não tem volta, então nada aqui age sem as duas falas do usuário.
"""

from __future__ import annotations

import logging
from typing import Any

from elyder.core.contracts import FactEdit, MemoryUnavailable, TurnInfo
from elyder.core.fact_edit import SEARCH_K, about_it, asked_to_forget, candidates, confirmed, options_text, picked

log = logging.getLogger("elyder.actions.forget_fact")

KEPT = "NADA foi apagado: "
MESSAGES = {
    "forgotten": ("apagado da memória; diga isso e avise, em poucas palavras, que a conversa ainda contém o "
                  "assunto (dá para limpar em Configurações, Assistente, Conversa). Não use mais esse fato"),
    "confirm": KEPT + "leia para o usuário o texto exato de `fact` e pergunte se pode apagar. Não tem volta",
    "choose": KEPT + "mais de um fato combina; leia as opções e pergunte qual, depois chame de novo com `option`",
    "needs_request": KEPT + "o usuário não pediu isso nesta fala. Não diga que apagou",
    "not_found": KEPT + ("nenhum fato guardado fala disso (pode nunca ter sido guardado). Diga isso ao usuário, "
                         "não ofereça apagar outro fato e, se o assunto não ficou claro, pergunte qual é"),
    "already_forgotten": "o usuário já apagou esse fato pela tela; diga isso em poucas palavras e não o use mais",
    "cancelled": KEPT + "o usuário cancelou o pedido na tela. Se ele quiser mesmo apagar, precisa pedir de novo",
    "busy": "esse fato já está sendo apagado pela tela; diga isso ao usuário",
    "changed": KEPT + "a conexão com a memória mudou; peça para o usuário repetir o pedido",
    "gone": "esse fato não existe mais na memória; diga isso ao usuário",
    "already_written": KEPT + "já mexi na memória neste turno; peça para o usuário repetir o pedido",
    "unknown": "não sei se apagou (a memória não respondeu a tempo); diga isso ao usuário",
    "not_configured": KEPT + "a memória não está configurada; diga isso ao usuário",
    "not_supported": KEPT + "este Sofias Memory não permite apagar fatos; diga isso ao usuário",
    "unavailable": KEPT + "a memória está indisponível agora; diga isso ao usuário",
    "not_saved": "não consegui apagar; o fato continua na memória. Diga isso ao usuário",
}


def _out(status: str, **extra: Any) -> dict[str, Any]:
    log.info("forget_fact → %s", status)   # o fato não vai para o log
    return {"status": status, "message": MESSAGES.get(status, MESSAGES["not_saved"]), **extra}


def forget_fact(parameters: dict[str, Any], memory: Any, turn: TurnInfo) -> dict[str, Any]:
    if not turn.user_started or not turn.turn_id:
        return _out("needs_request")
    if turn.wrote:
        return _out("already_written")

    edit = turn.edit if turn.edit and turn.edit.op == "forget" else None
    yes = bool(edit and edit.confirm and confirmed(turn.user_text, edit.options[0].item.content))
    if turn.forgotten and (yes or edit is None or not asked_to_forget(turn.user_text)):
        return _out("already_forgotten")
    if edit and yes:
        fact = edit.options[0].item
        result = turn.forget(edit) if turn.forget else memory.forget(fact.id, fact.content)
        if result.status in ("saved", "unknown"):
            turn.on_written and turn.on_written()
            return _out("forgotten" if result.status == "saved" else "unknown")
        return _out(result.reason if result.reason in MESSAGES else "not_saved")

    option = parameters.get("option")
    if edit and not edit.confirm and isinstance(option, (int, float)) and picked(turn.user_text, edit.options, int(option)):
        found = (edit.options[int(option) - 1],)
    elif asked_to_forget(turn.user_text):
        try:
            about = str(parameters.get("about", ""))
            hits = memory.search(about, SEARCH_K)
            found = candidates(about_it(hits, about, turn.user_text))
            log.info("forget_fact: %d achado(s), %d sobre o assunto", len(hits), len(found))
        except MemoryUnavailable as e:
            return _out(e.reason if e.reason in MESSAGES else "unavailable")
    else:
        return _out("needs_request")

    if not found:
        return _out("not_found")
    if turn.on_edit:
        turn.on_edit(FactEdit("forget", found, confirm=len(found) == 1))
    if len(found) > 1:
        return _out("choose", options=options_text(found))
    return _out("confirm", fact=found[0].item.content)


TOOL = {
    "name": "forget_fact",
    "description": (
        "Apaga para sempre um fato da memória de longo prazo. Use SÓ quando o usuário pedir para esquecer ou "
        "apagar. A primeira chamada só acha o fato: leia-o em voz alta e pergunte. Depois do sim do usuário, "
        "chame de novo para apagar."),
    "parameters": {
        "type": "object",
        "properties": {
            "about": {"type": "string", "description": "o assunto do fato, sem o nome do usuário (ex.: café)"},
            "option": {"type": "integer", "description": "o número escolhido pelo usuário, só depois de uma lista"},
        },
        "required": ["about"],
    },
    "handler": forget_fact,
}
