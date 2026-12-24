"""A trava de corrigir e esquecer fatos (Slice 10, ADR 0007). Só texto e regras, sem rede.

Quem decide é o que o usuário disse (a transcrição), nunca o modelo nem uma memória buscada. O
alvo é sempre um fato que o próprio app achou: o modelo nunca informa um id.
"""

from __future__ import annotations

import re
import unicodedata

from .contracts import MemoryHit

MARGIN = 0.10       # vantagem de relevância para um fato ser "o" fato; calibrar na validação
MAX_OPTIONS = 3
SEARCH_K = 10       # a busca é larga; quem corta é `about_it`
STRONG = 0.55       # sem palavra em comum (sinônimo, outro idioma), só uma relevância alta basta; calibrar
CONFIRM_WORDS = 6   # uma confirmação é curta; frase longa é outro assunto

_NOT = r"(?<!nao )(?<!nao me )(?<!nunca )(?<!don't )(?<!dont )(?<!not )(?<!never )"
_FORGET = re.compile(
    rf"\b{_NOT}(esque(ca|ce|cer)|apag(a|ue|ar)|remov(a|e|er)|delet(a|e|ar)|exclu(a|i|ir)"
    r"|tir(a|e|ar) (isso |esse fato |essa informacao )?da (sua )?memoria"
    r"|forget|delete|erase|remove)\b")
_CORRECT = re.compile(
    rf"\b({_NOT}(corrij\w*|corrig\w*|atualiz\w*|troque|trocar?|mude|correct|update|change)|na verdade|mud(ou|ei)"
    r"|nao (e|sou|estou|gosto|prefiro|moro|trabalho|tenho|uso|faco) mais|agora (e|eu|sou|prefiro|gosto|moro"
    r"|trabalho|tenho|uso|faco)|ta errado|esta errado|voce errou|actually|no longer|any ?more|changed"
    r"|(is|that's|you're) wrong|now (i|it|my))\b")
_YES = re.compile(r"^(sim|pode|isso|claro|com certeza|tenho certeza|confirm(o|ado|a)|apag(a|ue)|corrij\w*|corrige|troca"
                  r"|ok|okay|yes|yeah|sure|please do|go ahead|do it|delete it|confirm(ed)?)\b")
_NEVER_MIND = re.compile(r"\b(esquece|forget it)\b")   # quase sempre quer dizer "deixa pra lá"
_YES_WORDS = set("sim pode isso mesmo claro certeza tenho confirmo confirmado confirma apaga apague apagar esquecer "
                 "esqueca corrija corrige corrigir troca trocar favor quero okay yes yeah sure please ahead delete "
                 "forget confirm confirmed correct change memoria memory".split())
_BUT = re.compile(r"\b(nao|nunca|mas|espera|cancela\w*|outr[oa]s?|nenhum\w*|deixa|no|not|don't|dont|but|wait|cancel|other)\b")
_ORDINALS = (r"\b(primeir[oa]|first|(numero|opcao|number|option) (um|1|one))\b|^\W*(o |a )?(um|1|one)\W*$",
             r"\b(segund[oa]|second|(numero|opcao|number|option) (dois|2|two))\b|^\W*(o |a )?(dois|2|two)\W*$",
             r"\b(terceir[oa]|third|(numero|opcao|number|option) (tres|3|three))\b|^\W*(o |a )?(tres|3|three)\W*$")
_STOP = set("que com para por uma uns das dos ele ela isso esse essa este esta sobre usuario fato the user that this "
            "about and for his her their one".split())
# palavras que não dizem o assunto: quase todo fato é uma "preferência" ou um "gosto" do usuário
_GENERIC = _STOP | set(
    "preferencia preferencias prefere prefiro preferir favorito favorita favoritos favoritas gosta gosto gostar amo ama "
    "amar adoro adora memoria memorias registro registros informacao coisa fatos meu minha meus minhas seu sua tem tenho "
    "ter nao sim mais agora verdade voce falei disse falou quero quer favor sem como esqueca esquece esquecer apague apaga "
    "apagar remova remove remover delete deleta deletar exclua excluir tire tira corrija corrige corrigir atualize "
    "atualiza troque troca trocar mude mudou preference preferences prefer prefers favorite favorites favourite like likes "
    "love loves memory memories record fact facts my your have has had not now please actually forget erase correct update "
    "change with without what said told".split())


def plain(text: str) -> str:
    t = unicodedata.normalize("NFKD", (text or "").lower().replace("’", "'"))
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).split())


def asked_to_forget(user_text: str) -> bool:
    return bool(_FORGET.search(plain(user_text)))


def asked_to_correct(user_text: str) -> bool:
    return bool(_CORRECT.search(plain(user_text)))


def confirmed(user_text: str, *facts: str) -> bool:
    """Um "sim" curto, sem ressalva ("sim, mas o outro") e que não fala de outra coisa ("apaga o do
    chá" não confirma o fato do café). `facts`: os textos lidos ao usuário."""
    t = plain(user_text).lstrip(" .,!¡¿-")
    if len(t.split()) > CONFIRM_WORDS or not _YES.search(t) or _BUT.search(t) or "?" in t:
        return False
    if _NEVER_MIND.search(t) and not re.match(r"(sim|yes)\b", t):
        return False
    return _words(t) <= _YES_WORDS.union(*(_words(f) for f in facts))


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", plain(text)) if len(w) > 2 and w not in _STOP}


def picked(user_text: str, options: tuple[MemoryHit, ...], option: int) -> bool:
    """O usuário escolheu mesmo este? Pela posição ("o segundo") ou por uma palavra que só este
    fato tem. Outro assunto não escolhe nada."""
    if not 1 <= option <= len(options):
        return False
    said = plain(user_text)
    places = [i for i, rx in enumerate(_ORDINALS[:len(options)], 1) if re.search(rx, said)]
    if places:
        return places == [option]
    said_words = _words(user_text)
    score = [len(said_words & _words(h.item.content)) for h in options]
    return score[option - 1] > 0 and score.count(max(score)) == 1 and score[option - 1] == max(score)


def about_it(hits: list[MemoryHit], *asked: str) -> list[MemoryHit]:
    """Só os fatos que falam do assunto pedido. A busca sempre traz os mais próximos, mesmo quando
    o fato pedido não existe: "apague o almoço" não pode oferecer "toma chá à noite"."""
    said = _topics(*asked)
    return [h for h in hits if h.relevance >= STRONG
            or any(_same_word(a, b) for a in said for b in _topics(h.item.content))]


def _topics(*texts: str) -> set[str]:
    return {w for t in texts for w in re.findall(r"[a-z0-9]+", plain(t)) if len(w) > 2} - _GENERIC


def _same_word(a: str, b: str) -> bool:
    """Iguais, ou só com a terminação diferente (moro/mora, reunião/reuniões)."""
    if a == b:
        return True
    short = min(len(a), len(b))
    if short < 4 or abs(len(a) - len(b)) > 3:
        return False
    same = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), short)
    return same >= short - (1 if short < 6 else 2)


def candidates(hits: list[MemoryHit]) -> tuple[MemoryHit, ...]:
    """Um só: é o fato. Vários: empate, e o usuário escolhe."""
    if not hits:
        return ()
    ranked = sorted(hits, key=lambda h: h.relevance, reverse=True)
    top = ranked[0].relevance
    return tuple(h for h in ranked if top - h.relevance < MARGIN)[:MAX_OPTIONS]


def options_text(options: tuple[MemoryHit, ...]) -> list[str]:
    return [f"{i}. {h.item.content}" for i, h in enumerate(options, 1)]
