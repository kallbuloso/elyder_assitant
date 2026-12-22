"""Testa o orquestrador com um provider fake: sem rede, sem placa de som."""

from __future__ import annotations

import asyncio
import contextlib

import pytest

from elyder.core import assistant as app_mod
from elyder.core.contracts import AssistantTranscript, AudioOut, ToolCall, TurnComplete, UserTranscript
from elyder.memory.conversation import ConversationStore
from elyder.memory.fake import FakeMemory



class FakeHud:
    def __init__(self):
        self.calls = []
    def __getattr__(self, name):
        return lambda *a: self.calls.append((name, *a))


class FakeSession:
    def __init__(self, script):
        self.script, self.tool_results, self.audio, self.texts = script, [], [], []
    async def send_audio(self, pcm):
        self.audio.append(pcm)
    async def send_text(self, text):
        self.texts.append(text)
    async def end_audio(self):
        self.audio.append("END")
    async def send_tool_result(self, call, result):
        self.tool_results.append((call.name, result))
    async def events(self):
        for ev in self.script:
            yield ev
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.4)
        raise ConnectionError("fim do roteiro")


class FakeProvider:
    input_rate, output_rate = 16_000, 24_000
    def __init__(self, session):
        self.session, self.connects = session, []
    @contextlib.asynccontextmanager
    async def connect(self, **kw):
        self.connects.append(kw)
        yield self.session


class NullDev:
    level, playing, name = 0.0, False, "fake"
    def __init__(self, *a, **k): self.buf = []
    def start(self, *a): pass
    def stop(self): pass
    def write(self, pcm): self.buf.append(pcm)
    def clear(self): self.buf.clear()


def test_memory_search_finds_project_and_neighbors(memories):
    mem = FakeMemory(memories)
    hits = mem.search("o que falta pro lançamento do app")
    assert hits[0].item.id == "app"
    assert {"marina", "grafos"} <= {h.item.id for h in hits}
    assert all(0 < h.score < 1 for h in hits)


def test_turn_drives_hud(monkeypatch, tmp_path, memories):
    monkeypatch.setattr(app_mod, "Microphone", NullDev)
    monkeypatch.setattr(app_mod, "Speaker", NullDev)
    session = FakeSession([
        UserTranscript("O que falta "), UserTranscript("pro lançamento?", True),
        ToolCall("1", "recall_memory", {"query": "lançamento app"}),
        AssistantTranscript("Falta o design sync."), AudioOut(b"\x00\x01" * 100),
        TurnComplete(),
    ])
    hud = FakeHud()
    a = app_mod.Assistant(FakeProvider(session), FakeMemory(memories), hud,
                          ConversationStore(tmp_path / "c.json"))

    async def go():
        task = asyncio.create_task(a.run())
        await asyncio.sleep(0.3)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    asyncio.run(go())

    states = [c[1] for c in hud.calls if c[0] == "state"]
    assert states[:4] == ["idle", "listening", "thinking", "speaking"]
    assert session.tool_results[0][0] == "recall_memory"
    assert "Marina" in session.tool_results[0][1]["memories"]
    assert any(c[0] == "show_recall" for c in hud.calls)
    assert ("chat", "t1-user", "user", "O que falta pro lançamento?", True, "voice") in hud.calls
    assert ("chat", "t1-assistant", "assistant", "Falta o design sync.", True, "voice") in hud.calls


def test_root_unwraps_taskgroup_error():
    inner = ConnectionError("1011 keepalive")
    assert app_mod._root(ExceptionGroup("tg", [ExceptionGroup("x", [inner])])) is inner


def test_request_stop_ends_run(monkeypatch, tmp_path, memories):
    monkeypatch.setattr(app_mod, "Microphone", NullDev)
    monkeypatch.setattr(app_mod, "Speaker", NullDev)

    class Failing(FakeProvider):
        @contextlib.asynccontextmanager
        async def connect(self, **_):
            raise ConnectionError("cai sempre")
            yield

    a = app_mod.Assistant(Failing(None), FakeMemory(memories), FakeHud(),
                          ConversationStore(tmp_path / "c.json"))

    async def go():
        task = asyncio.create_task(a.run())
        await asyncio.sleep(0.1)
        a.request_stop()
        await asyncio.wait_for(task, 1)   # tem que terminar, não ficar reconectando
    asyncio.run(go())


def test_missing_memories_file_starts_empty(tmp_path):
    mem = FakeMemory(tmp_path / "nao-existe.json")
    assert mem.all() == [] and mem.search("app") == []


def test_log_line_never_has_what_was_said():
    from elyder.core.contracts import AssistantTranscript, ToolCall, TurnComplete, UserTranscript
    lines = [app_mod._event_summary(e) for e in (
        UserTranscript("segredo", True), AssistantTranscript("segredo"),
        ToolCall("1", "remember_fact", {"fact": "segredo"}), TurnComplete())]
    assert "segredo" not in " ".join(lines)
    assert lines[0] == "UserTranscript(7 caracteres, fim)" and lines[2] == "ToolCall(remember_fact)"
