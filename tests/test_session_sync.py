"""Slice 09: a conversa como Session, contra um Sofias Memory falso local (nunca o real)."""

from __future__ import annotations

import json
import logging
import threading
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from elyder.memory.conversation import ConversationStore
from elyder.memory.router import MemoryRouter
from elyder.memory.session_sync import APP, PREFIX, SETTING, SessionSync
from elyder.memory.sofias import MemoryBinding, SofiasClient, SofiasMemory

KEY = "sf-chave-de-teste-123"
CAPS = ["cognitive_memory.write", "cognitive_memory.recall", "sessions.write", "sessions.read",
        "sessions.archive", "sessions.delete"]


class SessionsServer:
    """Imita as rotas de Sessions do Sofias Memory v0.8.0-rc.2, inclusive os códigos de erro:
    Session inexistente é 404 INVALID_REQUEST, menos no DELETE (SESSION_NOT_FOUND)."""

    def __init__(self):
        self.info = {"contracts": {"cognitive_memory": "1", "sessions": "1"}, "capabilities": list(CAPS)}
        self.sessions: dict[str, dict] = {}       # session_uuid -> session
        self.entries: dict[str, list[dict]] = {}  # session_uuid -> entries
        self.calls: list[tuple[str, str]] = []
        self.down = False
        self.fail_append_after: int | None = None  # derruba os appends depois de N
        self.appends = 0
        self.clock = 0
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _do(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                url = urllib.parse.urlsplit(self.path)
                q = dict(urllib.parse.parse_qsl(url.query))
                outer.calls.append((self.command, url.path))
                status, payload = outer.handle(self.command, url.path, q, body)
                raw = b"" if payload is None else json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            do_GET = do_POST = do_DELETE = _do

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    @staticmethod
    def err(status, code):
        return status, {"error": {"code": code, "message": "x"}}

    def add_session(self, session_id, status="active", app=APP, entries=()):
        sid = str(uuid.uuid4())
        self.clock += 1
        self.sessions[sid] = {"session_uuid": sid, "session_id": session_id, "name": "x", "status": status,
                              "metadata": {"app": app}, "created_at": f"2026-12-17T10:00:{self.clock:02d}+00:00",
                              "updated_at": f"2026-12-17T10:00:{self.clock:02d}"}
        self.entries[sid] = [{"entry_id": str(uuid.uuid4()), "session_uuid": sid, "created_at": "2026-12-17T10:00:00",
                              **e} for e in entries]
        return sid

    def handle(self, method, path, q, body):
        if self.down:
            return self.err(503, "SERVICE_UNAVAILABLE")
        parts = path.strip("/").split("/")   # api v1 ...
        if path == "/api/v1/info":
            return 200, {"data": self.info}
        if parts[2:] == ["sessions"]:
            if method == "GET":
                items = [s for s in self.sessions.values()
                         if (not q.get("status") or s["status"] == q["status"])
                         and (not q.get("session_id") or s["session_id"] == q["session_id"])]
                off, lim = int(q.get("offset", 0)), int(q.get("limit", 50))
                return 200, {"data": {"items": items[off:off + lim], "limit": lim, "offset": off, "total": len(items)}}
            if any(s["session_id"] == body["session_id"] for s in self.sessions.values()):
                return self.err(409, "INVALID_REQUEST")
            sid = self.add_session(body["session_id"], app=body["metadata"]["app"])
            self.sessions[sid]["metadata"] = body["metadata"]
            return 201, {"data": self.sessions[sid]}
        sid = parts[3] if len(parts) > 3 else ""
        if sid not in self.sessions:
            return self.err(404, "SESSION_NOT_FOUND" if method == "DELETE" else "INVALID_REQUEST")
        s = self.sessions[sid]
        tail = parts[4:]
        if method == "DELETE" and not tail:
            del self.sessions[sid], self.entries[sid]
            return 204, None
        if tail == ["archive"]:
            s["status"] = "archived"
            return 200, {"data": s}
        if tail == ["restore"]:
            s["status"] = "active"
            return 200, {"data": s}
        if tail == ["entries"] and method == "GET":
            items = self.entries[sid][::-1] if q.get("order") == "desc" else self.entries[sid]
            off, lim = int(q.get("offset", 0)), int(q.get("limit", 50))
            return 200, {"data": {"items": items[off:off + lim], "limit": lim, "offset": off, "total": len(items)}}
        if tail == ["entries"]:
            for e in self.entries[sid]:
                if e["external_id"] == body["external_id"]:
                    same = (e["role"], e["content"], e["metadata"]) == (body["role"], body["content"], body["metadata"])
                    return (201, {"data": e}) if same else self.err(409, "IDEMPOTENCY_CONFLICT")
            if s["status"] == "archived":
                return self.err(409, "SESSION_ARCHIVED")
            if self.fail_append_after is not None and self.appends >= self.fail_append_after:
                return self.err(503, "SERVICE_UNAVAILABLE")
            self.appends += 1
            e = {"entry_id": str(uuid.uuid4()), "session_uuid": sid, "created_at": "2026-12-17T10:00:00", **body}
            self.entries[sid].append(e)
            return 201, {"data": e}
        return self.err(404, "NOT_FOUND")

    def texts(self, sid):
        return [(e["role"], e["content"]) for e in self.entries[sid]]


class DB:
    def __init__(self, **v):
        self.v = {SETTING: "0", **v}

    def values(self):
        return dict(self.v)

    def save(self, patch):
        self.v.update(patch)
        return self.values()


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


@pytest.fixture
def srv():
    s = SessionsServer()
    yield s
    s.close()


def _setup(srv, tmp_path, *, enabled=True, restored=None):
    store = ConversationStore(tmp_path / "c.json")
    router = MemoryRouter()
    states = []
    clock = Clock()
    router.swap(SofiasMemory(SofiasClient(srv.url, KEY), MemoryBinding(), on_change=states.append, clock=clock))
    db = DB(**{SETTING: "1" if enabled else "0"})
    sync = SessionSync(store, router, db, background=False,
                       on_restored=(lambda: restored.append(1)) if restored is not None else None)
    return store, sync, db, states, clock


def _only_session(srv):
    (sid,) = srv.sessions
    return sid


# ---------- contrato e chave ----------

def test_disabled_makes_no_session_calls(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path, enabled=False)
    store.add("user", "oi")
    sync.run_once()
    assert not [c for c in srv.calls if "/sessions" in c[1]] and srv.sessions == {}
    st = sync.status()   # o contrato é conferido mesmo desligada, para a tela saber o que oferecer
    assert st["checked"] and st["supported"] and st["can_delete"] and st["pending"] == 0


def test_enable_requires_the_contract(srv, tmp_path):
    srv.info = {"contracts": {"cognitive_memory": "1"}, "capabilities": CAPS[:2]}
    _store, sync, db, *_ = _setup(srv, tmp_path, enabled=False)
    r = sync.enable()
    assert (r["ok"], r["reason"]) == (False, "unsupported") and db.v[SETTING] == "0"
    assert not [c for c in srv.calls if "/sessions" in c[1]]


def test_enable_without_connection_is_refused(tmp_path):
    store = ConversationStore(tmp_path / "c.json")
    sync = SessionSync(store, MemoryRouter(), DB(), background=False)
    assert sync.enable()["reason"] == "not_configured"


def test_delete_capability_is_optional(srv, tmp_path):
    srv.info["capabilities"].remove("sessions.delete")
    _store, sync, *_ = _setup(srv, tmp_path, enabled=False)
    r = sync.enable()
    assert r["ok"] and r["supported"] and not r["can_delete"]
    assert sync.delete_all()["reason"] == "unsupported"


# ---------- envio ----------

def test_enable_uploads_whole_conversation_in_order(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path, enabled=False)
    store.add("user", "primeira", via="voice")
    store.add("assistant", "segunda", via="voice")
    assert sync.enable()["ok"]
    sid = _only_session(srv)
    s = srv.sessions[sid]
    assert s["session_id"] == PREFIX + store.conversation_id and s["metadata"]["app"] == APP
    assert srv.texts(sid) == [("user", "primeira"), ("assistant", "segunda")]
    first = store.turns()[0]
    e = srv.entries[sid][0]
    assert e["external_id"] == first["id"] and e["metadata"] == {"turn_id": first["turn_id"], "via": "voice"}
    assert store.unsynced() == [] and store.session_uuid == sid and sync.status()["pending"] == 0


def test_each_new_message_goes_up_and_resend_never_duplicates(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path)
    store.on_add = sync.kick
    store.add("user", "oi")
    store.add("assistant", "olá")
    sid = _only_session(srv)
    assert len(srv.entries[sid]) == 2
    store.forget_server()                     # força reenviar tudo, mesma Session por session_id
    store.set_session(store.conversation_id, sid)
    sync.run_once()
    assert len(srv.entries[sid]) == 2 and store.unsynced() == []


def test_looks_up_before_creating(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path)
    existing = srv.add_session(PREFIX + store.conversation_id)
    store.add("user", "oi")
    sync.run_once()
    assert list(srv.sessions) == [existing] and srv.texts(existing) == [("user", "oi")]


def test_offline_keeps_queue_in_order_and_sends_later(srv, tmp_path):
    store, sync, _db, states, clock = _setup(srv, tmp_path)
    for i in range(4):
        store.add("user", f"m{i}")
    srv.fail_append_after = 2
    sync.run_once()
    sid = _only_session(srv)
    assert srv.texts(sid) == [("user", "m0"), ("user", "m1")] and len(store.unsynced()) == 2
    assert states[-1] == "unavailable" and sync.status()["pending"] == 2
    srv.fail_append_after = None
    sync.run_once()                           # ainda na pausa: nem tenta
    assert len(srv.entries[sid]) == 2
    clock.t += 31
    sync.run_once()
    assert [c for _r, c in srv.texts(sid)] == ["m0", "m1", "m2", "m3"] and states[-1] == "ok"


def test_queue_survives_closing_the_app(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path)
    srv.down = True
    store.add("user", "fila")
    sync.run_once()
    srv.down = False
    store2 = ConversationStore(tmp_path / "c.json")
    router = MemoryRouter()
    router.swap(SofiasMemory(SofiasClient(srv.url, KEY), MemoryBinding()))
    SessionSync(store2, router, DB(**{SETTING: "1"}), background=False).run_once()
    assert srv.texts(_only_session(srv)) == [("user", "fila")]


def test_payload_conflict_is_skipped(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path)
    store.add("user", "local")
    sid = srv.add_session(PREFIX + store.conversation_id)
    srv.entries[sid].append({"entry_id": str(uuid.uuid4()), "external_id": store.turns()[0]["id"], "role": "user",
                             "content": "outro texto", "metadata": {}, "created_at": "x"})
    store.add("user", "depois")
    sync.run_once()
    assert store.unsynced() == [] and [c for _r, c in srv.texts(sid)] == ["outro texto", "depois"]


def test_session_archived_elsewhere_pauses(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path)
    store.add("user", "oi")
    sync.run_once()
    sid = _only_session(srv)
    srv.sessions[sid]["status"] = "archived"
    store.add("user", "não sobe")
    sync.run_once()
    assert sync.status()["paused"] == "archived" and len(srv.entries[sid]) == 1


def test_session_deleted_elsewhere_is_recreated(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path)
    store.add("user", "oi")
    sync.run_once()
    del srv.sessions[_only_session(srv)]
    store.add("user", "de novo")
    sync.run_once()
    # a conversa inteira sobe de novo: senão, na próxima abertura, o servidor venceria sem o começo
    assert srv.texts(_only_session(srv)) == [("user", "oi"), ("user", "de novo")]


def test_log_never_has_message_text(srv, tmp_path, caplog):
    caplog.set_level(logging.DEBUG, "elyder")
    store, sync, *_ = _setup(srv, tmp_path)
    store.add("user", "segredo-pessoal")
    sync.run_once()
    srv.down = True
    store.add("user", "outro-segredo")
    sync.run_once()
    assert "segredo" not in caplog.text and KEY not in caplog.text


# ---------- abrir, restaurar, limpar, desligar, apagar ----------

def test_restore_when_local_copy_is_empty(srv, tmp_path):
    restored = []
    conv, m1, m2 = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    srv.add_session(PREFIX + str(uuid.uuid4()))                       # mais antiga
    srv.add_session("outro-app:1", app="outro")                       # de outra origem
    sid = srv.add_session(PREFIX + conv, entries=[
        {"external_id": m1, "role": "user", "content": "voltei", "metadata": {"turn_id": m1, "via": "voice"}},
        {"external_id": m2, "role": "assistant", "content": "bem-vindo", "metadata": {"turn_id": m1}},
        {"external_id": None, "role": "tool", "content": "ignorado", "metadata": {}}])
    srv.sessions[sid]["metadata"]["conversation_id"] = conv
    store, sync, *_ = _setup(srv, tmp_path, restored=restored)
    sync.run_once()
    assert store.conversation_id == conv and store.session_uuid == sid and restored == [1]
    assert [(t["role"], t["text"], t["id"]) for t in store.turns()] == [("user", "voltei", m1),
                                                                        ("assistant", "bem-vindo", m2)]
    assert store.turns()[1]["turn_id"] == m1 and store.unsynced() == []


def test_open_with_local_copy_merges_server_wins(srv, tmp_path):
    restored = []
    store, sync, *_ = _setup(srv, tmp_path, restored=restored)
    store.add("user", "oi")
    sync.run_once()
    sid = _only_session(srv)
    srv.entries[sid][0]["content"] = "oi (corrigido no servidor)"
    store.add("user", "nova")
    srv.down = True
    sync.run_once()                                                   # fica na fila
    srv.down = False
    store2 = ConversationStore(tmp_path / "c.json")
    router = MemoryRouter()
    router.swap(SofiasMemory(SofiasClient(srv.url, KEY), MemoryBinding()))
    sync2 = SessionSync(store2, router, DB(**{SETTING: "1"}), background=False,
                        on_restored=lambda: restored.append(1))
    sync2.run_once()
    assert [t["text"] for t in store2.turns()] == ["oi (corrigido no servidor)", "nova"] and restored == [1]
    assert [c for _r, c in srv.texts(sid)] == ["oi (corrigido no servidor)", "nova"]


def test_clear_archives_old_session_and_starts_new_one(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path)
    store.add("user", "antiga")
    sync.run_once()
    old = _only_session(srv)
    srv.down = True
    store.clear()
    sync.run_once()                                                   # arquivar fica na fila
    assert srv.sessions[old]["status"] == "active" and store.pending_archives() == [old]
    srv.down = False
    store.add("user", "nova")
    sync._mem().report_ok()                                           # a memória voltou
    sync.run_once()
    new = [s for s in srv.sessions if s != old]
    assert srv.sessions[old]["status"] == "archived" and store.pending_archives() == []
    assert len(new) == 1 and srv.texts(new[0]) == [("user", "nova")]


def test_disable_archives_and_enable_restores(srv, tmp_path):
    store, sync, db, *_ = _setup(srv, tmp_path)
    store.add("user", "oi")
    sync.run_once()
    sid = _only_session(srv)
    sync.disable()
    assert srv.sessions[sid]["status"] == "archived" and db.v[SETTING] == "0"
    store.add("user", "desligada")
    sync.run_once()
    assert len(srv.entries[sid]) == 1
    sync.enable()
    assert srv.sessions[sid]["status"] == "active" and len(srv.entries[sid]) == 2


def test_delete_all_removes_only_elyder_sessions_and_keeps_local(srv, tmp_path):
    store, sync, db, *_ = _setup(srv, tmp_path)
    store.add("user", "oi")
    sync.run_once()
    archived = srv.add_session(PREFIX + str(uuid.uuid4()), status="archived")
    other = srv.add_session("outro-app:1", app="outro")
    r = sync.delete_all()
    assert r["ok"] and r["deleted"] == 2 and r["failed"] == 0
    assert list(srv.sessions) == [other] and archived not in srv.sessions
    assert db.v[SETTING] == "0" and [t["text"] for t in store.turns()] == ["oi"]
    assert store.session_uuid == "" and len(store.unsynced()) == 1


def test_delete_all_reports_failures(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path)
    srv.add_session(PREFIX + str(uuid.uuid4()))
    orig = srv.handle

    def flaky(method, path, q, body):
        return srv.err(500, "INTERNAL") if method == "DELETE" else orig(method, path, q, body)

    srv.handle = flaky
    r = sync.delete_all()
    assert not r["ok"] and r["failed"] == 1 and r["deleted"] == 0


# ---------- defeitos da auditoria contra a v0.8.0-rc.2 ----------

def _reopen(srv, tmp_path, db):
    """Fecha e abre o app: outro arquivo carregado, outra sincronização, a mesma configuração."""
    store, sync, _, states, clock = _setup(srv, tmp_path)
    sync.db = db
    return store, sync, states, clock


def _during_read(sync, action):
    """Roda `action` depois de o servidor responder e antes de a cópia local ser trocada."""
    read = sync._entries

    def entries(mem, sid):
        msgs = read(mem, sid)
        action()
        return msgs

    sync._entries = entries


def test_session_deleted_elsewhere_then_reopen(srv, tmp_path):
    store, sync, db, *_ = _setup(srv, tmp_path)
    store.add("user", "oi")
    sync.run_once()
    old = _only_session(srv)
    del srv.sessions[old]
    store, sync, states, _ = _reopen(srv, tmp_path, db)
    sync.run_once()
    assert srv.texts(_only_session(srv)) == [("user", "oi")] and states == []   # a memória segue no ar
    assert store.session_uuid != old


def test_archiving_a_deleted_session_does_not_block_the_queue(srv, tmp_path):
    store, sync, _db, states, _ = _setup(srv, tmp_path)
    store.add("user", "antiga")
    sync.run_once()
    del srv.sessions[_only_session(srv)]
    store.clear()
    store.add("user", "nova")
    sync.run_once()
    assert store.pending_archives() == [] and states == []
    assert srv.texts(_only_session(srv)) == [("user", "nova")]


def test_404_without_envelope_is_not_a_deleted_session(srv, tmp_path):
    store, sync, _db, states, _ = _setup(srv, tmp_path)
    store.add("user", "oi")
    sync.run_once()
    sid, orig = store.session_uuid, srv.handle
    srv.handle = lambda m, p, q, b: (404, {"x": 1}) if p.endswith("/entries") else orig(m, p, q, b)
    store.add("user", "b")
    sync.run_once()                           # página de proxy: fora do ar, nada é recriado
    assert states == ["unavailable"] and store.session_uuid == sid and len(store.unsynced()) == 1


def test_message_said_during_restore_is_kept_and_sent(srv, tmp_path):
    sid = srv.add_session(PREFIX + str(uuid.uuid4()), entries=[
        {"external_id": str(uuid.uuid4()), "role": "user", "content": "antiga", "metadata": {}}])
    store, sync, *_ = _setup(srv, tmp_path)
    _during_read(sync, lambda: store.add("user", "primeira"))
    sync.run_once()
    assert [t["text"] for t in store.turns()] == ["antiga", "primeira"]
    assert [c for _r, c in srv.texts(sid)] == ["antiga", "primeira"] and store.unsynced() == []


def test_clear_during_reconcile_stays_cleared(srv, tmp_path):
    store, sync, db, *_ = _setup(srv, tmp_path)
    store.add("user", "apagada")
    sync.run_once()
    sid = _only_session(srv)
    store, sync, *_ = _reopen(srv, tmp_path, db)
    _during_read(sync, store.clear)
    sync.run_once()
    assert store.turns() == [] and store.session_uuid == ""
    sync.run_once()
    assert srv.sessions[sid]["status"] == "archived"


def test_clear_while_the_session_is_created_archives_it(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path)
    store.add("user", "apagada")
    orig = srv.handle

    def handle(method, path, q, body):
        if method == "POST" and path == "/api/v1/sessions":
            store.clear()
        return orig(method, path, q, body)

    srv.handle = handle
    sync.run_once()
    srv.handle = orig
    sync.run_once()
    sid = _only_session(srv)                  # não sobra ativa: a restauração a traria de volta
    assert srv.sessions[sid]["status"] == "archived" and srv.texts(sid) == []


def test_enable_restores_even_after_reopening(srv, tmp_path):
    store, sync, db, *_ = _setup(srv, tmp_path)
    store.add("user", "oi")
    sync.run_once()
    sid = _only_session(srv)
    sync.disable()
    sync.enable()
    assert srv.sessions[sid]["status"] == "active" and not store.restore_pending
    sync.disable()
    sync.kick = lambda: None                  # fecha antes de a rodada acontecer
    sync.enable()
    store, sync, *_ = _reopen(srv, tmp_path, db)
    store.add("user", "depois")
    sync.run_once()
    assert sync.status()["paused"] == "" and [c for _r, c in srv.texts(sid)] == ["oi", "depois"]


def test_clear_leaves_the_archived_pause_behind(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path)
    store.add("user", "oi")
    sync.run_once()
    srv.sessions[_only_session(srv)]["status"] = "archived"
    store.add("user", "b")
    sync.run_once()
    assert sync.status()["paused"] == "archived"
    store.clear()
    store.add("user", "nova")
    assert sync.status()["paused"] == ""
    sync.run_once()
    assert srv.texts(store.session_uuid) == [("user", "nova")]


def test_long_conversation_comes_back_with_the_latest_messages(srv, tmp_path):
    store, sync, db, *_ = _setup(srv, tmp_path)
    store.add("user", "m0")
    sync.run_once()
    sid = _only_session(srv)
    srv.entries[sid] += [{"entry_id": str(uuid.uuid4()), "external_id": str(uuid.uuid4()), "role": "user",
                          "content": f"m{i}", "metadata": {}, "created_at": "2026-12-17T10:00:00Z"}
                         for i in range(1, 2100)]
    store, sync, *_ = _reopen(srv, tmp_path, db)
    sync.run_once()
    assert [t["text"] for t in store.turns()] == [f"m{i}" for i in range(1600, 2100)]


def test_unsent_messages_are_never_dropped_while_enabled(srv, tmp_path, monkeypatch):
    monkeypatch.setattr("elyder.memory.conversation.MAX_TURNS", 5)
    store, sync, db, _states, clock = _setup(srv, tmp_path)
    store.keep_unsent = sync.enabled
    srv.down = True
    for i in range(8):
        store.add("user", f"m{i}")
    sync.run_once()
    assert len(store.unsynced()) == 8
    srv.down = False
    clock.t += 31
    sync.run_once()
    assert [c for _r, c in srv.texts(_only_session(srv))] == [f"m{i}" for i in range(8)]
    assert [t["text"] for t in store.turns()] == [f"m{i}" for i in range(3, 8)]   # enviou: volta ao limite
    db.save({SETTING: "0"})
    for i in range(8, 16):
        store.add("user", f"m{i}")
    assert len(store.turns()) == 5            # desligada: o limite vale como antes


def test_times_stay_local(srv, tmp_path):
    from datetime import datetime
    utc = "2026-12-21T15:00:00.123456Z"
    local = datetime.fromisoformat(utc).astimezone().strftime("%Y-%m-%dT%H:%M:%S")
    sid = srv.add_session(PREFIX + str(uuid.uuid4()), entries=[
        {"external_id": str(uuid.uuid4()), "role": "user", "content": "oi", "metadata": {}, "created_at": utc}])
    store, sync, db, *_ = _setup(srv, tmp_path)
    sync.run_once()
    assert store.turns()[0]["ts"] == local    # restaurada: UTC vira hora local
    store.add("user", "b")
    said = store.turns()[1]["ts"]
    sync.run_once()
    srv.entries[sid][1]["created_at"] = utc
    store, sync, *_ = _reopen(srv, tmp_path, db)
    sync.run_once()
    assert store.turns()[1]["ts"] == said     # a hora em que foi dita não muda ao reabrir


def test_screen_is_told_even_when_disabled_or_paused(srv, tmp_path):
    store, sync, *_ = _setup(srv, tmp_path, enabled=False)
    seen = []
    sync.on_status = seen.append
    sync.run_once()
    assert seen[-1]["can_delete"] and not seen[-1]["enabled"]
    sync.enable()
    srv.down = True
    for text in ("a", "b"):                   # a segunda já encontra a pausa
        store.add("user", text)
        sync.run_once()
    assert seen[-1]["pending"] == 2


def test_disable_interrupts_a_long_upload(srv, tmp_path):
    store, sync, db, *_ = _setup(srv, tmp_path)
    for i in range(5):
        store.add("user", f"m{i}")
    orig = srv.handle
    waiting = []

    def handle(method, path, q, body):
        if path.endswith("/entries") and method == "POST" and not waiting:
            waiting.append(threading.Thread(target=sync.disable))
            waiting[0].start()
            assert sync._halt.wait(5)
        return orig(method, path, q, body)

    srv.handle = handle
    sync.run_once()
    waiting[0].join(10)
    sid = _only_session(srv)
    assert len(srv.entries[sid]) == 1 and srv.sessions[sid]["status"] == "archived" and db.v[SETTING] == "0"
