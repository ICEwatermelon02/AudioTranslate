# 实时音频翻译字幕

Windows 桌面端实时字幕工具：抓取系统播放的声音 → 实时语音识别 → LLM 翻译 → 显示在屏幕最上层的置顶小窗。源语言和目标语言独立可选（中 / 英 / 日 / 韩 / 西 / 法 / 德 / 俄 / 葡），既可用于网络电话的双向交流，也能单独给无字幕视频（生肉）生成实时字幕。

## 下载现成版本（不用装 Python）

到本仓库 [Releases](https://github.com/ICEwatermelon02/AudioTranslate/releases) 页面下载最新的 `AudioTranslate-win64.zip`，解压后双击 `AudioTranslate.exe` 即可。需要自备 API Key，注册步骤见压缩包里的《请阅读这个.txt》或《Please Read This.txt》。

下面是给想从源码运行或自己打包的人看的。

## 工作方式

```
系统输出音频 (WASAPI 回环)
        |
        v
语音识别（可选：阿里云 DashScope / Deepgram）
        |
        v
翻译（任何 OpenAI 兼容端点：DeepSeek / OpenAI / Moonshot / 通义 / Gemini / 本地 Ollama）
        |
        v
PySide6 置顶无边框小窗
```

- 识别：可切换服务商，默认阿里云百炼 `paraformer-realtime-v2`（国内便宜），也可选 Deepgram（海外更快，送 $200 额度）。按所在地区和手上的 Key 挑即可。
- 翻译：走 OpenAI 兼容协议，换厂商只改 `base_url` + `model` 两项，设置界面里选预设即可。流式输出，保留最近 8 句上下文，术语和人名不漂移。日韩翻译推荐 Gemini Flash（DeepSeek 中英最强，日韩是第二梯队）。
- 字幕缓存：译文区保留条数在设置里可调（1–30，默认 10），超出自动淘汰最旧的。
- 语言：**源语言与目标语言分开选**，互不影响。可选 `简体中文 / English / 日本語 / 한국어 / Español / Français / Deutsch / Русский / Português`，例如「日本語 → 简体中文」就能给没字幕的日剧、韩综当日语/韩语字幕用。中间那个 ⇄ 按钮一键对调。
- 抓音：`PyAudioWPatch` 的 WASAPI 回环，抓的是「送给输出设备的音频」，戴耳机同样有效。

## 安装

需要 Python 3.10–3.13（依赖已在 3.13 解析通过；`PyAudioWPatch` 需 0.2.12.9+，已写进 requirements）。

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 配置 Key

两种方式，任选其一：

1. 复制 `.env.example` 为 `.env`，填入 Key。
2. 直接启动后点「设置」，在弹窗里选服务商、填 Key，保存到 `%APPDATA%\AudioTranslate\config.json`。

只需要两类 Key：**一个识别服务的** + **一个翻译服务的**。

### 识别（二选一）

| 服务商 | Key | 适用 | 说明 |
|---|---|---|---|
| 阿里云百炼 | `DASHSCOPE_API_KEY` | 国内 | 便宜（约 0.86 元/音频小时），需实名 + 中国手机号，仅华北2（北京）地域 |
| Deepgram | `DEEPGRAM_API_KEY` | 海外 | 英文识别强，新账号送 $200（约 400+ 小时），国际信用卡即可注册 |

模型：DashScope 固定 `paraformer-realtime-v2`；Deepgram 默认 `nova-3`，日/韩识别也是 `nova-3` 最强。

> Deepgram 选 `自动` 时用 `language=multi`，只有 `nova-3` 支持；`nova-2` 会被强制按英文识别，别为了日韩降级到它。
> 显式选 `日本語` / `한국어` 时程序把语言码原样作为 `language` 参数发过去；万一报 `language not supported`，换阿里云识别即可（DashScope 已验证接受 `ja` / `ko` 提示词）。

### 翻译（任何 OpenAI 兼容端点）

| 预设 | base_url | 默认模型 |
|---|---|---|
| DeepSeek | `https://api.deepseek.com` | `deepseek-chat` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| Moonshot | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| 通义（兼容模式） | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| Gemini（日韩最佳） | `https://generativelanguage.googleapis.com/v1beta/openai/` | `gemini-2.5-flash` |
| 自定义 | 手填 | 手填（如本地 Ollama：`http://localhost:11434/v1`） |

Gemini 的 Key 在 [Google AI Studio](https://aistudio.google.com/apikey) 免费生成，有免费额度；选预设后只填 Key 即可，地址和模型会自动带出。

`DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` / `DEEPSEEK_MODEL` 这三个环境变量是通用的，字段名沿用了 `deepseek_` 前缀，但填任何 OpenAI 兼容服务的值都能用。

## 运行

```bat
python -m audio_translate.main
```

或双击 `run.bat`。

## 使用

1. 通话前先点「设置」，选对 **音频设备**：
   - 「默认回环设备」= 抓当前系统默认输出。最简单。
   - 列表里的具体设备 = 指定某块声卡 / 虚拟声卡的输出。
2. 选 **语言方向**（左边＝听到的语言，右边＝显示的语言）：
   - 你听英文、要看中文 → 左 `自动`，右 `简体中文`。
   - 听中文、要看英文 → 左 `自动`（或 `简体中文`），右 `English`。
   - 日剧 / 韩综生肉 → 左 `日本語` / `한국어`，右 `简体中文`。
   - 中间的 `⇄` 一键对调两边。
   - `自动` 只覆盖中英混合；其他语言请显式选源语言，识别准确率会高很多。
3. 点「开始」。有声音时小窗上方显示原文，下方滚动显示译文。
4. 字幕缓存条数在「设置」里调（1–30，默认 10），超出自动淘汰最旧的。
5. `Ctrl+Alt+M` 静音 / 恢复。窗口可拖动、可拖右下角缩放，位置和大小自动记忆。

### 看无字幕视频（生肉）

源语言选视频本身的语言（如 `日本語`），目标语言选 `简体中文`，播放后点「开始」，字幕跟着画面滚。

- 播放器别用独占全屏，否则置顶窗口会被盖住；改成窗口化、或无边框全屏（`Alt+Enter` 切换）即可。
- 剧集专有名词多，识别错一个字会被翻译放大。介意就在 `translator_deepseek.py` 的 `system_prompt()` 末尾补一句术语表。


## 隐私与隔离（重要）

WASAPI 回环抓的是**整个系统输出**，不是某一个软件。后台音乐、通知音都会被识别。三种处理方式，按干净程度排序：

1. **最干净：虚拟声卡单独路由。** 装 VB-CABLE，把通话软件的输出设备设为 `CABLE Input`，本程序在「音频设备」里选 `CABLE Output` 的回环。这样只有通话声音进入识别。
2. **较干净：耳机 + 关掉其他声音。** 戴耳机，通话时别放音乐、关通知。
3. **兜底：设置里选具体的输出设备**，至少避免抓到别的声卡。

另外：让对方知道你开了实时翻译字幕。别偷偷录别人通话。

## PTT（按住说话）模式

默认是「自动（服务端静音断句）」，不需要按键，说话人一停顿就出一句，延迟最低。

如果环境噪音大、误识别多，可在设置里切到「按住快捷键说话」：只有按住 `right ctrl`（可改）时才送音频，松开后把尾巴发完。缺点是你得在说话人开口时按下去，会丢开头一小截，且全程按着很累 —— 所以只建议作为降噪备选，不建议当主力。

## 已知限制

- **延迟约 1–2 秒**（说完一句到译文出现）。够理解，不适合逐字同步字幕。
- 电话音频有压缩和回声，识别错误率高于干净录音；专有名词建议在翻译提示里补术语表。
- 首句可能因为连接建立稍慢，属正常。
- 全局热键在目标程序以管理员权限运行时可能失效；把本程序也用管理员权限启动即可。
- 未做离线模式：识别和翻译都依赖云端 API，断网不可用。

## 目录

```
audio_translate/
  config.py              配置读写 + 服务商预设（%APPDATA%\AudioTranslate\config.json）
  i18n.py                界面文案（跟随系统语言中/英切换）
  bridge.py              Qt 信号桥，后台线程 → UI
  audio_capture.py       WASAPI 回环采集 + 重采样到 16kHz 单声道
  segmenter.py           送流闸门：连续模式 / PTT 模式 / 静音
  asr_base.py            识别服务商抽象 + 工厂（加新厂商只动这里）
  asr_dashscope.py       阿里云实时语音识别
  asr_deepgram.py        Deepgram 实时识别（WebSocket streaming）
  translator_deepseek.py OpenAI 兼容流式翻译
  pipeline.py            采集 → 识别 → 翻译 编排
  ui.py                  置顶无边框可缩放窗口 + 设置弹窗
  main.py                入口与控制器（热键、启停）
```

## 打包免安装版（发给别人用）

```bat
pip install pyinstaller
python -m PyInstaller --noconfirm --clean --windowed --name AudioTranslate ^
  --paths . --collect-submodules dashscope --collect-all pyaudiowpatch launch.py
```

产物在 `dist\AudioTranslate\`，整个文件夹一起发出去，使用者双击 `AudioTranslate.exe`，不需要装 Python。

`launch.py` 只是 PyInstaller 入口：`audio_translate` 内部用相对导入，直接打包 `main.py` 会失败。

**分发前务必检查**：不要带上 `.env`，也不要带上 `%APPDATA%\AudioTranslate\config.json`，里面是你的 API Key。

## 加一家新的识别服务

1. 在 `asr_dashscope.py` 旁边照样子写一个类，只要实现 `start()` / `feed(pcm)` / `stop()`，识别出文字时调 `on_text(text, ended)`，`ended=True` 表示一句说完了。
2. `asr_base.py` 的 `create_asr()` 里加一个分支。
3. 设置界面的下拉框会自动读到新项（`config.ASR_PROVIDERS` 同步改一下）。

翻译层不用管：只要是 OpenAI 兼容协议，填 base_url 和 model 就行，代码为零。
