"""Janela pywebview: carrega a interface Vue, expõe a API ao JS e roda a voz numa thread."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
import threading
from pathlib import Path
from collections.abc import Callable
from typing import Any

import webview

from ..config import Settings
from ..core.assistant import Assistant
from ..providers.gemini_catalog import GeminiCatalog
from ..providers.gemini_live import native_voice_error
from ..api_key import check_key, clean_key, redact
from ..core.audio import find_device, list_devices
from ..memory.connection import MemoryConnection
from ..memory.old_conversations import OldConversations
from ..memory.session_sync import SessionSync
from ..settings_db import AUDIO_KEYS, SettingsDB, validate
from .bridge import HudBridge

log = logging.getLogger("elyder")

ICON = Path(__file__).parent / "assets" / "elyder.ico"
APP_ID = "Elyder.Assistant"

NO_BUILD = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Elyder</title>
<body style="margin:0;height:100vh;display:grid;place-items:center;background:#0b1214;color:#e4eced;
font:15px/1.6 'Segoe UI',system-ui,sans-serif"><div style="max-width:460px;text-align:center">
<h1 style="font-size:20px;font-weight:600">A interface ainda não foi gerada</h1>
<p style="color:#a7b6b8">Rode uma vez, na pasta do projeto:</p>
<pre style="background:#152125;border:1px solid #2a4045;border-radius:10px;padding:12px;
font:13px 'Cascadia Mono',Consolas,monospace">cd frontend
npm install
npm run build</pre><p style="color:#a7b6b8">Depois abra o Elyder de novo.</p></div></body></html>"""


INSTANT = {"theme"}   # vale na hora e é salvo direto; o resto passa por apply()
MEMORY_KEYS = {"memory_url", "memory_conversation"}   # só pelas ações próprias, nunca por apply()
NO_KEY = "sem a chave da API, não dá para buscar vozes e modelos"

Factory = Callable[[str], tuple[Assistant, GeminiCatalog]]


