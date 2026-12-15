"""Slice 06: aparelhos de áudio pelo nome, troca ao vivo, meio-duplex no banco, limpar conversa."""

import asyncio
import concurrent.futures
import contextlib
from types import SimpleNamespace

import pytest

from elyder.config import load_settings
from elyder.core import assistant as app_mod
from elyder.core import audio
from elyder.memory.conversation import ConversationStore
from elyder.memory.fake import FakeMemory
from elyder.settings_db import SettingsDB, validate

from test_assistant import FakeHud, NullDev
from test_settings import ConfigurableProvider, FakeVault

DEVICES = [
    {"name": "Mapeador de som da Microsoft - Input", "max_input_channels": 2, "max_output_channels": 0},
    {"name": "Microfone (2- FIFINE Microphone", "max_input_channels": 1, "max_output_channels": 0},
    {"name": "Microfone (2- USB Audio)", "max_input_channels": 1, "max_output_channels": 0},
    {"name": "Fones de ouvido (High Definitio", "max_input_channels": 0, "max_output_channels": 2},
]


class FakeStream:
    opened: list = []

    def __init__(self, **kw):
        self.kw = kw
        FakeStream.opened.append(kw["device"])

    def start(self): pass
    def abort(self): pass
    def close(self): pass


@pytest.fixture
def fake_sd(monkeypatch):
    FakeStream.opened = []
    sd = SimpleNamespace(
        default=SimpleNamespace(hostapi=0),
        query_hostapis=lambda i: {"devices": list(range(len(DEVICES)))},
        query_devices=lambda i, kind=None: DEVICES[i] if i is not None else {"name": "padrão"},
        RawInputStream=FakeStream, RawOutputStream=FakeStream,
    )
    monkeypatch.setattr(audio, "sd", sd)
    return sd


def test_lists_devices_without_mapper(fake_sd):
    assert audio.list_devices("input") == ["Microfone (2- FIFINE Microphone", "Microfone (2- USB Audio)"]
    assert audio.list_devices("output") == ["Fones de ouvido (High Definitio"]


def test_device_by_name_falls_back_to_default_when_gone(fake_sd):
    mic = audio.Microphone(16_000, device="Microfone (2- USB Audio)")
    mic.start(lambda c: None)
    assert FakeStream.opened == [2] and not mic.missing
    mic.switch("Microfone (2- FIFINE Microphone")      # troca na hora: reabre só o fluxo
    assert FakeStream.opened == [2, 1]
    gone = audio.Microphone(16_000, device="Fone que foi desligado")
    gone.start(lambda c: None)
    assert FakeStream.opened[-1] is None and gone.missing  # padrão do sistema, e avisa


def test_audio_prefs_validated_and_half_duplex_from_db_not_env(tmp_path, monkeypatch):
    assert validate({"half_duplex": False}) == {"half_duplex": "0"}
    for bad in ({"half_duplex": "talvez"}, {"mic_device": "x" * 201}, {"speaker_device": "a\nb"}):
        with pytest.raises(ValueError):
            validate(bad)
    db = SettingsDB(tmp_path / "e.db")
    (tmp_path / ".env").write_text("ELYDER_HALF_DUPLEX=0\n", encoding="utf-8")
    assert load_settings(tmp_path, db=db, vault=FakeVault()).half_duplex is True   # o .env não vale mais
    db.save({"half_duplex": "0", "mic_device": "Microfone (2- USB Audio)"})
    s = load_settings(tmp_path, db=db, vault=FakeVault())
    assert s.half_duplex is False and s.mic_device == "Microfone (2- USB Audio)"
    assert s.prefs()["half_duplex"] == "0"


class SwitchDev(NullDev):
    def __init__(self, *a, device="", **k):
        super().__init__()
        self.device, self.missing, self.switched = device, False, []

    def switch(self, device):
        if device == "quebrado":
            raise OSError("aparelho ocupado")
        self.switched.append(device)
        self.device = device


def _run(monkeypatch, tmp_path, provider, action, store=None):
    monkeypatch.setattr(app_mod, "Microphone", SwitchDev)
    monkeypatch.setattr(app_mod, "Speaker", SwitchDev)
    monkeypatch.setattr(app_mod, "CONFIRM_AFTER", 0.1)
    hud = FakeHud()
    store = store or ConversationStore(tmp_path / "c.json")
    a = app_mod.Assistant(provider, FakeMemory(tmp_path / "m.json"), hud, store,
                          assistant_name="Elyder", model="m1", mic_device="velho")

    async def go():
        task = asyncio.create_task(a.run())
        await asyncio.sleep(0.2)
        result = await asyncio.wrap_future(action(a))
        await asyncio.sleep(0.2)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        return result
    return a, hud, asyncio.run(go())


