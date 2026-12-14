"""Configuração do Elyder: lê o `.env` uma vez e entrega um `Settings` imutável."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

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
    ui_dev: bool = False      # ELYDER_UI_DEV=1: janela abre o servidor do Vite (npm run dev)
    ui_dev_url: str = "http://localhost:5173"
    env_file: bool = False      # existe .env na raiz
    key_source: str = ""        # ".env" | "ambiente" | "" (sem chave)

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def frontend_dist(self) -> Path:
        return self.root / "frontend" / "dist" / "index.html"


def load_settings(root: Path = ROOT) -> Settings:
    # O .env manda: o que está nele vence variáveis herdadas do terminal (o VS Code e
    # `$env:` deixam cópias antigas lá). Sem .env, valem só as variáveis de ambiente.
    path = root / ".env"
    file = {k: v for k, v in dotenv_values(path).items() if v is not None} if path.exists() else {}

    def env(name: str, default: str | None = None) -> str | None:
        return file[name] if name in file else os.getenv(name, default)

    key = (env("GEMINI_API_KEY") or "").strip()
    key_source = (".env" if file.get("GEMINI_API_KEY", "").strip() else "ambiente") if key else ""
    return Settings(
        root=root,
        gemini_api_key=key,
        model=env("ELYDER_MODEL") or "gemini-3.8-live",
        voice=env("ELYDER_VOICE") or None,
        assistant_name=env("ELYDER_NAME") or "Elyder",
        user_name=env("ELYDER_USER_NAME", "").strip(),
        half_duplex=env("ELYDER_HALF_DUPLEX", "1") != "0",
        log_level=env("ELYDER_LOG", "INFO"),
        debug=env("ELYDER_DEBUG") == "1",
        ui_dev=env("ELYDER_UI_DEV") == "1",
        ui_dev_url=env("ELYDER_UI_DEV_URL") or "http://localhost:5173",
        env_file=path.exists(),
        key_source=key_source,
    )
