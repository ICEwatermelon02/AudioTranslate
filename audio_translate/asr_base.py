"""ASR 服务商抽象层。

每家识别服务的连接方式都不一样，但对外只暴露三个方法：

    start()  建立连接
    feed(pcm)  送 16kHz / 16bit / 单声道 PCM 帧
    stop()   关闭连接

识别结果通过 on_text(text, ended) 回调抛出：ended=True 表示这一句说完了。
换厂商只需要在 PROVIDERS 里加一个模块，pipeline 和 UI 都不用动。
"""

from __future__ import annotations

from typing import Callable, Protocol

from .config import AppConfig
from .i18n import t

OnText = Callable[[str, bool], None]
OnError = Callable[[str], None]


class ASRProvider(Protocol):
    def start(self) -> None: ...

    def feed(self, pcm: bytes) -> None: ...

    def stop(self) -> None: ...


def create_asr(cfg: AppConfig, on_text: OnText, on_error: OnError) -> ASRProvider:
    """按配置创建识别器。缺 key 或依赖时抛 RuntimeError，由上层提示用户。"""
    provider = (cfg.asr_provider or "dashscope").lower()

    if provider == "deepgram":
        from .asr_deepgram import DeepgramASR

        return DeepgramASR(
            api_key=cfg.deepgram_api_key,
            language=cfg.deepgram_language(),
            model=cfg.deepgram_model,
            base_url=cfg.deepgram_base_url,
            on_text=on_text,
            on_error=on_error,
        )

    if provider != "dashscope":
        raise RuntimeError(t("err.unknown_provider", provider=provider))

    from .asr_dashscope import DashScopeASR

    return DashScopeASR(
        api_key=cfg.dashscope_api_key,
        language_hints=cfg.language_hints(),
        on_text=on_text,
        on_error=on_error,
    )
