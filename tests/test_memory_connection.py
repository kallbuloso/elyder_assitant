"""Slice 08: conexão do Sofias Memory (Cofre falso, banco temporário, cliente falso)."""

from __future__ import annotations

import json

import pytest

from elyder.gui.window import Api, Runtime
from elyder.memory.connection import MemoryConnection
from elyder.memory.none import NoMemory
from elyder.memory.router import MemoryRouter
from elyder.memory.sofias import SofiasError, SofiasMemory
from elyder.settings_db import SettingsDB

KEY = "sf-chave-de-teste-123"
URL = "https://memoria.exemplo.com"


class FakeVault:
    def __init__(self, key="", broken=False):
        self.key, self.broken = key, broken
    def get(self):
        return self.key
    def set(self, key):
        if self.broken:
            raise OSError("sem cofre")
        self.key = key
    def delete(self):
        self.key = ""


class FakeClient:
    fail: str = ""
    def __init__(self, url, key):
        self.url, self.key = url, key
    def info(self):
        if FakeClient.fail:
            raise SofiasError(FakeClient.fail)


@pytest.fixture(autouse=True)
def _reset():
    FakeClient.fail = ""


def _conn(tmp_path, vault=None):
    db = SettingsDB(tmp_path / "elyder.db")
    router = MemoryRouter()
    vault = vault or FakeVault()
    return MemoryConnection(db, vault, router, client_factory=FakeClient, background=False), db, vault, router


def test_save_tests_then_stores_url_in_db_and_key_only_in_vault(tmp_path):
    conn, db, vault, router = _conn(tmp_path)
    out = conn.save(URL + "/", KEY)
    assert out["ok"] and out["url"] == URL and out["key_saved"]
    assert db.values()["memory_url"] == URL and vault.key == KEY
    assert isinstance(router.current, SofiasMemory)
    assert KEY not in json.dumps(out) and KEY not in (tmp_path / "elyder.db").read_bytes().decode("latin-1")


@pytest.mark.parametrize("reason", ["unavailable", "rejected", "unsupported", "redirected"])
def test_failed_test_saves_nothing(tmp_path, reason):
    conn, db, vault, router = _conn(tmp_path)
    FakeClient.fail = reason
    out = conn.save(URL, KEY)
    assert not out["ok"] and out["reason"] == reason and out["error"]
    assert db.values().get("memory_url", "") == "" and vault.key == ""
    assert isinstance(router.current, NoMemory)


def test_http_remote_url_is_refused_before_any_call(tmp_path):
    conn, db, *_ = _conn(tmp_path)
    calls = []
    conn._client_factory = lambda u, k: calls.append(u)
    out = conn.save("http://memoria.exemplo.com", KEY)
    assert out["reason"] == "invalid_url" and calls == []
    with pytest.raises(ValueError):
        db.save({"memory_url": "http://memoria.exemplo.com"})


def test_save_without_new_key_reuses_saved_one(tmp_path):
    conn, db, vault, router = _conn(tmp_path, FakeVault(KEY))
    assert conn.save(URL)["ok"]
    assert router.current.client.key == KEY
    conn2, *_ = _conn(tmp_path / "outro")
    (tmp_path / "outro").mkdir(exist_ok=True)
    assert conn2.save(URL)["reason"] == "invalid_key"


def test_broken_vault_keeps_key_for_session_only(tmp_path):
    conn, db, vault, router = _conn(tmp_path, FakeVault(broken=True))
    out = conn.save(URL, KEY)
    assert out["ok"] and "Cofre" in out["warning"] and vault.key == ""


def test_remove_clears_vault_db_and_memory(tmp_path):
    conn, db, vault, router = _conn(tmp_path)
    conn.save(URL, KEY)
    out = conn.remove()
    assert out["ok"] and not out["configured"] and out["state"] == "not_configured"
    assert vault.key == "" and db.values()["memory_url"] == "" and isinstance(router.current, NoMemory)


def test_start_uses_saved_connection_and_checks_contract(tmp_path):
    conn, db, vault, router = _conn(tmp_path, FakeVault(KEY))
    db.save({"memory_url": URL})
    FakeClient.fail = "unavailable"
    states = []
    conn._on_change = states.append
    conn.start()
    assert isinstance(router.current, SofiasMemory) and states == ["unavailable"]


def test_start_without_key_stays_without_memory(tmp_path):
    conn, db, vault, router = _conn(tmp_path)
    db.save({"memory_url": URL})
    conn.start()
    assert isinstance(router.current, NoMemory) and not conn.status()["configured"]


def test_api_never_returns_the_key(tmp_path):
    conn, *_ = _conn(tmp_path)
    api = Api(Runtime(None), hud=None, memory=conn)
    out = api.save_memory_connection(URL, KEY)
    status = api.memory_status()
    assert out["ok"] and KEY not in json.dumps(out) and KEY not in json.dumps(status)
    assert {k: v for k, v in status.items() if k != "conversation"} == {
        "configured": True, "url": URL, "key_saved": True, "state": "ok"}
    assert status["conversation"]["enabled"] is False   # sem SessionSync nesta janela
    assert api.remove_memory_connection()["ok"] and api.memory_status()["state"] == "not_configured"


def test_memory_keys_do_not_go_through_apply(tmp_path):
    api = Api(Runtime(None), hud=None)
    for patch in ({"memory_conversation": "1"}, {"memory_url": "https://m.exemplo.com"}):
        r = api.apply(patch)
        assert not r["ok"] and "memória" in r["error"]


def test_settings_accept_conversation_switch_only_as_0_or_1():
    from elyder.settings_db import validate
    assert validate({"memory_conversation": True}) == {"memory_conversation": "1"}
    with pytest.raises(ValueError):
        validate({"memory_conversation": "sim"})
