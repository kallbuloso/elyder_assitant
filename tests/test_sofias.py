"""Slice 08: cliente do Sofias Memory contra um servidor HTTP falso local (nunca o real)."""

from __future__ import annotations

import json
import logging
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from elyder.core.contracts import MemoryUnavailable
from elyder.memory import sofias
from elyder.memory.sofias import (
    MemoryBinding, Secret, SofiasClient, SofiasError, SofiasMemory, idempotency_key, validate_url,
)

KEY = "sf-chave-de-teste-123"
CONV = "6f1c3a52-6c55-4a7e-9a63-1d3f0f6b9e11"
TURN = "1b4e28ba-2fa1-11d2-883f-0016d3cca427"
INFO = {"contracts": {"cognitive_memory": "1"},
        "capabilities": ["cognitive_memory.write", "cognitive_memory.recall", "cognitive_memory.get"]}


def _item(mid, content, rel, current=True):
    return {"memory": {"memory_id": mid, "memory_type": "profile", "content": content, "lifecycle": "active"},
            "relevance": rel, "is_current_truth": current}


class Server:
    """Servidor falso: `routes[(método, caminho)]` devolve (status, corpo, atraso)."""

    def __init__(self):
        self.calls: list[dict] = []
        self.routes: dict = {}
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _do(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                outer.calls.append({"method": self.command, "path": self.path, "body": body,
                                    "headers": {k.lower(): v for k, v in self.headers.items()}})
                route = outer.routes.get((self.command, self.path), (404, {"error": {"code": "NOT_FOUND"}}, 0))
                status, payload, delay = route if len(route) == 3 else (*route, 0)
                if callable(payload):
                    status, payload = payload(len(outer.calls))
                if delay:
                    time.sleep(delay)
                raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                self.send_response(status)
                if 300 <= status < 400:
                    self.send_header("Location", outer.redirect_to)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            do_GET = do_POST = _do

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.redirect_to = ""
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def srv():
    s = Server()
    s.routes[("GET", "/api/v1/info")] = (200, {"data": INFO})
    yield s
    s.close()


@pytest.fixture
def fast(monkeypatch):
    monkeypatch.setattr(sofias, "SEARCH_DEADLINE", 0.5)
    monkeypatch.setattr(sofias, "WRITE_DEADLINE", 0.5)
    monkeypatch.setattr(sofias, "INFO_DEADLINE", 0.5)


def _mem(srv, **kw):
    return SofiasMemory(SofiasClient(srv.url, KEY), **kw)


# ---------- endereço ----------

@pytest.mark.parametrize("url", [
    "http://memoria.exemplo.com", "ftp://x", "https://user:senha@m.exemplo.com",
    "https://m.exemplo.com/?k=1", "https://m.exemplo.com/#x", "https://", "m.exemplo.com", "",
    "https://m.exemplo.com:99999",
])
def test_bad_urls_are_refused_before_any_call(url):
    with pytest.raises(SofiasError) as e:
        validate_url(url)
    assert e.value.reason == "invalid_url" and not e.value.sent


def test_good_urls():
    assert validate_url("https://m.exemplo.com/memoria/") == "https://m.exemplo.com/memoria"
    assert validate_url("http://localhost:8000") == "http://localhost:8000"
    assert validate_url("http://[::1]:8000").startswith("http://[::1]")


# ---------- chave ----------

def test_key_never_shows(srv, caplog):
    caplog.set_level(logging.DEBUG)
    c = SofiasClient(srv.url, KEY)
    assert KEY not in repr(c) and KEY not in repr(SofiasMemory(c)) and KEY not in str(Secret(KEY))
    srv.routes[("POST", "/api/v1/memories/recall")] = (403, {"error": {"code": "INVALID_API_KEY",
                                                                       "message": f"eco {KEY}"}})
    with pytest.raises(MemoryUnavailable) as e:
        SofiasMemory(c).search("café")
    assert e.value.reason == "rejected"
    assert KEY not in str(e.value) and KEY not in caplog.text
    assert srv.calls[-1]["headers"]["x-api-key"] == KEY   # a chave vai só no cabeçalho


def test_redirect_is_not_followed_and_key_is_not_resent(srv):
    other = Server()
    try:
        srv.redirect_to = other.url + "/api/v1/info"
        srv.routes[("GET", "/api/v1/info")] = (302, b"")
        with pytest.raises(SofiasError) as e:
            SofiasClient(srv.url, KEY).info()
        assert e.value.reason == "redirected" and other.calls == []
    finally:
        other.close()


# ---------- contrato ----------

def test_info_accepts_the_contract(srv):
    SofiasClient(srv.url, KEY).info()
    assert srv.calls[0]["path"] == "/api/v1/info"


@pytest.mark.parametrize("data", [
    {"contracts": {"cognitive_memory": "2"}, "capabilities": INFO["capabilities"]},
    {"contracts": {}, "capabilities": INFO["capabilities"], "version": "0.8.0"},   # versão não conta
    {"contracts": {"cognitive_memory": "1"}, "capabilities": ["cognitive_memory.recall"]},
    {"contracts": "x"},
])
def test_info_refuses_without_contract(srv, data):
    srv.routes[("GET", "/api/v1/info")] = (200, {"data": data})
    with pytest.raises(SofiasError) as e:
        SofiasClient(srv.url, KEY).info()
    assert e.value.reason == "unsupported"


def test_bad_json_and_oversized_response_are_unsupported(srv, monkeypatch):
    srv.routes[("GET", "/api/v1/info")] = (200, b"<html>")
    with pytest.raises(SofiasError) as e:
        SofiasClient(srv.url, KEY).info()
    assert e.value.reason == "unsupported"
    monkeypatch.setattr(sofias, "MAX_BYTES", 100)
    srv.routes[("GET", "/api/v1/info")] = (200, {"data": {**INFO, "pad": "x" * 500}})
    with pytest.raises(SofiasError):
        SofiasClient(srv.url, KEY).info()


# ---------- busca ----------

def test_search_shape_and_relevance(srv, caplog):
    caplog.set_level(logging.INFO, "elyder.memory.sofias")
    srv.routes[("POST", "/api/v1/memories/recall")] = (200, {"data": {"items": [
        _item("m1", "Prefere café sem açúcar.", 0.81),
        _item("m2", "Antigo", 0.7, current=False),
        _item("m3", "Fraco", 0.1),
        {"memory": {"memory_id": "m4", "content": None}, "relevance": 0.9},   # lápide
    ]}})
    mem = _mem(srv, binding=MemoryBinding())
    hits = mem.search("  como eu gosto do   café? ", k=4)
    body = srv.calls[-1]["body"]
    assert body == {"query": "como eu gosto do café?", "scopes": ["global"], "top_k": 4}
    assert [h.item.id for h in hits] == ["m1"] and hits[0].relevance == 0.81
    assert mem.describe(hits) == "- Prefere café sem açúcar."
    # o log mostra as relevâncias para calibrar o mínimo, nunca o conteúdo nem a pergunta
    assert "usadas [0.81], descartadas [0.7, 0.1]" in caplog.text
    assert "café" not in caplog.text and "Antigo" not in caplog.text


def test_negative_cosine_is_dropped_and_display_score_is_clamped(srv, monkeypatch):
    monkeypatch.setattr(sofias, "MIN_RELEVANCE", -1.0)
    srv.routes[("POST", "/api/v1/memories/recall")] = (200, {"data": {"items": [_item("m1", "x", -0.2)]}})
    hits = _mem(srv).search("x")
    assert hits[0].relevance == -0.2 and hits[0].score == 0.0


# ---------- fora do ar ----------

def test_slow_server_respects_deadline_then_pauses(srv, fast):
    changes = []
    srv.routes[("POST", "/api/v1/memories/recall")] = (200, {"data": {"items": []}}, 2)
    now = [100.0]
    mem = _mem(srv, on_change=changes.append, clock=lambda: now[0])
    t0 = time.monotonic()
    with pytest.raises(MemoryUnavailable):
        mem.search("x")
    assert time.monotonic() - t0 < 1.2
    calls = len(srv.calls)
    for _ in range(3):   # durante a pausa: resposta na hora, sem chamar o servidor
        t0 = time.monotonic()
        with pytest.raises(MemoryUnavailable):
            mem.search("x")
        assert time.monotonic() - t0 < 0.05
    assert len(srv.calls) == calls and changes == ["unavailable"]   # um aviso só
    srv.routes[("POST", "/api/v1/memories/recall")] = (200, {"data": {"items": []}})
    now[0] += sofias.PAUSE_AFTER_FAILURE + 1
    assert mem.search("x") == [] and changes == ["unavailable", "ok"]   # voltou sem reiniciar


def test_slow_name_resolution_respects_deadline(monkeypatch, fast):
    def slow_dns(*a, **k):
        time.sleep(3)
        raise socket.gaierror("lento")
    monkeypatch.setattr(socket, "getaddrinfo", slow_dns)
    mem = SofiasMemory(SofiasClient("http://localhost:1", KEY))
    t0 = time.monotonic()
    with pytest.raises(MemoryUnavailable):
        mem.search("x")
    assert time.monotonic() - t0 < 1.2


def test_connection_refused_is_unavailable():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    mem = SofiasMemory(SofiasClient(f"http://127.0.0.1:{port}", KEY))
    with pytest.raises(MemoryUnavailable) as e:
        mem.search("x")
    assert e.value.reason == "unavailable"
    r = SofiasMemory(SofiasClient(f"http://127.0.0.1:{port}", KEY)).remember(
        "x", "profile", conversation_id=CONV, turn_id=TURN)
    assert (r.status, r.reason) == ("not_saved", "unavailable")   # com certeza não chegou


# ---------- gravação ----------

def test_remember_shape_and_headers(srv):
    srv.routes[("POST", "/api/v1/memories")] = (201, {"data": {"memory_id": "novo-1"}})
    r = _mem(srv).remember(" Prefere  café sem açúcar. ", "profile", conversation_id=CONV, turn_id=TURN)
    assert (r.status, r.memory_id) == ("saved", "novo-1")
    call = srv.calls[-1]
    assert call["body"] == {
        "memory_type": "profile", "scope": "global", "content": "Prefere café sem açúcar.",
        "provenance": {"origin_kind": "user_asserted", "source_system": "elyder-assistant",
                       "conversation_uuid": CONV, "turn_uuid": TURN}}
    key = call["headers"]["idempotency-key"]
    assert key == idempotency_key(TURN, "Prefere café sem açúcar.") and "café" not in key
    assert not key.startswith("sys:")


def test_retry_uses_same_key_and_yields_one_fact(srv, fast):
    def flaky(n_calls):
        return (503, {"error": {"code": "DEPENDENCY_UNAVAILABLE"}}) if n_calls == 1 else \
               (201, {"data": {"memory_id": "m1"}})
    srv.routes[("POST", "/api/v1/memories")] = (0, flaky)
    r = _mem(srv).remember("x", "semantic", conversation_id=CONV, turn_id=TURN)
    assert r.status == "saved"
    keys = [c["headers"]["idempotency-key"] for c in srv.calls]
    assert len(keys) == 2 and keys[0] == keys[1]


def test_timeout_twice_is_unknown(srv, fast):
    srv.routes[("POST", "/api/v1/memories")] = (201, {"data": {"memory_id": "m1"}}, 2)
    r = _mem(srv).remember("x", "semantic", conversation_id=CONV, turn_id=TURN)
    assert (r.status, r.reason) == ("unknown", "unavailable")


def test_idempotency_conflict_is_not_saved(srv):
    srv.routes[("POST", "/api/v1/memories")] = (409, {"error": {"code": "IDEMPOTENCY_CONFLICT"}})
    r = _mem(srv).remember("x", "semantic", conversation_id=CONV, turn_id=TURN)
    assert (r.status, r.reason) == ("not_saved", "conflict") and len(srv.calls) == 1


def test_validation_error_is_not_retried(srv):
    srv.routes[("POST", "/api/v1/memories")] = (422, {"error": {"code": "INVALID_REQUEST"}})
    r = _mem(srv).remember("x", "semantic", conversation_id=CONV, turn_id=TURN)
    assert (r.status, r.reason) == ("not_saved", "invalid_request") and len(srv.calls) == 1


def test_empty_or_huge_content_is_not_sent(srv):
    m = _mem(srv)
    assert m.remember("  ", "profile", conversation_id=CONV, turn_id=TURN).status == "not_saved"
    assert m.remember("x" * 5000, "profile", conversation_id=CONV, turn_id=TURN).status == "not_saved"
    assert srv.calls == []


def test_same_content_same_turn_same_key():
    assert idempotency_key(TURN, "a  b") == idempotency_key(TURN, "a b")
    assert idempotency_key(TURN, "a b") != idempotency_key(CONV, "a b")


# ---------- achado da validação (2026-12-17): página de proxy durante o uso ----------

@pytest.mark.parametrize("route, detail", [
    ((404, b"<html>Not Found</html>"), "http 404"),
    ((200, b"<html>servidor parado</html>"), "corpo não é JSON"),
    ((200, {"data": {"outra": "coisa"}}), "resposta sem items"),
])
def test_odd_answer_during_use_is_offline_with_logged_reason(srv, caplog, route, detail):
    caplog.set_level(logging.INFO, "elyder.memory.sofias")
    srv.routes[("POST", "/api/v1/memories/recall")] = route
    changes = []
    mem = _mem(srv, on_change=changes.append)
    with pytest.raises(MemoryUnavailable) as e:
        mem.search("café")
    assert e.value.reason == "unavailable" and changes == ["unavailable"]
    assert f"busca falhou: {detail} → unavailable" in caplog.text
    assert "servidor parado" not in caplog.text and "café" not in caplog.text


def test_write_hitting_proxy_page_is_not_saved_and_offline(srv):
    srv.routes[("POST", "/api/v1/memories")] = (404, b"<html>Not Found</html>")
    mem = _mem(srv)
    r = mem.remember("x", "semantic", conversation_id=CONV, turn_id=TURN)
    assert (r.status, r.reason) == ("not_saved", "unavailable") and mem.state == "unavailable"


def test_contract_check_still_reports_unsupported(srv, caplog):
    caplog.set_level(logging.INFO, "elyder.memory.sofias")
    srv.routes[("GET", "/api/v1/info")] = (200, {"data": {"contracts": {}}})
    mem = _mem(srv)
    mem.check()
    assert mem.state == "unsupported" and "contrato falhou: sem contracts.cognitive_memory 1" in caplog.text
