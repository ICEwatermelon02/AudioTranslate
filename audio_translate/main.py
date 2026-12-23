from __future__ import annotations

import sys
import threading

from .i18n import init as init_i18n
from .i18n import t

REQUIRED_MODULES = [
    ("PySide6", "PySide6"),
    ("pyaudiowpatch", "PyAudioWPatch"),
    ("numpy", "numpy"),
    ("dashscope", "dashscope"),
    ("openai", "openai"),
    ("keyboard", "keyboard"),
]


def missing_modules() -> list[str]:
    missing = []
    for import_name, pip_name in REQUIRED_MODULES:
        try:
            __import__(import_name)
        except Exception:
            missing.append(pip_name)
    return missing


class Controller:
    def __init__(self, cfg, bridge, window):
        self.cfg = cfg
        self.bridge = bridge
        self.window = window
        self.pipeline = None
        self.running = False
        self.muted = False
        self._starting = False
        self._cancel_start = False
        self._hotkey_handles: list = []
        self._ptt_handles: list = []

    # ---- 运行控制 ----
    def start(self) -> None:
        if self.running or self._starting:
            return
        self._starting = True
        self._cancel_start = False
        self.bridge.status.emit("starting")
        threading.Thread(target=self._start_worker, name="startup", daemon=True).start()

    def _start_worker(self) -> None:
        pipeline = None
        error = None
        try:
            from .pipeline import Pipeline

            pipeline = Pipeline(self.cfg, self.bridge)
            pipeline.start()
        except Exception as exc:
            error = exc

        self._starting = False
        if error is not None or pipeline is None:
            if pipeline is not None:
                try:
                    pipeline.stop()
                except Exception:
                    pass
            self.bridge.error.emit(str(error) if error else t("err.start_failed"))
            self.bridge.running_changed.emit(False)
            return
        if self._cancel_start:
            try:
                pipeline.stop()
            except Exception:
                pass
            self.bridge.running_changed.emit(False)
            self.bridge.status.emit("stopped")
            return
        self.pipeline = pipeline
        self.running = True
        self.bridge.running_changed.emit(True)

    def stop(self) -> None:
        self._cancel_start = True
        if self.pipeline is not None:
            try:
                self.pipeline.stop()
            except Exception:
                pass
        self.pipeline = None
        self.running = False
        self.bridge.running_changed.emit(False)

    def toggle_running(self) -> None:
        if self.running or self._starting:
            self.stop()
        else:
            self.start()

    def toggle_mute(self) -> None:
        self.muted = not self.muted
        if self.pipeline is not None:
            self.pipeline.set_muted(self.muted)
        self.bridge.muted_changed.emit(self.muted)

    def set_ptt(self, held: bool) -> None:
        if self.pipeline is not None:
            self.pipeline.set_ptt(held)

    # ---- 配置 ----
    def apply_config(self, new_cfg) -> None:
        was_running = self.running
        self.stop()
        self.cfg = new_cfg
        self.window.apply_config(new_cfg)
        self.register_hotkeys()
        if was_running:
            self.start()

    # ---- 全局热键 ----
    def register_hotkeys(self) -> None:
        try:
            import keyboard
        except Exception:
            return

        for handle in self._hotkey_handles:
            try:
                keyboard.remove_hotkey(handle)
            except Exception:
                pass
        self._hotkey_handles.clear()

        for handle in self._ptt_handles:
            try:
                keyboard.unhook_key(handle)
            except Exception:
                pass
        self._ptt_handles.clear()

        try:
            handle = keyboard.add_hotkey(self.cfg.mute_hotkey, self.toggle_mute)
            self._hotkey_handles.append(handle)
        except Exception as exc:
            self.bridge.error.emit(t("err.mute_hotkey") + str(exc))

        # 穿透/锁定热键：穿透后窗口点不到，必须靠热键恢复
        for attr, callback, err_key in (
            ("passthrough_hotkey", self.window.toggle_passthrough, "err.passthrough_hotkey"),
            ("lock_hotkey", self.window.toggle_lock, "err.lock_hotkey"),
        ):
            hotkey = (getattr(self.cfg, attr, "") or "").strip()
            if not hotkey:
                continue
            try:
                self._hotkey_handles.append(keyboard.add_hotkey(hotkey, callback))
            except Exception as exc:
                self.bridge.error.emit(t(err_key) + str(exc))

        try:
            self._ptt_handles.append(
                keyboard.on_press_key(self.cfg.ptt_key, lambda _e: self.set_ptt(True))
            )
            self._ptt_handles.append(
                keyboard.on_release_key(self.cfg.ptt_key, lambda _e: self.set_ptt(False))
            )
        except Exception as exc:
            self.bridge.error.emit(t("err.ptt_hotkey") + str(exc))


def main() -> int:
    init_i18n()

    missing = missing_modules()
    if missing:
        message = t("dep.msg") + ", ".join(missing)
        print(message, file=sys.stderr)
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox

            app = QApplication(sys.argv)
            from .ui import DIALOG_CSS

            box = QMessageBox(QMessageBox.Icon.Critical, t("dep.title"), message)
            box.setStyleSheet(DIALOG_CSS)
            box.exec()
        except Exception:
            pass
        return 1

    from PySide6.QtWidgets import QApplication, QMessageBox

    from .bridge import Bridge
    from .config import AppConfig
    from .ui import SubtitleWindow

    app = QApplication(sys.argv)
    app.setApplicationName("AudioTranslate")
    # 主窗口是 Qt.Tool，设置对话框是普通 QDialog。若开启 quitOnLastWindowClosed，
    # 关闭设置对话框时它成了唯一"普通窗口"，Qt 会误判为最后一个窗口并退出整个应用。
    # 关闭此行为，退出完全交给 ✕ 按钮和右键菜单的 quit。
    app.setQuitOnLastWindowClosed(False)

    cfg = AppConfig.load()
    bridge = Bridge()

    holder: dict = {}

    def apply_config(new_cfg):
        controller = holder.get("controller")
        if controller is not None:
            controller.apply_config(new_cfg)

    window = SubtitleWindow(cfg, bridge, apply_config)
    controller = Controller(cfg, bridge, window)
    holder["controller"] = controller
    window.set_controller(controller)
    app.aboutToQuit.connect(controller.stop)

    window.show()
    controller.register_hotkeys()

    if cfg.asr_api_key() and cfg.deepseek_api_key:
        controller.start()
    else:
        # 不用模态框：它继承主窗半透明样式会让按钮看不见、点不动，程序像卡死。
        # 直接把提示写进字幕区，用户仍可点“设置”继续配置。
        window.show_notice(t("dep.hint_msg"))

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
