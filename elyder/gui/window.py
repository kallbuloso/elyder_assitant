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


class Api:
    """Exposto ao JS como window.pywebview.api.* (atributos com _ não são expostos)."""

    def __init__(self, assistant: Assistant | None, hud: HudBridge, on_ready: Any = None) -> None:
        self._assistant, self._hud, self._on_ready = assistant, hud, on_ready
        self._loaded = False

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


def run(settings: Settings, assistant: Assistant | None, hud: HudBridge, *, error: str = "") -> None:
    """Abre a janela e bloqueia até ela fechar. Com `error`, abre só para explicar o problema."""
    _set_app_id()
    if error:   # sem voz: só a tela, com o aviso do que fazer
        on_ready = lambda: (hud.set_history([]), hud.connection("error", error))  # noqa: E731
    else:
        on_ready = None

    url, html = _ui_source(settings)
    window = webview.create_window(
        settings.assistant_name, url=url, html=html, js_api=Api(assistant, hud, on_ready),
        width=1180, height=860, min_size=(900, 620), background_color="#0b1214",
    )
    hud.attach(window)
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
