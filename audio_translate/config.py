from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path


APP_DIR = Path(os.getenv("APPDATA", str(Path.home()))) / "AudioTranslate"
CONFIG_PATH = APP_DIR / "config.json"

# 翻译服务预设：全部是 OpenAI 兼容端点，换厂商只影响 base_url + model
TRANSLATE_PRESETS: dict[str, tuple[str, str]] = {
    "deepseek": ("https://api.deepseek.com", "deepseek-chat"),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "moonshot": ("https://api.moonshot.cn/v1", "moonshot-v1-8k"),
    "qwen": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus"),
    "gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai/",
        "gemini-2.5-flash",
    ),
}

# 识别服务商：dashscope（阿里云百炼）/ deepgram
ASR_PROVIDERS = ("dashscope", "deepgram")

# 支持的语言：code -> (界面显示名（用各自母语，避免依赖界面语言）, 提示词里的英文名)
# 顺序即下拉框顺序，中英放最前面，因为这是主要用法。
LANGUAGES: dict[str, tuple[str, str]] = {
    "zh": ("简体中文", "Simplified Chinese"),
    "en": ("English", "English"),
    "ja": ("日本語", "Japanese"),
    "ko": ("한국어", "Korean"),
    "es": ("Español", "Spanish"),
    "fr": ("Français", "French"),
    "de": ("Deutsch", "German"),
    "ru": ("Русский", "Russian"),
    "pt": ("Português", "Portuguese"),
}

# 「自动」只覆盖中英：两家识别服务在自动模式下都只按中英混合处理。
AUTO_HINTS = ("zh", "en")

# 旧版配置只有一个 source_lang 字段，读档时迁移成 src/dst 两个字段。
_LEGACY_LANG = {"auto": ("auto", "zh"), "en": ("en", "zh"), "zh": ("zh", "en")}


def lang_native(code: str) -> str:
    """界面显示用的语言名。"""
    return LANGUAGES.get(code, (code, code))[0]


def lang_english(code: str) -> str:
    """提示词用的英文语言名，比母语名更不容易被模型误解。"""
    return LANGUAGES.get(code, (code, code))[1]


