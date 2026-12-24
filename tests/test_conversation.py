"""Slice 01: conversa persistente (texto + voz, histórico e retomada)."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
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


_sleep = asyncio.sleep   # o real: os testes que pulam o backoff trocam asyncio.sleep


def _run(a, seconds=0.3, during=None):
    async def go():
        task = asyncio.create_task(a.run())
        await _sleep(0.05)
        if during:
            during()
        await _sleep(seconds)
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
    assert errors and "aba Chave" in errors[0][2]


def test_old_turns_without_via_still_load(tmp_path):
    p = tmp_path / "c.json"
    p.write_text('{"version": 1, "resume_handle": "", "turns": ['
                 '{"role": "user", "text": "oi", "ts": "2026-12-13T10:00:00"}]}', encoding="utf-8")
    store = ConversationStore(p)
    t = store.turns()[0]
    assert {k: t[k] for k in ("role", "text", "ts")} == {"role": "user", "text": "oi", "ts": "2026-12-13T10:00:00"}
    assert "via" not in t
    store.add("assistant", "olá", "voice")
    assert ConversationStore(p).turns()[1]["via"] == "voice"


def test_old_format_gets_stable_ids_on_open(tmp_path):
    """ADR 0005, item 9: o formato 1 ganha conversation_id e ids já na abertura, e eles
    não mudam entre aberturas (o Sofias Memory guarda esses ids)."""
    import json
    import uuid
    p = tmp_path / "c.json"
    p.write_text('{"version": 1, "resume_handle": "h", "turns": ['
                 '{"role": "user", "text": "oi"}, {"role": "assistant", "text": "olá"}]}', encoding="utf-8")
    first = ConversationStore(p)
    raw = json.loads(p.read_text(encoding="utf-8"))
    assert raw["version"] == 3 and raw["resume_handle"] == "h"
    assert raw["conversation_id"] == first.conversation_id
    uuid.UUID(first.conversation_id)
    again = ConversationStore(p)
    assert again.conversation_id == first.conversation_id
    assert [t["id"] for t in again.turns()] == [t["id"] for t in first.turns()]
    assert all(t["turn_id"] == t["id"] for t in again.turns())   # sem par conhecido no formato 1


def test_new_file_keeps_id_and_clear_starts_another_conversation(tmp_path):
    p = tmp_path / "c.json"
    store = ConversationStore(p)
    cid = store.conversation_id
    assert p.exists() and ConversationStore(p).conversation_id == cid
    turn = "1b4e28ba-2fa1-11d2-883f-0016d3cca427"
    store.add("user", "oi", "text", turn)
    store.add("assistant", "olá", "text", turn)
    assert [t["turn_id"] for t in store.turns()] == [turn, turn]
    assert len({t["id"] for t in store.turns()}) == 2
    store.clear()
    assert store.conversation_id != cid and ConversationStore(p).conversation_id == store.conversation_id


def test_corrupted_file_is_not_overwritten_just_by_opening(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{não é json", encoding="utf-8")
    ConversationStore(p)
    assert p.read_text(encoding="utf-8") == "{não é json"


def test_user_and_assistant_share_the_turn_id(monkeypatch, tmp_path):
    session = FakeSession([UserTranscript("oi", True), AssistantTranscript("olá", True), TurnComplete()])
    a, _ = _assistant(monkeypatch, FakeProvider(session), store := ConversationStore(tmp_path / "c.json"))
    _run(a)
    user, asst = store.turns()
    assert user["turn_id"] == asst["turn_id"] and user["id"] != asst["id"]


def test_dev_flags_come_from_environment_not_env_file(monkeypatch, tmp_path):
    """Sem .env (Slice 06): flags de dev só por variável de ambiente; a chave nunca vem dali."""
    from elyder.config import load_settings
    (tmp_path / ".env").write_text("ELYDER_UI_DEV=1\nELYDER_LOG=DEBUG\n", encoding="utf-8")
    monkeypatch.delenv("ELYDER_UI_DEV", raising=False)
    monkeypatch.delenv("ELYDER_LOG", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "herdada")
    s = load_settings(tmp_path)
    assert (s.ui_dev, s.log_level, s.gemini_api_key) == (False, "INFO", "")   # o arquivo não vale
    monkeypatch.setenv("ELYDER_UI_DEV", "1")
    assert load_settings(tmp_path).ui_dev is True


def test_ui_reload_gets_history_and_state_back():
    """Validação do Slice 03: recarregar a página (Vite) deixava a tela vazia e “Conectando”."""
    from types import SimpleNamespace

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
    api = Api(SimpleNamespace(assistant=Assistant(hud), catalog=None, running=True), hud)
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


# ---------- Slice 09: cópia e fila de envio (ADR 0006) ----------

def test_v2_file_becomes_v3_with_everything_unsynced(tmp_path):
    import json
    p = tmp_path / "c.json"
    conv, m1, m2 = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    p.write_text(json.dumps({"version": 2, "conversation_id": conv, "resume_handle": "", "turns": [
        {"role": "user", "text": "oi", "id": m1, "turn_id": m1},
        {"role": "assistant", "text": "olá", "id": m2, "turn_id": m1}]}), encoding="utf-8")
    store = ConversationStore(p)
    raw = json.loads(p.read_text(encoding="utf-8"))
    assert raw["version"] == 3 and raw["session_uuid"] == "" and raw["pending_archives"] == []
    assert [t["id"] for t in store.unsynced()] == [m1, m2]
    assert all("synced" not in t for t in store.turns())   # a marca não vai para a tela


def test_marked_synced_survives_reopen_and_ignores_other_conversation(tmp_path):
    p = tmp_path / "c.json"
    store = ConversationStore(p)
    store.add("user", "oi")
    store.add("assistant", "olá")
    first, second = (t["id"] for t in store.turns())
    store.mark_synced("outra-conversa", [first])          # a conversa foi limpa no meio do envio
    assert len(store.unsynced()) == 2
    store.mark_synced(store.conversation_id, [first])
    again = ConversationStore(p)
    assert [t["id"] for t in again.unsynced()] == [second]


def test_add_notifies_listener(tmp_path):
    calls = []
    store = ConversationStore(tmp_path / "c.json", on_add=lambda: calls.append(1))
    store.add("user", "oi")
    store.add("user", "   ")   # vazio não salva nem avisa
    assert calls == [1]


def test_server_wins_and_local_unsynced_stays_at_the_end(tmp_path):
    store = ConversationStore(tmp_path / "c.json")
    store.add("user", "local antiga")
    store.add("user", "local nova")
    old, new = (t["id"] for t in store.turns())
    store.mark_synced(store.conversation_id, [old])
    sid = str(uuid.uuid4())
    server = [{"role": "user", "text": "do servidor", "ts": "", "id": str(uuid.uuid4()), "turn_id": ""},
              {"role": "user", "text": "local antiga (servidor)", "ts": "", "id": old, "turn_id": old}]
    assert store.replace_from_server(store.conversation_id, sid, server, expected=store.conversation_id) is True
    assert [t["text"] for t in store.turns()] == ["do servidor", "local antiga (servidor)", "local nova"]
    assert [t["id"] for t in store.unsynced()] == [new] and store.session_uuid == sid
    assert store.replace_from_server(store.conversation_id, sid, server, expected=store.conversation_id) is False   # nada mudou


def test_restore_of_other_conversation_drops_local_and_handle(tmp_path):
    store = ConversationStore(tmp_path / "c.json")
    store.set_resume_handle("h")
    conv, sid, mid = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    store.replace_from_server(conv, sid, [{"role": "user", "text": "voltei", "ts": "", "id": mid, "turn_id": mid}],
                              expected=store.conversation_id)
    again = ConversationStore(tmp_path / "c.json")
    assert again.conversation_id == conv and again.session_uuid == sid and again.resume_handle is None
    assert [t["text"] for t in again.turns()] == ["voltei"] and again.unsynced() == []


def test_clear_queues_archive_of_old_session(tmp_path):
    store = ConversationStore(tmp_path / "c.json")
    store.add("user", "oi")
    sid = str(uuid.uuid4())
    store.set_session(store.conversation_id, sid)
    store.clear()
    again = ConversationStore(tmp_path / "c.json")
    assert again.pending_archives() == [sid] and again.session_uuid == ""
    again.unqueue_archive(sid)
    assert ConversationStore(tmp_path / "c.json").pending_archives() == []


def test_forget_server_marks_everything_unsynced(tmp_path):
    store = ConversationStore(tmp_path / "c.json")
    store.add("user", "oi")
    store.set_session(store.conversation_id, str(uuid.uuid4()))
    store.mark_synced(store.conversation_id, [store.turns()[0]["id"]])
    store.archive_current()
    store.forget_server()
    assert store.session_uuid == "" and store.pending_archives() == [] and len(store.unsynced()) == 1