def test_switching_audio_does_not_reconnect(monkeypatch, tmp_path):
    provider = ConfigurableProvider()
    a, _, err = _run(monkeypatch, tmp_path, provider,
                     lambda a: a.request_audio({"mic_device": "novo", "half_duplex": "0"}))
    assert err == "" and a.mic.switched == ["novo"] and a.half_duplex is False
    assert len(provider.connects) == 1                  # a sessão continuou


def test_device_that_fails_to_open_restores_previous(monkeypatch, tmp_path):
    a, _, err = _run(monkeypatch, tmp_path, ConfigurableProvider(),
                     lambda a: a.request_audio({"mic_device": "quebrado"}))
    assert "quebrado" in err and a.mic.device == "velho"


def test_clear_conversation_starts_fresh(monkeypatch, tmp_path):
    store = ConversationStore(tmp_path / "c.json")
    store.add("user", "meu projeto é Atlas")
    store.set_resume_handle("handle-antigo")
    provider = ConfigurableProvider()
    _, hud, err = _run(monkeypatch, tmp_path, provider, lambda a: a.request_clear(), store)
    assert err == ""
    assert ConversationStore(tmp_path / "c.json").turns() == [] and store.resume_handle is None
    last = provider.connects[-1]
    assert last["resume_handle"] is None and "Atlas" not in last["system_instruction"]
    assert ("set_history", []) in hud.calls


class AudioAssistant:
    def __init__(self, err=""):
        self.err, self.got, self.mic = err, [], SimpleNamespace(level=0.42)

    def request_audio(self, prefs):
        self.got.append(prefs)
        f = concurrent.futures.Future()
        f.set_result(self.err)
        return f

    def audio(self):
        return {"missing": {"mic": False, "speaker": False}}


def test_api_audio_saves_only_when_device_opens(tmp_path, fake_sd):
    from elyder.gui.window import Api
    db = SettingsDB(tmp_path / "e.db")
    runtime = SimpleNamespace(assistant=AudioAssistant("ocupado"), catalog=None, running=True)
    assert Api(runtime, FakeHud(), db=db).set_audio({"mic_device": "x"}) == {"ok": False, "error": "ocupado"}
    assert db.values() == {}
    runtime.assistant = AudioAssistant()
    api = Api(runtime, FakeHud(), db=db)
    r = api.set_audio({"mic_device": "Microfone (2- USB Audio)", "half_duplex": False})
    assert r["ok"] and r["inputs"] == ["Microfone (2- FIFINE Microphone", "Microfone (2- USB Audio)"]
    assert db.values() == {"mic_device": "Microfone (2- USB Audio)", "half_duplex": "0"}
    assert api.mic_level() == 0.42
    assert api.set_audio({"model": "x"})["ok"] is False          # só áudio por aqui
    assert api.apply({"half_duplex": "1"})["ok"] is False        # e áudio não reconecta


def test_api_without_assistant_reports_missing_device(tmp_path, fake_sd):
    from elyder.gui.window import Api
    db = SettingsDB(tmp_path / "e.db")
    db.save({"speaker_device": "Caixa que sumiu"})
    settings = load_settings(tmp_path, db=db, vault=FakeVault())
    api = Api(SimpleNamespace(assistant=None, catalog=None, running=False), FakeHud(), settings=settings, db=db)
    assert api.audio_devices()["missing"] == {"mic": False, "speaker": True}
    assert api.clear_conversation()["ok"] is False
    assert api.mic_level() == 0.0


def test_mic_icon_follows_backend_toggle(monkeypatch, tmp_path):
    """O ícone do botão segue o microfone, não o estado de voz (antes ficava 'ligado')."""
    def toggle_twice(a):
        a.request_toggle_mic()
        a.request_toggle_mic()
        f = concurrent.futures.Future()
        a._loop.call_soon_threadsafe(f.set_result, "")   # depois dos dois toggles
        return f
    _, hud, _ = _run(monkeypatch, tmp_path, ConfigurableProvider(), toggle_twice)
    assert [c[1] for c in hud.calls if c[0] == "mic"] == [False, True, False]
