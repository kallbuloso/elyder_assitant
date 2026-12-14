"""Slice 01: conversa persistente (texto + voz, histórico e retomada)."""

from __future__ import annotations

import asyncio
import contextlib
from datetime import datetime

from elyder.core import assistant as app_mod
from elyder.core.contracts import AssistantTranscript, AudioOut, ResumeHandle, TurnComplete, UserTranscript
from elyder.memory.conversation import ConversationStore
from elyder.memory.fake import FakeMemory
from elyder.core.prompt import build_system
from test_assistant import FakeHud, FakeProvider, FakeSession, NullDev


def _assistant(monkeypatch, provider, store, **kw):
    monkeypatch.setattr(app_mod, "Microphone", NullDev)
    monkeypatch.setattr(app_mod, "Speaker", NullDev)
    hud = FakeHud()
    a = app_mod.Assistant(provider, FakeMemory(store.path.parent / "sem-memorias.json"), hud, store, **kw)
    return a, hud


def _run(a, seconds=0.3, during=None):
    async def go():
        task = asyncio.create_task(a.run())
        await asyncio.sleep(0.05)
        if during:
            during()
        await asyncio.sleep(seconds)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    asyncio.run(go())


def test_typed_text_is_sent_and_saved(monkeypatch, tmp_path):
    store = ConversationStore(tmp_path / "c.json")
    session = FakeSession([])
    a, hud = _assistant(monkeypatch, FakeProvider(session), store)
    _run(a, during=lambda: a.request_send_text("  oi, meu projeto é Atlas  "))
    assert session.texts == ["oi, meu projeto é Atlas"]
    assert [(t["role"], t["text"], t["via"]) for t in store.turns()] == [("user", "oi, meu projeto é Atlas", "text")]
    assert ("chat", "t1-user", "user", "oi, meu projeto é Atlas", True, "text") in hud.calls


def test_voice_turn_saved_once_with_partials(monkeypatch, tmp_path):
    store = ConversationStore(tmp_path / "c.json")
    session = FakeSession([
        UserTranscript("Qual é "), UserTranscript("meu projeto?", True),
        AssistantTranscript("Seu projeto "), AudioOut(b"\0\0" * 10), AssistantTranscript("é o Atlas."),
        TurnComplete(),
        ResumeHandle("h-1"),
    ])
    a, hud = _assistant(monkeypatch, FakeProvider(session), store)
    _run(a)
    assert [(t["role"], t["text"]) for t in store.turns()] == [
        ("user", "Qual é meu projeto?"), ("assistant", "Seu projeto é o Atlas.")]
    assert ("chat", "t1-assistant", "assistant", "Seu projeto é o Atlas.", True, "voice") in hud.calls
    assert [t["via"] for t in store.turns()] == ["voice", "voice"]
    assert ConversationStore(tmp_path / "c.json").resume_handle == "h-1"   # persistiu no arquivo


def test_reopen_loads_history_and_handle(monkeypatch, tmp_path):
    store = ConversationStore(tmp_path / "c.json")
    store.add("user", "meu projeto é Atlas")
    store.add("assistant", "Anotado.")
    store.set_resume_handle("h-9")
    provider = FakeProvider(FakeSession([]))
    a, hud = _assistant(monkeypatch, provider, ConversationStore(tmp_path / "c.json"))
    _run(a, seconds=0.1)
    assert provider.connects[0]["resume_handle"] == "h-9"
    assert "HISTÓRICO" not in provider.connects[0]["system_instruction"]   # o servidor já tem o contexto
    history = next(c[1] for c in hud.calls if c[0] == "set_history")
    assert [t["text"] for t in history] == ["meu projeto é Atlas", "Anotado."]


def test_rejected_handle_falls_back_to_history(monkeypatch, tmp_path):
    store = ConversationStore(tmp_path / "c.json")
    store.add("user", "meu projeto é Atlas")
    store.set_resume_handle("expirado")

    class RejectsHandle(FakeProvider):
        @contextlib.asynccontextmanager
        async def connect(self, **kw):
            self.connects.append(kw)
            if kw.get("resume_handle"):
                raise ConnectionError("1008 invalid handle")
            yield self.session

    provider = RejectsHandle(FakeSession([]))
    monkeypatch.setattr(app_mod.asyncio, "sleep", _fast_sleep(asyncio.sleep))
    a, _ = _assistant(monkeypatch, provider, store)
    _run(a, seconds=0.2)
    assert provider.connects[0]["resume_handle"] == "expirado"
    assert provider.connects[1]["resume_handle"] is None
    assert "meu projeto é Atlas" in provider.connects[1]["system_instruction"]
    assert store.resume_handle is None


def _fast_sleep(real):
    async def sleep(d, *a):   # pula o backoff de reconexão
        await real(min(d, 0.01), *a)
    return sleep


def test_prompt_identity_date_and_history():
    s = build_system(assistant_name="Sexta", user_name="Chefe",
                     history=[{"role": "user", "text": f"m{i}"} for i in range(30)],
                     now=datetime(2026, 12, 14, 9, 5))
    assert "Você é Sexta" in s and "Chame o usuário de Chefe" in s
    assert "segunda-feira, 14 de dezembro de 2026, 09:05" in s
    assert '"m6"' in s and '"m5"' not in s   # só as 24 últimas
    assert "HISTÓRICO" not in build_system(assistant_name="Elyder")


