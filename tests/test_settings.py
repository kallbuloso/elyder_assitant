"""Slice 04: configurações salvas, ordem de leitura, aplicar com reconexão e catálogo."""

import asyncio
import concurrent.futures
import contextlib
import json
import logging
import sqlite3
import threading
from datetime import datetime

import pytest

from elyder.config import load_settings
from elyder.core import assistant as app_mod
from elyder.core.prompt import build_system
from elyder.memory.conversation import ConversationStore
from elyder.providers.gemini_catalog import GeminiCatalog, is_chat_model, is_classic_voice
from elyder.api_key import clean_key, redact
from elyder.settings_db import SettingsDB, validate
from types import SimpleNamespace

from test_assistant import FakeHud, NullDev


# ---- banco (elyder.db) ----
class FakeVault:
    def __init__(self, key="", broken=False):
        self.key, self.broken = key, broken

    def get(self):
        return self.key

    def set(self, key):
        if self.broken:
            raise RuntimeError("cofre trancado")
        self.key = key

    def delete(self):
        self.key = ""


def test_db_saves_merges_and_keeps_source(tmp_path):
    p = tmp_path / "elyder.db"
    SettingsDB(p).save({"theme": "light", "assistant_name": " Sofia "})
    SettingsDB(p).save({"voice": "kore"}, source="importado")
    db = SettingsDB(p)
    assert db.values() == {"theme": "light", "assistant_name": "Sofia", "voice": "kore"}
    assert db.sources() == {"theme": "tela", "assistant_name": "tela", "voice": "importado"}
    with sqlite3.connect(p) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 1


@pytest.mark.parametrize("patch", [
    {"language": "fr"}, {"theme": "azul"}, {"assistant_name": ""}, {"assistant_name": "a\nb"},
    {"user_name": "x" * 41}, {"model": "tem espaço"}, {"model": ""}, {"cor": "x"}, {"voice": 3},
])
def test_invalid_values_are_rejected(patch):
    with pytest.raises(ValueError):
        validate(patch)


def test_corrupted_db_is_set_aside(tmp_path):
    p = tmp_path / "elyder.db"
    p.write_bytes(b"isto nao e um banco" * 50)
    db = SettingsDB(p)
    assert db.values() == {}
    assert (tmp_path / "elyder.db.corrompido").exists()
    db.save({"theme": "light"})
    assert SettingsDB(p).values() == {"theme": "light"}


def test_bad_value_in_db_does_not_break_the_rest(tmp_path):
    p = tmp_path / "elyder.db"
    SettingsDB(p).save({"assistant_name": "Sofia"})
    with sqlite3.connect(p) as con:
        con.execute("INSERT INTO settings VALUES ('theme', 'azul', 'tela', '')")
    con.close()
    assert SettingsDB(p).values() == {"assistant_name": "Sofia"}


def test_only_db_and_vault_count_no_env_file(monkeypatch, tmp_path):
    """Sem .env (Slice 06): nem o arquivo nem o ambiente mudam preferências ou chave."""
    (tmp_path / ".env").write_text("GEMINI_API_KEY=do-arquivo\nELYDER_NAME=DoEnv\n", encoding="utf-8")
    monkeypatch.setenv("ELYDER_NAME", "DoAmbiente")
    monkeypatch.setenv("GEMINI_API_KEY", "do-ambiente")
    db, vault = SettingsDB(tmp_path / "e.db"), FakeVault("do-cofre")
    db.save({"assistant_name": "Sofia"})
    s = load_settings(tmp_path, db=db, vault=vault)
    assert (s.assistant_name, s.gemini_api_key) == ("Sofia", "do-cofre")
    assert s.sources["assistant_name"] == "tela" and s.sources["voice"] == "padrão"
    assert "do-cofre" not in repr(s)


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


def _runtime(assistant=None, catalog=None):
    return SimpleNamespace(assistant=assistant, catalog=catalog, running=assistant is not None)


class KeyedProvider(ConfigurableProvider):
    def __init__(self):
        super().__init__()
        self.key = "antiga"

    def set_api_key(self, key):
        old, self.key = self.key, key
        return old

    @contextlib.asynccontextmanager
    async def connect(self, **kw):
        self.connects.append({**kw, "key": self.key})
        if self.key == "recusada":
            raise ConnectionError("1008 API key not valid")
        yield LiveSession()


