"""Janela pywebview: cria a janela, expõe a API ao JS e roda a voz numa thread própria."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
import threading
from typing import Any

import webview

from ..config import Settings
from ..core.assistant import Assistant
from .bridge import HudBridge

log = logging.getLogger("elyder")


class Api:
    """Exposto ao JS como window.pywebview.api.* (atributos com _ não são expostos)."""

    def __init__(self, assistant: Assistant, hud: HudBridge) -> None:
        self._assistant, self._hud = assistant, hud

    def ready(self) -> None:
        log.info("HUD conectado ao Python")
        self._hud.mark_ready()

    def toggle_mic(self) -> None:
        self._assistant.request_toggle_mic()

    def send_text(self, text: str) -> None:
        self._assistant.request_send_text(str(text))


def run(settings: Settings, assistant: Assistant, hud: HudBridge) -> None:
    """Abre a janela e bloqueia até ela fechar; depois encerra a voz e o processo."""
    window = webview.create_window(
        settings.assistant_name, url=str(settings.ui_dir / "hud.html"), js_api=Api(assistant, hud),
        width=1380, height=900, min_size=(900, 620), background_color="#0a1113",
    )
    hud.attach(window)
    _close_on_ctrl_c(window)

    # backend próprio e daemon: se travar, não segura o processo
    backend = threading.Thread(target=lambda: asyncio.run(assistant.run()), name="elyder-voice", daemon=True)
    backend.start()
    webview.start(debug=settings.debug)   # bloqueia até a janela fechar

    assistant.request_stop()
    backend.join(timeout=3)
    if backend.is_alive():
        log.warning("voz não encerrou em 3s; forçando saída")
    logging.shutdown()
    os._exit(0)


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
