from __future__ import annotations

import threading
from typing import Callable

import dashscope

from .i18n import t

try:  # 1.x 与 2.x 的导入路径不同
    from dashscope.audio.asr import Recognition, RecognitionCallback
except Exception:  # pragma: no cover
    from dashscope.legacy_1x.audio.asr import Recognition, RecognitionCallback

ASR_MODEL = "paraformer-realtime-v2"


class _Callback(RecognitionCallback):
    def __init__(self, on_text: Callable[[str, bool], None], on_error: Callable[[str], None]):
        self._on_text = on_text
        self._on_error = on_error

    def on_open(self) -> None:  # pragma: no cover - SDK 回调
        pass

    def on_close(self) -> None:  # pragma: no cover
        pass

    def on_complete(self) -> None:  # pragma: no cover
        pass

    def on_error(self, result) -> None:  # pragma: no cover
        try:
            self._on_error(str(result))
        except Exception:
            pass

    def on_event(self, result) -> None:
        try:
            sentence = result.get_sentence()
        except Exception:
            return
        if isinstance(sentence, list):
            sentence = sentence[-1] if sentence else None
        if not sentence or not isinstance(sentence, dict):
            return

        text = sentence.get("text")
        if not text or sentence.get("heartbeat"):
            return

        # 2.x 的 legacy 接口把 is_sentence_end 定义成接收 sentence 的静态方法
        ended = bool(sentence.get("sentence_end")) or sentence.get("end_time") is not None
        if not ended:
            fn = getattr(result, "is_sentence_end", None)
            if callable(fn):
                try:
                    ended = bool(fn(sentence))
                except TypeError:
                    try:
                        ended = bool(fn())
                    except Exception:
                        ended = False
                except Exception:
                    ended = False
        try:
            self._on_text(text, ended)
        except Exception:
            pass


class DashScopeASR:
    """阿里云百炼 paraformer-realtime-v2 双向流式识别。"""

    def __init__(
        self,
        api_key: str,
        language_hints: list[str],
        on_text: Callable[[str, bool], None],
        on_error: Callable[[str], None],
    ):
        if not api_key:
            raise RuntimeError(t("err.missing_dashscope"))
        dashscope.api_key = api_key
        self._on_error = on_error
        self._closed = False
        self._lock = threading.Lock()

        cb = _Callback(on_text, on_error)
        common = dict(model=ASR_MODEL, format="pcm", sample_rate=16000, callback=cb)
        try:
            self._rec = Recognition(language_hints=language_hints, **common)
        except TypeError:
            # 老版本 SDK 不接受 language_hints 关键字
            self._rec = Recognition(**common)

    def start(self) -> None:
        self._rec.start()

    def feed(self, pcm: bytes) -> None:
        if self._closed or not pcm:
            return
        try:
            with self._lock:
                self._rec.send_audio_frame(pcm)
        except Exception as exc:  # 连接断开等
            if not self._closed:
                self._on_error(t("err.asr_send_failed") + str(exc))

    def stop(self) -> None:
        self._closed = True
        try:
            self._rec.stop()
        except Exception:
            pass
