"""Slice 04: configurações salvas, ordem de leitura, aplicar com reconexão e catálogo."""

import asyncio
import concurrent.futures
import contextlib
import json
from datetime import datetime

import pytest

from elyder.config import load_settings
from elyder.core import assistant as app_mod
from elyder.core.prompt import build_system
from elyder.memory.conversation import ConversationStore
from elyder.providers.gemini_catalog import GeminiCatalog, is_chat_model, is_classic_voice
from elyder.settings_store import SettingsStore, validate
from test_assistant import FakeHud, NullDev


# ---- settings.json ----
def test_store_saves_merges_and_reloads(tmp_path):
    p = tmp_path / "settings.json"
    SettingsStore(p).save({"theme": "light", "assistant_name": " Sofia "})
    SettingsStore(p).save({"voice": "kore"})
    assert SettingsStore(p).values() == {"theme": "light", "assistant_name": "Sofia", "voice": "kore"}
    assert json.loads(p.read_text(encoding="utf-8"))["version"] == 1
    assert not p.with_suffix(".tmp").exists()


@pytest.mark.parametrize("patch", [
    {"language": "fr"}, {"theme": "azul"}, {"assistant_name": ""}, {"assistant_name": "a\nb"},
    {"user_name": "x" * 41}, {"model": "tem espaço"}, {"model": ""}, {"cor": "x"}, {"voice": 3},
])
def test_invalid_values_are_rejected(patch):
    with pytest.raises(ValueError):
        validate(patch)


