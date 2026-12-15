"""Janela pywebview: carrega a interface Vue, expõe a API ao JS e roda a voz numa thread."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
import threading
from pathlib import Path
from typing import Any

import webview

from ..config import Settings
from ..core.assistant import Assistant
from ..providers.gemini_catalog import GeminiCatalog
from ..settings_store import SettingsStore, validate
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


class Api:
    """Exposto ao JS como window.pywebview.api.* (atributos com _ não são expostos)."""

    def __init__(self, assistant: Assistant | None, hud: HudBridge, on_ready: Any = None, *,
                 settings: Settings | None = None, store: SettingsStore | None = None,
                 catalog: GeminiCatalog | None = None) -> None:
        self._assistant, self._hud, self._on_ready = assistant, hud, on_ready
        self._loaded = False
        self._store, self._catalog = store, catalog
        self._prefs = settings.prefs() if settings else {}
        self._sources = dict(settings.sources) if settings else {}
        self._window: Any = None

    def ready(self) -> None:
        reload, self._loaded = self._loaded, True
        log.info("interface %s ao Python", "recarregada e reconectada" if reload else "conectada")
        self._hud.mark_ready()
        if reload and self._assistant:
            self._assistant.resync_ui()
        if self._on_ready:
            self._on_ready()

    def toggle_mic(self) -> None:
        if self._assistant:
            self._assistant.request_toggle_mic()

    def send_text(self, text: str) -> None:
        if self._assistant:
            self._assistant.request_send_text(str(text))

    # ---- configurações (Slice 04) ----
    def get_settings(self) -> dict[str, Any]:
        return {"values": dict(self._prefs), "sources": dict(self._sources),
                "online": self._catalog is not None}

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
            clean = validate(patch)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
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
        if self._catalog is None:
            return {"error": "sem a chave da API, não dá para buscar vozes e modelos"}
        try:
            return fn(self._catalog)
        except Exception as e:
            log.warning("catálogo: %s: %s", type(e).__name__, e)
            return {"error": f"{type(e).__name__}: {e}"}

    def _save(self, clean: dict[str, str]) -> None:
        if self._store:
            self._store.save(clean)
        self._prefs.update(clean)
        self._sources.update({k: "tela" for k in clean})


def run(settings: Settings, assistant: Assistant | None, hud: HudBridge, *, error: str = "",
        store: SettingsStore | None = None, catalog: GeminiCatalog | None = None) -> None:
    """Abre a janela e bloqueia até ela fechar. Com `error`, abre só para explicar o problema."""
    _set_app_id()
    if error:   # sem voz: só a tela, com o aviso do que fazer
        on_ready = lambda: (hud.set_history([]), hud.connection("error", error))  # noqa: E731
    else:
        on_ready = None

    url, html = _ui_source(settings)
    api = Api(assistant, hud, on_ready, settings=settings, store=store, catalog=catalog)
    window = webview.create_window(
        settings.assistant_name, url=url, html=html, js_api=api,
        width=1180, height=860, min_size=(900, 620), background_color="#0b1214",
    )
    hud.attach(window)
    api._window = window
    _close_on_ctrl_c(window)

    backend = None
    if assistant:   # thread própria e daemon: se a voz travar, não segura o processo
        backend = threading.Thread(target=lambda: asyncio.run(assistant.run()), name="elyder-voice", daemon=True)
        backend.start()
    # http_server: módulos ES do build do Vite não carregam por file://
    webview.start(debug=settings.debug, http_server=True, icon=str(ICON) if ICON.exists() else None)

    if assistant and backend:
        assistant.request_stop()
        backend.join(timeout=3)
        if backend.is_alive():
            log.warning("voz não encerrou em 3s; forçando saída")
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
