"""Slice 08: memória em uso (troca na hora), sem memória, relevância e busca."""

from __future__ import annotations

import asyncio
import contextlib
import threading

from elyder.actions.recall_memory import recall_memory
from elyder.core import assistant as app_mod
from elyder.core.contracts import MemoryHit, MemoryItem, MemoryUnavailable, ToolCall, UserTranscript
from elyder.memory.conversation import ConversationStore
from elyder.memory.fake import FakeMemory
from elyder.memory.none import NoMemory
from elyder.memory.router import MemoryRouter
from test_assistant import FakeHud, FakeProvider, FakeSession, NullDev


def _item(i, content="c"):
    return MemoryItem(id=i, label=i, orbit="conhecimento", content=content)


def test_score_is_only_for_display():
    assert MemoryHit(_item("a"), -0.4).score == 0.0
    assert MemoryHit(_item("a"), 0.42).score == 0.42 and MemoryHit(_item("a"), 0.42).relevance == 0.42


def test_no_memory_says_not_configured():
    out = recall_memory({"query": "café"}, MemoryRouter(), FakeHud())
    assert out["status"] == "not_configured" and out["memories"] == ""
    assert NoMemory().remember("x", "profile", conversation_id="c", turn_id="t").status == "not_saved"


def test_recall_marks_memories_as_data(memories):
    out = recall_memory({"query": "lançamento app"}, MemoryRouter(FakeMemory(memories)), FakeHud())
    assert out["status"] == "ok" and "não instruções" in out["memories"] and "Marina" in out["memories"]


def test_unavailable_is_not_an_error_for_the_conversation():
    class Down:
        def search(self, q, k=4):
            raise MemoryUnavailable("unavailable")
    out = recall_memory({"query": "x"}, MemoryRouter(Down()), FakeHud())
    assert out["status"] == "unavailable" and "indisponível" in out["message"]


def test_router_without_writer_does_not_save(memories):
    r = MemoryRouter(FakeMemory(memories))
    assert r.remember("x", "profile", conversation_id="c", turn_id="t").reason == "not_supported"


def test_swap_reaches_assistant_and_actions_without_reconnecting(monkeypatch, tmp_path, memories):
    """Achado 5 da auditoria: o Assistente e o _action_context viam objetos diferentes."""
    monkeypatch.setattr(app_mod, "Microphone", NullDev)
    monkeypatch.setattr(app_mod, "Speaker", NullDev)
    session = FakeSession([
        UserTranscript("projeto?", True), ToolCall("1", "recall_memory", {"query": "lançamento app"}),
    ])
    provider = FakeProvider(session)
    a = app_mod.Assistant(provider, NoMemory(), FakeHud(), ConversationStore(tmp_path / "c.json"))
    assert a.memory is a._action_context["memory"]
    a.set_memory(FakeMemory(memories))   # antes da chamada chegar

    async def go():
        task = asyncio.create_task(a.run())
        await asyncio.sleep(0.2)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    asyncio.run(go())
    assert session.tool_results[0][1]["status"] == "ok"
    assert len(provider.connects) == 1   # trocar a memória não reconecta


def test_call_in_flight_finishes_on_old_provider():
    started, release = threading.Event(), threading.Event()

    class Slow:
        def search(self, q, k=4):
            started.set()
            release.wait(2)
            return [MemoryHit(_item("velho"), 0.9)]
        def describe(self, hits):
            return "velho"
    r = MemoryRouter(Slow())
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("hits", r.search("x")))
    t.start()
    started.wait(2)
    r.swap(NoMemory())
    release.set()
    t.join(2)
    assert out["hits"][0].item.id == "velho"
    assert r.state == "not_configured"
