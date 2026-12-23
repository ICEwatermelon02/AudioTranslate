"""极简 i18n：按系统默认语言在中文 / 英文之间切换界面文字。

只用 Qt 自带的 QLocale 判断系统语言，不引入 gettext。中文系统→中文，
其余一律英文。所有界面文案集中在 STRINGS，key 用点号分层。
"""

from __future__ import annotations

import locale
import os

_lang = "en"

STRINGS: dict[str, dict[str, str]] = {
    # 顶部状态
    "status.starting": {"zh": "连接中", "en": "Connecting"},
    "status.running": {"zh": "识别中", "en": "Listening"},
    "status.stopped": {"zh": "已停止", "en": "Stopped"},
    "status.muted": {"zh": "已静音", "en": "Muted"},
    "status.error": {"zh": "出错", "en": "Error"},
    # 按钮
    "btn.start": {"zh": "开始", "en": "Start"},
    "btn.stop": {"zh": "停止", "en": "Stop"},
    "btn.muted": {"zh": "已静音", "en": "Muted"},
    "btn.settings": {"zh": "设置", "en": "Settings"},
    "btn.cancel": {"zh": "取消", "en": "Cancel"},
    "btn.save": {"zh": "保存", "en": "Save"},
    # 底部提示
    "hint.menu": {
        "zh": "{mute} 静音 · {passthrough} 穿透 · {lock} 锁定",
        "en": "{mute} mute · {passthrough} pass-through · {lock} lock",
    },
    # 右键菜单
    "menu.toggle": {"zh": "开始 / 停止", "en": "Start / Stop"},
    "menu.mute": {"zh": "静音切换", "en": "Toggle mute"},
    "menu.settings": {"zh": "设置", "en": "Settings"},
    "menu.passthrough": {"zh": "鼠标穿透：{state}", "en": "Click-through: {state}"},
    "menu.lock": {"zh": "窗口锁定：{state}", "en": "Lock window: {state}"},
    "state.on": {"zh": "开", "en": "On"},
    "state.off": {"zh": "关", "en": "Off"},
    "menu.quit": {"zh": "退出", "en": "Quit"},
    # 语言方向（标题栏）
    "dir.pair": {"zh": "{src} → {dst}", "en": "{src} → {dst}"},
    # 设置对话框
    "dialog.title": {"zh": "设置", "en": "Settings"},
    "tab.general": {"zh": "常规", "en": "General"},
    "tab.api": {"zh": "API 配置", "en": "API setup"},
    "tab.help": {"zh": "帮助", "en": "Help"},
    "tab.other": {"zh": "其他", "en": "Other"},
    "device.default": {
        "zh": "默认回环设备（跟随系统输出）",
        "en": "Default loopback (follows system output)",
    },
    "device.enum_error": {
        "zh": "（无法枚举设备：{err}）",
        "en": "Cannot list devices: {err}",
    },
    "lang.auto": {
        "zh": "自动识别（中 / 英）",
        "en": "Auto detect (ZH / EN)",
    },
    "lang.auto_short": {"zh": "自动", "en": "Auto"},
    "tip.swap": {
        "zh": "对调源语言与目标语言",
        "en": "Swap source and target language",
    },
    "mode.auto": {
        "zh": "自动（服务端静音断句）",
        "en": "Auto (server-side silence split)",
    },
    "mode.ptt": {"zh": "按住快捷键说话（PTT）", "en": "Push-to-talk (PTT)"},
    # 表单标签（两行：名称 + 说明）
    "label.device": {"zh": "音频设备\n抓取哪路声音", "en": "Audio source\nWhich audio to capture"},
    "label.lang": {
        "zh": "语言方向\n听到什么 → 显示成什么",
        "en": "Direction\nSpoken → shown",
    },
    "label.mode": {"zh": "分段模式\n何时切分一句话", "en": "Segmentation\nWhen to split a sentence"},
    "label.ptt": {"zh": "PTT 按键\n按住送音频的键（仅PTT）", "en": "PTT key\nHold to send audio (PTT only)"},
    "label.mute": {"zh": "静音热键\n临时掐断识别", "en": "Mute hotkey\nTemporarily stop recognition"},
    "label.font": {"zh": "字号\n字幕文字大小", "en": "Font size\nSubtitle text size"},
    "label.history": {
        "zh": "字幕缓存\n保留几条对照（1-30）",
        "en": "History limit\nEntries to keep (1-30)",
    },
    "label.opacity": {"zh": "不透明度\n窗口透明程度", "en": "Opacity\nWindow transparency"},
    "label.show_orig": {
        "zh": "显示原文\n上方是否显示识别文本",
        "en": "Show source\nShow recognized text above",
    },
    "label.passthrough": {
        "zh": "鼠标穿透\n开启后鼠标可点穿字幕窗，游戏/办公不挡操作（用热键恢复）",
        "en": "Click-through\nLet mouse pass through the subtitle window (use hotkey to restore)",
    },
    "label.lock": {
        "zh": "窗口锁定\n禁止拖动和缩放，防止误触改变位置",
        "en": "Lock window\nDisable move and resize to prevent accidental changes",
    },
    "label.passthrough_hotkey": {
        "zh": "穿透热键\n切换鼠标穿透的按键",
        "en": "Click-through hotkey\nKey to toggle mouse passthrough",
    },
    "label.lock_hotkey": {
        "zh": "锁定热键\n切换窗口锁定的按键",
        "en": "Lock hotkey\nKey to toggle window lock",
    },
    "label.dashscope": {
        "zh": "DashScope Key\n阿里云语音识别密钥",
        "en": "DashScope Key\nAlibaba Cloud ASR key",
    },
    "label.deepgram": {
        "zh": "Deepgram Key\nDeepgram 语音识别密钥",
        "en": "Deepgram Key\nDeepgram ASR key",
    },
    "label.asr": {
        "zh": "识别服务\n语音转文字用哪家",
        "en": "ASR provider\nWhich service transcribes audio",
    },
    "label.asr_model": {
        "zh": "识别模型\n留空用默认",
        "en": "ASR model\nLeave blank for default",
    },
    "label.translate": {
        "zh": "翻译服务\nOpenAI 兼容端点",
        "en": "Translator\nOpenAI-compatible endpoint",
    },
    "label.translate_key": {
        "zh": "翻译 Key\n所选翻译服务的密钥",
        "en": "Translator key\nKey for the selected service",
    },
    "label.translate_base": {
        "zh": "接口地址\nOpenAI 兼容 base_url",
        "en": "Base URL\nOpenAI-compatible base_url",
    },
    "label.translate_model": {
        "zh": "翻译模型\n如 deepseek-chat",
        "en": "Model\ne.g. deepseek-chat",
    },
    "asr.dashscope": {
        "zh": "阿里云百炼（DashScope）· 国内快、便宜",
        "en": "Alibaba Cloud DashScope · cheap, fast in China",
    },
    "asr.deepgram": {
        "zh": "Deepgram · 海外快、送 $200",
        "en": "Deepgram · fast abroad, $200 free credit",
    },
    "preset.deepseek": {"zh": "DeepSeek（便宜）", "en": "DeepSeek (cheap)"},
    "preset.openai": {"zh": "OpenAI 官方", "en": "OpenAI"},
    "preset.moonshot": {"zh": "Moonshot（月之暗面）", "en": "Moonshot"},
    "preset.qwen": {"zh": "通义千问（阿里兼容模式）", "en": "Qwen (Alibaba compatible mode)"},
    "preset.gemini": {"zh": "Gemini（日韩翻译最佳）", "en": "Gemini (best for JP/KR)"},
    "preset.custom": {"zh": "自定义（手填地址与模型）", "en": "Custom (set URL and model)"},
    "note.apikey": {
        "zh": "API Key 仅保存在本机：%APPDATA%\\AudioTranslate\\config.json",
        "en": "API keys are stored locally: %APPDATA%\\AudioTranslate\\config.json",
    },
    "note.provider": {
        "zh": "识别与翻译可分别选服务商，按需选择即可。",
        "en": "ASR and translation can use different vendors — pick whatever suits your case.",
    },
    # 帮助页
    "help.title": {"zh": "怎么使用", "en": "How to use"},
    "help.body": {
        "zh": (
            "1. 先在「API 配置」里填好识别与翻译的 Key，保存。\n"
            "2. 点主窗口的「开始」，小窗会显示原文与译文。\n"
            "3. 看外语视频时，在「常规」把源语言选成视频的语言（如日本語）。\n"
            "4. 拖动标题栏移动窗口，拖右下角斜纹缩放。\n\n"
            "快捷键\n"
            "  静音热键（默认 Ctrl+Alt+M）：临时掐断识别\n"
            "  穿透热键（默认 Ctrl+Alt+T）：鼠标点穿字幕窗\n"
            "  锁定热键（默认 Ctrl+Alt+L）：锁住窗口防误触\n"
            "  按住 PTT 键（默认右 Ctrl）：按住才送音频\n\n"
            "注意\n"
            "  鼠标穿透后窗口无法点击，只能用穿透热键恢复。\n"
            "  锁定时右下角缩放手柄也会失效，解锁后恢复。\n\n"
            "详细说明请看随附的《请阅读这个.txt》。"
        ),
        "en": (
            "1. Fill in the ASR and translation keys under \"API setup\", then save.\n"
            "2. Click \"Start\" on the main window; original and translated text appear.\n"
            "3. For foreign videos, set the source language to the video's language (e.g. 日本語).\n"
            "4. Drag the title bar to move; drag the bottom-right grip to resize.\n\n"
            "Hotkeys\n"
            "  Mute (default Ctrl+Alt+M): pause recognition temporarily\n"
            "  Click-through (default Ctrl+Alt+T): let clicks pass through the window\n"
            "  Lock (default Ctrl+Alt+L): lock the window in place\n"
            "  PTT key (default Right Ctrl): hold to send audio\n\n"
            "Notes\n"
            "  While click-through is on, the window cannot be clicked - use its hotkey to restore.\n"
            "  While locked, the resize grip is disabled until unlocked.\n\n"
            'For full details, see the bundled "Please Read This.txt".'
        ),
    },
    "other.title": {"zh": "其他", "en": "Other"},
    "other.about": {
        "zh": (
            "<b>AudioTranslate · 实时音频翻译字幕</b><br><br>"
            "该程序免费开源，如果你是从第三方购买获得，请立刻退款。<br>"
            'GitHub 仓库：<a href="https://github.com/ICEwatermelon02/AudioTranslate">'
            "https://github.com/ICEwatermelon02/AudioTranslate</a><br><br>"
            "本程序代码由 AI（腾讯混元 Hy）生成，配置保存在 "
            "%APPDATA%\\AudioTranslate\\config.json。"
        ),
        "en": (
            "<b>AudioTranslate · Real-time audio translation subtitles</b><br><br>"
            "This program is free and open source. If you bought it from a third party, "
            "request a refund immediately.<br>"
            'GitHub repo: <a href="https://github.com/ICEwatermelon02/AudioTranslate">'
            "https://github.com/ICEwatermelon02/AudioTranslate</a><br><br>"
            "Code generated by AI (Tencent Hunyuan Hy). "
            "Settings are stored in %APPDATA%\\AudioTranslate\\config.json."
        ),
    },
    # 字幕区
    "sub.translating": {"zh": "翻译中…", "en": "Translating…"},
    "sub.error_prefix": {"zh": "出错：", "en": "Error: "},
    # 启动期提示
    "dep.title": {"zh": "缺少依赖", "en": "Missing dependencies"},
    "dep.msg": {
        "zh": "缺少依赖，请先在项目目录运行：\n\n    pip install -r requirements.txt\n\n缺少：",
        "en": "Missing dependencies. Run in the project directory:\n\n"
        "    pip install -r requirements.txt\n\nMissing: ",
    },
    "dep.hint_title": {"zh": "还差一步", "en": "One more step"},
    "dep.hint_msg": {
        "zh": "还没有配置 API Key。\n\n点击窗口上的“设置”，选好识别服务与翻译服务，填入对应的 Key，然后保存。",
        "en": 'API keys are not configured.\n\nClick "Settings", pick your ASR and '
        "translation providers, fill in their keys, then save.",
    },
    "err.start_failed": {"zh": "启动失败", "en": "Failed to start"},
    "err.missing_dashscope": {
        "zh": "缺少 DASHSCOPE_API_KEY，请在设置或 .env 中填写。",
        "en": "DASHSCOPE_API_KEY is missing. Fill it in Settings or .env.",
    },
    "err.missing_deepseek": {
        "zh": "缺少 DEEPSEEK_API_KEY，请在设置或 .env 中填写。",
        "en": "DEEPSEEK_API_KEY is missing. Fill it in Settings or .env.",
    },
    "err.missing_translate": {
        "zh": "缺少翻译服务的 API Key，请在设置或 .env 中填写。",
        "en": "Translation API key is missing. Fill it in Settings or .env.",
    },
    "err.missing_deepgram": {
        "zh": "缺少 DEEPGRAM_API_KEY，请在设置或 .env 中填写。",
        "en": "DEEPGRAM_API_KEY is missing. Fill it in Settings or .env.",
    },
    "err.unknown_provider": {
        "zh": "未知的识别服务：{provider}",
        "en": "Unknown ASR provider: {provider}",
    },
    "err.same_lang": {
        "zh": "源语言和目标语言不能相同，请在设置里换一个目标语言。",
        "en": "Source and target language are the same. Pick a different target in Settings.",
    },
    "err.asr_connect_failed": {
        "zh": "{provider} 连接失败：{detail}",
        "en": "{provider} connection failed: {detail}",
    },
    "err.capture_failed": {"zh": "音频采集中断：", "en": "Audio capture interrupted: "},
    "err.translate_failed": {"zh": "翻译失败：", "en": "Translation failed: "},
    "err.asr_send_failed": {"zh": "识别发送失败：", "en": "Failed to send audio for recognition: "},
    "device.fallback_name": {"zh": "设备 {index}", "en": "Device {index}"},
    "err.mute_hotkey": {
        "zh": "静音热键注册失败：",
        "en": "Failed to register mute hotkey: ",
    },
    "err.ptt_hotkey": {
        "zh": "PTT 热键注册失败：",
        "en": "Failed to register PTT hotkey: ",
    },
    "err.passthrough_hotkey": {
        "zh": "穿透热键注册失败：",
        "en": "Failed to register click-through hotkey: ",
    },
    "err.lock_hotkey": {
        "zh": "锁定热键注册失败：",
        "en": "Failed to register lock hotkey: ",
    },
}


