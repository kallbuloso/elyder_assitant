"""Configuração do Elyder: lê o `.env` uma vez e entrega um `Settings` imutável."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    root: Path
    gemini_api_key: str
    model: str = "gemini-3.8-live"
    voice: str | None = None
    assistant_name: str = "Elyder"
    user_name: str = ""
    half_duplex: bool = True
    log_level: str = "INFO"
    debug: bool = False

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def ui_dir(self) -> Path:
        return self.root / "ui"


def load_settings(root: Path = ROOT) -> Settings:
    load_dotenv(root / ".env")
    env = os.getenv
    return Settings(
        root=root,
        gemini_api_key=env("GEMINI_API_KEY", "").strip(),
        model=env("ELYDER_MODEL") or "gemini-3.8-live",
        voice=env("ELYDER_VOICE") or None,
        assistant_name=env("ELYDER_NAME") or "Elyder",
        user_name=env("ELYDER_USER_NAME", "").strip(),
        half_duplex=env("ELYDER_HALF_DUPLEX", "1") != "0",
        log_level=env("ELYDER_LOG", "INFO"),
        debug=env("ELYDER_DEBUG") == "1",
    )
