"""Captura do microfone e reprodução no alto-falante (sounddevice, PCM16 mono)."""

from __future__ import annotations

import threading
from collections.abc import Callable

import logging

import numpy as np
import sounddevice as sd

log = logging.getLogger("elyder.audio")


def level(pcm: bytes) -> float:
    """Nível 0..1 perceptível a partir de PCM16 (RMS com curva de raiz)."""
    if not pcm:
        return 0.0
    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(x * x)))
    return min(1.0, (rms ** 0.5) * 1.8)


def device_name(device, kind: str) -> str:
    try:
        return str(sd.query_devices(device, kind)["name"])
    except Exception as e:
        return f"? ({e})"


# o "mapeador de som" do MME é só um apelido do padrão do sistema, que já é a primeira opção
_MAPPER = ("sound mapper", "mapeador de som")


def list_devices(kind: str) -> list[str]:
    """Nomes dos aparelhos de entrada ("input") ou saída ("output") da API de áudio padrão do
    Windows: as outras repetem os mesmos aparelhos com outro nome."""
    channels = "max_input_channels" if kind == "input" else "max_output_channels"
    out: list[str] = []
    try:
        for i in sd.query_hostapis(sd.default.hostapi)["devices"]:
            d = sd.query_devices(i)
            name = str(d["name"])
            if d[channels] > 0 and name not in out and not any(m in name.lower() for m in _MAPPER):
                out.append(name)
    except Exception as e:   # sem driver de áudio: lista vazia, fica o padrão
        log.warning("não deu para listar os aparelhos de áudio: %s", e)
    return out


def find_device(name: str, kind: str) -> int | None:
    """Número do aparelho pelo nome (o número muda quando se pluga um fone). None: padrão."""
    if not name:
        return None
    channels = "max_input_channels" if kind == "input" else "max_output_channels"
    try:
        for i in sd.query_hostapis(sd.default.hostapi)["devices"]:
            d = sd.query_devices(i)
            if d["name"] == name and d[channels] > 0:
                return int(i)
    except Exception as e:
        log.warning("não deu para procurar o aparelho %r: %s", name, e)
    return None


class Microphone:
    """`device` é o nome do aparelho ("" = padrão do sistema). Se o nome sumiu (fone
    desligado), usa o padrão e marca `missing`."""

    def __init__(self, rate: int, block_ms: int = 40, device: str = "") -> None:
        self.rate = rate
        self._block = int(rate * block_ms / 1000)
        self.device = device or ""
        self.missing = False
        self._stream: sd.RawInputStream | None = None
        self._on_chunk: Callable[[bytes], None] | None = None
        self.level = 0.0
        self.name = ""

    def start(self, on_chunk: Callable[[bytes], None]) -> None:
        self._on_chunk = on_chunk

        def cb(indata, _frames, _time, _status) -> None:
            chunk = bytes(indata)
            self.level = level(chunk)
            on_chunk(chunk)

        index = find_device(self.device, "input")
        self.missing = bool(self.device) and index is None
        self._stream = sd.RawInputStream(
            samplerate=self.rate, channels=1, dtype="int16",
            blocksize=self._block, device=index, callback=cb,
        )
        self._stream.start()
        self.name = device_name(index, "input")

    def switch(self, device: str) -> None:
        """Troca de aparelho na hora: só o fluxo de áudio reabre."""
        self.device = device or ""
        if self._stream and self._on_chunk:
            self.stop()
            self.level = 0.0
            self.start(self._on_chunk)

    def stop(self) -> None:
        if self._stream:
            self._stream.abort()   # stop() espera o buffer esvaziar e pode travar no fechamento
            self._stream.close()
            self._stream = None


class Speaker:
    """Buffer de saída alimentado pelo provider; o callback do driver consome."""

    def __init__(self, rate: int, device: str = "") -> None:
        self.rate = rate
        self._buf = bytearray()
        self._lock = threading.Lock()
        self.device = device or ""
        self.missing = False
        self._stream: sd.RawOutputStream | None = None
        self.level = 0.0
        self.name = ""

    def start(self) -> None:
        def cb(outdata, frames, _time, _status) -> None:
            need = frames * 2
            with self._lock:
                chunk = bytes(self._buf[:need])
                del self._buf[:need]
            if len(chunk) < need:
                chunk += b"\x00" * (need - len(chunk))
            self.level = level(chunk)
            outdata[:] = chunk

        index = find_device(self.device, "output")
        self.missing = bool(self.device) and index is None
        self._stream = sd.RawOutputStream(
            samplerate=self.rate, channels=1, dtype="int16",
            device=index, callback=cb,
        )
        self._stream.start()
        self.name = device_name(index, "output")

    def switch(self, device: str) -> None:
        """Troca de aparelho na hora; o que falta tocar continua no aparelho novo."""
        self.device = device or ""
        if self._stream:
            self.stop()
            self.start()

    def write(self, pcm: bytes) -> None:
        with self._lock:
            self._buf.extend(pcm)

    def clear(self) -> None:
        with self._lock:
            self._buf.clear()

    @property
    def playing(self) -> bool:
        with self._lock:
            return len(self._buf) > 0

    def stop(self) -> None:
        if self._stream:
            self._stream.abort()   # stop() espera o buffer esvaziar e pode travar no fechamento
            self._stream.close()
            self._stream = None
