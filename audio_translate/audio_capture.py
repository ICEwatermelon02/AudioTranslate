from __future__ import annotations

import numpy as np

from .i18n import t

TARGET_RATE = 16000
FRAME_MS = 30


def _resample_to_16k_mono(raw: bytes, src_rate: int, channels: int) -> bytes:
    """把设备原始 PCM（int16 交错）转成 16kHz 单声道 int16。"""
    audio = np.frombuffer(raw, dtype=np.int16)
    if audio.size == 0:
        return b""

    if channels > 1:
        usable = audio.size - (audio.size % channels)
        if usable <= 0:
            return b""
        audio = audio[:usable].reshape(-1, channels).mean(axis=1)

    audio = audio.astype(np.float32)
    if src_rate != TARGET_RATE and audio.size:
        factor = src_rate / TARGET_RATE
        # 降采样前做一次简单低通，减轻混叠
        if factor > 1.5:
            width = max(1, int(round(factor)))
            audio = np.convolve(audio, np.ones(width, dtype=np.float32) / width, mode="same")
        out_len = int(round(audio.size * TARGET_RATE / src_rate))
        if out_len <= 0:
            return b""
        x_old = np.arange(audio.size, dtype=np.float64)
        x_new = np.linspace(0, audio.size - 1, out_len)
        audio = np.interp(x_new, x_old, audio)

    audio = np.clip(audio, -32768, 32767).astype(np.int16)
    return audio.tobytes()


def list_loopback_devices() -> list[dict]:
    """枚举 WASAPI 回环（输出）设备。"""
    import pyaudiowpatch as pyaudio

    p = pyaudio.PyAudio()
    devices: list[dict] = []
    try:
        default_index = None
        try:
            default_index = int(p.get_default_wasapi_loopback()["index"])
        except Exception:
            default_index = None

        for i in range(p.get_device_count()):
            info = p.get_device_info_by_index(i)
            if not info.get("isLoopbackDevice"):
                continue
            devices.append(
                {
                    "index": i,
                    "name": info.get("name", t("device.fallback_name", index=i)),
                    "rate": int(info.get("defaultSampleRate", 48000)),
                    "channels": int(info.get("maxInputChannels", 2)),
                    "default": i == default_index,
                }
            )
    finally:
        p.terminate()
    return devices


class LoopbackCapture:
    """按 30ms 小块读取系统输出音频，转成 16kHz 单声道。"""

    def __init__(self, device_index: int = -1):
        self.device_index = device_index if device_index >= 0 else -1
        self.rate = 48000
        self.channels = 2
        self._p = None
        self._stream = None
        self._frames = 0

    def open(self) -> None:
        import pyaudiowpatch as pyaudio

        self._p = pyaudio.PyAudio()
        if self.device_index >= 0:
            info = self._p.get_device_info_by_index(self.device_index)
        else:
            info = self._p.get_default_wasapi_loopback()

        self.rate = int(info["defaultSampleRate"])
        self.channels = max(1, int(info["maxInputChannels"]))
        self._frames = max(1, int(self.rate * FRAME_MS / 1000))

        if not info.get("isLoopbackDevice"):
            # 传进来的可能是普通麦克风，WASAPI 回环才需要 input_device_index 直连
            pass

        self._stream = self._p.open(
            format=pyaudio.paInt16,
            channels=self.channels,
            rate=self.rate,
            input=True,
            input_device_index=int(info["index"]),
            frames_per_buffer=self._frames,
        )

    @property
    def device_name(self) -> str:
        return getattr(self, "_device_name", "")

    def read(self) -> bytes:
        if self._stream is None:
            return b""
        raw = self._stream.read(self._frames, exception_on_overflow=False)
        return _resample_to_16k_mono(raw, self.rate, self.channels)

    def close(self) -> None:
        try:
            if self._stream is not None:
                self._stream.stop_stream()
                self._stream.close()
        except Exception:
            pass
        try:
            if self._p is not None:
                self._p.terminate()
        except Exception:
            pass
        self._stream = None
        self._p = None
