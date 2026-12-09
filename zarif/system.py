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
        self._frame_aumid: dict[int, str] = {}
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
        from . import shell
        mapping: dict[str, list] = {}
        for w in winapi.list_app_windows(self.pid):
            if w.base == "explorer.exe" and w.cls != "CabinetWClass":
                continue
            key = w.base
            if w.base == "applicationframehost.exe":
                # Store uygulaması: çerçevenin içindeki asıl uygulamayı bul
                aumid = self._frame_aumid.get(w.hwnd)
                if aumid is None:
                    aumid = shell.window_aumid(w.hwnd)
                    if not aumid:
                        child = shell.frame_child_pid(w.hwnd, w.pid)
                        aumid = shell.process_aumid(child) if child else ""
                    if aumid:  # askıdaki uygulamada çocuk süreç görünmeyebilir; bulunana kadar tekrar dene
                        self._frame_aumid[w.hwnd] = aumid
                if not aumid:
                    continue
                w.aumid = aumid
                key = "aumid:" + aumid.lower()
            elif "\\windowsapps\\" in w.exe.lower():
                w.aumid = shell.process_aumid(w.pid)
            mapping.setdefault(key, []).append(w)
        if len(self._frame_aumid) > 256:
            self._frame_aumid.clear()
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