@pytest.mark.parametrize("new,expected", [("nova", "nova"), ("recusada", "antiga")])
def test_assistant_new_key_reconnects_or_restores(monkeypatch, tmp_path, new, expected):
    provider = KeyedProvider()
    monkeypatch.setattr(app_mod, "Microphone", NullDev)
    monkeypatch.setattr(app_mod, "Speaker", NullDev)
    monkeypatch.setattr(app_mod, "CONFIRM_AFTER", 0.1)
    from elyder.memory.fake import FakeMemory
    a = app_mod.Assistant(provider, FakeMemory(tmp_path / "m.json"), FakeHud(),
                          ConversationStore(tmp_path / "c.json"), assistant_name="Elyder")

    async def go():
        task = asyncio.create_task(a.run())
        await asyncio.sleep(0.2)
        err = await asyncio.wrap_future(a.request_new_key(new))
        await asyncio.sleep(0.2)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        return err
    err = asyncio.run(go())
    assert bool(err) == (new == "recusada")
    assert provider.key == expected and provider.connects[-1]["key"] == expected


def test_api_saves_only_when_apply_succeeds(tmp_path):
    from elyder.gui.window import Api

    class Assistant:
        def __init__(self, err):
            self.err = err

        def request_apply(self, prefs):
            f = concurrent.futures.Future()
            f.set_result(self.err)
            return f

    db = SettingsDB(tmp_path / "e.db")
    assert Api(_runtime(Assistant("modelo recusado")), FakeHud(), db=db).apply({"model": "x"}) == \
        {"ok": False, "error": "modelo recusado"}
    assert db.values() == {}
    api = Api(_runtime(Assistant("")), FakeHud(), db=db)
    assert api.apply({"model": "x"}) == {"ok": True}
    assert db.values() == {"model": "x"}
    assert api.get_settings()["sources"]["model"] == "tela"
    assert api.save_settings({"model": "y"})["ok"] is False   # só o tema salva direto
    assert api.save_settings({"theme": "light"}) == {"ok": True}


# ---- vozes nativas só nos modelos que as aceitam ----
class ApplyAssistant:
    def __init__(self):
        self.applied = []

    def request_apply(self, prefs):
        self.applied.append(prefs)
        f = concurrent.futures.Future()
        f.set_result("")
        return f


@pytest.mark.parametrize("saved,patch,ok", [
    ({"model": "gemini-3.8-live"}, {"voice": "pt-br-advisor-10"}, False),     # voz nativa no 3.8
    ({"voice": "pt-br-advisor-10", "model": "gemini-4-live"}, {"model": "gemini-3.8-live"}, False),
    ({"model": "gemini-3.8-live"}, {"voice": "pt-br-advisor-10", "model": "gemini-4-live"}, True),
    ({"model": "gemini-3.8-live"}, {"voice": "achird"}, True),                 # clássica vale em todos
])
def test_apply_refuses_native_voice_on_model_that_ignores_it(tmp_path, saved, patch, ok):
    from elyder.gui.window import Api
    db = SettingsDB(tmp_path / "e.db")
    db.save(saved)
    assistant = ApplyAssistant()
    settings = load_settings(tmp_path, db=db, vault=FakeVault())
    r = Api(_runtime(assistant), FakeHud(), settings=settings, db=db).apply(patch)
    assert r["ok"] is ok
    if not ok:
        assert "gemini-4-live" in r["error"] and assistant.applied == []   # nem tenta reconectar
        assert db.values() == saved


def test_native_voice_sample_uses_model_that_accepts_it(tmp_path, monkeypatch):
    cat = GeminiCatalog("x", tmp_path)
    used = []

    async def speak(voice, text, language, model):
        used.append(model)
        return b"\0\0" * 10
    monkeypatch.setattr(cat, "_speak", speak)
    cat.sample("pt-br-advisor-10", name="Sofia", language="pt-BR", model="gemini-3.8-live")
    cat.sample("achird", name="Sofia", language="pt-BR", model="gemini-3.8-live")
    assert used == ["gemini-4-live", "gemini-3.8-live"]


# ---- chave da API ----
SECRET = "AIzaSEGREDO-de-teste-123"


class KeyAssistant:
    """Assistente falso que registra chaves novas; `fail` simula a sessão nova não abrir."""
    def __init__(self, fail=""):
        self.keys, self.fail, self.stopped = [], fail, False

    def request_new_key(self, key):
        self.keys.append(key)
        f = concurrent.futures.Future()
        f.set_result(self.fail and f"{self.fail} com {key}")
        return f

    def request_stop(self):
        self.stopped = True


