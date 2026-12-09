"""Zarif uygulamasının ana denetleyicisi: bileşenleri açar/kapatır, tepsi simgesini yönetir."""
from __future__ import annotations

import atexit
import signal
import sys
import time
import traceback

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QFont, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from . import icons, winapi
from .config import APP_NAME, DATA_DIR, LOG_FILE, Config
from .system import SystemWatcher
from .theme import Theme, ui_font_family

SERVER_NAME = "Zarif-tek-kopya"


class Controller(QObject):
    def __init__(self, app: QApplication):
        super().__init__()
        self.app = app
        self.cfg = Config()
        self.theme = Theme(self.cfg)
        self.watcher = SystemWatcher()
        from .wallbg import WallpaperBlur
        from .weather import WeatherService
        self.wallblur = WallpaperBlur(self)
        from .dock_theme import DockThemes
        self.dock_themes = DockThemes(self.cfg, self)
        self.weather = WeatherService(self.cfg)
        from .winrt_bridge import WinRT
        self.winrt = WinRT(self)
        from .apps import StartApps
        self.apps = StartApps(self)  # Başlat menüsü uygulamaları (arama için)
        self.weather_panel = None
        self.dock = None
        self.menubar = None
        self.settings = None
        self.cc = None
        self.launchpad = None
        self._tb_timer = QTimer(self)
        self._tb_timer.setInterval(400)
        self._tb_timer.timeout.connect(self._enforce_taskbar)
        self._tb_guard = winapi.TaskbarGuard()
        app.setWindowIcon(QIcon(icons.app_logo(self.cfg.get("accent"))))
        self._make_tray()
        self._apply_taskbar()
        self._sync_components()
        self.cfg.changed.connect(self._on_cfg)
        QTimer.singleShot(5000, self._preload_launchpad)
        if self.cfg.get("first_run"):
            self.cfg.set("first_run", False)
            QTimer.singleShot(500, self.open_settings)

    # ---------------------------------------------------------------- bileşenler
    def _sync_components(self):
        if self.cfg.get("menubar_enabled") and self.menubar is None:
            from .notch import Notch
            self.menubar = Notch(self)
            self.menubar.show()
        elif not self.cfg.get("menubar_enabled") and self.menubar is not None:
            self.menubar.release()
            self.menubar.close()
            self.menubar.deleteLater()
            self.menubar = None
        style = "bar" if self.cfg.get("dock_style") == "bar" else "deck"
        if self.dock is not None and getattr(self, "_dock_style", None) != style:
            self.dock.release()
            self.dock.close()
            self.dock.deleteLater()
            self.dock = None
        if self.cfg.get("dock_enabled") and self.dock is None:
            if style == "deck":
                from .deck import Deck
                self.dock = Deck(self)
            else:
                from .dock import Dock
                self.dock = Dock(self)
            self._dock_style = style
            self.dock.show()
        elif not self.cfg.get("dock_enabled") and self.dock is not None:
            self.dock.release()
            self.dock.close()
            self.dock.deleteLater()
            self.dock = None
        self._update_tray_checks()

    def _on_cfg(self, key: str):
        if key in ("dock_enabled", "menubar_enabled", "dock_style"):
            self._sync_components()
        elif key == "hide_taskbar":
            self._apply_taskbar()
        elif key == "accent":
            logo = QIcon(icons.app_logo(self.cfg.get("accent")))
            self.app.setWindowIcon(logo)
            self.tray.setIcon(logo)

    def open_settings(self, page: str | None = None):
        if self.settings is None:
            from .settings_window import SettingsWindow
            self.settings = SettingsWindow(self)
        if page:
            self.settings.select(page)
        self.settings.show()
        self.settings.setWindowState(self.settings.windowState() & ~Qt.WindowState.WindowMinimized)
        self.settings.raise_()
        self.settings.activateWindow()

    # ---------------------------------------------------------------- Windows görev çubuğu
    def _apply_taskbar(self):
        """Zarif açıkken görev çubuğunu tamamen gizler; kapatınca eski haline döner."""
        if self.cfg.get("hide_taskbar"):
            if "taskbar_autohide_before" not in self.cfg.data:
                self.cfg.data["taskbar_autohide_before"] = winapi.taskbar_autohide_get()
                self.cfg.save()
            winapi.taskbar_autohide_set(True)  # ekran alanını serbest bırakır
            winapi.show_taskbar(False)
            self._tb_guard.start()
            self._tb_timer.start()
        else:
            self._tb_timer.stop()
            self._tb_guard.stop()
            self._restore_taskbar()

    def _restore_taskbar(self):
        if not winapi.taskbar_shown():
            winapi.show_taskbar(True)
        before = self.cfg.data.pop("taskbar_autohide_before", None)
        if before is not None:
            winapi.taskbar_autohide_set(bool(before))
            self.cfg.save()

    def _enforce_taskbar(self):
        if winapi.taskbar_shown():
            winapi.show_taskbar(False)

    # ---------------------------------------------------------------- Uygulamalar
    def _preload_launchpad(self):
        if self.launchpad is None:
            from .launchpad import Launchpad
            self.launchpad = Launchpad(self)
        self.launchpad.preload()

    def open_launchpad(self):
        if self.launchpad is None:
            from .launchpad import Launchpad
            self.launchpad = Launchpad(self)
        self.launchpad.toggle()

    def toggle_control_center(self, top_center):
        if self.cc is None:
            from .control_center import ControlCenter
            self.cc = ControlCenter(self)
        if self.cc.isVisible():
            self.cc.hide()
        else:
            self.cc.popup_at(top_center)

    def toggle_weather(self, top_center):
        if self.weather_panel is None:
            from .weather_panel import WeatherPanel
            self.weather_panel = WeatherPanel(self)
        if self.weather_panel.isVisible():
            self.weather_panel.hide()
        else:
            self.weather_panel.popup_at(top_center)

    def after_explorer_restart(self):
        def again():
            if self.menubar is not None:
                self.menubar.reregister()
            if self.dock is not None:
                self.dock.update_reserve()
            self._apply_taskbar()
        QTimer.singleShot(4000, again)

    def notify(self, title: str, text: str):
        self.tray.showMessage(title, text, QSystemTrayIcon.MessageIcon.Warning, 4000)

    # ---------------------------------------------------------------- tepsi
    def _make_tray(self):
        self.tray = QSystemTrayIcon(QIcon(icons.app_logo(self.cfg.get("accent"))), self)
        self.tray.setToolTip("Zarif — macOS tarzı görünüm")
        m = self.theme.make_menu()
        m.addAction("Görünüm Ayarları…", self.open_settings)
        m.addSeparator()
        self._act_dock = m.addAction("Dock")
        self._act_dock.setCheckable(True)
        self._act_dock.toggled.connect(lambda v: self.cfg.set("dock_enabled", v))
        self._act_bar = m.addAction("Üst Çentik")
        self._act_bar.setCheckable(True)
        self._act_bar.toggled.connect(lambda v: self.cfg.set("menubar_enabled", v))
        m.addSeparator()
        m.addAction("Çık", self.quit)
        self._tray_menu = m
        self.theme.changed.connect(lambda: m.setStyleSheet(self.theme.menu_qss()))
        self.tray.setContextMenu(m)
        self.tray.activated.connect(
            lambda r: self.open_settings() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def _update_tray_checks(self):
        for act, key in ((self._act_dock, "dock_enabled"), (self._act_bar, "menubar_enabled")):
            act.blockSignals(True)
            act.setChecked(bool(self.cfg.get(key)))
            act.blockSignals(False)

    def shutdown(self):
        if getattr(self, "_shut", False):
            return
        self._shut = True
        if self.menubar is not None:
            self.menubar.release()
        if self.dock is not None:
            self.dock.release()
        self._tb_timer.stop()
        self._tb_guard.stop()
        self._restore_taskbar()

    def quit(self):
        self.shutdown()
        self.tray.hide()
        self.app.quit()


def _install_excepthook():
    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(time.strftime("\n[%Y-%m-%d %H:%M:%S]\n") + text)
        except Exception:
            pass
        if sys.stderr:
            sys.stderr.write(text)

    sys.excepthook = hook


def run() -> int:
    _install_excepthook()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    f = QFont(ui_font_family())
    f.setPixelSize(13)
    app.setFont(f)

    # tek kopya: ikinci kez açılırsa var olanın ayar penceresini göster
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    quit_cmd = "--cik" in sys.argv or "--quit" in sys.argv
    if sock.waitForConnected(300):
        sock.write(b"quit" if quit_cmd else b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        return 0
    if quit_cmd:
        return 0
    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.listen(SERVER_NAME)

    ctl = Controller(app)

    def on_conn():
        c = server.nextPendingConnection()
        msg = b""
        if c:
            c.waitForReadyRead(300)
            msg = bytes(c.readAll())
            c.close()
        if msg.startswith(b"quit"):
            ctl.quit()
        else:
            ctl.open_settings()

    server.newConnection.connect(on_conn)
    if "--ayarlar" in sys.argv or "--settings" in sys.argv:
        ctl.open_settings()

    atexit.register(ctl.shutdown)
    signal.signal(signal.SIGINT, lambda *_: ctl.quit())
    keepalive = QTimer()
    keepalive.timeout.connect(lambda: None)  # Ctrl+C'nin Python'a ulaşması için
    keepalive.start(300)
    return app.exec()