class Runtime:
    """O assistente de voz e o catálogo, que só existem com uma chave. Sem chave a janela
    abre na tela "Conectar ao Gemini" e o assistente começa quando a chave chega."""

    def __init__(self, factory: Factory | None) -> None:
        self._factory = factory
        self.assistant: Assistant | None = None
        self.catalog: GeminiCatalog | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self.assistant is not None

    def start(self, key: str) -> None:
        if self.running or self._factory is None:
            return
        self.assistant, self.catalog = self._factory(key)
        assistant = self.assistant
        # thread própria e daemon: se a voz travar, não segura o processo
        self._thread = threading.Thread(target=lambda: asyncio.run(assistant.run()), name="elyder-voice", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self.assistant and self._thread:
            self.assistant.request_stop()
            self._thread.join(timeout=3)
            if self._thread.is_alive():
                log.warning("voz não encerrou em 3s")
        self.assistant = self.catalog = None
        self._thread = None


class Api:
    """Exposto ao JS como window.pywebview.api.* (atributos com _ não são expostos)."""

    def __init__(self, runtime: Runtime, hud: HudBridge, *, settings: Settings | None = None,
                 db: SettingsDB | None = None, vault: Any = None, check: Callable[[str], str] = check_key,
                 memory: MemoryConnection | None = None, sync: SessionSync | None = None) -> None:
        self._runtime, self._hud = runtime, hud
        self._memory = memory
        self._sync = sync
        self._old = OldConversations(sync) if sync else None
        self._loaded = False
        self._db, self._vault, self._check = db, vault, check
        self._prefs = settings.prefs() if settings else {}
        self._sources = dict(settings.sources) if settings else {}
        self._key_in_vault = bool(settings and settings.gemini_api_key)
        self._window: Any = None

    @property
    def _assistant(self) -> Assistant | None:
        return self._runtime.assistant

    def ready(self) -> None:
        reload, self._loaded = self._loaded, True
        log.info("interface %s ao Python", "recarregada e reconectada" if reload else "conectada")
        self._hud.mark_ready()
        if self._assistant:
            if reload:
                self._assistant.resync_ui()
        else:
            self._hud.set_history([])

    def toggle_mic(self) -> None:
        if self._assistant:
            self._assistant.request_toggle_mic()

    def send_text(self, text: str) -> None:
        if self._assistant:
            self._assistant.request_send_text(str(text))

    # ---- configurações (Slices 04 e 05) ----
    def get_settings(self) -> dict[str, Any]:
        return {"values": dict(self._prefs), "sources": dict(self._sources),
                "online": self._runtime.catalog is not None,
                "key": {"saved": self._runtime.running, "vault": self._key_in_vault}}

    def save_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        """Só o que vale na hora (tema). Nomes, idioma, voz e modelo vão por apply()."""
        try:
            if not patch or set(patch) - INSTANT:
                raise ValueError("use apply() para estas configurações")
            self._save(validate(patch))
            return {"ok": True}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def apply(self, patch: dict[str, Any]) -> dict[str, Any]:
        """Reconecta com a configuração nova; só salva se a sessão nova abrir."""
        try:
            if set(patch or {}) & (INSTANT | set(AUDIO_KEYS) | MEMORY_KEYS):
                raise ValueError("tema, áudio e memória não passam por apply()")
            clean = validate(patch)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        final = {**self._prefs, **clean}
        err = native_voice_error(final.get("model", ""), final.get("voice"))
        if err:
            return {"ok": False, "error": err}
        if self._assistant:
            try:
                err = self._assistant.request_apply(clean).result(timeout=70)
            except Exception as e:   # o futuro estourou o tempo ou o laço caiu
                err = f"{type(e).__name__}: {e}"
            if err:
                return {"ok": False, "error": err}
        self._save(clean)
        if "assistant_name" in clean and self._window is not None:
            self._window.set_title(clean["assistant_name"])
        return {"ok": True}

    # ---- áudio (Slice 06): vale na hora, sem reconectar ----
    def audio_devices(self) -> dict[str, Any]:
        """Aparelhos para o menu e se algum salvo sumiu (aí o app usa o padrão)."""
        if self._assistant:
            missing = self._assistant.audio()["missing"]
        else:
            missing = {"mic": bool(self._prefs.get("mic_device")) and find_device(self._prefs["mic_device"], "input") is None,
                       "speaker": bool(self._prefs.get("speaker_device"))
                       and find_device(self._prefs["speaker_device"], "output") is None}
        return {"inputs": list_devices("input"), "outputs": list_devices("output"), "missing": missing}

    def set_audio(self, patch: dict[str, Any]) -> dict[str, Any]:
        """Troca microfone, alto-falante ou meio-duplex; só salva se o aparelho abrir."""
        try:
            if not patch or set(patch) - set(AUDIO_KEYS):
                raise ValueError("só microfone, alto-falante e meio-duplex")
            clean = validate(patch)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        if self._assistant:
            try:
                err = self._assistant.request_audio(clean).result(timeout=10)
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
            if err:
                return {"ok": False, "error": err}
        self._save(clean)
        return {"ok": True, **self.audio_devices()}

    def mic_level(self) -> float:
        """Nível do microfone (0..1) para a barra do menu; o fluxo fica sempre aberto."""
        return round(self._assistant.mic.level, 3) if self._assistant else 0.0

    # ---- limpar conversa (Slice 06) ----
    def clear_conversation(self) -> dict[str, Any]:
        if not self._assistant:
            return {"ok": False, "error": "o assistente não está rodando"}
        try:
            err = self._assistant.request_clear().result(timeout=40)
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
        # a conversa já foi apagada; um erro aqui é só da sessão nova, que tenta de novo sozinha
        return {"ok": True, "warning": err}

    # ---- chave da API (Slice 05): entra, nunca sai ----
    def set_api_key(self, key: Any) -> dict[str, Any]:
        """Testa a chave, conecta com ela e guarda no Cofre. Nunca devolve a chave."""
        try:
            key = clean_key(key)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        err = self._check(key)
        if err:
            return {"ok": False, "error": redact(err, key)}
        if self._assistant:
            try:
                err = self._assistant.request_new_key(key).result(timeout=70)
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
            if err:
                return {"ok": False, "error": redact(err, key)}
            if self._runtime.catalog:
                self._runtime.catalog.set_api_key(key)
        else:
            self._runtime.start(key)
        warning = ""
        try:
            self._vault.set(key)
            self._key_in_vault = True
            log.info("chave da API guardada no Cofre do Windows")
        except Exception as e:   # sem Cofre: vale só até fechar o app; nunca em texto no disco
            self._key_in_vault = False
            log.warning("Cofre do Windows indisponível (%s); a chave vale só nesta sessão", type(e).__name__)
            warning = "não deu para guardar no Cofre do Windows; a chave vale só até fechar o app"
        return {"ok": True, "warning": warning}

    def remove_api_key(self) -> dict[str, Any]:
        """Apaga do Cofre e desliga o assistente; a tela volta para "Conectar ao Gemini"."""
        try:
            self._vault.delete()
        except Exception as e:
            return {"ok": False, "error": f"não deu para apagar do Cofre: {type(e).__name__}"}
        self._key_in_vault = False
        self._runtime.stop()
        self._hud.set_history([])
        log.info("chave da API removida do Cofre")
        return {"ok": True}

    # ---- Sofias Memory (Slice 08): a chave entra, nunca sai ----
    def memory_status(self) -> dict[str, Any]:
        if self._memory is None:
            return {"configured": False, "url": "", "key_saved": False, "state": "not_configured"}
        return {**self._memory.status(), "conversation": self._conversation_status()}

    def save_memory_connection(self, url: Any, key: Any = None) -> dict[str, Any]:
        """Testa e grava. Nunca devolve a chave; o erro é sempre texto nosso."""
        if self._memory is None:
            return {"ok": False, "error": "memória indisponível nesta janela"}
        r = self._memory.save(url, key)
        if r.get("ok") and self._sync:
            self._sync.kick()   # conexão nova: a conversa confere o contrato e envia a fila
        return {**r, "conversation": self._conversation_status()}

    def remove_memory_connection(self) -> dict[str, Any]:
        if self._memory is None:
            return {"ok": True}
        return {**self._memory.remove(), "conversation": self._conversation_status()}

    # ---- conversa no Sofias Memory (Slice 09) ----
    def _conversation_status(self) -> dict[str, Any]:
        return self._sync.status() if self._sync else {"enabled": False, "available": False, "checked": False,
                                                        "supported": False, "can_delete": False, "pending": 0,
                                                        "paused": ""}

    def set_conversation_sync(self, on: Any) -> dict[str, Any]:
        if self._sync is None:
            return {"ok": False, "reason": "not_configured"}
        return self._sync.enable() if on is True else self._sync.disable()

    def delete_server_conversations(self) -> dict[str, Any]:
        if self._sync is None:
            return {"ok": False, "reason": "not_configured"}
        return self._sync.delete_all()

    # ---- conversas antigas (Slice 12): reler e apagar uma ----
    def old_conversations(self) -> dict[str, Any]:
        return self._old.list() if self._old else {"ok": False, "reason": "not_configured"}

    def old_conversation_titles(self, ids: Any) -> dict[str, Any]:
        return self._old.titles(ids) if self._old else {"ok": True, "items": {}}

    def read_old_conversation(self, session_id: Any, offset: Any = 0) -> dict[str, Any]:
        return self._old.read(str(session_id), offset) if self._old else {"ok": False, "reason": "not_configured"}

    def delete_old_conversation(self, session_id: Any) -> dict[str, Any]:
        return self._old.delete(str(session_id)) if self._old else {"ok": False, "reason": "not_configured"}

    # ---- memórias na tela (Slice 11): só o que o app mostrou pode ser apagado ----
    def answer_forget(self, card_id: Any, delete: Any) -> dict[str, Any]:
        """Botões do cartão. Só `True` apaga; qualquer outra coisa cancela."""
        if not self._assistant:
            return {"ok": False, "reason": "expired"}
        return self._assistant.facts.answer(str(card_id), delete is True)

    def forget_fact(self, memory_id: Any) -> dict[str, Any]:
        if not self._assistant:
            return {"ok": False, "state": "failed", "reason": "not_configured"}
        return self._assistant.facts.forget_shown(str(memory_id))

    def models(self) -> dict[str, Any]:
        return self._catalog_call(lambda c: c.models())

    def voices(self, language: str) -> dict[str, Any]:
        return self._catalog_call(lambda c: c.voices(str(language)))

    def voice_sample(self, voice: str, name: str, language: str) -> dict[str, Any]:
        def make(c: GeminiCatalog) -> dict[str, Any]:
            clean = validate({"voice": str(voice), "assistant_name": str(name) or "Elyder",
                              "language": str(language)})
            url = c.sample(clean["voice"], name=clean["assistant_name"], language=clean["language"],
                           model=self._prefs.get("model") or "gemini-3.8-live")
            return {"url": url}
        return self._catalog_call(make)

    def _catalog_call(self, fn: Any) -> dict[str, Any]:
        catalog = self._runtime.catalog
        if catalog is None:
            return {"error": NO_KEY}
        try:
            return fn(catalog)
        except Exception as e:
            log.warning("catálogo: %s: %s", type(e).__name__, e)
            return {"error": f"{type(e).__name__}: {e}"}

    def _save(self, clean: dict[str, str]) -> None:
        if self._db:
            self._db.save(clean)
        self._prefs.update(clean)
        self._sources.update({k: "tela" for k in clean})


def run(settings: Settings, factory: Factory, hud: HudBridge, *, db: SettingsDB, vault: Any,
        memory: MemoryConnection | None = None, sync: SessionSync | None = None) -> None:
    """Abre a janela e bloqueia até ela fechar. Com chave, o assistente começa junto;
    sem chave, começa quando a pessoa colar uma na tela."""
    _set_app_id()
    runtime = Runtime(factory)
    if settings.gemini_api_key:
        runtime.start(settings.gemini_api_key)

    url, html = _ui_source(settings)
    if sync is not None:   # conversa restaurada do servidor: a voz e a tela recebem o histórico novo
        sync.on_restored = lambda: runtime.assistant and runtime.assistant.request_history_changed()
    api = Api(runtime, hud, settings=settings, db=db, vault=vault, memory=memory, sync=sync)
    window = webview.create_window(
        settings.assistant_name, url=url, html=html, js_api=api,
        width=1180, height=860, min_size=(900, 620), background_color="#0b1214",
    )
    hud.attach(window)
    api._window = window
    _close_on_ctrl_c(window)

    # http_server: módulos ES do build do Vite não carregam por file://
    webview.start(debug=settings.debug, http_server=True, icon=str(ICON) if ICON.exists() else None)

    runtime.stop()
    logging.shutdown()
    os._exit(0)


def _ui_source(settings: Settings) -> tuple[str | None, str | None]:
    if settings.ui_dev:
        log.info("interface em modo dev: %s (rode `npm run dev` em frontend/)", settings.ui_dev_url)
        return settings.ui_dev_url, None
    if settings.frontend_dist.exists():
        return str(settings.frontend_dist), None
    log.warning("frontend/dist não encontrado: rode `npm install` e `npm run build` em frontend/")
    return None, NO_BUILD


def _set_app_id() -> None:
    """Sem isto o Windows agrupa a janela com o python.exe e mostra o ícone dele na barra."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)  # type: ignore[attr-defined]
        except Exception as e:
            log.debug("AppUserModelID não aplicado: %s", e)


def _close_on_ctrl_c(window: Any) -> None:
    """Ctrl+C fecha a janela. No Windows o loop da GUI não deixa o SIGINT chegar ao Python,
    então registramos direto no console (o handler roda numa thread do próprio Windows)."""
    if sys.platform == "win32":
        import ctypes
        handler_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)

        def handler(ctrl_type: int) -> bool:
            if ctrl_type in (0, 1, 2):   # Ctrl+C, Ctrl+Break, fechar console
                window.destroy()
                return True
            return False

        _close_on_ctrl_c.ref = handler_type(handler)   # type: ignore[attr-defined]  # manter viva
        ctypes.windll.kernel32.SetConsoleCtrlHandler(_close_on_ctrl_c.ref, True)  # type: ignore[attr-defined]
    else:
        signal.signal(signal.SIGINT, lambda *_: window.destroy())
