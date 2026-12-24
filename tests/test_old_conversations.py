"""Slice 12: reler e apagar conversas antigas, contra um Sofias Memory falso local (nunca o real)."""

from __future__ import annotations

import logging
import uuid

import pytest

from elyder.gui.window import Api, Runtime
from elyder.memory import session_sync
from elyder.memory.old_conversations import OldConversations
from elyder.memory.session_sync import CONTRACT, PREFIX
from elyder.memory.sofias import MemoryBinding, SofiasClient, SofiasError, SofiasMemory
from test_assistant import FakeHud
from test_session_sync import KEY, _setup, srv  # noqa: F401  (fixture)


def _say(role, text):
    return {"role": role, "content": text, "external_id": str(uuid.uuid4()), "metadata": {"via": "voice"}}


def _add(srv, *entries, status="archived", **kw):  # noqa: F811
    return srv.add_session(PREFIX + str(uuid.uuid4()), status=status, entries=entries, **kw)


@pytest.fixture
def old(srv, tmp_path):  # noqa: F811
    store, sync, db, states, _ = _setup(srv, tmp_path)
    o = OldConversations(sync)
    o.store, o.sync, o.db, o.states = store, sync, db, states
    return o


def _ids(r):
    return [i["id"] for i in r["items"]]


def test_lists_only_ours_newest_first_without_the_current(srv, old):  # noqa: F811
    a, b = _add(srv, _say("user", "a")), _add(srv, _say("user", "b"), status="active")
    srv.add_session("elyder:x", app="outro")
    srv.add_session("de-outro-app")
    old.store.add("user", "conversa atual")
    old.sync.run_once()
    assert old.store.session_uuid in srv.sessions
    r = old.list()
    assert _ids(r) == [b, a] and r["can_delete"] is True
    assert r["items"][0]["started"].startswith("2026-12-17T")


def test_works_with_the_sending_off(srv, tmp_path):  # noqa: F811
    _, sync, *_ = _setup(srv, tmp_path, enabled=False)
    sid = _add(srv, _say("user", "a"))
    assert _ids(OldConversations(sync).list()) == [sid]


def test_cleared_conversation_shows_up(srv, old):  # noqa: F811
    old.store.add("user", "vai virar antiga")
    old.sync.run_once()
    sid = old.store.session_uuid
    assert _ids(old.list()) == []
    old.store.clear()
    old.sync.run_once()
    assert _ids(old.list()) == [sid]


def test_titles(srv, old):  # noqa: F811
    a = _add(srv, _say("assistant", "Olá."), _say("user", "Como   está\no tempo?"), _say("assistant", "Bom."))
    empty = _add(srv)
    long = _add(srv, _say("user", "palavra " * 40))
    old.list()
    r = old.titles([a, empty, long, str(uuid.uuid4()), 7])["items"]
    assert r[a] == {"title": "Como está o tempo?", "total": 3} and r[empty] == {"title": "", "total": 0}
    assert set(r) == {a, empty, long} and r[long]["title"].endswith("…") and len(r[long]["title"]) <= 90
    assert old.titles("não é lista") == {"ok": True, "items": {}}


def test_reads_in_order_and_pages_without_gaps(srv, old, monkeypatch):  # noqa: F811
    sid = _add(srv, *[_say("user" if i % 2 == 0 else "assistant", f"m{i}") for i in range(250)])
    old.list()
    pages, offset = [], 0
    while offset is not None:
        r = old.read(sid, offset)
        pages.insert(0, [m["text"] for m in r["messages"]])
        offset = r["next"]
    assert [len(p) for p in pages] == [50, 100, 100] and sum(pages, []) == [f"m{i}" for i in range(250)]
    assert r["total"] == 250 and r["messages"][0]["role"] == "user" and r["messages"][0]["via"] == "voice"


def test_exact_page_has_no_previous(srv, old):  # noqa: F811
    sid = _add(srv, *[_say("user", str(i)) for i in range(100)])
    old.list()
    assert old.read(sid)["next"] is None


def test_reading_leaves_the_current_conversation_alone(srv, old, caplog):  # noqa: F811
    caplog.set_level(logging.DEBUG)
    sid = _add(srv, _say("user", "segredo antigo"))
    old.store.add("user", "atual")
    before = old.store.path.read_bytes()
    old.list(), old.titles([sid]), old.read(sid)
    assert old.store.path.read_bytes() == before and "segredo" not in caplog.text


