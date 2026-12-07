"""macOS 'Sistem Ayarları' tarzında ayar penceresi."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QFileDialog, QFrame, QGridLayout,
                               QComboBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton,
                               QScrollArea, QSlider, QStackedWidget, QVBoxLayout, QWidget)

from . import dock_theme, icons, robot, soft, tweaks, wallpapers, weather, winapi
from .system import run_async
from .config import APP_NAME, default_apps
from .theme import MAC_ACCENTS, rgba, ui_font_family


# ====================================================================== küçük bileşenler
class ToggleSwitch(QAbstractButton):
    def __init__(self, theme, checked: bool = False):
        super().__init__()
        self.theme = theme
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pos = 1.0 if checked else 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.valueChanged.connect(self._set_pos)
        self.toggled.connect(self._animate)

    def sizeHint(self):
        return QSize(40, 24)

    def _animate(self, on: bool):
        self._anim.stop()
        self._anim.setStartValue(float(self._pos))
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def _set_pos(self, v):
        self._pos = float(v)
        self.update()

    def set_silently(self, on: bool):
        self.blockSignals(True)
        self.setChecked(on)
        self.blockSignals(False)
        self._pos = 1.0 if on else 0.0
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.theme.pal()
        r = QRectF(1, (self.height() - 22) / 2, 38, 22)
        off = QColor(pal["control_off"])
        off.setAlpha(min(255, off.alpha() + 25))
        on = self.theme.accent
        t = self._pos
        col = QColor(round(off.red() + (on.red() - off.red()) * t), round(off.green() + (on.green() - off.green()) * t),
                     round(off.blue() + (on.blue() - off.blue()) * t), round(off.alpha() + (255 - off.alpha()) * t))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(r, 11, 11)
        d = 18
        x = r.left() + 2 + (r.width() - d - 4) * t
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawEllipse(QRectF(x, r.top() + 2.6, d, d))
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(x, r.top() + 2, d, d))


class AccentDot(QAbstractButton):
    def __init__(self, color: str, name: str):
        super().__init__()
        self.color = QColor(color)
        self.setCheckable(True)
        self.setToolTip(name)
        self.setFixedSize(26, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(3, 3, 20, 20)
        p.setPen(QPen(self.color.darker(115), 1))
        p.setBrush(self.color)
        p.drawEllipse(r)
        if self.isChecked():
            p.setPen(QPen(self.color, 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(1, 1, 24, 24))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("white"))
            p.drawEllipse(QRectF(10, 10, 6, 6))


class ModeCard(QAbstractButton):
    def __init__(self, theme, dark: bool, label: str):
        super().__init__()
        self.theme, self.dark, self.label = theme, dark, label
        self.setCheckable(True)
        self.setFixedSize(156, 128)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.theme.pal()
        r = QRectF(6, 6, 144, 90)
        if self.isChecked():
            p.setPen(QPen(self.theme.accent, 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(-3, -3, 3, 3), 11, 11)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor("#1C2541" if self.dark else "#9FD3FF"))
        g.setColorAt(1, QColor("#4B2A7A" if self.dark else "#F6D5F7"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 8, 8)
        win = QRectF(r.x() + 20, r.y() + 14, 104, 56)
        p.setBrush(QColor("#2C2C2E" if self.dark else "#FFFFFF"))
        p.drawRoundedRect(win, 5, 5)
        p.setBrush(QColor("#3A3A3C" if self.dark else "#ECECEE"))
        p.drawRoundedRect(QRectF(win.x(), win.y(), win.width(), 12), 5, 5)
        for i, c in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
            p.setBrush(QColor(c))
            p.drawEllipse(QRectF(win.x() + 6 + i * 9, win.y() + 3.5, 5, 5))
        p.setBrush(self.theme.accent)
        p.drawRoundedRect(QRectF(win.x() + 8, win.y() + 22, 40, 6), 3, 3)
        p.setBrush(QColor(255, 255, 255, 60) if self.dark else QColor(0, 0, 0, 25))
        for i in range(2):
            p.drawRoundedRect(QRectF(win.x() + 8, win.y() + 34 + i * 9, 80 - i * 24, 5), 2.5, 2.5)
        p.setBrush(QColor(255, 255, 255, 70 if self.dark else 140))
        p.drawRoundedRect(QRectF(r.center().x() - 34, r.bottom() - 13, 68, 9), 4, 4)
        f = QFont(ui_font_family())
        f.setPixelSize(13)
        f.setWeight(QFont.Weight.DemiBold if self.isChecked() else QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(pal["text"])
        p.drawText(QRectF(0, 100, self.width(), 26), Qt.AlignmentFlag.AlignCenter, self.label)


class WallpaperThumb(QAbstractButton):
    def __init__(self, theme, name: str):
        super().__init__()
        self.theme, self.name = theme, name
        self.pix = wallpapers.thumbnail(name)
        self.setFixedSize(184, 140)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"“{name}” duvar kâğıdını uygula")

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(4, 4, 176, 110)
        p.drawPixmap(r, self.pix, QRectF(self.pix.rect()))
        if self.underMouse():
            p.setPen(QPen(self.theme.accent, 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), 10, 10)
        f = QFont(ui_font_family())
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(self.theme.pal()["text"])
        p.drawText(QRectF(0, 116, self.width(), 22), Qt.AlignmentFlag.AlignCenter, self.name)

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()


class DockThemeCard(QAbstractButton):
    """Dock teması önizlemesi: gerçek tema değişkenleriyle küçük bir Dock + robot."""

    def __init__(self, settings, name: str):
        super().__init__()
        self.st, self.name = settings, name
        self.theme = settings.theme
        self.setCheckable(True)
        self.setFixedSize(206, 150)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"Dock'u “{dock_theme.NAMES[name]}” temasına geçir")
        from .dock import is_stack
        apps = [d for d in (settings.cfg.get("dock_apps") or []) if not is_stack(d)]
        self.left = apps[:3]
        right = apps[3:4]
        for b in ("builtin:downloads", "builtin:trash"):
            right.append({"name": b, "target": b})
        self.right = right[:3]

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        spec = dock_theme.THEMES[self.name]
        r = QRectF(6, 6, 194, 104)
        clip = QPainterPath()
        clip.addRoundedRect(r, 10, 10)
        p.save()
        p.setClipPath(clip)
        wb = getattr(self.st.ctl, "wallblur", None)
        if wb is not None and wb.pixmap is not None:
            src = wb.pixmap
            # duvar kâğıdının alt-orta kısmı (Dock'un durduğu yer)
            sw, sh = src.width() * 0.42, src.width() * 0.42 * r.height() / r.width()
            p.drawPixmap(r, src, QRectF((src.width() - sw) / 2, src.height() - sh * 1.15, sw, sh))
        else:
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, QColor("#6E8BB8"))
            g.setColorAt(1, QColor("#C9A9C9"))
            p.fillRect(r, g)
        # mini Dock: 16 px ikon, 20 px adım
        ic, step, th, gap, bot = 16.0, 20.0, 26.0, 5.0, 26.0
        cy = r.center().y() + 8
        cx = r.center().x()
        dpr = self.devicePixelRatioF()
        for items, sgn in ((self.left, -1), (self.right, 1)):
            L = 5 * 2 + len(items) * step
            cap = QRectF(cx - bot / 2 - gap - L, cy - th / 2, L, th) if sgn < 0 else                 QRectF(cx + bot / 2 + gap, cy - th / 2, L, th)
            dock_theme.paint_dock(p, cap, spec)
            for i, d in enumerate(items):
                c = cap.x() + 5 + step * i + step / 2
                ir = QRectF(c - ic / 2, cy - ic / 2, ic, ic)
                pastel = dock_theme.plate_color(d) if spec["pastel"] > 0 else None
                dock_theme.paint_plate(p, ir, spec, pastel)
                px = int((round(ic * 1.15 * dpr) + 7) // 8 * 8)
                p.drawPixmap(ir, dock_theme.logo(d, self.name, px), QRectF(0, 0, px, px))
        rpal = dock_theme.robot_palette(spec, soft.palette(self.theme.dark))
        robot.draw(p, QRectF(cx - bot / 2, cy - bot / 2 + 1, bot, bot), rpal, 0.0, 1.0)
        p.restore()
        if self.isChecked():
            p.setPen(QPen(self.theme.accent, 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(-2.5, -2.5, 2.5, 2.5), 12, 12)
        elif self.underMouse():
            p.setPen(QPen(self.theme.pal()["text"], 1.0))
            p.setOpacity(0.35)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(-2, -2, 2, 2), 12, 12)
            p.setOpacity(1.0)
        f = QFont(ui_font_family())
        f.setPixelSize(13)
        f.setWeight(QFont.Weight.DemiBold if self.isChecked() else QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(self.theme.pal()["text"])
        p.drawText(QRectF(0, 116, self.width(), 26), Qt.AlignmentFlag.AlignCenter, dock_theme.NAMES[self.name])

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()


class Card(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self._v = QVBoxLayout(self)
        self._v.setContentsMargins(0, 0, 0, 0)
        self._v.setSpacing(0)
        self._rows = 0

    def _sep(self):
        if self._rows:
            s = QFrame()
            s.setObjectName("sep")
            s.setFixedHeight(1)
            wrap = QHBoxLayout()
            wrap.setContentsMargins(14, 0, 14, 0)
            wrap.addWidget(s)
            self._v.addLayout(wrap)
        self._rows += 1

    def add_row(self, title: str, widget: QWidget | None = None, subtitle: str | None = None):
        self._sep()
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(16)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("rowTitle")
        texts.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("rowSub")
            s.setWordWrap(True)
            texts.addWidget(s)
        h.addLayout(texts, 1)
        if widget is not None:
            h.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        self._v.addWidget(row)
        return row

    def add_widget(self, w: QWidget, margins=(14, 12, 14, 12)):
        self._sep()
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(*margins)
        lay.addWidget(w)
        self._v.addWidget(box)


def section(text: str) -> QLabel:
    l = QLabel(text)
    l.setObjectName("section")
    return l


# ====================================================================== pencere
class SettingsWindow(QWidget):
    PAGES = [
        ("general", "Genel", "#8E8E93", "⚙"),
        ("appearance", "Kişiselleştirme", "#007AFF", "◐"),
        ("dock", "Dock ve Görev Çubuğu", "#5856D6", "▬"),
        ("menubar", "Üst Çentik", "#34C759", "☰"),
        ("weather", "Hava Durumu", "#32ADE6", "☁"),
        ("wallpaper", "Masaüstü ve Duvar Kâğıdı", "#FF9500", "⛰"),
        ("restore", "Geri Yükle", "#FF3B30", "↺"),
    ]

    def __init__(self, ctl):
        super().__init__()
        self.ctl, self.cfg, self.theme = ctl, ctl.cfg, ctl.theme
        self.setWindowTitle("Zarif — Görünüm Ayarları")
        self.setWindowIcon(QIcon(icons.app_logo(self.cfg.get("accent"))))
        self.resize(940, 650)
        self.setMinimumSize(780, 520)
        self.toggles: dict[str, ToggleSwitch] = {}

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.sidebar = QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(236)
        self.sidebar.setIconSize(QSize(22, 22))
        self.sidebar.setFrameShape(QFrame.Shape.NoFrame)
        self.stack = QStackedWidget()
        for key, title, color, sym in self.PAGES:
            self.sidebar.addItem(QListWidgetItem(QIcon(icons.sidebar_icon(color, sym)), title))
            self.stack.addWidget(self._scroll(getattr(self, f"_page_{key}")(), title))
        self.sidebar.currentRowChanged.connect(self._page_changed)
        self.sidebar.setCurrentRow(0)
        root.addWidget(self.sidebar)
        root.addWidget(self.stack, 1)

        self.theme.changed.connect(self._apply_theme)
        self.cfg.changed.connect(lambda _k: self._sync())
        self._apply_theme()

    # ---------------------------------------------------------------- yardımcılar
    def select(self, key: str):
        for i, (k, *_r) in enumerate(self.PAGES):
            if k == key:
                self.sidebar.setCurrentRow(i)

    def _page_changed(self, i: int):
        self.stack.setCurrentIndex(i)
        if self.PAGES[i][0] == "weather":
            self._w_load_provinces()

    def _scroll(self, body: QWidget, title: str) -> QScrollArea:
        page = QWidget()
        page.setObjectName("page")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        v = QVBoxLayout(page)
        v.setContentsMargins(30, 22, 30, 30)
        v.setSpacing(12)
        t = QLabel(title)
        t.setObjectName("pageTitle")
        v.addWidget(t)
        v.addWidget(body)
        v.addStretch(1)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sa.setWidget(page)
        return sa

    def _body(self) -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        return w, v

    def _cfg_toggle(self, key: str) -> ToggleSwitch:
        t = ToggleSwitch(self.theme, bool(self.cfg.get(key)))
        t.toggled.connect(lambda v, k=key: self.cfg.set(k, v))
        self.toggles["cfg:" + key] = t
        return t

    def _sys_toggle(self, name: str, getter, setter) -> ToggleSwitch:
        t = ToggleSwitch(self.theme, getter())

        def apply(v):
            try:
                setter(v)
            except OSError as ex:
                QMessageBox.warning(self, "Zarif", f"Ayar uygulanamadı: {ex}")
                t.set_silently(getter())

        t.toggled.connect(apply)
        t._getter = getter
        self.toggles["sys:" + name] = t
        return t

    def _yes_no(self, title: str, text: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Question, title, text,
                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
        box.button(QMessageBox.StandardButton.Yes).setText("Uygula")
        box.button(QMessageBox.StandardButton.No).setText("Vazgeç")
        return box.exec() == QMessageBox.StandardButton.Yes

    # ---------------------------------------------------------------- sayfalar
    def _page_general(self):
        w, v = self._body()
        hero = Card()
        inner = QWidget()
        h = QHBoxLayout(inner)
        h.setSpacing(18)
        logo = QLabel()
        logo.setPixmap(icons.app_logo(self.cfg.get("accent"), 84))
        h.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop)
        tv = QVBoxLayout()
        tv.setSpacing(6)
        t = QLabel("Windows'unu macOS tarzına yaklaştır")
        t.setObjectName("heroTitle")
        d = QLabel("Tek tıkla: mavi vurgu rengi, şeffaflık efektleri, gizlenen Windows görev çubuğu, "
                   "özgün dalgalı duvar kâğıdı, Dock ve üst menü çubuğu.\n"
                   "Mevcut Windows ayarların önce yedeklenir; “Geri Yükle” bölümünden tek tıkla geri dönebilirsin.")
        d.setObjectName("rowSub")
        d.setWordWrap(True)
        btn = QPushButton("Mac Görünümünü Uygula")
        btn.setObjectName("primary")
        btn.clicked.connect(self._apply_mac_look)
        tv.addWidget(t)
        tv.addWidget(d)
        tv.addSpacing(6)
        tv.addWidget(btn, 0, Qt.AlignmentFlag.AlignLeft)
        h.addLayout(tv, 1)
        hero.add_widget(inner, (18, 18, 18, 18))
        v.addWidget(hero)

        v.addWidget(section("Uygulama"))
        c = Card()
        start = ToggleSwitch(self.theme, winapi.startup_enabled(APP_NAME))
        start.toggled.connect(self._set_startup)
        self.toggles["startup"] = start
        c.add_row("Windows ile başlat", start, "Oturum açıldığında Dock ve menü çubuğu kendiliğinden gelir.")
        c.add_row("Bulanık cam efekti", self._cfg_toggle("blur"),
                  "Menü çubuğu ve Denetim Merkezi'nin arkasını bulanıklaştırır.")
        v.addWidget(c)

        v.addWidget(section("İpuçları"))
        tips = Card()
        for line in ("Dock'a uygulama eklemek için bir .exe, kısayol veya klasörü Dock'un üstüne sürükle.",
                     "Dock'taki bir simgeye sağ tıklayarak kaldırabilir, açık pencerelerine geçebilirsin.",
                     "Dock'taki Uygulamalar simgesi, Başlat menüsü yerine aramalı uygulama ekranını açar.",
                     "Menü çubuğundaki saate tıklamak Windows bildirim merkezini açar.",
                     "Video veya oyun tam ekrana geçince Dock ve menü çubuğu kendiliğinden gizlenir."):
            tips.add_row("• " + line)
        v.addWidget(tips)
        return w

    def _page_appearance(self):
        w, v = self._body()
        v.addWidget(section("Görünüm"))
        c = Card()
        row = QWidget()
        h = QHBoxLayout(row)
        h.setSpacing(18)
        self.mode_light = ModeCard(self.theme, False, "Açık")
        self.mode_dark = ModeCard(self.theme, True, "Koyu")
        grp = QButtonGroup(self)
        for m in (self.mode_light, self.mode_dark):
            grp.addButton(m)
            h.addWidget(m)
        h.addStretch(1)
        self.mode_light.clicked.connect(lambda: self._set_dark(False))
        self.mode_dark.clicked.connect(lambda: self._set_dark(True))
        c.add_widget(row)
        v.addWidget(c)

        v.addWidget(section("Dock Görünümü"))
        cd = Card()
        trow = QWidget()
        th = QHBoxLayout(trow)
        th.setContentsMargins(0, 0, 0, 0)
        th.setSpacing(10)
        self.dock_theme_cards = {}
        tgrp = QButtonGroup(self)
        for name in dock_theme.ORDER:
            card = DockThemeCard(self, name)
            card.setChecked(self.ctl.dock_themes.name == name)
            card.clicked.connect(lambda _=False, n=name: self.ctl.dock_themes.set(n))
            tgrp.addButton(card)
            th.addWidget(card)
            self.dock_theme_cards[name] = card
        th.addStretch(1)
        cd.add_widget(trow)
        sub = QLabel("Yalnızca Dock'u (uygulama şeridini ve ortadaki robotu) etkiler; seçim anında uygulanır "
                     "ve kaydedilir.")
        sub.setObjectName("rowSub")
        sub.setWordWrap(True)
        cd.add_widget(sub, (14, 0, 14, 12))
        v.addWidget(cd)

        v.addWidget(section("Vurgu rengi"))
        c2 = Card()
        dots = QWidget()
        dh = QHBoxLayout(dots)
        dh.setContentsMargins(0, 0, 0, 0)
        dh.setSpacing(6)
        self.accent_group = QButtonGroup(self)
        for name, col in MAC_ACCENTS:
            d = AccentDot(col, name)
            d.clicked.connect(lambda _=False, c=col: self._set_accent(c))
            self.accent_group.addButton(d)
            dh.addWidget(d)
        c2.add_row("Renk", dots, "Windows'un vurgu rengini ve Zarif bileşenlerini birlikte değiştirir.")
        v.addWidget(c2)

        v.addWidget(section("Efektler"))
        c3 = Card()
        c3.add_row("Şeffaflık efektleri", self._sys_toggle("transp", tweaks.transparency, tweaks.set_transparency),
                   "Windows menülerinde ve görev çubuğunda yarı saydam arka plan.")
        v.addWidget(c3)
        return w

    def _slider(self, key: str, lo: int, hi: int, scale: float = 1.0) -> QSlider:
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(lo, hi)
        s.setFixedWidth(220)
        s.setFixedHeight(24)
        s.setValue(round(float(self.cfg.get(key)) * scale))
        s.valueChanged.connect(lambda val, k=key: self.cfg.set(k, val / scale if scale != 1.0 else val))
        return s

    def _page_dock(self):
        w, v = self._body()
        v.addWidget(section("Dock"))
        c = Card()
        c.add_row("Dock'u göster", self._cfg_toggle("dock_enabled"))
        style = QComboBox()
        style.addItem("Tek simge (Deck)", "deck")
        style.addItem("Çubuk", "bar")
        style.setCurrentIndex(0 if self.cfg.get("dock_style") != "bar" else 1)
        style.currentIndexChanged.connect(lambda i, b=style: self.cfg.set("dock_style", b.itemData(i)))
        self.cfg.changed.connect(lambda k, b=style: k == "dock_style" and b.setCurrentIndex(
            0 if self.cfg.get("dock_style") != "bar" else 1))
        c.add_row("Görünüm", style,
                  "Tek simge: ekranda istediğin yere sürükleyebileceğin yuvarlak bir düğme; tıklayınca uygulamalar "
                  "açılır. Çubuk: macOS'taki gibi alt kenarda simge dizisi. Aşağıdaki ayarlar çubuk içindir.")
        c.add_row("Boyut", self._slider("dock_size", 32, 80))
        c.add_row("Büyütme", self._cfg_toggle("dock_magnification"), "Fare üstüne gelince simgeler büyür.")
        c.add_row("Büyütme miktarı", self._slider("dock_magnify", 120, 220, 100.0))
        c.add_row("Simgeleri kare çerçevede göster", self._cfg_toggle("dock_tiles"),
                  "Farklı biçimdeki Windows simgelerini macOS'taki gibi aynı yuvarlak karelere oturtur.")
        c.add_row("Açık uygulamaları göster", self._cfg_toggle("dock_show_running"),
                  "Dock'ta sabitli olmayan ama açık olan uygulamalar ayraçtan sonra görünür.")
        c.add_row("Pencere gelince gizle", self._cfg_toggle("dock_smart_hide"),
                  "Ekranı kaplayan ya da Dock'un altına uzanan bir pencere öndeyken Dock çekilir; "
                  "fareyi alt kenara götürünce belirir. Pencereler ekranı boşluksuz kaplar.")
        c.add_row("Dock'u her zaman otomatik gizle", self._cfg_toggle("dock_autohide"),
                  "Fareyi ekranın alt kenarına götürünce belirir.")
        v.addWidget(c)

        v.addWidget(section("Windows görev çubuğu"))
        c2 = Card()
        c2.add_row("Windows görev çubuğunu tamamen gizle", self._cfg_toggle("hide_taskbar"),
                   "Zarif açıkken görev çubuğu hiç görünmez; Zarif'ten çıkınca geri gelir. Başlat menüsü yerine "
                   "Dock'taki Uygulamalar'ı, saat ve bildirimler için menü çubuğunu kullan.")
        c2.add_row("Dock için ekranda yer ayır", self._cfg_toggle("dock_reserve"),
                   "Açıkken büyütülmüş pencereler Dock'un üstünde biter ve altta boşluk kalır. "
                   "Kapalıyken (önerilen) Dock pencere gelince kendiliğinden çekilir.")
        self.tb_autohide_row = c2.add_row(
            "Görev çubuğunu otomatik gizle",
            self._sys_toggle("tb_hide", tweaks.taskbar_autohide, tweaks.set_taskbar_autohide),
            "Görev çubuğunu tamamen gizlemek istemiyorsan: fare alta gidince belirir.")
        c2.add_row("Simgeleri ortala",
                   self._sys_toggle("tb_center", tweaks.taskbar_centered, tweaks.set_taskbar_centered))
        v.addWidget(c2)

        v.addWidget(section("Dock'taki uygulamalar"))
        c3 = Card()
        reset = QPushButton("Varsayılanlara Dön")
        reset.clicked.connect(lambda: self.cfg.set("dock_apps", default_apps()))
        c3.add_row("Uygulama listesini sıfırla", reset,
                   "Dosya Gezgini, tarayıcı, Terminal, Not Defteri, Ayarlar, İndirilenler ve Çöp Kutusu.")
        v.addWidget(c3)
        return w

    def _page_menubar(self):
        w, v = self._body()
        c = Card()
        c.add_row("Çentiği göster", self._cfg_toggle("menubar_enabled"),
                  "Ekranın üst ortasında, kameranın altında küçük siyah bir çentik. Fareyi yaklaştırınca "
                  "açılır: Zarif menüsü, öndeki uygulama, hava durumu, pil, Wi‑Fi, Denetim Merkezi ve saat. "
                  "Ekranda yer kaplamaz; büyütülen pencereler ekranı tam doldurur.")
        c.add_row("Tarihi göster", self._cfg_toggle("menubar_show_date"))
        c.add_row("Pil durumunu göster", self._cfg_toggle("menubar_show_battery"), "Yalnızca dizüstü bilgisayarlarda.")
        c.add_row("Hava durumunu göster", self._cfg_toggle("menubar_show_weather"),
                  "Ana şehrin sıcaklığı; tıklayınca 5 günlük tahmin açılır.")
        v.addWidget(c)
        return w

    def _page_weather(self):
        w, v = self._body()
        intro = QLabel("Veriler doğrudan Meteoroloji Genel Müdürlüğü'nden (mgm.gov.tr) alınır ve 15 dakikada bir "
                       "yenilenir. İl ve ilçe seçip şehir ekle; ilk şehir çentikte görünür.")
        intro.setObjectName("rowSub")
        intro.setWordWrap(True)
        v.addWidget(intro)

        v.addWidget(section("Şehir ekle"))
        add = Card()
        box = QWidget()
        bv = QVBoxLayout(box)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(8)
        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        bv.addLayout(h)
        self.w_il = QComboBox()
        self.w_il.setMinimumWidth(170)
        self.w_il.addItem("İller yükleniyor…")
        self.w_il.setEnabled(False)
        self.w_ilce = QComboBox()
        self.w_ilce.setMinimumWidth(200)
        self.w_ilce.setEnabled(False)
        self.w_add = QPushButton("Ekle")
        self.w_add.setObjectName("primary")
        self.w_add.setEnabled(False)
        h.addWidget(self.w_il, 1)
        h.addWidget(self.w_ilce, 1)
        h.addWidget(self.w_add)
        self.w_status = QLabel("")
        self.w_status.setObjectName("rowSub")
        self.w_status.setWordWrap(True)
        bv.addWidget(self.w_status)
        add.add_widget(box)
        v.addWidget(add)
        self.w_il.currentIndexChanged.connect(self._w_il_changed)
        self.w_add.clicked.connect(self._w_add_city)

        v.addWidget(section("Şehirlerim"))
        self.w_list = Card()
        v.addWidget(self.w_list)
        self._w_rows: list[QWidget] = []
        self._w_provinces: list[dict] = []
        self._w_districts: list[dict] = []
        self._w_build_list()
        self.cfg.changed.connect(lambda k: k in ("weather_cities", "weather_primary") and self._w_build_list())
        return w

    def _w_load_provinces(self):
        if self._w_provinces or getattr(self, "_w_loading", False):
            return
        self._w_loading = True
        run_async(weather.provinces, self._w_got_provinces)

    def _w_got_provinces(self, data):
        self._w_loading = False
        if not data:
            self.w_il.setItemText(0, "MGM'ye ulaşılamadı")
            self.w_status.setText("MGM sunucusu şu an yanıt vermiyor. Bir dakika içinde kendiliğinden yeniden "
                                  "denenecek.")
            QTimer.singleShot(60000, lambda: self.isVisible() and self._w_load_provinces())
            return
        self._w_provinces = data
        self.w_il.blockSignals(True)
        self.w_il.clear()
        self.w_il.addItem("İl seç…")
        for d in data:
            self.w_il.addItem(d["il"])
        self.w_il.blockSignals(False)
        self.w_il.setEnabled(True)
        self.w_status.setText("")

    def _w_il_changed(self, i: int):
        self.w_ilce.clear()
        self.w_ilce.setEnabled(False)
        self.w_add.setEnabled(False)
        if i <= 0 or i > len(self._w_provinces):
            return
        il = self._w_provinces[i - 1]["il"]
        self.w_ilce.addItem("İlçeler yükleniyor…")
        self._w_req = il
        run_async(lambda: weather.districts(il), lambda res, il=il: self._w_got_districts(il, res))

    def _w_got_districts(self, il: str, res):
        if il != getattr(self, "_w_req", None):
            return
        self.w_ilce.clear()
        prov = next((d for d in self._w_provinces if d["il"] == il), None)
        items = []
        if prov:
            items.append(dict(prov, ilce=prov.get("ilce") or "Merkez"))
        for d in res or []:
            if prov and d.get("merkezId") == prov.get("merkezId"):
                continue
            items.append(d)
        self._w_districts = items
        for d in items:
            name = d.get("ilce") or il
            self.w_ilce.addItem(f"{name} (il merkezi)" if prov and d is items[0] else name)
        self.w_ilce.setEnabled(bool(items))
        self.w_add.setEnabled(bool(items))
        if res is None:
            self.w_status.setText("İlçeler alınamadı; yalnızca il merkezi eklenebilir.")

    def _w_add_city(self):
        i = self.w_ilce.currentIndex()
        if not (0 <= i < len(self._w_districts)):
            return
        entry = weather.city_entry(self._w_districts[i])
        cities = list(self.cfg.get("weather_cities") or [])
        if any(c["merkezId"] == entry["merkezId"] for c in cities):
            self.w_status.setText(f"{weather.city_label(entry)} zaten listende.")
            return
        cities.append(entry)
        self.cfg.set("weather_cities", cities)
        self.w_status.setText(f"{weather.city_label(entry)} eklendi.")

    def _w_build_list(self):
        lay = self.w_list.layout()
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                sub = it.layout()
                while sub.count():
                    x = sub.takeAt(0)
                    if x.widget():
                        x.widget().deleteLater()
        self.w_list._rows = 0
        cities = list(self.cfg.get("weather_cities") or [])
        if not cities:
            self.w_list.add_row("Henüz şehir yok", None, "Yukarıdan il ve ilçe seçip “Ekle”ye bas.")
            return
        primary = int(self.cfg.get("weather_primary") or 0)
        if not 0 <= primary < len(cities):
            primary = 0
        for idx, c in enumerate(cities):
            box = QWidget()
            hb = QHBoxLayout(box)
            hb.setContentsMargins(0, 0, 0, 0)
            hb.setSpacing(6)
            if idx == primary:
                tag = QLabel("Çentikte")
                tag.setObjectName("rowSub")
                hb.addWidget(tag)
            else:
                mk = QPushButton("Çentikte Göster")
                mk.clicked.connect(lambda _=False, i=idx: self.cfg.set("weather_primary", i))
                hb.addWidget(mk)
            rm = QPushButton("Kaldır")
            rm.setObjectName("danger")
            rm.clicked.connect(lambda _=False, i=idx: self._w_remove(i))
            hb.addWidget(rm)
            sub = "İl merkezi" if (c.get("ilce") or "") in ("", c.get("il"), "Merkez") else c.get("il")
            self.w_list.add_row(weather.city_label(c), box, sub)

    def _w_remove(self, i: int):
        cities = list(self.cfg.get("weather_cities") or [])
        if not 0 <= i < len(cities):
            return
        cities.pop(i)
        primary = int(self.cfg.get("weather_primary") or 0)
        if i < primary or primary >= len(cities):
            self.cfg.set("weather_primary", max(0, primary - 1) if i < primary else 0)
        self.cfg.set("weather_cities", cities)

    def _page_wallpaper(self):
        w, v = self._body()
        v.addWidget(section("Masaüstü"))
        cd = Card()
        cd.add_row("Masaüstü simgelerini göster",
                   self._sys_toggle("desk_icons", tweaks.desktop_icons, tweaks.set_desktop_icons),
                   "Kapatınca masaüstü macOS'taki gibi sade görünür. Simgeler silinmez, yalnızca gizlenir.")
        v.addWidget(cd)
        v.addWidget(section("Zarif koleksiyonu — ekran çözünürlüğünde üretilir"))
        c = Card()
        grid_w = QWidget()
        grid = QGridLayout(grid_w)
        grid.setSpacing(10)
        for i, name in enumerate(wallpapers.PRESETS):
            t = WallpaperThumb(self.theme, name)
            t.clicked.connect(lambda _=False, n=name: self._set_wallpaper_preset(n))
            grid.addWidget(t, i // 3, i % 3)
        c.add_widget(grid_w)
        v.addWidget(c)
        c2 = Card()
        pick = QPushButton("Resim Seç…")
        pick.clicked.connect(self._pick_wallpaper)
        c2.add_row("Kendi resmin", pick)
        v.addWidget(c2)
        return w

    def _page_restore(self):
        w, v = self._body()
        c = Card()
        self.restore_btn = QPushButton("Orijinal Ayarlara Dön")
        self.restore_btn.setObjectName("danger")
        self.restore_btn.clicked.connect(self._restore)
        self.restore_row = c.add_row("Windows ayarlarını geri yükle", self.restore_btn, "")
        self.restore_sub = self.restore_row.findChild(QLabel, "rowSub")
        v.addWidget(c)
        c2 = Card()
        rex = QPushButton("Yeniden Başlat")
        rex.clicked.connect(self._restart_explorer)
        c2.add_row("Dosya Gezgini'ni yeniden başlat", rex,
                   "Vurgu rengi gibi bazı değişiklikler görev çubuğunda ancak bundan sonra görünür. "
                   "Açık Dosya Gezgini pencereleri kapanır.")
        v.addWidget(c2)
        c3 = Card()
        quit_btn = QPushButton("Zarif'ten Çık")
        quit_btn.clicked.connect(self.ctl.quit)
        c3.add_row("Dock ve menü çubuğunu kapat", quit_btn, "Windows ayarların olduğu gibi kalır.")
        v.addWidget(c3)
        return w

    # ---------------------------------------------------------------- eylemler
    def _set_dark(self, dark: bool):
        tweaks.set_dark(dark)
        self.theme._poll()

    def _set_accent(self, col: str):
        try:
            tweaks.set_accent(col)
        except OSError as ex:
            QMessageBox.warning(self, "Zarif", f"Windows vurgu rengi değiştirilemedi: {ex}")
        self.cfg.set("accent", col)

    def _screen_px(self) -> tuple[int, int]:
        scr = self.screen() or QGuiApplication.primaryScreen()
        dpr = scr.devicePixelRatio()
        return round(scr.size().width() * dpr), round(scr.size().height() * dpr)

    def _set_wallpaper_preset(self, name: str):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            path = wallpapers.ensure(name, *self._screen_px())
            tweaks.set_wallpaper(str(path))
        finally:
            QApplication.restoreOverrideCursor()
        self._sync()

    def _pick_wallpaper(self):
        start = str(Path.home() / "Pictures")
        path, _ = QFileDialog.getOpenFileName(self, "Duvar kâğıdı seç", start,
                                              "Resimler (*.png *.jpg *.jpeg *.bmp *.webp)")
        if path:
            tweaks.set_wallpaper(os.path.normpath(path))
            self._sync()

    def _apply_mac_look(self):
        dark = tweaks.is_dark()
        wp = "Gece" if dark else "Okyanus"
        text = ("Şunlar uygulanacak:\n\n"
                "•  Vurgu rengi: Mavi\n"
                "•  Şeffaflık efektleri: açık\n"
                "•  Windows görev çubuğu: gizli (Zarif'ten çıkınca geri gelir)\n"
                f"•  Duvar kâğıdı: “{wp}”\n"
                "•  Dock ve üst çentik: açık\n\n"
                "Açık/koyu mod olduğu gibi kalır. Mevcut ayarların önce yedeklenir.")
        if not self._yes_no("Mac Görünümünü Uygula", text):
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            tweaks.ensure_backup()
            tweaks.set_accent("#007AFF")
            self.cfg.set("accent", "#007AFF")
            tweaks.set_transparency(True)
            tweaks.set_taskbar_centered(True)
            self.cfg.set("hide_taskbar", True)
            tweaks.set_wallpaper(str(wallpapers.ensure(wp, *self._screen_px())))
            self.cfg.set("dock_enabled", True)
            self.cfg.set("menubar_enabled", True)
        except OSError as ex:
            QMessageBox.warning(self, "Zarif", f"Bazı ayarlar uygulanamadı: {ex}")
        finally:
            QApplication.restoreOverrideCursor()
        self._sync()

    def _restore(self):
        if not tweaks.has_backup():
            return
        if not self._yes_no("Geri Yükle", "Zarif'in değiştirdiği tüm Windows ayarları (renkler, şeffaflık, görev "
                                          "çubuğu, duvar kâğıdı) ilk değişiklikten önceki haline döndürülsün mü?"):
            return
        self.cfg.set("hide_taskbar", False)
        tweaks.restore()
        self.theme._poll()
        self._sync()
        QMessageBox.information(self, "Zarif", "Ayarlar geri yüklendi. Vurgu rengi görev çubuğunda tam görünmüyorsa "
                                               "Dosya Gezgini'ni yeniden başlat.")

    def _restart_explorer(self):
        if not self._yes_no("Dosya Gezgini", "Dosya Gezgini yeniden başlatılsın mı? Açık klasör pencereleri kapanır."):
            return
        winapi.restart_explorer()
        self.ctl.after_explorer_restart()

    def _set_startup(self, on: bool):
        if on:
            main = Path(__file__).resolve().parent.parent / "main.py"
            exe = Path(sys.executable)
            pyw = exe.with_name("pythonw.exe")
            cmd = f'"{pyw if pyw.exists() else exe}" "{main}"'
            winapi.set_startup(APP_NAME, cmd)
        else:
            winapi.set_startup(APP_NAME, None)

    # ---------------------------------------------------------------- senkron + tema
    def showEvent(self, e):
        super().showEvent(e)
        self._sync()

    def _sync(self):
        for key, t in self.toggles.items():
            if key.startswith("cfg:"):
                t.set_silently(bool(self.cfg.get(key[4:])))
            elif key.startswith("sys:"):
                t.set_silently(bool(t._getter()))
            elif key == "startup":
                t.set_silently(winapi.startup_enabled(APP_NAME))
        dark = tweaks.is_dark()
        self.mode_dark.setChecked(dark)
        self.mode_light.setChecked(not dark)
        for name, card in getattr(self, "dock_theme_cards", {}).items():
            card.setChecked(self.ctl.dock_themes.name == name)
        acc = (self.cfg.get("accent") or "").lower()
        for b in self.accent_group.buttons():
            b.setChecked(b.color.name().lower() == acc)
        self.tb_autohide_row.setEnabled(not self.cfg.get("hide_taskbar"))
        has = tweaks.has_backup()
        self.restore_btn.setEnabled(has)
        if self.restore_sub:
            self.restore_sub.setText(f"Yedek tarihi: {tweaks.backup_time()}" if has
                                     else "Henüz bir değişiklik yapılmadı; geri yüklenecek yedek yok.")
        for t in self.findChildren(QAbstractButton):
            t.update()

    def _apply_theme(self):
        p = self.theme.pal()
        acc = self.theme.accent
        self.setStyleSheet(f"""
            * {{ font-family: "{ui_font_family()}"; }}
            SettingsWindow, QWidget#page, QMessageBox, QDialog {{ background: {rgba(p['window'])}; }}
            QLabel {{ color: {rgba(p['text'])}; background: transparent; font-size: 13px; }}
            QLabel#pageTitle {{ font-size: 22px; font-weight: 600; padding-bottom: 4px; }}
            QLabel#heroTitle {{ font-size: 17px; font-weight: 600; }}
            QLabel#section {{ color: {rgba(p['text2'])}; font-size: 12px; font-weight: 600; padding: 8px 4px 0 4px; }}
            QLabel#rowSub {{ color: {rgba(p['text2'])}; font-size: 11px; }}
            QFrame#card {{ background: {rgba(p['card'])}; border: 1px solid {rgba(p['border'])}; border-radius: 10px; }}
            QFrame#sep {{ background: {rgba(p['sep'])}; border: none; }}
            QListWidget#sidebar {{ background: {rgba(p['sidebar'])}; border: none; border-right: 1px solid {rgba(p['border'])};
                padding: 16px 10px; outline: 0; color: {rgba(p['text'])}; font-size: 13px; }}
            QListWidget#sidebar::item {{ padding: 6px 6px; border-radius: 7px; margin: 1px 0; }}
            QListWidget#sidebar::item:selected {{ background: {acc.name()}; color: white; }}
            QListWidget#sidebar::item:hover:!selected {{ background: {rgba(p['hover'])}; }}
            QPushButton {{ background: {rgba(p['btn'])}; color: {rgba(p['text'])}; border: 1px solid {rgba(p['border'])};
                border-radius: 6px; padding: 5px 14px; font-size: 13px; }}
            QPushButton:hover {{ background: {rgba(p['btn_hover'])}; }}
            QPushButton:disabled {{ color: {rgba(p['text2'])}; }}
            QPushButton#primary {{ background: {acc.name()}; color: white; border: none; padding: 8px 18px; font-weight: 600; }}
            QPushButton#primary:hover {{ background: {acc.lighter(110).name()}; }}
            QPushButton#primary:disabled {{ background: {rgba(p['btn'])}; color: {rgba(p['text2'])};
                border: 1px solid {rgba(p['border'])}; }}
            QPushButton#danger {{ color: #FF3B30; }}
            QPushButton#danger:disabled {{ color: {rgba(p['text2'])}; }}
            QSlider::groove:horizontal {{ height: 4px; background: {rgba(p['slider_bg'])}; border-radius: 2px; }}
            QSlider::sub-page:horizontal {{ background: {acc.name()}; border-radius: 2px; }}
            QSlider::handle:horizontal {{ background: white; border: 1px solid rgba(0,0,0,60); width: 18px; height: 18px;
                margin: -8px 0; border-radius: 9px; }}
            QComboBox {{ background: {rgba(p['btn'])}; color: {rgba(p['text'])}; border: 1px solid {rgba(p['border'])};
                border-radius: 6px; padding: 5px 10px; font-size: 13px; }}
            QComboBox:disabled {{ color: {rgba(p['text2'])}; }}
            QComboBox::drop-down {{ border: none; width: 22px; }}
            QComboBox QAbstractItemView {{ background: {rgba(p['card'])}; color: {rgba(p['text'])};
                selection-background-color: {acc.name()}; selection-color: white; border: 1px solid {rgba(p['border'])};
                outline: 0; }}
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
            QScrollBar::handle:vertical {{ background: {rgba(p['sep'])}; border-radius: 4px; min-height: 30px; margin: 2px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        """)
        # Windows 11 başlık çubuğunu koyu/açık moda uydur
        try:
            import ctypes
            val = ctypes.c_int(1 if self.theme.dark else 0)
            winapi.dwmapi.DwmSetWindowAttribute(int(self.winId()), 20, ctypes.byref(val), 4)
        except Exception:
            pass
        self.update()
