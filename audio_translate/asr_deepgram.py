"""Deepgram 实时识别（WebSocket streaming）。

不依赖 deepgram-sdk，直接用 websocket-client 走官方 streaming 协议，
少一个依赖、少一层封装，出问题也好看日志。

协议要点：
- 音频用 binary 帧送，必须是 16kHz / 16bit / 单声道 PCM
- 结果消息 type == "Results"，关键字段是 is_final 与 speech_final
  is_final      这一段不再变（interim → final）
  speech_final  endpointing 判定说话人停了，相当于"这句说完了"
- 句子 = 若干个 is_final 片段累积到 speech_final 为止
"""

from __future__ import annotations

import json
import threading
import time
from typing import Callable, Optional
from urllib.parse import urlencode

from websocket import ABNF, WebSocketApp

try:  # 4xx 握手失败会带状态码，用于判定"重试也没用"
    from websocket import WebSocketBadStatusException
except Exception:  # pragma: no cover
    WebSocketBadStatusException = ()  # type: ignore[assignment,misc]

from .i18n import t

_MAX_FAILURES = 3
_CONNECT_TIMEOUT = 8.0


def _is_cjk(ch: str) -> bool:
    return "\u3400" <= ch <= "\u9fff" or "\u3040" <= ch <= "\u30ff"


def _join(left: str, right: str) -> str:
    """拼接识别片段：中日韩之间不加空格，英文之间加空格。"""
    if not left:
        return right
    if not right:
        return left
    if left[-1] in "，。！？、；：,.!?;:":
        return left + right
    if _is_cjk(left[-1]) and _is_cjk(right[0]):
        return left + right
    return f"{left} {right}"


class DeepgramASR:
    """Deepgram /v1/listen 实时识别。"""

    def __init__(
        self,
        api_key: str,
        language: str,
        model: str,
        base_url: str,
        on_text: Callable[[str, bool], None],
        on_error: Callable[[str], None],
    ):
        if not api_key:
            raise RuntimeError(t("err.missing_deepgram"))

        self._api_key = api_key
        self._language = language or "en"
        self._model = model or "nova-3"
        self._base_url = base_url or "wss://api.deepgram.com/v1/listen"
        self._on_text = on_text
        self._on_error = on_error

        self._ready = threading.Event()
        self._closed = False
        self._started = False
        self._app: Optional[WebSocketApp] = None
        self._thread: Optional[threading.Thread] = None
        self._send_lock = threading.Lock()
        self._committed = ""
        self._last_error = ""
        self._dropped = 0
        self._fatal = False

    # ---- 连接参数 ----
    def _url(self) -> str:
        params = {
            "model": self._model,
            "language": self._language,
            "encoding": "linear16",
            "sample_rate": "16000",
            "channels": "1",
            "interim_results": "true",
            "punctuate": "true",
            "smart_format": "true",
            "endpointing": "300",
        }
        sep = "&" if "?" in self._base_url else "?"
        return f"{self._base_url}{sep}{urlencode(params)}"

    def _headers(self) -> list[str]:
        # websocket-client 只认 "Key: Value" 字符串列表，传元组会在拼握手包时炸
        return [f"Authorization: Token {self._api_key}"]

    # ---- 生命周期 ----
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="deepgram-ws", daemon=True)
        self._thread.start()

        deadline = time.monotonic() + _CONNECT_TIMEOUT
        while time.monotonic() < deadline:
            if self._ready.is_set():
                self._started = True
                return
            # 连接线程已经退出（鉴权失败、连续重试耗尽），不必等满超时
            if self._thread is not None and not self._thread.is_alive():
                break
            time.sleep(0.05)

        self.stop()
        raise RuntimeError(
            t("err.asr_connect_failed", provider="Deepgram", detail=self._last_error or "")
        )

    def feed(self, pcm: bytes) -> None:
        if self._closed or not pcm:
            return
        app = self._app
        if app is None or not self._ready.is_set():
            # 连接还没建立（或正在重连），直接丢弃，不阻塞采集线程
            self._dropped += 1
            return
        try:
            with self._send_lock:
                app.send(pcm, opcode=ABNF.OPCODE_BINARY)
        except Exception:
            # 断线交给重连逻辑处理，不在这里刷错误
            self._ready.clear()

    def stop(self) -> None:
        self._closed = True
        self._ready.clear()
        app = self._app
        if app is not None:
            try:
                app.close()
            except Exception:
                pass
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        self._thread = None

    # ---- 连接线程 ----
    def _run(self) -> None:
        failures = 0
        while not self._closed:
            url = self._url()
            app = WebSocketApp(
                url,
                header=self._headers(),
                on_open=self._on_open,
                on_message=self._on_message,
                on_error=self._on_error_cb,
                on_close=self._on_close,
            )
            self._app = app
            try:
                app.run_forever(ping_interval=10, ping_timeout=5)
            except Exception as exc:  # pragma: no cover - 网络异常
                self._remember(f"{type(exc).__name__}: {exc}")
            self._ready.clear()
            self._app = None
            if self._closed or self._fatal:
                break
            failures = 0 if self._started else failures + 1
            if failures >= _MAX_FAILURES:
                self._fail(t("err.asr_connect_failed", provider="Deepgram", detail=self._last_error))
                break
            time.sleep(1.0)

    # ---- 回调 ----
    def _on_open(self, _ws) -> None:
        self._committed = ""
        self._ready.set()

    def _on_close(self, _ws, *_args) -> None:
        self._ready.clear()

    def _on_error_cb(self, _ws, error) -> None:
        self._remember(str(error))
        # key 错、余额不足、模型无权限：重连一百次也一样，直接收摊
        if WebSocketBadStatusException and isinstance(error, WebSocketBadStatusException):
            if getattr(error, "status_code", 0) in (401, 403, 404):
                self._fatal = True

    def _remember(self, message: str) -> None:
        self._last_error = message
        if self._started:
            self._fail(message)

    def _fail(self, message: str) -> None:
        try:
            self._on_error(message)
        except Exception:
            pass

    def _on_message(self, _ws, message: str) -> None:
        try:
            data = json.loads(message)
        except Exception:
            return
        if not isinstance(data, dict) or data.get("type") != "Results":
            return

        channel = data.get("channel") or {}
        alternatives = channel.get("alternatives") or []
        transcript = ""
        if alternatives:
            transcript = (alternatives[0].get("transcript") or "").strip()

        is_final = bool(data.get("is_final"))
        speech_final = bool(data.get("speech_final"))

        if is_final:
            if transcript:
                self._committed = _join(self._committed, transcript)
            if speech_final:
                sentence = self._committed.strip()
                self._committed = ""
                if sentence:
                    self._emit(sentence, True)
            elif self._committed:
                self._emit(self._committed, False)
            return

        if not transcript:
            return
        self._emit(_join(self._committed, transcript), False)

    def _emit(self, text: str, ended: bool) -> None:
        if not text:
            return
        try:
            self._on_text(text, ended)
        except Exception:
            pass
