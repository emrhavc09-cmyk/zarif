"""Renkler, yazı tipleri ve ortak stil — Windows'un açık/koyu moduna kendiliğinden uyar."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase
from PySide6.QtWidgets import QMenu

from . import tweaks

MAC_ACCENTS = [
    ("Mavi", "#007AFF"), ("Mor", "#AF52DE"), ("Pembe", "#FF2D55"), ("Kırmızı", "#FF3B30"),
    ("Turuncu", "#FF9500"), ("Sarı", "#FFCC00"), ("Yeşil", "#28CD41"), ("Grafit", "#8E8E93"),
]

_ui_font: str | None = None
_icon_font: str | None = None


def ui_font_family() -> str:
    global _ui_font
    if _ui_font is None:
        fams = set(QFontDatabase.families())
        _ui_font = next((f for f in ("Segoe UI Variable Text", "Segoe UI") if f in fams), "Segoe UI")
    return _ui_font


def icon_font_family() -> str:
    global _icon_font
    if _icon_font is None:
        fams = set(QFontDatabase.families())
        _icon_font = "Segoe Fluent Icons" if "Segoe Fluent Icons" in fams else "Segoe MDL2 Assets"
    return _icon_font


def rgba(c: QColor) -> str:
    return f"rgba({c.red()},{c.green()},{c.blue()},{c.alpha()})"


def make_palette(dark: bool) -> dict[str, QColor]:
    C = QColor
    if dark:
        return {
            "text": C(245, 245, 247), "text2": C(160, 160, 166), "hover": C(255, 255, 255, 38),
            "bar_blur": C(30, 30, 34, 95), "bar_solid": C(32, 32, 34, 242),
            "panel_blur": C(34, 34, 36, 150), "panel_solid": C(40, 40, 42, 248),
            "tint": C(24, 24, 28, 120),
            "tile": C(255, 255, 255, 24), "border": C(255, 255, 255, 30), "sep": C(255, 255, 255, 36),
            "dock": C(52, 52, 56, 175), "dock_blur": C(44, 44, 50, 70), "dock_border": C(255, 255, 255, 48), "bubble": C(44, 44, 46, 245),
            "window": C(30, 30, 32), "sidebar": C(40, 40, 43), "card": C(46, 46, 49),
            "btn": C(255, 255, 255, 24), "btn_hover": C(255, 255, 255, 38),
            "control_off": C(255, 255, 255, 46), "slider_bg": C(255, 255, 255, 42),
            "slider_fill": C(255, 255, 255, 235), "menu": C(42, 42, 44, 250), "dot": C(235, 235, 240, 220),
        }
    return {
        "text": C(29, 29, 31), "text2": C(110, 110, 115), "hover": C(0, 0, 0, 24),
        "bar_blur": C(250, 250, 252, 110), "bar_solid": C(242, 242, 244, 242),
        "panel_blur": C(240, 240, 242, 165), "panel_solid": C(238, 238, 240, 250),
        "tint": C(236, 236, 240, 110),
        "tile": C(255, 255, 255, 150), "border": C(0, 0, 0, 24), "sep": C(0, 0, 0, 30),
        "dock": C(255, 255, 255, 125), "dock_blur": C(255, 255, 255, 70), "dock_border": C(255, 255, 255, 150), "bubble": C(246, 246, 248, 248),
        "window": C(236, 236, 238), "sidebar": C(226, 226, 230), "card": C(255, 255, 255),
        "btn": C(255, 255, 255), "btn_hover": C(246, 246, 248),
        "control_off": C(0, 0, 0, 32), "slider_bg": C(0, 0, 0, 30),
        "slider_fill": C(255, 255, 255, 255), "menu": C(248, 248, 250, 252), "dot": C(40, 40, 44, 200),
    }


class Theme(QObject):
    changed = Signal()

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.dark = tweaks.is_dark()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(1500)
        cfg.changed.connect(lambda k: k in ("accent", "blur") and self.changed.emit())

    def _poll(self):
        d = tweaks.is_dark()
        if d != self.dark:
            self.dark = d
            self.changed.emit()

    @property
    def accent(self) -> QColor:
        return QColor(self.cfg.get("accent"))

    @property
    def blur(self) -> bool:
        return bool(self.cfg.get("blur"))

    def pal(self) -> dict[str, QColor]:
        return make_palette(self.dark)

    def font(self, px: int = 13, weight=QFont.Weight.Normal) -> QFont:
        f = QFont(ui_font_family())
        f.setPixelSize(px)
        f.setWeight(weight)
        return f

    def tint_abgr(self) -> int:
        c = self.pal()["tint"]
        return (c.alpha() << 24) | (c.blue() << 16) | (c.green() << 8) | c.red()

    def menu_qss(self) -> str:
        from .soft import menu_qss
        return menu_qss(self.dark, ui_font_family())

    def make_menu(self, parent=None, title: str = "") -> QMenu:
        m = QMenu(title, parent)
        m.setWindowFlags(m.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        m.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        m.setStyleSheet(self.menu_qss())
        return m

    def add_submenu(self, menu: QMenu, title: str) -> QMenu:
        sub = self.make_menu(menu, title)
        menu.addMenu(sub)
        return sub