def load_env_file() -> None:
    """读取项目根目录或当前目录下的 .env，不强制依赖 python-dotenv。"""
    candidates = [Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"]
    for path in candidates:
        if not path.exists():
            continue
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key:
                    os.environ.setdefault(key, value)
        except Exception:
            pass
        break


def guess_translate_preset(base_url: str) -> str:
    """按 base_url 反查预设，认不出就是 custom。"""
    target = (base_url or "").rstrip("/")
    for name, (url, _model) in TRANSLATE_PRESETS.items():
        if target and url.rstrip("/") == target:
            return name
    return "custom"


@dataclass
class AppConfig:
    # 语音识别（ASR）服务商：dashscope / deepgram
    asr_provider: str = "dashscope"
    dashscope_api_key: str = ""
    deepgram_api_key: str = ""
    deepgram_model: str = "nova-3"
    deepgram_base_url: str = "wss://api.deepgram.com/v1/listen"

    # 翻译：任何 OpenAI 兼容端点。字段名沿用 deepseek_* 以兼容旧配置。
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    translate_preset: str = "deepseek"

    # 语言：src_lang 是"听到什么"（auto=自动识别，目前覆盖中/英），
    # dst_lang 是"显示成什么"。分两个字段才能支持 日语→中文 这类组合。
    src_lang: str = "auto"
    dst_lang: str = "zh"

    # 音频
    input_device_index: int = -1  # -1 表示默认回环设备
    capture_mode: str = "continuous"  # continuous（自动断句）/ ptt（按住说话）
    ptt_key: str = "right ctrl"
    mute_hotkey: str = "ctrl+alt+m"

    # 窗口
    window_x: int = 90
    window_y: int = 90
    window_w: int = 520
    window_h: int = 320
    opacity: float = 0.92
    font_size: int = 20
    history_limit: int = 10  # 译文区保留的对照条数，设置里可调
    show_original: bool = True
    # 窗口行为：穿透后鼠标可点穿到下层，锁定后禁止拖动/缩放。
    # 两者都配了热键，避免穿透后连设置都点不开而无法恢复。
    mouse_passthrough: bool = False
    window_locked: bool = False
    passthrough_hotkey: str = "ctrl+alt+t"
    lock_hotkey: str = "ctrl+alt+l"

    @classmethod
    def load(cls) -> "AppConfig":
        load_env_file()
        cfg = cls()
        data: dict = {}
        if CONFIG_PATH.exists():
            try:
                data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                valid = {f.name for f in fields(cls)}
                for key, value in data.items():
                    if key in valid:
                        setattr(cfg, key, value)
            except Exception:
                data = {}

        # 旧配置只有 source_lang 一个字段，迁移成 src_lang / dst_lang
        if "source_lang" in data and "src_lang" not in data and "dst_lang" not in data:
            cfg.src_lang, cfg.dst_lang = _LEGACY_LANG.get(str(data["source_lang"]), ("auto", "zh"))

        if cfg.src_lang != "auto" and cfg.src_lang not in LANGUAGES:
            cfg.src_lang = "auto"
        if cfg.dst_lang not in LANGUAGES:
            cfg.dst_lang = "zh"

        # 预设与 base_url 对不上时自愈，避免改了 URL 却还显示旧预设
        if cfg.translate_preset not in TRANSLATE_PRESETS and cfg.translate_preset != "custom":
            cfg.translate_preset = guess_translate_preset(cfg.deepseek_base_url)
        elif cfg.translate_preset in TRANSLATE_PRESETS:
            preset_url = TRANSLATE_PRESETS[cfg.translate_preset][0]
            if cfg.deepseek_base_url.rstrip("/") != preset_url.rstrip("/"):
                cfg.translate_preset = guess_translate_preset(cfg.deepseek_base_url)

        if cfg.asr_provider not in ASR_PROVIDERS:
            cfg.asr_provider = "dashscope"

        # 环境变量优先级最高，避免把密钥写进文件
        if os.getenv("ASR_PROVIDER"):
            cfg.asr_provider = os.environ["ASR_PROVIDER"].strip().lower()
        # SOURCE_LANG 是旧变量名，SRC_LANG 优先
        for env_name, attr in (("SOURCE_LANG", "src_lang"), ("SRC_LANG", "src_lang"), ("DST_LANG", "dst_lang")):
            value = (os.getenv(env_name) or "").strip().lower()
            if value:
                setattr(cfg, attr, value)
        if cfg.src_lang != "auto" and cfg.src_lang not in LANGUAGES:
            cfg.src_lang = "auto"
        if cfg.dst_lang not in LANGUAGES:
            cfg.dst_lang = "zh"
        if os.getenv("DASHSCOPE_API_KEY"):
            cfg.dashscope_api_key = os.environ["DASHSCOPE_API_KEY"]
        if os.getenv("DEEPGRAM_API_KEY"):
            cfg.deepgram_api_key = os.environ["DEEPGRAM_API_KEY"]
        if os.getenv("DEEPGRAM_MODEL"):
            cfg.deepgram_model = os.environ["DEEPGRAM_MODEL"]
        if os.getenv("DEEPGRAM_BASE_URL"):
            cfg.deepgram_base_url = os.environ["DEEPGRAM_BASE_URL"]
        if os.getenv("DEEPSEEK_API_KEY"):
            cfg.deepseek_api_key = os.environ["DEEPSEEK_API_KEY"]
        if os.getenv("DEEPSEEK_BASE_URL"):
            cfg.deepseek_base_url = os.environ["DEEPSEEK_BASE_URL"]
        if os.getenv("DEEPSEEK_MODEL"):
            cfg.deepseek_model = os.environ["DEEPSEEK_MODEL"]

        try:
            cfg.history_limit = max(1, min(30, int(cfg.history_limit)))
        except (TypeError, ValueError):
            cfg.history_limit = 10
        return cfg

    def save(self) -> None:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ---- 语言参数 ----
    def same_language(self) -> bool:
        """源语言与目标语言相同（自动除外）。"""
        return self.src_lang != "auto" and self.src_lang == self.dst_lang

    def language_hints(self) -> list[str]:
        """DashScope 用的 language_hints。自动只按中英混合处理。"""
        if self.src_lang == "auto":
            return list(AUTO_HINTS)
        return [self.src_lang]

    def deepgram_language(self) -> str:
        """Deepgram 的 language 参数。auto 用 multi（仅 nova-3 支持）。"""
        if self.src_lang == "auto":
            if not (self.deepgram_model or "").startswith("nova-3"):
                return "en"
            return "multi"
        return self.src_lang

    # ---- 校验 ----
    def asr_api_key(self) -> str:
        return self.deepgram_api_key if self.asr_provider == "deepgram" else self.dashscope_api_key
