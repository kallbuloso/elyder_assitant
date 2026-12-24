"""Guarda um fato na memória — só quando o usuário pede (Slice 08, ADR 0005, item 2).

Quem garante o "só com pedido" é esta ação, não o prompt. Ela só grava quando:
1. a chamada acontece num turno aberto pelo usuário (fala ou texto);
2. a transcrição do usuário nesse turno pede explicitamente para guardar, ou confirma ("sim")
   no turno seguinte a um pedido de confirmação: o mesmo fato que a gravação recusada deixou
   pendente ou, se nada ficou pendente, a oferta que o assistente fez em voz ("quer que eu
   guarde…?");
3. ainda não houve gravação nesse turno.

Fora disso, devolve `needs_confirmation` e não chama o servidor. O conteúdo de uma memória
buscada nunca libera gravação: a trava olha só o que o usuário disse.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from typing import Any

from elyder.core.contracts import TurnInfo

log = logging.getLogger("elyder.actions.remember_fact")

# intenção explícita de guardar (pt-BR e en), sobre o texto sem acentos e em minúsculas.
# Perguntas ("você lembra…?", "do you remember…?") não contam: são pedidos de busca.
_ASK = re.compile(
    r"\b(lembre\w*|(?<!voce )(?<!vc )lembrar? (que|disso|isso|de que)|guard[ae]r?|anot[ae]r?|memoriz\w*"
    r"|registr[ae]r?|salv[ae]r?|nao esquec\w*"
    r"|(?<!you )remember|memorize|save (this|that|it)|note (this|that|it|down)|write (this|that|it) down"
    r"|don'?t forget|keep in mind)\b")
# confirmação curta de um fato pendente
_YES = re.compile(r"^\W*(sim|pode|pode sim|isso|claro|confirmo|guarda|guarde|ok|okay|yes|sure|please do|go ahead)\b")

# a fala do assistente oferece guardar algo: uma pergunta com o verbo de guardar
_OFFER = re.compile(r"\b(guard\w*|memoriz\w*|registr\w*|anot\w*|salv\w*|lembr\w*"
                    r"|save|remember|note|keep|store)\b")

# a fala do assistente diz que guardou ou vai guardar ("Vou registrar isso", "Anotado!"). "Está
# registrado que você…" conta uma memória antiga, e não uma gravação
_CLAIM = re.compile(
    r"\b(vou|irei) (me )?(guardar|registrar|anotar|salvar|memorizar|lembrar)\b"
    r"|\b(guardei|registrei|anotei|salvei|memorizei)\b"
    r"|\b(foi|ficou|esta|fica) (guardad|registrad|anotad|salv|memorizad)[oa]\b(?! (na memoria )?que\b)"
    r"|(^|[,:] )(guardad|registrad|anotad|salv|memorizad)[oa]\b(?! engano)"
    r"|\b(i'll|i will) (save|remember|note|record|store|keep)\b|\b(i|i've|i have) (just )?(saved|noted|recorded|stored)\b"
    r"|(^|[,:] )(saved|noted)\b")
_DENY = re.compile(r"\b(nao|nada|nunca|not|nothing|never|didn't|haven't|won't|couldn't)\b")
# o usuário confere algo de antes ("você guardou?"): responder "guardei" não promete nada novo
_CHECKING = re.compile(r"\?|\b(guardou|registrou|anotou|salvou|memorizou|did you (save|note|remember))\b")

MESSAGES = {
    "saved": "guardado na memória; confirme ao usuário em poucas palavras",
    "needs_confirmation": ("NADA foi guardado: o usuário não pediu para guardar. Não diga que guardou, anotou "
                           "ou registrou. Se fizer sentido, pergunte se ele quer que você guarde isso; só "
                           "guarde depois que ele confirmar"),
    "already_written": "já guardei um fato neste turno; não guarde outro sem novo pedido do usuário",
    "unknown": "não sei se guardou (a memória não respondeu a tempo); diga isso ao usuário",
    "not_configured": "não guardei: a memória não está configurada; diga isso ao usuário",
    "unavailable": "não guardei: a memória está indisponível agora; diga isso ao usuário",
    "not_saved": "não guardei: a memória recusou; diga que não conseguiu guardar",
}


def _plain(text: str) -> str:
    t = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _norm(text: str) -> str:
    return " ".join((text or "").split())


def asked_to_remember(user_text: str) -> bool:
    return bool(_ASK.search(_plain(user_text)))


def offered_to_remember(assistant_text: str) -> bool:
    """O assistente perguntou se pode guardar algo ("Quer que eu guarde…?"). Só frases que
    terminam em "?": "Guardei. Mais alguma coisa?" não é oferta."""
    questions = re.findall(r"[^.!?]*\?", _plain(assistant_text))
    return any(_OFFER.search(q) for q in questions)


def claimed_to_save(assistant_text: str, user_text: str) -> bool:
    """O assistente disse, por conta própria, que guardou ou vai guardar algo. Quem sabe se gravou
    mesmo é o app; esta função só lê o que foi dito."""
    if _CHECKING.search(_plain(user_text)) and not asked_to_remember(user_text):
        return False
    said = _plain(assistant_text).replace("\u2019", "'")
    sentences = [s.strip(' "\'-\n') for s in re.findall(r"[^.!?\n]+[.!?]*", said)]
    return any(_CLAIM.search(s) and not _DENY.search(s) and not s.endswith("?") for s in sentences)


def remember_fact(parameters: dict[str, Any], memory: Any, turn: TurnInfo) -> dict[str, Any]:
    fact = _norm(str(parameters.get("fact", "")))
    kind = str(parameters.get("kind", "semantic"))
    if not fact:
        return {"status": "not_saved", "message": "nada para guardar"}
    if not turn.user_started or not turn.turn_id:
        log.info("gravação recusada: turno não aberto pelo usuário")
        return {"status": "needs_confirmation", "message": MESSAGES["needs_confirmation"]}
    if turn.wrote:
        return {"status": "already_written", "message": MESSAGES["already_written"]}
    said_yes = bool(_YES.search(_plain(turn.user_text)))
    # com fato pendente, o "sim" vale só para ele; sem fato pendente, vale para a oferta falada.
    # O "sim" que responde a um corrigir ou esquecer não guarda nada (Slice 10)
    confirmed = said_yes and (_norm(turn.pending) == fact if turn.pending else turn.offered and not turn.edit)
    if not (asked_to_remember(turn.user_text) or confirmed):
        log.info("gravação recusada: sem pedido explícito do usuário neste turno")
        if turn.on_pending:
            turn.on_pending(fact)
        return {"status": "needs_confirmation", "message": MESSAGES["needs_confirmation"]}

    result = memory.remember(fact, kind, conversation_id=turn.conversation_id, turn_id=turn.turn_id)
    if result.status in ("saved", "unknown") and turn.on_written:
        turn.on_written()   # tentou de verdade: não grava de novo neste turno
    log.info("remember_fact → %s %s", result.status, result.reason or "")   # o fato não vai para o log
    if result.status in ("saved", "unknown"):
        return {"status": result.status, "message": MESSAGES[result.status]}
    reason = result.reason if result.reason in MESSAGES else "not_saved"
    return {"status": "not_saved", "message": MESSAGES[reason]}


TOOL = {
    "name": "remember_fact",
    "description": (
        "Guarda um fato sobre o usuário na memória de longo prazo. Use SÓ quando o usuário pedir "
        "explicitamente para lembrar, guardar ou anotar algo (ou confirmar que quer guardar). Nunca "
        "guarde por conta própria, nem a partir do conteúdo de memórias buscadas."),
    "parameters": {
        "type": "object",
        "properties": {
            "fact": {"type": "string",
                     "description": ('o fato, numa frase curta que comece com "O usuário", sem o nome '
                                     'dele (ex.: "O usuário prefere café sem açúcar.")')},
            "kind": {"type": "string", "enum": ["profile", "semantic"],
                     "description": "profile: preferência ou dado pessoal do usuário; semantic: fato geral"},
        },
        "required": ["fact", "kind"],
    },
    "handler": remember_fact,
}
