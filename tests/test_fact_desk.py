"""Slice 11: memórias consultadas e confirmação na tela. O app só apaga o que mostrou, uma vez só."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import threading

import pytest

from elyder.core import assistant as app_mod
from elyder.core.contracts import (
    AssistantTranscript, FactEdit, RememberResult, ToolCall, TurnComplete, UserTranscript,
)
from elyder.core.fact_desk import FactDesk
from elyder.gui.bridge import HudBridge
from elyder.gui.window import Api, Runtime
from elyder.memory.conversation import ConversationStore
from elyder.memory.router import MemoryRouter
from test_assistant import FakeHud, FakeProvider, FakeSession, NullDev
from test_fact_edit import AGAIN, ASK, COFFEE, TEA_AM, Mem, _hit, _statuses


def _desk(mem=None):
    hud = FakeHud()
    mem = mem or Mem()
    return FactDesk(MemoryRouter(mem), hud), hud, mem


def _cards(hud):
    return [c[1] for c in hud.calls if c[0] == "forget_card"]


def _ask(desk, mid="m1", text=COFFEE):
    edit = FactEdit("forget", (_hit(mid, text),), confirm=True)
    desk.ask(edit)
    return edit


class Slow(Mem):
    """Segura a exclusão até o teste liberar."""
    def __init__(self, **kw):
        super().__init__(**kw)
        self.started, self.go = threading.Event(), threading.Event()

    def forget(self, memory_id, content):
        self.started.set()
        assert self.go.wait(2)
        return super().forget(memory_id, content)


# ---------- cartão ----------

def test_card_shows_the_exact_fact_and_the_button_deletes_it_once():
    desk, hud, mem = _desk()
    _ask(desk)
    card = _cards(hud)[-1]
    assert (card["state"], card["text"]) == ("waiting", COFFEE) and mem.writes == []
    assert desk.answer(card["id"], True) == {"ok": True}
    assert mem.writes == [("forget", "m1")] and ("fact_gone", "m1") in hud.calls
    assert [c["state"] for c in _cards(hud)] == ["waiting", "deleting", "deleted"]
    assert _cards(hud)[-1]["text"] == ""                       # apagado não fica guardado para repor a tela
    assert desk.answer(card["id"], True)["ok"] is False and len(mem.writes) == 1


def test_cancel_beats_a_later_yes():
    desk, hud, mem = _desk()
    edit = _ask(desk)
    assert desk.answer(_cards(hud)[-1]["id"], False)["ok"] and _cards(hud)[-1] is None
    assert desk.forget_by_voice(edit).reason == "cancelled" and mem.writes == []


def test_expired_or_replaced_card_deletes_nothing():
    desk, hud, mem = _desk()
    _ask(desk)
    old = _cards(hud)[-1]["id"]
    desk.ask(None)
    assert desk.answer(old, True) == {"ok": False, "reason": "expired"}
    _ask(desk, "m2", TEA_AM)
    assert desk.answer(old, True)["ok"] is False and mem.writes == []


def test_only_a_single_fact_to_forget_gets_a_card():
    desk, hud, _ = _desk()
    desk.ask(FactEdit("correct", (_hit("m1", COFFEE),), "novo", True))
    desk.ask(FactEdit("forget", (_hit("a", COFFEE), _hit("b", TEA_AM))))
    assert _cards(hud) == []


@pytest.mark.parametrize("first", ["button", "voice"])
def test_button_and_voice_together_delete_once(first):
    desk, hud, mem = _desk(Slow())
    edit = _ask(desk)
    card = _cards(hud)[-1]["id"]
    ways = {"button": lambda: desk.answer(card, True), "voice": lambda: desk.forget_by_voice(edit)}
    t = threading.Thread(target=ways[first])
    t.start()
    assert mem.started.wait(2)
    late = ways["voice" if first == "button" else "button"]()
    assert late == ({"ok": False, "reason": "expired"} if first == "voice" else RememberResult("not_saved", "busy"))
    mem.go.set()
    t.join(2)
    assert mem.writes == [("forget", "m1")]


@pytest.mark.parametrize("status, reason, state, gone", [
    ("not_saved", "unavailable", "failed", False), ("unknown", "unavailable", "unknown", False),
    ("not_saved", "gone", "gone", True),
])
def test_the_screen_says_what_happened(status, reason, state, gone):
    desk, hud, _ = _desk(Mem(status=status, reason=reason))
    edit = _ask(desk)
    desk.answer(_cards(hud)[-1]["id"], True)
    assert (_cards(hud)[-1]["state"], _cards(hud)[-1]["reason"]) == (state, reason)
    assert (("fact_gone", "m1") in hud.calls) is gone
    assert desk.forget_by_voice(edit).reason == ("already_forgotten" if gone else reason)
    desk.settle()
    assert _cards(hud)[-1] is None                             # o próximo turno tira o resultado da tela


def test_an_exception_never_leaks_the_fact_nor_sticks_the_card(caplog):
    class Broken(Mem):
        def forget(self, memory_id, content):
            raise RuntimeError(content)
    desk, hud, _ = _desk(Broken())
    _ask(desk)
    desk.answer(_cards(hud)[-1]["id"], True)
    assert _cards(hud)[-1]["state"] == "unknown" and "açúcar" not in caplog.text


# ---------- lista ----------

def test_only_what_was_shown_can_be_forgotten():
    desk, hud, mem = _desk()
    assert desk.forget_shown("m1")["reason"] == "not_shown" and mem.writes == []
    desk.recalled("t1-assistant", [_hit("m1", COFFEE), _hit("m2", TEA_AM)])
    assert ("recalled", "t1-assistant", [{"id": "m1", "text": COFFEE}, {"id": "m2", "text": TEA_AM}]) in hud.calls
    assert desk.forget_shown("m1")["state"] == "deleted" and mem.writes == [("forget", "m1")]
    assert desk.forget_shown("m1")["state"] == "gone" and len(mem.writes) == 1
    desk.recalled("t2-assistant", [_hit("m1", COFFEE)])        # busca atrasada não ressuscita o fato
    assert not any(c[:2] == ("recalled", "t2-assistant") for c in hud.calls)


def test_failure_keeps_the_fact_and_allows_another_try():
    mem = Mem(status="not_saved", reason="unavailable")
    desk, hud, _ = _desk(mem)
    desk.recalled("t1-assistant", [_hit("m1", COFFEE)])
    assert desk.forget_shown("m1")["state"] == "failed" and ("fact_gone", "m1") not in hud.calls
    mem.status = "saved"
    assert desk.forget_shown("m1")["state"] == "deleted"


def test_forgetting_on_the_list_closes_the_card_of_the_same_fact():
    desk, hud, mem = _desk()
    edit = _ask(desk)
    desk.forget_shown("m1")
    assert _cards(hud)[-1] is None and desk.forgotten(edit)
    assert desk.forget_by_voice(edit).reason == "already_forgotten" and len(mem.writes) == 1


def test_changing_the_connection_or_clearing_invalidates_the_list():
    other = Mem()
    router = MemoryRouter(Mem())
    desk = FactDesk(router, FakeHud())
    desk.recalled("t1-assistant", [_hit("m1", COFFEE)])
    router.swap(other)
    assert desk.forget_shown("m1")["reason"] == "changed" and other.writes == []
    desk.reset()
    assert desk.forget_shown("m1")["reason"] == "not_shown"


# ---------- no assistente ----------

def _run(monkeypatch, tmp_path, script, mem):
    """Roda o roteiro; um callable no roteiro é um clique, com (assistente, hud)."""
    monkeypatch.setattr(app_mod, "Microphone", NullDev)
    monkeypatch.setattr(app_mod, "Speaker", NullDev)
    hud = FakeHud()

    class Session(FakeSession):
        async def events(self):
            for ev in self.script:
                if callable(ev):
                    await asyncio.to_thread(ev, a, hud)
                    continue
                yield ev
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.4)
            raise ConnectionError("fim do roteiro")

    session = Session(script)
    a = app_mod.Assistant(FakeProvider(session), mem, hud, ConversationStore(tmp_path / "c.json"))

    async def go():
        task = asyncio.create_task(a.run())
        await asyncio.sleep(0.35)
        hud.at_end = list(hud.calls)      # antes de encerrar, que fecha o cartão
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    asyncio.run(go())
    return session, hud


def _click(delete):
    def click(a, hud):
        card = [c for c in _cards(hud) if c][-1]
        a.facts.answer(card["id"], delete)
    return click


def test_recall_is_tied_to_its_answer(monkeypatch, tmp_path):
    look = {"query": "café"}
    _, hud = _run(monkeypatch, tmp_path, [
        UserTranscript("oi", True), AssistantTranscript("Oi."), TurnComplete(),
        UserTranscript("como gosto do café?", True), ToolCall("1", "recall_memory", look),
        AssistantTranscript("Sem açúcar."), TurnComplete()], Mem(_hit("m1", COFFEE)))
    assert [c for c in hud.calls if c[0] == "recalled"] == [("recalled", "t2-assistant", [{"id": "m1", "text": COFFEE}])]
    assert COFFEE not in (tmp_path / "c.json").read_text(encoding="utf-8")


def test_no_hits_no_line(monkeypatch, tmp_path):
    _, hud = _run(monkeypatch, tmp_path, [UserTranscript("oi", True), ToolCall("1", "recall_memory", {"query": "x"})],
                  Mem())
    assert not any(c[0] == "recalled" for c in hud.calls)


@pytest.mark.parametrize("after", [
    [AGAIN], [UserTranscript("sim", True), AGAIN], [UserTranscript("já apagou?", True), AGAIN]])
def test_after_the_click_the_model_hears_already_deleted(monkeypatch, tmp_path, caplog, after):
    caplog.set_level(logging.DEBUG)
    mem = Mem(_hit("m1", COFFEE))
    before = ASK if len(after) > 1 else ASK[:2]
    session, hud = _run(monkeypatch, tmp_path, [*before, _click(True), *after], mem)
    assert _statuses(session) == ["confirm", "already_forgotten"] and mem.writes == [("forget", "m1")]
    assert "açúcar" not in caplog.text


def test_after_the_click_another_fact_can_still_be_asked(monkeypatch, tmp_path):
    mem = Mem(_hit("m1", COFFEE))

    def next_fact(*_):
        mem.hits = [_hit("m2", TEA_AM)]
    session, _ = _run(monkeypatch, tmp_path, [
        *ASK, _click(True), next_fact, UserTranscript("agora esqueça o chá", True),
        ToolCall("2", "forget_fact", {"about": "chá"})], mem)
    assert _statuses(session) == ["confirm", "confirm"] and mem.writes == [("forget", "m1")]


def test_cancel_then_yes_deletes_nothing(monkeypatch, tmp_path):
    mem = Mem(_hit("m1", COFFEE))
    session, _ = _run(monkeypatch, tmp_path, [*ASK, _click(False), UserTranscript("sim", True), AGAIN], mem)
    assert _statuses(session) == ["confirm", "cancelled"] and mem.writes == []


def test_voice_yes_closes_the_card(monkeypatch, tmp_path):
    mem = Mem(_hit("m1", COFFEE))
    session, hud = _run(monkeypatch, tmp_path, [*ASK, UserTranscript("sim", True), AGAIN], mem)
    assert _statuses(session) == ["confirm", "forgotten"] and _cards(hud)[-1] is None
    assert ("fact_gone", "m1") in hud.calls


def test_other_subject_closes_the_card_and_the_old_click_is_refused(monkeypatch, tmp_path):
    mem = Mem(_hit("m1", COFFEE))
    _, hud = _run(monkeypatch, tmp_path, [
        *ASK, UserTranscript("que horas são?", True), AssistantTranscript("Dez."), TurnComplete(), _click(True)], mem)
    assert [c for c in hud.at_end if c[0] == "forget_card"][-1] == ("forget_card", None) and mem.writes == []


def test_card_stays_open_while_the_user_can_still_answer(monkeypatch, tmp_path):
    _, hud = _run(monkeypatch, tmp_path, ASK, Mem(_hit("m1", COFFEE)))
    assert [c for c in hud.at_end if c[0] == "forget_card"][-1][1]["state"] == "waiting"


def test_corrected_fact_leaves_the_lists(monkeypatch, tmp_path):
    _, hud = _run(monkeypatch, tmp_path, [
        UserTranscript("na verdade, com açúcar", True),
        ToolCall("1", "correct_fact", {"about": "café", "new_fact": "Com açúcar."})], Mem(_hit("m1", COFFEE)))
    assert ("fact_gone", "m1") in hud.calls


def test_clearing_closes_the_card_and_ignores_a_late_recall(monkeypatch, tmp_path):
    monkeypatch.setattr(app_mod, "Microphone", NullDev)
    monkeypatch.setattr(app_mod, "Speaker", NullDev)
    hud = FakeHud()
    a = app_mod.Assistant(FakeProvider(FakeSession([])), Mem(), hud, ConversationStore(tmp_path / "c.json"))

    async def no_reconnect():
        return ""
    monkeypatch.setattr(a, "_reconnect", no_reconnect)
    a._start_turn("voice")
    turn = a._turn_info()
    turn.on_edit(FactEdit("forget", (_hit("m1", COFFEE),), confirm=True))
    asyncio.run(a._clear())
    turn.on_recall([_hit("m1", COFFEE)])
    assert _cards(hud)[-1] is None and not any(c[0] == "recalled" for c in hud.calls)


# ---------- janela e ponte ----------

def test_window_api_only_true_deletes():
    desk, hud, mem = _desk()
    runtime = Runtime(None)
    api = Api(runtime, hud)
    assert api.answer_forget("x", True)["ok"] is False and api.forget_fact("m1")["state"] == "failed"
    runtime.assistant = type("A", (), {"facts": desk})()
    _ask(desk)
    assert api.answer_forget(_cards(hud)[-1]["id"], "true")["ok"] and mem.writes == []   # não é True: cancela
    _ask(desk)
    api.answer_forget(_cards(hud)[-1]["id"], True)
    assert mem.writes == [("forget", "m1")]


def test_bridge_calls_and_card_survives_reload():
    b = HudBridge()
    b.recalled("t1-assistant", [{"id": "m1", "text": 'com "aspas"'}])
    b.fact_gone("m1")
    b.forget_card({"id": "c", "state": "waiting", "reason": "", "text": "x"})
    b.forget_card(None)
    sent = [b._q.get_nowait() for _ in range(4)]
    assert '.addRecall("t1-assistant", [{"id": "m1", "text": "com \\"aspas\\""}])' in sent[0]
    assert sent[1].endswith('.factGone("m1")') and sent[3].endswith(".setForgetCard(null)")
    assert b._sticky["setForgetCard"] == sent[3]
