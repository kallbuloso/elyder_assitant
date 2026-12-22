"""Elyder: ponto de entrada. `py main.py` (ou `py main.py --mic` para testar o microfone)."""

from __future__ import annotations

import logging
import sys

from elyder.api_key import MEMORY_USERNAME, KeyVault
from elyder.config import ROOT, load_settings
from elyder.core.assistant import Assistant
from elyder.gui import window
from elyder.gui.bridge import HudBridge
from elyder.memory.connection import MemoryConnection
from elyder.memory.conversation import ConversationStore
from elyder.memory.router import MemoryRouter
from elyder.memory.session_sync import SessionSync
from elyder.providers.gemini_catalog import GeminiCatalog
from elyder.providers.gemini_live import GeminiLiveProvider
from elyder.settings_db import SettingsDB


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
    logging.basicConfig(level=load_settings(vault=None).log_level, format="%(asctime)s %(name)s %(message)s")
    log = logging.getLogger("elyder")
    db, vault = SettingsDB(ROOT / "data" / "elyder.db"), KeyVault()
    settings = load_settings(db=db, vault=vault)
    if not settings.gemini_api_key:
        log.info("sem chave no Cofre do Windows: a janela pede a chave")
    hud = HudBridge()
    # memória fora do Assistente: sobrevive à troca de chave e troca sem reconectar (Slice 08)
    memory = MemoryRouter()
    # a conversa também: uma só, que sobe como Session quando a chave estiver ligada (Slice 09)
    conversation = ConversationStore(settings.data_dir / "conversation.json")
    sync = SessionSync(conversation, memory, db, on_status=hud.conversation_sync)
    conversation.on_add = sync.kick
    conversation.keep_unsent = sync.enabled

    def memory_changed(state: str) -> None:
        hud.memory_state(state)
        if state == "ok":
            sync.kick()   # a memória voltou: envia a fila da conversa

    connection = MemoryConnection(db, KeyVault(username=MEMORY_USERNAME), memory, on_change=memory_changed)
    connection.start()
    sync.kick()           # em segundo plano: confere o servidor e envia o que faltou

    def factory(key: str) -> tuple[Assistant, GeminiCatalog]:
        cur = load_settings(db=db, vault=None)   # o que estiver salvo agora, não na abertura
        provider = GeminiLiveProvider(api_key=key, model=cur.model, voice=cur.voice, language=cur.language)
        assistant = Assistant(
            provider, memory, hud,
            conversation,
            assistant_name=cur.assistant_name, user_name=cur.user_name,
            language=cur.language, model=cur.model, voice=cur.voice or "",
            half_duplex=cur.half_duplex, mic_device=cur.mic_device, speaker_device=cur.speaker_device,
        )
        return assistant, GeminiCatalog(key, cur.data_dir)

    window.run(settings, factory, hud, db=db, vault=vault, memory=connection, sync=sync)


if __name__ == "__main__":
    main()
