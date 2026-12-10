from __future__ import annotations

from collections import deque
from dataclasses import replace

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPalette, QPen, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .audio_capture import list_loopback_devices
from .bridge import Bridge
from .config import LANGUAGES, TRANSLATE_PRESETS, AppConfig, guess_translate_preset, lang_native
from .i18n import t

PANEL_CSS = """
#panel {
  background: rgba(15,18,25,%d);
  border: 1px solid rgba(255,255,255,26);
  border-radius: 14px;
}
QLabel { color: #e9edf5; background: transparent; }
QLabel#dim { color: #8b94a7; }
QLabel#orig { color: #9aa4b8; }
QLabel#hint { color: #6f7889; }
QPushButton {
  color: #cdd5e3; background: rgba(255,255,255,16);
  border: 1px solid rgba(255,255,255,22); border-radius: 8px;
  padding: 4px 10px;
}
QPushButton:hover { background: rgba(255,255,255,34); }
QPushButton:pressed { background: rgba(255,255,255,50); }
QTextEdit { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 2px 0px 2px 0px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,58); border-radius: 4px; min-height: 22px; }
QScrollBar::handle:vertical:hover { background: rgba(255,255,255,110); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""

# 设置对话框是主窗口的子控件，会继承上面的深色 stylesheet。
# 显式套一套浅色主题覆盖，否则浅色文字画在白底上等于隐形。
DIALOG_CSS = """
QDialog { background: #f5f6f8; }
QLabel { color: #1f2430; background: transparent; }
QPushButton {
  color: #1f2430; background: #e8ebf0;
  border: 1px solid #cfd4dd; border-radius: 6px; padding: 5px 14px;
}
QPushButton:hover { background: #dde2ea; }
QComboBox, QLineEdit, QSpinBox {
  background: #ffffff; color: #1f2430;
  border: 1px solid #cfd4dd; border-radius: 6px; padding: 4px 8px;
}
QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled {
  background: #eceff3; color: #98a0ad; border-color: #dfe3ea;
}
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: #eef0f4; width: 10px; margin: 0; border-radius: 5px; }
QScrollBar::handle:vertical { background: #c3c9d4; min-height: 24px; border-radius: 5px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
"""


class LevelMeter(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._v = 0.0
        self.setFixedHeight(4)

    def set_level(self, value: float) -> None:
        self._v = max(0.0, min(1.0, value))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 22))
        painter.drawRoundedRect(self.rect(), 2, 2)
        width = int(self.width() * self._v)
        if width > 0:
            painter.setBrush(QColor("#3ddc97"))
            painter.drawRoundedRect(0, 0, width, self.height(), 2, 2)
        painter.end()


class ResizeGrip(QWidget):
    """右下角可拖拽缩放手柄。QSizeGrip 在无边框半透明窗上几乎抓不住，自绘一个更大更明确的。"""

    def __init__(self, window: "SubtitleWindow"):
        super().__init__(window)
        self._window = window
        self._drag_origin: QPoint | None = None
        self._start_size = window.size()
        self.setFixedSize(20, 20)
        self.setCursor(Qt.CursorShape.SizeFDiagCursor)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = event.globalPosition().toPoint()
            self._start_size = self._window.size()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_origin is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        delta = event.globalPosition().toPoint() - self._drag_origin
        new_w = max(self._window.minimumWidth(), self._start_size.width() + delta.x())
        new_h = max(self._window.minimumHeight(), self._start_size.height() + delta.y())
        self._window.resize(new_w, new_h)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._drag_origin is not None:
            self._drag_origin = None
            self._window.persist_geometry()
        event.accept()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(255, 255, 255, 110), 1.5)
        painter.setPen(pen)
        w, h = self.width(), self.height()
        for i in range(3):
            offset = 5 + i * 5
            painter.drawLine(w - offset, h - 2, w - 2, h - offset)
        painter.end()


class TitleBar(QWidget):
    """无边框窗口的拖拽标题栏。"""

    def __init__(self, window: "SubtitleWindow"):
        super().__init__(window)
        self._window = window
        self._drag_offset: QPoint | None = None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._window.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None:
            self._drag_offset = None
            self._window.persist_geometry()
        event.accept()


class SubtitleWindow(QWidget):
    def __init__(self, cfg: AppConfig, bridge: Bridge, on_apply) -> None:
        super().__init__()
        self.cfg = cfg
        self.on_apply = on_apply
        self.controller = None
        self._first_token = False
        self._last_level = 0.0
        self._max_lines = max(1, int(cfg.history_limit or 10))  # 译文区最多保留的对照条数
        self._history: list[tuple[str, str]] = []  # 已完成的 (原文, 译文)
        self._current_source = ""  # 当前正在翻译的原文
        self._current = ""  # 正在流式输出的译文

        self._build()
        self._connect(bridge)
        self._apply_config_visuals()
        self._restore_geometry()

    # ---- 构建 ----
    def _build(self) -> None:
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMinimumSize(360, 220)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.panel = QFrame(self)
        self.panel.setObjectName("panel")
        self.panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer.addWidget(self.panel)

        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(6)

        # 标题栏
        self.titlebar = TitleBar(self)
        bar = QHBoxLayout(self.titlebar)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(8)

        self.dot = QLabel()
        self.dot.setFixedSize(10, 10)
        self.status_lbl = QLabel(t("status.stopped"))
        self.status_lbl.setObjectName("dim")

        self.dir_lbl = QLabel("")
        self.dir_lbl.setObjectName("dim")

        self.btn_power = QPushButton(t("btn.start"))
        self.btn_power.setFixedWidth(64)
        self.btn_settings = QPushButton(t("btn.settings"))
        self.btn_close = QPushButton("✕")
        self.btn_close.setFixedWidth(32)

        bar.addWidget(self.dot)
        bar.addWidget(self.status_lbl)
        bar.addStretch(1)
        bar.addWidget(self.dir_lbl)
        bar.addWidget(self.btn_power)
        bar.addWidget(self.btn_settings)
        bar.addWidget(self.btn_close)
        layout.addWidget(self.titlebar)

        # 原文
        self.orig_lbl = QLabel("")
        self.orig_lbl.setObjectName("orig")
        self.orig_lbl.setWordWrap(True)
        layout.addWidget(self.orig_lbl)

        # 译文
        self.view = QTextEdit()
        self.view.setReadOnly(True)
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.view.viewport().setAutoFillBackground(False)
        layout.addWidget(self.view, 1)

        # 底部
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(8)
        self.level_meter = LevelMeter()
        bottom.addWidget(self.level_meter, 1)
        self.hint_lbl = QLabel(t("hint.menu", hotkey=self.cfg.mute_hotkey.upper()))
        self.hint_lbl.setObjectName("hint")
        bottom.addWidget(self.hint_lbl)
        self.grip = ResizeGrip(self)
        bottom.addWidget(self.grip)
        layout.addLayout(bottom)

        self.btn_power.clicked.connect(self._on_power)
        self.btn_settings.clicked.connect(self.open_settings)
        self.btn_close.clicked.connect(QApplication.quit)

    # ---- 信号 ----
    def _connect(self, bridge: Bridge) -> None:
        bridge.status.connect(self._set_status)
        bridge.level.connect(self._on_level)
        bridge.partial.connect(self._on_partial)
        bridge.final.connect(self._on_final)
        bridge.translation_start.connect(self._on_translation_start)
        bridge.translation_token.connect(self._on_translation_token)
        bridge.translation_done.connect(self._on_translation_done)
        bridge.error.connect(self._on_error)
        bridge.running_changed.connect(self.set_running)
        bridge.muted_changed.connect(self.set_muted)

    def set_controller(self, controller) -> None:
        self.controller = controller

    # ---- 状态 ----
    def set_running(self, running: bool) -> None:
        self.btn_power.setText(t("btn.stop") if running else t("btn.start"))

    def set_muted(self, muted: bool) -> None:
        if muted:
            text = t("btn.muted")
        elif self.controller and self.controller.running:
            text = t("btn.stop")
        else:
            text = t("btn.start")
        self.btn_power.setText(text)

    def _set_status(self, status: str) -> None:
        colors = {
            "starting": "#3b82f6",
            "running": "#3ddc97",
            "stopped": "#6b7280",
            "muted": "#f5a524",
            "error": "#ef4444",
        }
        texts = {k: t(f"status.{k}") for k in colors}
        color = colors.get(status, "#6b7280")
        self.dot.setStyleSheet(f"background:{color};border-radius:5px;")
        self.status_lbl.setText(texts.get(status, status))

    def _on_level(self, value: float) -> None:
        # 把 RMS 粗略映射到 0~1
        self._last_level = min(1.0, value / 3000.0)
        self.level_meter.set_level(self._last_level)

    # ---- 字幕 ----
    def _on_partial(self, text: str) -> None:
        self.orig_lbl.setText(text)

    def _on_final(self, text: str) -> None:
        self.orig_lbl.setText(text)

    def _render_translations(self) -> None:
        """重建译文区：每条译文上方配一行灰色原文，超出上限裁掉最旧的。"""
        # (文本, 颜色, 字号偏移)：已完成为白色译文，进行中为灰色
        blocks: list[tuple[str, str, int]] = []
        for src, dst in self._history:
            blocks.append((f"› {src}", "#7d8799", -4))  # 原文：暗灰小字
            blocks.append((dst, "#ffffff", 0))  # 译文：白色
        if self._current_source or self._current or self._first_token:
            if self._current_source:
                blocks.append((f"› {self._current_source}", "#7d8799", -4))
            blocks.append((self._current or t("sub.translating"), "#9aa4b8", 0))

        self.view.clear()
        cursor = self.view.textCursor()
        base_size = int(self.cfg.font_size)
        for i, (text, color, offset) in enumerate(blocks):
            if i:
                cursor.insertBlock()
            fmt = cursor.charFormat()
            fmt.setForeground(QColor(color))
            fmt.setFontPointSize(max(9, base_size + offset))
            cursor.setCharFormat(fmt)
            cursor.insertText(text)
        self.view.setTextCursor(cursor)
        self.view.moveCursor(QTextCursor.MoveOperation.End)
        self.view.ensureCursorVisible()

    def _on_translation_start(self, text: str) -> None:
        self.orig_lbl.setText(text)
        self._first_token = True
        self._current_source = text
        self._current = ""
        self._render_translations()

    def _on_translation_token(self, token: str) -> None:
        if self._first_token:
            self._first_token = False
        self._current += token
        self._render_translations()

    def _on_translation_done(self, full: str) -> None:
        final = full.strip() if full else self._current.strip()
        if final:
            self._history.append((self._current_source, final))
            if len(self._history) > self._max_lines:
                self._history = self._history[-self._max_lines:]
        self._current_source = ""
        self._current = ""
        self._first_token = False
        self._render_translations()

    def _on_error(self, message: str) -> None:
        self._set_status("error")
        self.orig_lbl.setText(t("sub.error_prefix") + message)

    # ---- 交互 ----
    def _on_power(self) -> None:
        if self.controller is not None:
            self.controller.toggle_running()

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.cfg, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result_cfg is not None:
            self.on_apply(dialog.result_cfg)

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        menu = QMenu(self)
        menu.addAction(t("menu.toggle"), self._on_power)
        menu.addAction(t("menu.mute"), lambda: self.controller and self.controller.toggle_mute())
        menu.addAction(t("menu.settings"), self.open_settings)
        menu.addSeparator()
        menu.addAction(t("menu.quit"), QApplication.quit)
        menu.exec(event.globalPos())

    # ---- 几何 ----
    def _restore_geometry(self) -> None:
        self.setGeometry(self.cfg.window_x, self.cfg.window_y, self.cfg.window_w, self.cfg.window_h)
        screen = QGuiApplication.primaryScreen()
        if screen is not None and not screen.availableGeometry().intersects(self.geometry()):
            geo = screen.availableGeometry()
            self.setGeometry(geo.center().x() - self.cfg.window_w // 2, geo.top() + 60, self.cfg.window_w, self.cfg.window_h)

    def persist_geometry(self) -> None:
        geo = self.geometry()
        self.cfg.window_x, self.cfg.window_y = geo.x(), geo.y()
        self.cfg.window_w, self.cfg.window_h = geo.width(), geo.height()
        try:
            self.cfg.save()
        except Exception:
            pass

    def closeEvent(self, event) -> None:  # noqa: N802
        self.persist_geometry()
        # Tool 窗口 + quitOnLastWindowClosed=False 时，系统关窗不会退出进程。
        # 主窗口一关闭就显式退出，避免留下看不到却还在跑的僵尸进程。
        QApplication.quit()
        super().closeEvent(event)

    # ---- 配置 ----
    def _apply_config_visuals(self) -> None:
        alpha = int(max(0.3, min(1.0, self.cfg.opacity)) * 255)
        self.setStyleSheet(PANEL_CSS % alpha)
        # 字号由 _render_translations 的 charFormat 统一控制，这里只管背景/边框/颜色，
        # 避免 stylesheet 的 font-size 覆盖 charFormat 导致改字号不生效。
        self.view.setStyleSheet("QTextEdit{background:transparent;border:none;color:#ffffff;}")
        palette = self.view.palette()
        palette.setColor(QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
        self.view.setPalette(palette)
        self.view.viewport().setAutoFillBackground(False)
        self.orig_lbl.setFont(QFont("Microsoft YaHei", max(11, self.cfg.font_size - 7)))
        # 缓存条数改小后立即裁掉多余的旧条目，不等新译文进来
        self._max_lines = max(1, int(self.cfg.history_limit or 10))
        if len(self._history) > self._max_lines:
            self._history = self._history[-self._max_lines:]
        # 字号/原文显示开关变化后，立即用新配置重绘译文区
        if hasattr(self, "view"):
            self._render_translations()
        self.orig_lbl.setVisible(self.cfg.show_original)
        src_txt = t("lang.auto_short") if self.cfg.src_lang == "auto" else lang_native(self.cfg.src_lang)
        self.dir_lbl.setText(t("dir.pair", src=src_txt, dst=lang_native(self.cfg.dst_lang)))
        self.hint_lbl.setText(t("hint.menu", hotkey=self.cfg.mute_hotkey.upper()))

    def apply_config(self, cfg: AppConfig) -> None:
        self.cfg = cfg
        self._apply_config_visuals()


class SettingsDialog(QDialog):
    def __init__(self, cfg: AppConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.result_cfg: AppConfig | None = None
        self.setWindowTitle(t("dialog.title"))
        self.setMinimumWidth(580)
        self.setStyleSheet(DIALOG_CSS)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)

        # 设置项已经不少，低分辨率屏会顶出屏幕，套一层滚动区兜底
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        container = QWidget()
        form = QFormLayout(container)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(10)
        scroll.setWidget(container)
        outer.addWidget(scroll, 1)

        self.device_combo = QComboBox()
        self.device_combo.addItem(t("device.default"), -1)
        try:
            for dev in list_loopback_devices():
                mark = "★ " if dev["default"] else ""
                label = f'{mark}{dev["name"]}  ({dev["rate"]}Hz, {dev["channels"]}ch)'
                self.device_combo.addItem(label, dev["index"])
        except Exception as exc:
            self.device_combo.addItem(t("device.enum_error", err=exc), -1)
        self._select_data(self.device_combo, cfg.input_device_index)

        self.src_combo = QComboBox()
        self.src_combo.addItem(t("lang.auto"), "auto")
        for code, (native, _en) in LANGUAGES.items():
            self.src_combo.addItem(native, code)
        self._select_data(self.src_combo, cfg.src_lang)

        self.dst_combo = QComboBox()
        for code, (native, _en) in LANGUAGES.items():
            self.dst_combo.addItem(native, code)
        self._select_data(self.dst_combo, cfg.dst_lang)

        self.swap_btn = QPushButton("⇄")
        self.swap_btn.setFixedWidth(34)
        self.swap_btn.setToolTip(t("tip.swap"))
        self.swap_btn.clicked.connect(self._swap_lang)

        # 设备名可能很长（"扬声器 (Realtek(R) Audio) (48000Hz, 2ch)"），
        # 不限制的话会把整张表单撑宽，这里改成长度上限 + 省略号。
        for combo in (self.device_combo, self.src_combo, self.dst_combo):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)
        # 语言两个框并排占两倍宽度，长度上限收紧一点，避免整行顶出对话框
        self.src_combo.setMinimumContentsLength(8)
        self.dst_combo.setMinimumContentsLength(8)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem(t("mode.auto"), "continuous")
        self.mode_combo.addItem(t("mode.ptt"), "ptt")
        self._select_data(self.mode_combo, cfg.capture_mode)

        self.ptt_edit = QLineEdit(cfg.ptt_key)
        self.mute_edit = QLineEdit(cfg.mute_hotkey)

        self.font_spin = QSpinBox()
        self.font_spin.setRange(12, 40)
        self.font_spin.setValue(int(cfg.font_size))

        self.history_spin = QSpinBox()
        self.history_spin.setRange(1, 30)
        self.history_spin.setValue(int(cfg.history_limit or 10))

        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(40, 100)
        self.opacity_slider.setValue(int(cfg.opacity * 100))

        self.show_orig_check = QCheckBox("")
        self.show_orig_check.setChecked(bool(cfg.show_original))

        # ---- 识别服务商 ----
        self.asr_combo = QComboBox()
        self.asr_combo.addItem(t("asr.dashscope"), "dashscope")
        self.asr_combo.addItem(t("asr.deepgram"), "deepgram")
        self._select_data(self.asr_combo, cfg.asr_provider)

        self.dashscope_edit = QLineEdit(cfg.dashscope_api_key)
        self.dashscope_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.dashscope_edit.setPlaceholderText("sk-...")

        self.deepgram_edit = QLineEdit(cfg.deepgram_api_key)
        self.deepgram_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.deepgram_edit.setPlaceholderText("dg-...")

        self.asr_model_edit = QLineEdit(cfg.deepgram_model)
        self.asr_model_edit.setPlaceholderText("nova-3")

        # ---- 翻译服务商 ----
        self.translate_combo = QComboBox()
        for name in ("deepseek", "openai", "moonshot", "qwen", "gemini", "custom"):
            self.translate_combo.addItem(t(f"preset.{name}"), name)
        self._select_data(self.translate_combo, cfg.translate_preset)

        self.translate_key_edit = QLineEdit(cfg.deepseek_api_key)
        self.translate_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.translate_key_edit.setPlaceholderText("sk-...")

        self.translate_base_edit = QLineEdit(cfg.deepseek_base_url)
        self.translate_model_edit = QLineEdit(cfg.deepseek_model)

        # 源语言 / 目标语言并排，中间一个对调按钮
        lang_box = QWidget()
        lang_row = QHBoxLayout(lang_box)
        lang_row.setContentsMargins(0, 0, 0, 0)
        lang_row.setSpacing(6)
        lang_row.addWidget(self.src_combo, 1)
        lang_row.addWidget(self.swap_btn)
        lang_row.addWidget(self.dst_combo, 1)

        form.addRow(t("label.device"), self.device_combo)
        form.addRow(t("label.lang"), lang_box)
        form.addRow(t("label.mode"), self.mode_combo)
        form.addRow(t("label.ptt"), self.ptt_edit)
        form.addRow(t("label.mute"), self.mute_edit)
        form.addRow(t("label.font"), self.font_spin)
        form.addRow(t("label.history"), self.history_spin)
        form.addRow(t("label.opacity"), self.opacity_slider)
        form.addRow(t("label.show_orig"), self.show_orig_check)

        note = QLabel(t("note.apikey"))
        note.setWordWrap(True)
        form.addRow(note)

        form.addRow(t("label.asr"), self.asr_combo)
        form.addRow(t("label.dashscope"), self.dashscope_edit)
        form.addRow(t("label.deepgram"), self.deepgram_edit)
        form.addRow(t("label.asr_model"), self.asr_model_edit)

        # 只显示当前服务商相关的行，避免一堆灰色禁用的输入框把对话框拉长
        self._dashscope_row = self._row_widgets(form, self.dashscope_edit)
        self._deepgram_row = self._row_widgets(form, self.deepgram_edit) + self._row_widgets(
            form, self.asr_model_edit
        )

        form.addRow(t("label.translate"), self.translate_combo)
        form.addRow(t("label.translate_key"), self.translate_key_edit)
        form.addRow(t("label.translate_base"), self.translate_base_edit)
        form.addRow(t("label.translate_model"), self.translate_model_edit)

        # 预设服务不需要露地址和模型，选「自定义」才显示这两行
        self._translate_detail_row = self._row_widgets(
            form, self.translate_base_edit
        ) + self._row_widgets(form, self.translate_model_edit)

        provider_note = QLabel(t("note.provider"))
        provider_note.setWordWrap(True)
        form.addRow(provider_note)

        self.asr_combo.currentIndexChanged.connect(self._sync_provider_fields)
        self.translate_combo.currentIndexChanged.connect(self._sync_provider_fields)
        self._sync_provider_fields()

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton(t("btn.cancel"))
        save = QPushButton(t("btn.save"))
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        outer.addLayout(buttons)

        screen = QGuiApplication.primaryScreen()
        available = screen.availableGeometry().height() if screen is not None else 900
        self.resize(620, min(available * 4 // 5, 920))

    @staticmethod
    def _select_data(combo: QComboBox, value) -> None:
        for i in range(combo.count()):
            if combo.itemData(i) == value:
                combo.setCurrentIndex(i)
                return

    def _swap_lang(self) -> None:
        """对调源/目标语言。源是「自动」时没有对应项，就来回切目标（中↔英）。"""
        src = str(self.src_combo.currentData() or "auto")
        dst = str(self.dst_combo.currentData() or "zh")
        if src == "auto":
            self._select_data(self.dst_combo, "en" if dst == "zh" else "zh")
            return
        self._select_data(self.src_combo, dst)
        self._select_data(self.dst_combo, src)

    @staticmethod
    def _row_widgets(form: QFormLayout, field) -> list:
        """取一行的标签与控件，用于整行显示/隐藏。"""
        label = form.labelForField(field)
        return [w for w in (label, field) if w is not None]

    def _sync_provider_fields(self) -> None:
        """只保留当前服务商相关的行，并同步翻译预设的地址与模型。"""
        asr = str(self.asr_combo.currentData() or "dashscope")
        for w in self._dashscope_row:
            w.setVisible(asr == "dashscope")
        for w in self._deepgram_row:
            w.setVisible(asr == "deepgram")

        preset = str(self.translate_combo.currentData() or "custom")
        custom = preset not in TRANSLATE_PRESETS
        if not custom:
            base_url, model = TRANSLATE_PRESETS[preset]
            self.translate_base_edit.setText(base_url)
            self.translate_model_edit.setText(model)
        for w in self._translate_detail_row:
            w.setVisible(custom)

    def _save(self) -> None:
        src_lang = str(self.src_combo.currentData() or "auto")
        dst_lang = str(self.dst_combo.currentData() or "zh")
        if src_lang != "auto" and src_lang == dst_lang:
            QMessageBox.warning(self, t("dialog.title"), t("err.same_lang"))
            return
        cfg = replace(
            self.cfg,
            input_device_index=int(self.device_combo.currentData()),
            src_lang=src_lang,
            dst_lang=dst_lang,
            capture_mode=str(self.mode_combo.currentData()),
            ptt_key=self.ptt_edit.text().strip() or "right ctrl",
            mute_hotkey=self.mute_edit.text().strip() or "ctrl+alt+m",
            font_size=int(self.font_spin.value()),
            history_limit=int(self.history_spin.value()),
            opacity=float(self.opacity_slider.value()) / 100.0,
            show_original=bool(self.show_orig_check.isChecked()),
            asr_provider=str(self.asr_combo.currentData()),
            dashscope_api_key=self.dashscope_edit.text().strip(),
            deepgram_api_key=self.deepgram_edit.text().strip(),
            deepgram_model=self.asr_model_edit.text().strip() or "nova-3",
            translate_preset=str(self.translate_combo.currentData())
            or guess_translate_preset(self.translate_base_edit.text()),
            deepseek_api_key=self.translate_key_edit.text().strip(),
            deepseek_base_url=self.translate_base_edit.text().strip() or self.cfg.deepseek_base_url,
            deepseek_model=self.translate_model_edit.text().strip() or self.cfg.deepseek_model,
        )
        cfg.save()
        self.result_cfg = cfg
        self.accept()
