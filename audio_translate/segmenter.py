from __future__ import annotations

import numpy as np

SEND_CHUNK_BYTES = 3200  # 100ms @ 16kHz mono int16


class AudioGate:
    """决定哪些音频帧送给识别服务。

    continuous: 全程送流，由服务端做静音断句（推荐，延迟最低）。
    ptt:        只在按住快捷键时送流，松开后把尾巴发完。
    """

    def __init__(self, mode: str = "continuous"):
        self.mode = mode
        self.muted = False
        self.level = 0.0
        self._ptt = False
        self._buf = bytearray()

    def set_ptt(self, held: bool) -> None:
        self._ptt = held

    def _flush(self, force: bool = False) -> bytes | None:
        if not self._buf:
            return None
        if force and len(self._buf) < SEND_CHUNK_BYTES:
            out = bytes(self._buf)
            self._buf.clear()
            return out
        if len(self._buf) >= SEND_CHUNK_BYTES:
            n = (len(self._buf) // SEND_CHUNK_BYTES) * SEND_CHUNK_BYTES
            out = bytes(self._buf[:n])
            del self._buf[:n]
            return out
        return None

    def feed(self, pcm: bytes) -> bytes | None:
        if not pcm:
            return None

        arr = np.frombuffer(pcm, dtype=np.int16)
        if arr.size:
            self.level = float(np.sqrt(np.mean(arr.astype(np.float32) ** 2)))
        else:
            self.level = 0.0

        if self.muted:
            # 静音时仍送静音帧，避免长连接空闲超时；不采集真实内容。
            self._buf.extend(b"\x00" * len(pcm))
            return self._flush()

        if self.mode == "ptt" and not self._ptt:
            # 松开键时不发真实声音，但补零帧保活，避免服务端 23s 静默断连。
            self._buf.extend(b"\x00" * len(pcm))
            return self._flush()

        self._buf.extend(pcm)
        return self._flush()
