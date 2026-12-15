"""Configuração do Elyder: monta um `Settings` imutável a partir do banco, do Cofre e das flags de dev."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .settings_db import DEFAULTS, SettingsDB

log = logging.getLogger("elyder")

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    root: Path
    gemini_api_key: str = field(repr=False)
    model: str = "gemini-3.8-live"
    voice: str | None = None
    assistant_name: str = "Elyder"
    user_name: str = ""
    language: str = "pt-BR"
    theme: str = "dark"
    mic_device: str = ""        # nome do aparelho; "" = padrão do sistema
    speaker_device: str = ""
    half_duplex: bool = True
    log_level: str = "INFO"
    debug: bool = False
    ui_dev: bool = False      # ELYDER_UI_DEV=1: janela abre o servidor do Vite (npm run dev)
    ui_dev_url: str = "http://localhost:5173"
    # de onde veio cada preferência: "tela" | "importado" | "padrão"
    sources: dict[str, str] = field(default_factory=dict)

    def prefs(self) -> dict[str, str]:
        """As preferências editáveis pela tela, com os valores em uso."""
        return {"language": self.language, "theme": self.theme, "assistant_name": self.assistant_name,
                "user_name": self.user_name, "voice": self.voice or "", "model": self.model,
                "mic_device": self.mic_device, "speaker_device": self.speaker_device,
                "half_duplex": "1" if self.half_duplex else "0"}

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def db_file(self) -> Path:
        return self.data_dir / "elyder.db"

    @property
    def frontend_dist(self) -> Path:
        return self.root / "frontend" / "dist" / "index.html"


def load_settings(root: Path = ROOT, *, db: SettingsDB | None = None, vault: Any = None) -> Settings:
    """Preferências só do banco (ou padrão) e chave só do Cofre (ADR 0004). Sem .env: as
    flags de desenvolvedor vêm de variáveis de ambiente ($env:ELYDER_UI_DEV=1)."""
    env = os.getenv

    db = db or SettingsDB(root / "data" / "elyder.db")
    saved, saved_sources = db.values(), db.sources()
    prefs = {name: saved.get(name, default) for name, default in DEFAULTS.items()}
    sources = {name: saved_sources.get(name, "padrão") for name in DEFAULTS}

    key = ""
    if vault is not None:
        try:
            key = vault.get()
        except Exception as e:
            log.warning("não deu para ler o Cofre do Windows: %s", type(e).__name__)

    return Settings(
        root=root,
        gemini_api_key=key,
        model=prefs["model"],
        voice=prefs["voice"] or None,
        assistant_name=prefs["assistant_name"],
        user_name=prefs["user_name"],
        language=prefs["language"],
        theme=prefs["theme"],
        sources=sources,
        mic_device=prefs["mic_device"],
        speaker_device=prefs["speaker_device"],
        half_duplex=prefs["half_duplex"] != "0",
        log_level=env("ELYDER_LOG", "INFO"),
        debug=env("ELYDER_DEBUG") == "1",
        ui_dev=env("ELYDER_UI_DEV") == "1",
        ui_dev_url=env("ELYDER_UI_DEV_URL") or "http://localhost:5173",
    )
