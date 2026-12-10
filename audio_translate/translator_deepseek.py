from __future__ import annotations

from typing import Callable

from openai import OpenAI

from .config import lang_english, lang_native
from .i18n import t

_RULES = (
    "只输出译文本身，不要解释、不要加引号、不要保留原句，也不要标注语言名。"
    "人名、地名、数字、专业术语必须准确；语气保持口语化，符合目标语言的表达习惯。"
    "如果这句话已经是目标语言，就原样输出，不要翻译成别的语言。"
)


def system_prompt(src_lang: str, dst_lang: str) -> str:
    """按源/目标语言拼提示词。语言名同时给母语写法和英文名，模型更不容易搞错。"""
    dst_name = f"{lang_native(dst_lang)}（{lang_english(dst_lang)}）"
    if src_lang == "auto":
        head = f"你是一名专业口译员。自动判断用户输入的语言，翻译成{dst_name}。"
    else:
        src_name = f"{lang_native(src_lang)}（{lang_english(src_lang)}）"
        head = f"你是一名专业口译员。把用户提供的{src_name}口语内容翻译成{dst_name}。"
    return head + _RULES


class Translator:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        src_lang: str = "auto",
        dst_lang: str = "zh",
        history_size: int = 8,
    ):
        if not api_key:
            raise RuntimeError(t("err.missing_translate"))
        self._client = OpenAI(api_key=api_key, base_url=base_url, timeout=30.0)
        self._model = model
        self._system = system_prompt(src_lang, dst_lang)
        self._history: list[tuple[str, str]] = []
        self._history_size = max(0, history_size)

    def _messages(self, text: str) -> list[dict]:
        messages: list[dict] = [{"role": "system", "content": self._system}]
        for src, dst in self._history[-self._history_size :] if self._history_size else []:
            messages.append({"role": "user", "content": src})
            messages.append({"role": "assistant", "content": dst})
        messages.append({"role": "user", "content": text})
        return messages

    def translate(
        self,
        text: str,
        on_token: Callable[[str], None],
        on_done: Callable[[str], None],
        on_error: Callable[[str], None],
    ) -> None:
        text = (text or "").strip()
        if not text:
            return
        try:
            stream = self._client.chat.completions.create(
                model=self._model,
                messages=self._messages(text),
                stream=True,
                temperature=0.2,
            )
            pieces: list[str] = []
            for chunk in stream:
                choices = getattr(chunk, "choices", None)
                if not choices:
                    continue
                delta = getattr(choices[0], "delta", None)
                piece = getattr(delta, "content", None) if delta is not None else None
                if piece:
                    pieces.append(piece)
                    on_token(piece)

            full = "".join(pieces).strip()
            if self._history_size:
                self._history.append((text, full))
                if len(self._history) > self._history_size:
                    self._history = self._history[-self._history_size :]
            on_done(full)
        except Exception as exc:
            on_error(str(exc))
