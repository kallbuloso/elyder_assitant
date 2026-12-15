"""Elyder: ponto de entrada. `py main.py` (ou `py main.py --mic` para testar o microfone)."""

from __future__ import annotations

import logging
import sys

from elyder.config import load_settings
from elyder.core.assistant import Assistant
from elyder.gui import window
from elyder.gui.bridge import HudBridge
from elyder.memory.conversation import ConversationStore
from elyder.memory.fake import FakeMemory
from elyder.providers.gemini_catalog import GeminiCatalog
from elyder.providers.gemini_live import GeminiLiveProvider
from elyder.settings_store import SettingsStore


def mic_test(seconds: int = 6) -> None:
    """Lista dispositivos e mostra o nível do microfone, sem Gemini."""
    import time

    import sounddevice as sd

    from elyder.core.audio import Microphone, device_name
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
    settings = load_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(name)s %(message)s")
    log = logging.getLogger("elyder")
    if not settings.env_file:
        log.warning("sem .env na pasta do projeto; usando só variáveis de ambiente")
    if settings.key_source == "ambiente":
        log.warning("GEMINI_API_KEY veio de uma variável de ambiente (terminal ou Windows), não do .env")
    hud = HudBridge()
    store = SettingsStore(settings.settings_file)
    if not settings.gemini_api_key:
        log.error("GEMINI_API_KEY ausente no .env")
        return window.run(settings, None, hud, error=(
            "Falta a chave GEMINI_API_KEY. Copie o arquivo .env.example para .env, "
            "preencha a chave (aistudio.google.com/apikey) e abra o Elyder de novo."), store=store)

    provider = GeminiLiveProvider(api_key=settings.gemini_api_key, model=settings.model, voice=settings.voice,
                                  language=settings.language)
    assistant = Assistant(
        provider, FakeMemory(settings.data_dir / "memories.json"), hud,
        ConversationStore(settings.data_dir / "conversation.json"),
        assistant_name=settings.assistant_name, user_name=settings.user_name,
        language=settings.language, model=settings.model, voice=settings.voice or "",
        half_duplex=settings.half_duplex,
    )
    window.run(settings, assistant, hud, store=store,
               catalog=GeminiCatalog(settings.gemini_api_key, settings.data_dir))


if __name__ == "__main__":
    main()