def test_corrupted_store_starts_empty(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{não é json", encoding="utf-8")
    store = ConversationStore(p)
    assert store.turns() == [] and store.resume_handle is None
    store.add("user", "oi")
    assert ConversationStore(p).turns()[0]["text"] == "oi"


def test_mic_off_ends_spoken_turn(monkeypatch, tmp_path):
    """Desligar o mic depois de falar avisa o fim do áudio, senão o servidor espera silêncio."""
    session = FakeSession([])
    a, hud = _assistant(monkeypatch, FakeProvider(session), ConversationStore(tmp_path / "c.json"))

    def speak_then_mic_off():   # roda na thread do loop, na ordem real: liga, fala, desliga
        a._toggle_mic()
        for _ in range(3):
            a._enqueue(b"\x01\x00" * 640)
        a._toggle_mic()

    _run(a, seconds=0.2, during=speak_then_mic_off)
    assert session.audio[-1] == "END"
    assert session.audio.count("END") == 1 and len(session.audio) == 4   # 3 blocos, depois o fim


def test_connection_states_in_order(monkeypatch, tmp_path):
    """Slice 03: a tela sabe se está conectando, conectada ou reconectando."""
    store = ConversationStore(tmp_path / "c.json")
    session = FakeSession([])   # o roteiro acaba em 0,4 s e a sessão "cai": backoff de 2 s e reconecta
    a, hud = _assistant(monkeypatch, FakeProvider(session), store)
    _run(a, seconds=2.8)
    states = [c[1] for c in hud.calls if c[0] == "connection"]
    assert states[:5] == ["connecting", "connected", "reconnecting", "reconnecting", "connected"]


def test_rejected_api_key_shows_error(monkeypatch, tmp_path):
    class BadKey(FakeProvider):
        @contextlib.asynccontextmanager
        async def connect(self, **kw):
            raise ConnectionError("1007 API key not valid. Please pass a valid API key.")
            yield

    monkeypatch.setattr(app_mod.asyncio, "sleep", _fast_sleep(asyncio.sleep))
    a, hud = _assistant(monkeypatch, BadKey(None), ConversationStore(tmp_path / "c.json"))
    _run(a, seconds=0.1)
    errors = [c for c in hud.calls if c[0] == "connection" and c[1] == "error"]
    assert errors and "GEMINI_API_KEY" in errors[0][2]


def test_old_turns_without_via_still_load(tmp_path):
    p = tmp_path / "c.json"
    p.write_text('{"version": 1, "resume_handle": "", "turns": ['
                 '{"role": "user", "text": "oi", "ts": "2026-12-13T10:00:00"}]}', encoding="utf-8")
    store = ConversationStore(p)
    assert store.turns() == [{"role": "user", "text": "oi", "ts": "2026-12-13T10:00:00"}]
    store.add("assistant", "olá", "voice")
    assert ConversationStore(p).turns()[1]["via"] == "voice"


def test_env_file_wins_over_inherited_variables(monkeypatch, tmp_path):
    """Validação do Slice 03: o terminal herdava cópias antigas e o .env era ignorado."""
    from elyder.config import load_settings
    monkeypatch.setenv("GEMINI_API_KEY", "herdada")
    monkeypatch.setenv("ELYDER_UI_DEV", "0")
    (tmp_path / ".env").write_text("GEMINI_API_KEY=do-arquivo\nELYDER_UI_DEV=1\n", encoding="utf-8")
    s = load_settings(tmp_path)
    assert (s.gemini_api_key, s.ui_dev, s.key_source) == ("do-arquivo", True, ".env")

    (tmp_path / ".env").write_text("GEMINI_API_KEY=\n", encoding="utf-8")   # chave apagada no .env
    assert load_settings(tmp_path).gemini_api_key == ""

    (tmp_path / ".env").unlink()   # sem .env: vale o ambiente, e o log avisa
    s = load_settings(tmp_path)
    assert (s.gemini_api_key, s.key_source, s.env_file) == ("herdada", "ambiente", False)


def test_ui_reload_gets_history_and_state_back():
    """Validação do Slice 03: recarregar a página (Vite) deixava a tela vazia e “Conectando”."""
    from elyder.gui.bridge import HudBridge
    from elyder.gui.window import Api

    class Window:
        def __init__(self):
            self.js = []

        def evaluate_js(self, js):
            self.js.append(js)

    class Assistant:
        def __init__(self, hud):
            self.hud = hud

        def resync_ui(self):
            self.hud.set_history([{"role": "user", "text": "oi", "ts": ""}])

    hud = HudBridge()
    win = Window()
    hud.attach(win)
    api = Api(Assistant(hud), hud)
    hud.connection("connecting")
    hud.connection("connected")
    hud.state("idle")
    api.ready()
    _wait_for(lambda: len(win.js) >= 3)
    win.js.clear()

    api.ready()   # a página recarregou
    _wait_for(lambda: len(win.js) >= 3)
    sent = " ".join(win.js)
    assert 'setConnection("connected", "")' in sent and "connecting" not in sent
    assert 'setState("idle")' in sent and 'setHistory([{"role": "user", "text": "oi"' in sent


def _wait_for(cond, timeout=2.0):
    import time
    end = time.monotonic() + timeout
    while not cond() and time.monotonic() < end:
        time.sleep(0.02)
    assert cond()
