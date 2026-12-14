"""Captura do microfone e reprodução no alto-falante (sounddevice, PCM16 mono)."""

from __future__ import annotations

import threading
from collections.abc import Callable

import numpy as np
import sounddevice as sd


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


class Microphone:
    def __init__(self, rate: int, block_ms: int = 40, device: int | str | None = None) -> None:
        self.rate = rate
        self._block = int(rate * block_ms / 1000)
        self._device = device
        self._stream: sd.RawInputStream | None = None
        self.level = 0.0
        self.name = ""

    def start(self, on_chunk: Callable[[bytes], None]) -> None:
        def cb(indata, _frames, _time, _status) -> None:
            chunk = bytes(indata)
            self.level = level(chunk)
            on_chunk(chunk)

        self._stream = sd.RawInputStream(
            samplerate=self.rate, channels=1, dtype="int16",
            blocksize=self._block, device=self._device, callback=cb,
        )
        self._stream.start()
        self.name = device_name(self._device, "input")

    def stop(self) -> None:
        if self._stream:
            self._stream.abort()   # stop() espera o buffer esvaziar e pode travar no fechamento
            self._stream.close()
            self._stream = None


class Speaker:
    """Buffer de saída alimentado pelo provider; o callback do driver consome."""

    def __init__(self, rate: int, device: int | str | None = None) -> None:
        self.rate = rate
        self._buf = bytearray()
        self._lock = threading.Lock()
        self._device = device
        self._stream: sd.RawOutputStream | None = None
        self.level = 0.0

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

        self._stream = sd.RawOutputStream(
            samplerate=self.rate, channels=1, dtype="int16",
            device=self._device, callback=cb,
        )
        self._stream.start()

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