def test_delete_removes_only_that_one(srv, old):  # noqa: F811
    a, b = _add(srv, _say("user", "a")), _add(srv, _say("user", "b"))
    old.list()
    assert old.delete(a) == {"ok": True} and list(srv.sessions) == [b]
    assert old.delete(a)["reason"] == "not_listed" and old.read(a)["reason"] == "not_listed"


def _deletes(srv):  # noqa: F811
    return [c for c in srv.calls if c[0] == "DELETE"]


def test_refuses_what_was_not_listed_or_is_the_current(srv, old):  # noqa: F811
    mine = _add(srv, _say("user", "a"))
    other = srv.add_session("de-outro-app")
    assert old.delete(mine)["reason"] == "not_listed"          # ainda não listou
    old.list()
    assert old.delete(other)["reason"] == "not_listed"
    old.store.set_session(old.store.conversation_id, mine)      # virou a atual depois de listada
    assert old.delete(mine)["reason"] == "not_listed" and _deletes(srv) == []


def test_another_connection_forgets_the_list(srv, old):  # noqa: F811
    sid = _add(srv, _say("user", "a"))
    old.list()
    old.sync.router.swap(SofiasMemory(SofiasClient(srv.url, KEY), MemoryBinding()))
    assert old.delete(sid)["reason"] == "not_listed" and _deletes(srv) == []


def test_already_deleted_elsewhere(srv, old):  # noqa: F811
    a, b = _add(srv, _say("user", "a")), _add(srv, _say("user", "b"))
    old.list()
    srv.sessions.clear()
    assert old.delete(a) == {"ok": True} and old.read(b)["reason"] == "gone"


def test_without_delete_capability(srv, old):  # noqa: F811
    srv.info["capabilities"].remove("sessions.delete")
    sid = _add(srv, _say("user", "a"))
    assert old.list()["can_delete"] is False
    assert old.delete(sid)["reason"] == "unsupported" and _deletes(srv) == []


def test_unsupported_and_not_configured(srv, old):  # noqa: F811
    srv.info["contracts"] = {"cognitive_memory": CONTRACT}
    assert old.list() == {"ok": False, "reason": "unsupported"}
    old.sync.router.swap(None)
    assert old.list()["reason"] == old.read("x")["reason"] == old.delete("x")["reason"] == "not_configured"


def test_offline_is_never_an_empty_list_and_retry_works_at_once(srv, old):  # noqa: F811
    sid = _add(srv, _say("user", "a"))
    old.list()
    srv.down = True
    assert old.list() == {"ok": False, "reason": "unavailable"}
    assert old.read(sid)["reason"] == "unavailable" and old.titles([sid])["items"] == {}
    assert old.delete(sid)["reason"] == "unavailable"           # 503: com certeza não apagou
    srv.down = False
    assert _ids(old.list()) == [sid] and old.states[-1] == "ok"


def test_delete_without_answer_is_unknown_and_can_be_repeated(srv, old, monkeypatch):  # noqa: F811
    sid = _add(srv, _say("user", "a"))
    old.list()
    client = old.sync._mem().client
    real = client.request

    def lost(method, *a, **kw):
        r = real(method, *a, **kw)
        if method == "DELETE":
            raise SofiasError("unavailable", retry=True, detail="sem resposta")
        return r
    monkeypatch.setattr(client, "request", lost)
    assert old.delete(sid)["reason"] == "unknown"
    monkeypatch.setattr(client, "request", real)
    assert old.delete(sid) == {"ok": True}


def test_deleting_takes_it_off_the_archive_queue(srv, old):  # noqa: F811
    old.store.add("user", "a")
    old.sync.run_once()
    sid = old.store.session_uuid
    old.store.clear()                                           # ainda não arquivada no servidor
    old.list()
    assert old.delete(sid) == {"ok": True} and old.store.pending_archives() == []
    old.store.add("user", "nova")
    old.sync.run_once()
    assert old.store.unsynced() == [] and sid not in srv.sessions


def test_window_api(srv, old):  # noqa: F811
    sid = _add(srv, _say("user", "oi"))
    assert Api(Runtime(None), FakeHud()).old_conversations()["reason"] == "not_configured"
    api = Api(Runtime(None), FakeHud(), sync=old.sync)
    assert _ids(api.old_conversations()) == [sid]
    assert api.old_conversation_titles([sid])["items"][sid]["title"] == "oi"
    assert api.read_old_conversation(sid)["messages"][0]["text"] == "oi"
    assert api.delete_old_conversation(sid) == {"ok": True} and srv.sessions == {}
    assert session_sync.PAGE == 100
