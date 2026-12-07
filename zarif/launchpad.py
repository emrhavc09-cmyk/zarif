"""Tam ekran 'Uygulamalar' ızgarası (Başlat menüsünün yerine): bulanık arka plan + arama."""
from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QFileInfo, QPropertyAnimation, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QTextOption
from PySide6.QtWidgets import (QAbstractButton, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout,
                               QWidget)

from . import icons, winapi
from .theme import ui_font_family

SKIP_WORDS = ("uninstall", "kaldır", "readme", "release notes", "help", "yardım", "documentation", "website",
              "web site", "license", "lisans", "manual", "kılavuz", "what's new", "sürüm notları")
SKIP_EXT = (".chm", ".html", ".htm", ".pdf", ".txt", ".url", ".rtf", ".hlp")


def scan_apps() -> list[dict]:
    """Başlat menüsündeki kısayolları toplar (tekrarları ve yardım/kaldırma kısayollarını atar)."""
    roots = [os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs"),
             os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs")]
    seen: dict[str, dict] = {}
    for root in roots:
        for dirpath, _dirs, files in os.walk(root):
            for f in files:
                if not f.lower().endswith(".lnk"):
                    continue
                name = f[:-4]
                low = name.casefold()
                if low in seen or any(w in low for w in SKIP_WORDS):
                    continue
                path = os.path.join(dirpath, f)
                tgt = QFileInfo(path).symLinkTarget()
                if tgt and tgt.lower().endswith(SKIP_EXT):
                    continue
                icon = tgt if tgt and tgt.lower().endswith(".exe") and os.path.exists(tgt) else path
                seen[low] = {"name": name, "target": path, "icon": icon}
    win = os.environ.get("SystemRoot", r"C:\Windows")
    extras = [
        {"name": "Ayarlar", "target": "builtin:settings", "icon": "builtin:settings"},
        {"name": "Dosya Gezgini", "target": os.path.join(win, "explorer.exe")},
        {"name": "Hesap Makinesi", "target": os.path.join(win, "System32", "calc.exe")},
        {"name": "Not Defteri", "target": os.path.join(win, "System32", "notepad.exe")},
    ]
    for e in extras:
        seen.setdefault(e["name"].casefold(), e)
    return sorted(seen.values(), key=lambda d: d["name"].casefold())


class AppTile(QAbstractButton):
    W, H, ICON = 132, 132, 76

    def __init__(self, data: dict):
        super().__init__()
        self.data = data
        self.pixmap = None
        self.setFixedSize(self.W, self.H)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(data["name"])

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
                         | QPainter.RenderHint.TextAntialiasing)
        hover = self.underMouse()
        if hover or self.hasFocus():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 34 if hover else 22))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(6, 2, -6, -2), 16, 16)
        size = self.ICON * (0.94 if self.isDown() else 1.0)
        r = QRectF((self.W - size) / 2, 10 + (self.ICON - size) / 2, size, size)
        if self.pixmap is not None:
            p.drawPixmap(r, self.pixmap, QRectF(self.pixmap.rect()))
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 30))
            p.drawRoundedRect(r.adjusted(8, 8, -8, -8), 14, 14)
        f = QFont(ui_font_family())
        f.setPixelSize(12)
        p.setFont(f)
        fm = QFontMetricsF(f)
        text = fm.elidedText(self.data["name"], Qt.TextElideMode.ElideRight, (self.W - 16) * 2 - 10)
        tr = QRectF(8, 10 + self.ICON + 6, self.W - 16, fm.height() * 2 + 2)
        opt = QTextOption(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        p.setPen(QColor(0, 0, 0, 90))
        p.drawText(tr.translated(0, 1), text, opt)
        p.setPen(QColor("white"))
        p.drawText(tr, text, opt)


class Launchpad(QWidget):
    def __init__(self, ctl):
        flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.NoDropShadowWindowHint)
        super().__init__(None, flags)
        self.ctl, self.cfg, self.theme = ctl, ctl.cfg, ctl.theme
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Zarif Uygulamalar")
        self.apps: list[dict] = []
        self.tiles: list[AppTile] = []
        self._queue: list[AppTile] = []
        self._cols = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 70, 0, 30)
        root.setSpacing(28)
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Ara")
        self.search.setFixedSize(280, 34)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._launch_first)
        self.search.installEventFilter(self)
        top.addStretch(1)
        top.addWidget(self.search)
        top.addStretch(1)
        root.addLayout(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.holder = QWidget()
        self.holder.setObjectName("holder")
        self.grid = QGridLayout(self.holder)
        self.grid.setSpacing(14)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.scroll.setWidget(self.holder)
        root.addWidget(self.scroll, 1)
        self.setStyleSheet(f"""
            QLineEdit {{ background: rgba(255,255,255,38); color: white; border: 1px solid rgba(255,255,255,50);
                         border-radius: 9px; padding: 0 12px; font-family: "{ui_font_family()}"; font-size: 14px;
                         selection-background-color: rgba(255,255,255,90); }}
            QScrollArea, QWidget#holder {{ background: transparent; }}
            QScrollBar:vertical {{ background: transparent; width: 8px; }}
            QScrollBar::handle:vertical {{ background: rgba(255,255,255,60); border-radius: 4px; min-height: 40px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        """)

        self._loader = QTimer(self)
        self._loader.setInterval(25)
        self._loader.timeout.connect(self._load_some)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(160)
        self.theme.changed.connect(self._reapply_blur)

    # ---------------------------------------------------------------- veri
    def _ensure_tiles(self):
        if self.tiles:
            return
        self.apps = scan_apps()
        self.tiles = []
        for d in self.apps:
            t = AppTile(d)
            t.clicked.connect(lambda _=False, tile=t: self._launch(tile.data))
            self.tiles.append(t)
        self._queue = list(self.tiles)
        self._loader.start()

    def preload(self):
        self._ensure_tiles()

    def _load_some(self):
        tiles, dark = bool(self.cfg.get("dock_tiles")), True
        for _ in range(2):
            if not self._queue:
                self._loader.stop()
                return
            t = self._queue.pop(0)
            t.pixmap = icons.app_pixmap(t.data, tiles, dark)
            t.update()

    def _relayout(self, visible: list[AppTile]):
        while self.grid.count():
            self.grid.takeAt(0)
        for t in self.tiles:
            t.setVisible(False)
        cols = max(4, min(9, (self.width() - 160) // (AppTile.W + 14)))
        self._cols = cols
        for i, t in enumerate(visible):
            self.grid.addWidget(t, i // cols, i % cols)
            t.setVisible(True)
        self.scroll.verticalScrollBar().setValue(0)
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(0))

    def _matches(self) -> list[AppTile]:
        q = self.search.text().strip().casefold()
        return [t for t in self.tiles if not q or q in t.data["name"].casefold()]

    def _filter(self):
        vis = self._matches()
        # aranan öğeleri önce yükle
        self._queue = [t for t in vis if t.pixmap is None] + [t for t in self._queue if t not in vis]
        if self._queue and not self._loader.isActive():
            self._loader.start()
        self._relayout(vis)

    # ---------------------------------------------------------------- aç / kapa
    def open(self):
        self._ensure_tiles()
        scr = QGuiApplication.primaryScreen()
        self.setGeometry(scr.geometry())
        self.search.clear()
        self._relayout(self.tiles)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self.search.setFocus()
        self._reapply_blur()
        self._fade.stop()
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()

    def toggle(self):
        if self.isVisible():
            self.hide()
        else:
            self.open()

    def _reapply_blur(self):
        if self.isVisible():
            winapi.set_acrylic(int(self.winId()), 0x7A141418)

    def _launch(self, data: dict):
        self.hide()
        try:
            if data["target"] == "builtin:settings":
                os.startfile("ms-settings:")
            else:
                winapi.launch(data["target"])
        except OSError as ex:
            self.ctl.notify("Açılamadı", f"{data['name']}: {ex.strerror or ex}")

    def _launch_first(self):
        vis = self._matches()
        if vis:
            self._launch(vis[0].data)

    # ---------------------------------------------------------------- olaylar
    def paintEvent(self, _e):
        QPainter(self).fillRect(self.rect(), QColor(10, 10, 14, 70))

    def mousePressEvent(self, e):
        self.hide()  # boş alana tıklayınca kapan

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)

    def eventFilter(self, obj, ev):
        if obj is self.search and ev.type() == QEvent.Type.KeyPress and ev.key() == Qt.Key.Key_Escape:
            if self.search.text():
                self.search.clear()
            else:
                self.hide()
            return True
        return False

    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and self.isVisible() and not self.isActiveWindow():
            QTimer.singleShot(0, lambda: (not self.isActiveWindow()) and self.hide())
        super().changeEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.tiles and self.isVisible():
            self._relayout(self._matches())
