import json
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import sounddevice  # noqa: F401
except OSError:  # CI/containers sem PortAudio: os testes não tocam na placa de som
    sys.modules["sounddevice"] = types.SimpleNamespace(RawInputStream=None, RawOutputStream=None)


MEMORIES = [
    {"id": "app", "label": "Lançamento App", "orbit": "projetos",
     "content": "Lançamento do app no fim do mês. Pendências: design sync com a Marina e arquitetura de grafos.",
     "related": ["marina", "grafos"]},
    {"id": "marina", "label": "Marina", "orbit": "pessoas", "kind": "copper",
     "content": "Marina é a designer do app.", "related": ["app"]},
    {"id": "grafos", "label": "Arquitetura de Grafos", "orbit": "conhecimento",
     "content": "Definir a arquitetura de grafos do app.", "related": ["app"]},
    {"id": "jantar", "label": "Jantar", "orbit": "rotina", "content": "Jantar no sábado.", "related": []},
]


@pytest.fixture
def memories(tmp_path) -> Path:
    """Memórias de teste em arquivo temporário: data/memories.json é local e não vai pro git."""
    p = tmp_path / "memories.json"
    p.write_text(json.dumps(MEMORIES, ensure_ascii=False), encoding="utf-8")
    return p
