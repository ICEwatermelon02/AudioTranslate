from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class Bridge(QObject):
    """后台线程与 UI 线程之间的信号桥。所有跨线程更新都走这里。"""

    status = Signal(str)
    level = Signal(float)
    partial = Signal(str)
    final = Signal(str)
    translation_start = Signal(str)
    translation_token = Signal(str)
    translation_done = Signal(str)
    error = Signal(str)
    running_changed = Signal(bool)
    muted_changed = Signal(bool)