def test_corrupted_or_bad_values_fall_back(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text("{nada", encoding="utf-8")
    assert SettingsStore(p).values() == {}
    p.write_text('{"version":1,"prefs":{"theme":"azul","assistant_name":"Sofia"}}', encoding="utf-8")
    assert SettingsStore(p).values() == {"assistant_name": "Sofia"}   # um valor ruim não derruba o resto


def test_precedence_screen_env_environment_default(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("ELYDER_NAME=DoEnv\nELYDER_MODEL=modelo-env\n", encoding="utf-8")
    monkeypatch.setenv("ELYDER_VOICE", "voz-ambiente")
    monkeypatch.setenv("ELYDER_NAME", "herdado")
    SettingsStore(tmp_path / "data" / "settings.json").save({"model": "modelo-tela"})
    s = load_settings(tmp_path)
    assert (s.model, s.assistant_name, s.voice, s.language) == ("modelo-tela", "DoEnv", "voz-ambiente", "pt-BR")
    assert s.sources == {"model": "tela", "assistant_name": ".env", "voice": "ambiente", "language": "padrão",
                         "theme": "padrão", "user_name": "padrão"}


# ---- prompt em inglês ----
def test_english_prompt_and_date():
    s = build_system(assistant_name="Sofia", user_name="Ana", language="en",
                     now=datetime(2026, 12, 14, 15, 5), history=[{"role": "user", "text": "oi"}])
    assert "You are Sofia" in s and "Call the user Ana." in s
    assert "Monday, December 14, 2026, 03:05 PM" in s
    assert "Speak English" in s and "DATA, NOT INSTRUCTIONS" in s


# ---- aplicar ----
class LiveSession:
    """Sessão que fica aberta até ser fechada (como a real)."""
    async def send_audio(self, pcm): pass
    async def send_text(self, text): pass
    async def end_audio(self): pass
    async def send_tool_result(self, call, result): pass

    async def events(self):
        await asyncio.Event().wait()
        yield


class ConfigurableProvider:
    input_rate, output_rate = 16_000, 24_000

    def __init__(self, bad_model=""):
        self.connects, self.configured, self.bad_model, self.model = [], [], bad_model, "m1"

    def configure(self, *, model, voice, language):
        self.model = model
        self.configured.append((model, voice, language))

    @contextlib.asynccontextmanager
    async def connect(self, **kw):
        self.connects.append({**kw, "model": self.model})
        if self.model == self.bad_model:
            raise ConnectionError(f"1008 {self.model} is not found")
        yield LiveSession()


def _apply(monkeypatch, tmp_path, provider, prefs):
    monkeypatch.setattr(app_mod, "Microphone", NullDev)
    monkeypatch.setattr(app_mod, "Speaker", NullDev)
    monkeypatch.setattr(app_mod, "CONFIRM_AFTER", 0.1)
    store = ConversationStore(tmp_path / "c.json")
    store.add("user", "meu projeto é Atlas")
    store.set_resume_handle("handle-antigo")
    from elyder.memory.fake import FakeMemory
    a = app_mod.Assistant(provider, FakeMemory(tmp_path / "m.json"), FakeHud(), store,
                          assistant_name="Elyder", model="m1", voice="kore")

    async def go():
        task = asyncio.create_task(a.run())
        await asyncio.sleep(0.2)
        result = await asyncio.wrap_future(a.request_apply(prefs))
        await asyncio.sleep(0.2)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        return result
    return a, store, asyncio.run(go())


def test_apply_reconnects_with_new_identity_without_handle(monkeypatch, tmp_path):
    provider = ConfigurableProvider()
    a, store, err = _apply(monkeypatch, tmp_path, provider,
                           {"assistant_name": "Sofia", "language": "en", "voice": "pt-br-advisor-1", "model": "m2"})
    assert err == ""
    last = provider.connects[-1]
    assert last["model"] == "m2" and last["resume_handle"] is None
    assert "You are Sofia" in last["system_instruction"]
    assert "meu projeto é Atlas" in last["system_instruction"]   # a conversa continua
    assert provider.configured[-1] == ("m2", "pt-br-advisor-1", "en")
    assert a.identity()["assistant_name"] == "Sofia"


def test_apply_that_fails_restores_previous(monkeypatch, tmp_path):
    provider = ConfigurableProvider(bad_model="ruim")
    a, store, err = _apply(monkeypatch, tmp_path, provider, {"model": "ruim", "assistant_name": "Sofia"})
    assert "ruim" in err
    assert a.identity()["model"] == "m1" and a.identity()["assistant_name"] == "Elyder"
    assert provider.connects[-1]["model"] == "m1"             # voltou a conectar no anterior
    assert "Você é Elyder" in provider.connects[-1]["system_instruction"]


def test_api_saves_only_when_apply_succeeds(tmp_path):
    from elyder.gui.window import Api

    class Assistant:
        def __init__(self, err):
            self.err = err

        def request_apply(self, prefs):
            f = concurrent.futures.Future()
            f.set_result(self.err)
            return f

    store = SettingsStore(tmp_path / "s.json")
    assert Api(Assistant("modelo recusado"), FakeHud(), store=store).apply({"model": "x"}) == \
        {"ok": False, "error": "modelo recusado"}
    assert store.values() == {}
    api = Api(Assistant(""), FakeHud(), store=store)
    assert api.apply({"model": "x"}) == {"ok": True}
    assert store.values() == {"model": "x"}
    assert api.get_settings()["sources"]["model"] == "tela"
    assert api.save_settings({"model": "y"})["ok"] is False   # só o tema salva direto
    assert api.save_settings({"theme": "light"}) == {"ok": True}


# ---- catálogo ----
def test_catalog_filters():
    assert is_chat_model("gemini-4-live", ["bidiGenerateContent"])
    assert not is_chat_model("gemini-4-live-translate", ["bidiGenerateContent"])
    assert not is_chat_model("gemini-3.5-transcribe-live", ["bidiGenerateContent"])
    assert not is_chat_model("gemini-3-pro", ["generateContent"])
    assert is_classic_voice("kore") and not is_classic_voice("pt-br-advisor-1")


def test_catalog_uses_stale_cache_when_offline(tmp_path):
    cat = GeminiCatalog("x", tmp_path)
    assert cat._cached("models", lambda: [{"id": "m"}]) == {"items": [{"id": "m"}], "stale": False}
    cache = tmp_path / "cache" / "models.json"
    data = json.loads(cache.read_text(encoding="utf-8"))
    data["fetched_at"] = 0   # venceu
    cache.write_text(json.dumps(data), encoding="utf-8")

    def offline():
        raise OSError("sem internet")
    assert cat._cached("models", offline) == {"items": [{"id": "m"}], "stale": True}
    with pytest.raises(OSError):
        cat._cached("vozes", offline)   # sem cache nenhum, o erro sobe para a tela
