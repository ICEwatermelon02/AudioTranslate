from __future__ import annotations

import queue
import threading
import time
from typing import Optional

from .audio_capture import LoopbackCapture
from .asr_base import ASRProvider, create_asr
from .bridge import Bridge
from .config import AppConfig
from .i18n import t
from .segmenter import AudioGate
from .translator_deepseek import Translator


class Pipeline:
    def __init__(self, cfg: AppConfig, bridge: Bridge):
        self.cfg = cfg
        self.bridge = bridge

        self._stop = threading.Event()
        self._cap_thread: Optional[threading.Thread] = None
        self._tr_thread: Optional[threading.Thread] = None

        self._capture: Optional[LoopbackCapture] = None
        self._gate: Optional[AudioGate] = None
        self._asr: Optional[ASRProvider] = None
        self._translator: Optional[Translator] = None

        self._queue: "queue.Queue[Optional[str]]" = queue.Queue()

    # ---- 生命周期 ----
    def start(self) -> None:
        if self.cfg.same_language():
            raise RuntimeError(t("err.same_lang"))
        if not self.cfg.asr_api_key():
            missing = "err.missing_deepgram" if self.cfg.asr_provider == "deepgram" else "err.missing_dashscope"
            raise RuntimeError(t(missing))
        if not self.cfg.deepseek_api_key:
            raise RuntimeError(t("err.missing_translate"))

        self._stop.clear()
        self._queue = queue.Queue()

        try:
            self._capture = LoopbackCapture(self.cfg.input_device_index)
            self._capture.open()

            self._gate = AudioGate(self.cfg.capture_mode)
            self._translator = Translator(
                api_key=self.cfg.deepseek_api_key,
                base_url=self.cfg.deepseek_base_url,
                model=self.cfg.deepseek_model,
                src_lang=self.cfg.src_lang,
                dst_lang=self.cfg.dst_lang,
            )
            self._asr = create_asr(self.cfg, self._on_asr_text, self._on_error)
            self._asr.start()
        except Exception:
            self._cleanup_partial()
            raise

        self._tr_thread = threading.Thread(target=self._translate_loop, name="translator", daemon=True)
        self._tr_thread.start()
        self._cap_thread = threading.Thread(target=self._capture_loop, name="capture", daemon=True)
        self._cap_thread.start()
        self.bridge.status.emit("running")

    def _cleanup_partial(self) -> None:
        if self._asr is not None:
            try:
                self._asr.stop()
            except Exception:
                pass
            self._asr = None
        if self._capture is not None:
            try:
                self._capture.close()
            except Exception:
                pass
            self._capture = None
        self._gate = None
        self._translator = None

    def stop(self) -> None:
        self._stop.set()

        if self._asr is not None:
            try:
                self._asr.stop()
            except Exception:
                pass
            self._asr = None

        if self._capture is not None:
            try:
                self._capture.close()
            except Exception:
                pass
            self._capture = None

        self._queue.put(None)
        for thread in (self._cap_thread, self._tr_thread):
            if thread is not None and thread.is_alive():
                thread.join(timeout=1.5)
        self._cap_thread = None
        self._tr_thread = None
        self.bridge.status.emit("stopped")

    # ---- 控制 ----
    def set_muted(self, muted: bool) -> None:
        if self._gate is not None:
            self._gate.muted = muted
        self.bridge.status.emit("muted" if muted else "running")

    def set_ptt(self, held: bool) -> None:
        if self._gate is not None:
            self._gate.set_ptt(held)

    # ---- 内部线程 ----
    def _capture_loop(self) -> None:
        last_emit = 0.0
        try:
            while not self._stop.is_set():
                pcm = self._capture.read() if self._capture is not None else b""
                if not pcm:
                    continue
                gate = self._gate
                if gate is None:
                    continue
                chunk = gate.feed(pcm)
                now = time.monotonic()
                if now - last_emit >= 0.066:
                    self.bridge.level.emit(gate.level)
                    last_emit = now
                if chunk and self._asr is not None:
                    self._asr.feed(chunk)
        except Exception as exc:
            if not self._stop.is_set():
                self.bridge.error.emit(t("err.capture_failed") + str(exc))
                self.bridge.status.emit("error")

    def _on_asr_text(self, text: str, ended: bool) -> None:
        text = (text or "").strip()
        if not text:
            return
        if ended:
            self.bridge.final.emit(text)
            self._queue.put(text)
        else:
            self.bridge.partial.emit(text)

    def _translate_loop(self) -> None:
        while not self._stop.is_set():
            try:
                text = self._queue.get(timeout=0.3)
            except queue.Empty:
                continue
            if text is None:
                break
            translator = self._translator
            if translator is None:
                continue
            self.bridge.translation_start.emit(text)
            try:
                translator.translate(
                    text,
                    on_token=lambda piece: self.bridge.translation_token.emit(piece),
                    on_done=lambda full: self.bridge.translation_done.emit(full),
                    on_error=lambda msg: self.bridge.error.emit(t("err.translate_failed") + str(msg)),
                )
            except Exception as exc:
                self.bridge.error.emit(t("err.translate_failed") + str(exc))

    def _on_error(self, message: str) -> None:
        self.bridge.error.emit(message)
