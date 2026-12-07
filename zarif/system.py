"""Sistem durumunu izler: ön plandaki uygulama, tam ekran, açık pencereler."""
from __future__ import annotations

import os
import threading

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from . import winapi


class SystemWatcher(QObject):
    foregroundChanged = Signal(object)   # dict(hwnd, name, exe, title)
    fullscreenChanged = Signal(bool)
    windowsChanged = Signal(object)      # {exe adı: [WinInfo, ...]}

    def __init__(self):
        super().__init__()
        self.pid = os.getpid()
        self.fullscreen = False
        self.fg: dict | None = None
        self._fg_key = None
        self.windows: dict = {}
        self._win_sig = None
        self._t1 = QTimer(self)
        self._t1.timeout.connect(self._poll_fg)
        self._t1.start(500)
        self._t2 = QTimer(self)
        self._t2.timeout.connect(self.poll_windows)
        self._t2.start(1500)
        QTimer.singleShot(0, self._poll_fg)
        QTimer.singleShot(0, self.poll_windows)

    def _poll_fg(self):
        info = winapi.foreground_info()
        if info is None or info.pid == self.pid:
            return
        fs = winapi.is_fullscreen(info.hwnd)
        if fs != self.fullscreen:
            self.fullscreen = fs
            self.fullscreenChanged.emit(fs)
        name = winapi.app_display_name(info)
        key = (info.hwnd, name)
        if key != self._fg_key:
            self._fg_key = key
            self.fg = {"hwnd": info.hwnd, "name": name, "exe": info.exe, "title": info.title, "cls": info.cls}
            self.foregroundChanged.emit(self.fg)

    def poll_windows(self):
        mapping: dict[str, list] = {}
        for w in winapi.list_app_windows(self.pid):
            if w.base == "explorer.exe" and w.cls != "CabinetWClass":
                continue
            mapping.setdefault(w.base, []).append(w)
        sig = tuple(sorted((k, tuple((x.hwnd, x.title) for x in v)) for k, v in mapping.items()))
        if sig != self._win_sig:
            self._win_sig = sig
            self.windows = mapping
            self.windowsChanged.emit(mapping)


class _Bridge(QObject):
    done = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.done.connect(self._deliver)

    @Slot(object, object)
    def _deliver(self, cb, result):
        cb(result)


_bridge: _Bridge | None = None


def run_async(fn, callback):
    """fn'i arka planda çalıştırır, sonucu ana iş parçacığında callback'e verir."""
    global _bridge
    if _bridge is None:
        _bridge = _Bridge()
    bridge = _bridge

    def work():
        try:
            result = fn()
        except Exception:
            result = None
        bridge.done.emit(callback, result)

    threading.Thread(target=work, daemon=True).start()