def test_first_key_starts_assistant_and_goes_to_vault(tmp_path, caplog):
    from elyder.gui.window import Api, Runtime
    started = []

    def factory(key):
        started.append(key)
        a = KeyAssistant()
        a.run = lambda: asyncio.sleep(0)
        return a, SimpleNamespace(set_api_key=lambda k: None)

    vault = FakeVault()
    rt = Runtime(factory)
    api = Api(rt, FakeHud(), db=SettingsDB(tmp_path / "e.db"), vault=vault,
              check=lambda k: "" if k == SECRET else f"API key not valid: {k}")
    caplog.set_level(logging.DEBUG)
    bad = api.set_api_key("chave-errada")
    assert bad["ok"] is False and "chave-errada" not in bad["error"]   # nem o texto errado volta
    assert started == [] and vault.key == ""
    assert api.get_settings()["key"]["saved"] is False

    r = api.set_api_key(f"  {SECRET}\n")
    assert r == {"ok": True, "warning": ""}
    assert started == [SECRET] and vault.key == SECRET
    info = api.get_settings()
    assert info["key"] == {"saved": True, "vault": True} and info["online"]
    assert SECRET not in json.dumps(info) and SECRET not in json.dumps(r)
    assert SECRET not in caplog.text


def test_change_key_reconnects_and_wrong_key_keeps_old(tmp_path):
    from elyder.gui.window import Api
    keys = []
    assistant = KeyAssistant()
    vault = FakeVault("antiga")
    api = Api(_runtime(assistant, SimpleNamespace(set_api_key=keys.append)), FakeHud(), vault=vault,
              check=lambda k: "" if k.startswith("AIza") else "a API recusou esta chave")
    assert api.set_api_key("errada")["ok"] is False
    assert (assistant.keys, vault.key) == ([], "antiga")
    assert api.set_api_key(SECRET)["ok"] is True
    assert (assistant.keys, vault.key, keys) == ([SECRET], SECRET, [SECRET])

    assistant.fail = "não conectou"   # testada, mas a sessão nova não abriu: Cofre não muda
    r = api.set_api_key("AIzaOutra")
    assert r["ok"] is False and "AIzaOutra" not in r["error"] and vault.key == SECRET


def test_broken_vault_keeps_key_only_for_this_session(tmp_path):
    from elyder.gui.window import Api
    api = Api(_runtime(KeyAssistant()), FakeHud(), vault=FakeVault(broken=True), check=lambda k: "")
    r = api.set_api_key(SECRET)
    assert r["ok"] is True and "Cofre" in r["warning"]
    assert api.get_settings()["key"]["vault"] is False


def test_remove_key_stops_assistant(tmp_path):
    from elyder.gui.window import Api, Runtime
    assistant = KeyAssistant()
    rt = Runtime(None)
    rt.assistant, rt._thread = assistant, threading.Thread(target=lambda: None)
    rt._thread.start()
    vault = FakeVault(SECRET)
    api = Api(rt, FakeHud(), vault=vault)
    assert api.remove_api_key() == {"ok": True}
    assert vault.key == "" and assistant.stopped and not rt.running
    assert api.get_settings()["key"]["saved"] is False and api.get_settings()["online"] is False


def test_redact_and_clean_key():
    assert redact(f"erro com {SECRET} no meio", SECRET) == "erro com ••• no meio"
    assert clean_key(f"  {SECRET} ") == SECRET
    for bad in ("", "tem espaço", "x" * 300, None):
        with pytest.raises(ValueError):
            clean_key(bad)


# ---- catálogo ----
def test_catalog_filters():
    assert is_chat_model("gemini-4-live", ["bidiGenerateContent"])
    assert not is_chat_model("gemini-4-live-translate", ["bidiGenerateContent"])
    assert not is_chat_model("gemini-3.5-transcribe-live", ["bidiGenerateContent"])
    assert not is_chat_model("gemini-3-pro", ["generateContent"])
    assert is_classic_voice("kore") and not is_classic_voice("pt-br-advisor-1")
    assert not is_chat_model("gemini-3.8-live-extended-thinking", ["bidiGenerateContent"])   # não conecta


def test_catalog_uses_stale_cache_when_offline(tmp_path):
    cat = GeminiCatalog("x", tmp_path)
    assert cat._cached("models", lambda: [{"id": "m"}]) == {"items": [{"id": "m"}], "stale": False}
    cache = tmp_path / "cache" / "models-v2.json"
    data = json.loads(cache.read_text(encoding="utf-8"))
    data["fetched_at"] = 0   # venceu
    cache.write_text(json.dumps(data), encoding="utf-8")

    def offline():
        raise OSError("sem internet")
    assert cat._cached("models", offline) == {"items": [{"id": "m"}], "stale": True}
    with pytest.raises(OSError):
        cat._cached("vozes", offline)   # sem cache nenhum, o erro sobe para a tela
