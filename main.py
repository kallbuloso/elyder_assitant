"""Elyder: ponto de entrada. `py main.py`"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
import threading
from pathlib import Path

import webview
from dotenv import load_dotenv

from elyder.app import Assistant
from elyder.conversation import ConversationStore
from elyder.hud_bridge import HudBridge
from elyder.memory_fake import FakeMemory
from elyder.providers.gemini_live import GeminiLiveProvider

ROOT = Path(__file__).resolve().parent


class Api:
    """Exposto ao JS como window.pywebview.api.* (atributos com _ não são expostos)."""

    def __init__(self, assistant: Assistant, hud: HudBridge) -> None:
        self._assistant, self._hud = assistant, hud

    def ready(self) -> None:
        logging.getLogger("elyder").info("HUD conectado ao Python")
        self._hud.mark_ready()

    def toggle_mic(self) -> None:
        self._assistant.request_toggle_mic()

    def send_text(self, text: str) -> None:
        self._assistant.request_send_text(str(text))


def mic_test(seconds: int = 6) -> None:
    """`python main.py --mic`: lista dispositivos e mostra o nível do microfone, sem Gemini."""
    import time
    import sounddevice as sd
    from elyder.audio import Microphone, device_name
    print(sd.query_devices())
    print(f"\nentrada padrão: {device_name(None, 'input')}\nfale agora por {seconds}s...\n")
    mic = Microphone(16_000)
    peak = 0.0
    mic.start(lambda _c: None)
    end = time.time() + seconds
    while time.time() < end:
        peak = max(peak, mic.level)
        print(f"\r{'#' * int(mic.level * 50):<50} {mic.level:.2f}", end="", flush=True)
        time.sleep(0.05)
    mic.stop()
    print(f"\n\npico: {peak:.2f} -> " + ("OK" if peak > 0.15 else
          "quase nada. Confira o dispositivo de entrada padrão do Windows e Privacidade > Microfone."))


def main() -> None:
    if "--mic" in sys.argv:
        return mic_test()
    load_dotenv(ROOT / ".env")
    logging.basicConfig(level=os.getenv("ELYDER_LOG", "INFO"), format="%(asctime)s %(name)s %(message)s")
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        sys.exit("Defina GEMINI_API_KEY no .env (veja .env.example).")

    hud = HudBridge()
    provider = GeminiLiveProvider(
        api_key=key,
        model=os.getenv("ELYDER_MODEL", "gemini-3.8-live"),
        voice=os.getenv("ELYDER_VOICE") or None,
    )
    assistant = Assistant(
        provider, FakeMemory(ROOT / "data" / "memories.json"), hud,
        ConversationStore(ROOT / "data" / "conversation.json"),
        assistant_name=os.getenv("ELYDER_NAME") or "Elyder",
        user_name=os.getenv("ELYDER_USER_NAME", "").strip(),
        half_duplex=os.getenv("ELYDER_HALF_DUPLEX", "1") != "0",
    )
    window = webview.create_window(
        "Elyder", url=str(ROOT / "ui" / "hud.html"), js_api=Api(assistant, hud),
        width=1380, height=900, min_size=(900, 620), background_color="#0a1113",
    )
    hud.attach(window)
    _close_on_ctrl_c(window)

    # backend próprio e daemon: se travar, não segura o processo
    backend = threading.Thread(target=lambda: asyncio.run(assistant.run()), name="elyder-voice", daemon=True)
    backend.start()
    webview.start(debug=os.getenv("ELYDER_DEBUG") == "1")   # bloqueia até a janela fechar

    log = logging.getLogger("elyder")
    assistant.request_stop()
    backend.join(timeout=3)
    if backend.is_alive():
        log.warning("voz não encerrou em 3s; forçando saída")
    logging.shutdown()
    os._exit(0)


def _close_on_ctrl_c(window) -> None:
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

        _close_on_ctrl_c.ref = handler_type(handler)   # manter referência viva
        ctypes.windll.kernel32.SetConsoleCtrlHandler(_close_on_ctrl_c.ref, True)
    else:
        signal.signal(signal.SIGINT, lambda *_: window.destroy())


if __name__ == "__main__":
    main()