def detect_system_language() -> str:
    """系统语言是中文 → zh，其他一律 en。

    优先用 Qt 的 QLocale（最准确，跟随 Windows 显示语言）；PySide6 不可用时
    退回 Python 的 locale / 环境变量，保证依赖缺失时提示框也能选对语言。
    """
    try:
        from PySide6.QtCore import QLocale

        if QLocale.system().language() == QLocale.Language.Chinese:
            return "zh"
        return "en"
    except Exception:
        pass

    for hint in (
        os.environ.get("LANG", ""),
        os.environ.get("LC_ALL", ""),
        os.environ.get("LANGUAGE", ""),
    ):
        if hint.lower().startswith("zh"):
            return "zh"
    try:
        code = locale.getlocale()[0] or ""
        if code.lower().startswith("zh"):
            return "zh"
    except Exception:
        pass
    return "en"


def init() -> str:
    """在创建 QApplication 之后尽早调用，锁定界面语言。"""
    global _lang
    _lang = detect_system_language()
    return _lang


def language() -> str:
    return _lang


def t(key: str, **kwargs) -> str:
    entry = STRINGS.get(key)
    if not entry:
        return key
    text = entry.get(_lang) or entry.get("en") or entry.get("zh") or key
    if kwargs:
        try:
            text = text.format(**kwargs)
        except Exception:
            pass
    return text
