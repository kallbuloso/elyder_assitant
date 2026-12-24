"""Os fatos que estão na tela e o cartão de "Apagar este fato?" (Slice 11).

A voz (thread da ação) e o botão (thread da janela) podem confirmar o mesmo pedido ao mesmo tempo:
toda exclusão passa por aqui, sob uma trava, e só a primeira vale. A tela só apaga o que o app
mostrou nesta execução. Nada daqui é gravado, e o texto dos fatos não vai para o log.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import Any

from ..memory.conversation import new_id
from .contracts import FactEdit, MemoryHit, MemoryItem, RememberResult

log = logging.getLogger("elyder.facts")


@dataclass
class _Card:
    edit: FactEdit
    id: str = field(default_factory=new_id)
    state: str = "waiting"      # waiting | deleting | deleted | gone | failed | unknown
    reason: str = ""

    @property
    def fact(self) -> MemoryItem:
        return self.edit.options[0].item


class FactDesk:
    def __init__(self, memory: Any, hud: Any) -> None:
        self._memory, self._hud = memory, hud       # memory: o MemoryRouter
        self._lock = threading.RLock()
        self._shown: dict[str, tuple[str, Any]] = {}   # id → (texto, memória de onde veio)
        self._gone: set[str] = set()
        self._busy: set[str] = set()
        self._card: _Card | None = None
        self._last: tuple[FactEdit | None, RememberResult | None] = (None, None)   # fim do último cartão

    # ---- o que aparece ----
    def recalled(self, msg_id: str, hits: list[MemoryHit]) -> None:
        """As memórias que a busca trouxe para a resposta `msg_id`."""
        with self._lock:
            facts = [h.item for h in hits if h.item.id not in self._gone]
            self._remember_shown(*facts)
            if facts:
                self._hud.recalled(msg_id, [{"id": f.id, "text": f.content} for f in facts])

    def ask(self, edit: FactEdit | None) -> None:
        """O pedido à espera do usuário mudou. Só o de esquecer um único fato tem cartão."""
        with self._lock:
            if edit and edit.op == "forget" and edit.confirm:
                self._remember_shown(edit.options[0].item)
                self._show(_Card(edit))
            elif self._card and self._card.state == "waiting":
                self._show(None)

    def settle(self) -> None:
        """Começou outro turno: um resultado já lido sai da tela."""
        with self._lock:
            if self._card and self._card.state not in ("waiting", "deleting"):
                self._show(None)

    def reset(self) -> None:
        with self._lock:
            self._shown.clear()
            if self._card:
                self._show(None)

    def gone(self, memory_id: str) -> None:
        """O fato deixou de valer (apagado ou corrigido): some das listas."""
        with self._lock:
            self._gone.add(memory_id)
            self._shown.pop(memory_id, None)
            self._hud.fact_gone(memory_id)
            if self._card and self._card.state == "waiting" and self._card.fact.id == memory_id:
                self._show(None)

    def forgotten(self, edit: FactEdit | None) -> bool:
        with self._lock:
            return bool(edit and edit.op == "forget" and edit.confirm and edit.options[0].item.id in self._gone)

    # ---- quem confirma ----
    def answer(self, card_id: str, delete: bool) -> dict[str, Any]:
        """O botão do cartão. O resultado aparece no próprio cartão."""
        with self._lock:
            card = self._card
            if card is None or card.id != card_id or card.state == "deleting":
                return {"ok": False, "reason": "expired"}
            if not delete:                      # Cancelar, ou fechar um resultado
                self._show(None)
                return {"ok": True}
            if card.state != "waiting":
                return {"ok": False, "reason": "expired"}
            card.state = "deleting"
            self._show(card)
        result = self._forget(card.fact.id)
        log.info("esquecer pelo cartão → %s", result.status)
        with self._lock:
            self._last = (card.edit, result)
            card.state, card.reason = _state(result), result.reason
            if self._card is card:              # a conversa pode ter sido limpa nesse meio-tempo
                self._show(card)
        return {"ok": True}

    def forget_shown(self, memory_id: str) -> dict[str, Any]:
        """"Esquecer" na lista de memórias consultadas."""
        result = self._forget(memory_id)
        log.info("esquecer pela lista → %s", result.status)
        return {"ok": True, "state": _state(result), "reason": result.reason}

    def forget_by_voice(self, edit: FactEdit) -> RememberResult:
        """O "sim" falado ou digitado. Só vale se o cartão ainda espera."""
        with self._lock:
            card = self._card
            if card is None or card.edit is not edit or card.state != "waiting":
                return self._too_late(edit)
            card.state = "deleting"
            self._show(card)
        result = self._forget(card.fact.id)
        with self._lock:
            if self._card is card:              # quem conta o resultado é o assistente
                self._show(None)
        return result

    # ---- internos ----
    def _too_late(self, edit: FactEdit) -> RememberResult:
        memory_id = edit.options[0].item.id
        if memory_id in self._gone:
            return RememberResult("not_saved", "already_forgotten")
        if memory_id in self._busy:
            return RememberResult("not_saved", "busy")
        last_edit, last = self._last
        return last if last_edit is edit and last else RememberResult("not_saved", "cancelled")

    def _forget(self, memory_id: str) -> RememberResult:
        with self._lock:
            if memory_id in self._gone:
                return RememberResult("not_saved", "gone")
            if memory_id not in self._shown:
                return RememberResult("not_saved", "not_shown")
            content, source = self._shown[memory_id]
            if source is not self._memory.current:
                return RememberResult("not_saved", "changed")   # a conexão com a memória mudou
            if memory_id in self._busy:
                return RememberResult("not_saved", "busy")
            self._busy.add(memory_id)
        try:
            result = self._memory.forget(memory_id, content)
        except Exception as e:                  # o texto da exceção pode ter o fato: só o tipo
            log.warning("esquecer falhou: %s", type(e).__name__)
            result = RememberResult("unknown", "unavailable")
        with self._lock:
            self._busy.discard(memory_id)
            if result.status == "saved" or result.reason == "gone":
                self.gone(memory_id)
        return result

    def _remember_shown(self, *facts: MemoryItem) -> None:
        source = self._memory.current
        self._shown.update({f.id: (f.content, source) for f in facts})

    def _show(self, card: _Card | None) -> None:
        self._card = card
        self._hud.forget_card(None if card is None else {
            "id": card.id, "state": card.state, "reason": card.reason,
            # depois de apagado, o texto não fica guardado para repor a tela
            "text": "" if card.state in ("deleted", "gone") else card.fact.content})


def _state(result: RememberResult) -> str:
    if result.status == "saved":
        return "deleted"
    if result.reason == "gone":
        return "gone"
    return "unknown" if result.status == "unknown" else "failed"
