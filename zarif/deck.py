"""Deck: görev çubuğunun yerine tek, sürüklenebilir yuvarlak bir simge.

Simgeyi ekranda istediğin yere sürükle; konumu hatırlanır. Üzerine gelince (ya da
tıklayınca) sabitli ve açık uygulamalar simgenin iki yanına yayılır; simge ekranın
sağ/sol kenarındaysa yukarı ve aşağı yayılır. Tam panel sağ tık menüsünde. Sağ tık: kısayollar ve ayarlar.
Dosya ya da kısayolu simgenin üstüne bırakınca Deck'e sabitlenir.
"""
from __future__ import annotations

import os
import random
import time

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QGuiApplication, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from . import dock_theme, icons, robot, soft, winapi
from .apps import running_entry
from .dock import EXCLUDED, Dock, is_stack, match_of


# ---------------------------------------------------------------- ortak eylemler
def activate(ctl, data: dict, windows: list):
    target = data.get("target", "")
    try:
        if target == "builtin:start":
            ctl.open_launchpad()
        elif target == "builtin:trash":
            winapi.launch("shell:RecycleBinFolder")
        elif windows:
            winapi.activate_window(windows[0].hwnd)
        elif target == "builtin:settings":
            os.startfile("ms-settings:")
        else:
            winapi.launch(target, data.get("args"))
    except OSError as ex:
        ctl.notify("Açılamadı", f"{data.get('name', '')}: {ex.strerror or ex}")


def pin(cfg, data: dict):
    apps = list(cfg.get("dock_apps") or [])
    first_stack = next((i for i, d in enumerate(apps) if is_stack(d)), len(apps))
    apps.insert(first_stack, dict(data))
    cfg.set("dock_apps", apps)


def unpin(cfg, data: dict):
    t = data.get("target", "").lower()
    cfg.set("dock_apps", [d for d in (cfg.get("dock_apps") or []) if d.get("target", "").lower() != t])


def app_menu(ctl, parent, data: dict, windows: list, pinned: bool, before_exec=None):
    m = ctl.theme.make_menu(parent)
    for w in windows[:10]:
        title = w.title if len(w.title) <= 48 else w.title[:45] + "…"
        m.addAction(title, lambda h=w.hwnd: winapi.activate_window(h))
    if windows:
        m.addSeparator()
    target = data.get("target", "")
    if not target.startswith("builtin:") and os.path.exists(target):
        m.addAction("Dosya Gezgini'nde Göster", lambda: winapi.reveal_in_explorer(target))
    if pinned:
        if target != "builtin:trash":
            m.addAction("Deck'ten Kaldır", lambda: unpin(ctl.cfg, data))
    else:
        m.addAction("Deck'te Tut", lambda: pin(ctl.cfg, data))
    if windows:
        m.addSeparator()
        m.addAction("Kapat", lambda ws=list(windows): [winapi.close_window(w.hwnd) for w in ws])
    if before_exec:
        before_exec()
    return m


# ---------------------------------------------------------------- panel
class DeckPanel(QWidget):
    M = 20          # gölge payı
    P = 16
    COLS = 5
    CELL_W, CELL_H = 92, 98
    ICON = 54

    def __init__(self, deck):
        flags = Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
        super().__init__(None, flags)
        self.deck, self.ctl, self.cfg, self.theme = deck, deck.ctl, deck.cfg, deck.theme
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.hidden_at = 0.0
        self.sections: list[tuple[str, list[dict]]] = []
        self.cells: list[tuple[QRectF, dict]] = []
        self.hover = -1
        self.press = -1
        self.menu_open = False

    def build(self):
        windows = self.ctl.watcher.windows
        pinned = self.cfg.get("dock_apps") or []
        apps = [d for d in pinned if not is_stack(d)]
        stacks = [d for d in pinned if is_stack(d)]
        pinned_matches = {match_of(d) for d in pinned}
        running = []
        for base, wins in sorted(windows.items()):
            if base in pinned_matches or base in EXCLUDED:
                continue
            running.append({"name": winapi.app_display_name(wins[0]), "target": wins[0].exe, "match": base})

        def entry(d, is_pinned):
            m = match_of(d)
            return {"data": d, "pinned": is_pinned, "windows": windows.get(m, []) if m else []}
        self.sections = [("Uygulamalar", [entry(d, True) for d in apps])]
        if running:
            self.sections.append(("Açık", [entry(d, False) for d in running]))
        if stacks:
            self.sections.append(("Klasörler", [entry(d, True) for d in stacks]))
        tiles, dark = bool(self.cfg.get("dock_tiles")), self.theme.dark
        for _t, items in self.sections:
            for it in items:
                it["pm"] = icons.app_pixmap(it["data"], tiles, dark)
        rows = sum((len(items) + self.COLS - 1) // self.COLS for _t, items in self.sections)
        h = self.P * 2 + len(self.sections) * 26 + rows * self.CELL_H + (len(self.sections) - 1) * 8
        w = self.P * 2 + self.COLS * self.CELL_W
        self.setFixedSize(w + 2 * self.M, h + 2 * self.M)

    def popup_near(self, btn: QRect):
        if time.monotonic() - self.hidden_at < 0.25:
            return
        self.build()
        scr = QGuiApplication.screenAt(btn.center()) or QGuiApplication.primaryScreen()
        sg = scr.geometry()
        x = btn.center().x() - self.width() // 2
        x = max(sg.x(), min(x, sg.right() - self.width() + 1))
        if btn.center().y() > sg.center().y():  # simge altta: panel üstte açılsın
            y = btn.top() - self.height() + self.M - 6
        else:
            y = btn.bottom() - self.M + 6
        y = max(sg.y(), min(y, sg.bottom() - self.height() + 1))
        self.move(x, y)
        self.hover = -1
        self.show()

    def hideEvent(self, e):
        self.hidden_at = time.monotonic()
        self.deck.update()
        super().hideEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
                         | QPainter.RenderHint.TextAntialiasing)
        pal = soft.palette(self.theme.dark)
        panel = QRectF(self.M, self.M, self.width() - 2 * self.M, self.height() - 2 * self.M)
        soft.shadow(p, panel, 28, pal, 2.0)
        soft.surface(p, panel, 28, pal, "panel", raised=False)
        self.cells = []
        x0, y = panel.x() + self.P, panel.y() + self.P
        label_f = self.theme.font(11)
        fm = QFontMetricsF(label_f)
        idx = 0
        for si, (title, items) in enumerate(self.sections):
            p.setFont(self.theme.font(11, QFont.Weight.DemiBold))
            p.setPen(pal["text2"])
            p.drawText(QRectF(x0 + 6, y, 300, 22), Qt.AlignmentFlag.AlignVCenter, title.upper())
            y += 26
            for i, it in enumerate(items):
                cx = x0 + (i % self.COLS) * self.CELL_W
                cy = y + (i // self.COLS) * self.CELL_H
                cell = QRectF(cx + 2, cy, self.CELL_W - 4, self.CELL_H - 6)
                if idx == self.hover:
                    soft.surface(p, cell, 18, pal, "tile")
                ir = QRectF(cell.center().x() - self.ICON / 2, cell.y() + 8, self.ICON, self.ICON)
                if it["pm"] is not None:
                    p.drawPixmap(ir, it["pm"], QRectF(it["pm"].rect()))
                p.setFont(label_f)
                p.setPen(pal["text"])
                name = fm.elidedText(it["data"].get("name", ""), Qt.TextElideMode.ElideRight, cell.width() - 6)
                p.drawText(QRectF(cell.x() + 3, ir.bottom() + 6, cell.width() - 6, 16),
                           Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, name)
                if it["windows"]:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(pal["dot_on"])
                    p.drawEllipse(QPointF(cell.center().x(), cell.bottom() - 3), 2.2, 2.2)
                self.cells.append((cell, it))
                idx += 1
            rows = (len(items) + self.COLS - 1) // self.COLS
            y += rows * self.CELL_H + 8

    def _index_at(self, pos) -> int:
        for i, (r, _it) in enumerate(self.cells):
            if r.contains(pos):
                return i
        return -1

    def mouseMoveEvent(self, e):
        i = self._index_at(e.position())
        if i != self.hover:
            self.hover = i
            self.setCursor(Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor)
            if i >= 0:
                self.setToolTip(self.cells[i][1]["data"].get("name", ""))
            self.update()

    def mousePressEvent(self, e):
        if not QRectF(self.rect()).adjusted(self.M, self.M, -self.M, -self.M).contains(e.position()):
            self.hide()
            return
        self.press = self._index_at(e.position())

    def mouseReleaseEvent(self, e):
        i = self._index_at(e.position())
        pressed, self.press = self.press, -1
        if i < 0 or i != pressed:
            return
        it = self.cells[i][1]
        if e.button() == Qt.MouseButton.RightButton:
            m = app_menu(self.ctl, self, it["data"], it["windows"], it["pinned"])
            m.exec(e.globalPosition().toPoint())
            self.build()
            self.update()
        elif e.button() == Qt.MouseButton.LeftButton:
            self.hide()
            activate(self.ctl, it["data"], it["windows"])


# ---------------------------------------------------------------- yelpaze
def _collect(ctl, cfg) -> list[dict]:
    """Sabitli uygulamalar, açık (sabitsiz) uygulamalar, klasörler: sırayla, grup etiketiyle."""
    windows = ctl.watcher.windows
    pinned = cfg.get("dock_apps") or []
    pinned_matches = {match_of(d) for d in pinned}
    out = []

    def add(d, is_pinned, group):
        m = match_of(d)
        out.append({"data": d, "pinned": is_pinned, "group": group,
                    "windows": windows.get(m, []) if m else []})
    for d in pinned:
        if not is_stack(d) and d.get("target") != "builtin:start":  # Uygulamalar yerine arama var
            add(d, True, 0)
    apps = getattr(ctl, "apps", None)
    for base, wins in sorted(windows.items(), key=lambda kv: winapi.app_display_name(kv[1][0]).casefold()):
        if base in pinned_matches or base in EXCLUDED:
            continue
        add(running_entry(apps, base, wins), False, 1)
    for d in pinned:
        if is_stack(d):
            add(d, True, 2)
    return out


def _ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


class DeckFan(QWidget):
    """Deck'in üzerine gelince uygulamalar iki yana (kenardaysa yukarı/aşağı) yayılır."""
    CELL = 56       # bir simgenin adımı
    ICON = 48
    THICK = 68      # kapsülün kalınlığı
    GAP = 12        # deck ile kapsül arası
    SEP = 14        # gruplar arası ek boşluk
    M = 22          # gölge payı
    LABEL = 44      # yatayda etiket balonu için yer
    LABEL_W = 220   # dikeyde etiket balonu için yer

    def __init__(self, deck):
        flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.NoDropShadowWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.deck, self.ctl, self.cfg, self.theme = deck, deck.ctl, deck.cfg, deck.theme
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setWindowTitle("Zarif Deck Yelpaze")
        self.items: list[dict] = []
        self.sides: list[dict] = []     # {"rect": QRectF (yerel), "dir": QPointF, "items": [...]}
        self.vertical = False
        self.label_side = "top"
        self.hover = -1
        self.press = -1
        self.menu_open = False
        self.t = 0.0
        self.closing = False
        self._outside_since = 0.0
        self.cell = self.CELL
        self.thick = self.THICK
        self.hv: dict[int, float] = {}   # öğe → büyüme ilerlemesi (0..1)
        self._search = None
        self._preview = None
        self._pv_index = -1
        self._pv_outside = 0.0
        self._pv_timer = QTimer(self)
        self._pv_timer.setSingleShot(True)
        self._pv_timer.timeout.connect(self._hover_preview)
        self._hv_last = 0.0
        self._hv_timer = QTimer(self)
        self._hv_timer.setInterval(16)
        self._hv_timer.timeout.connect(self._hv_step)
        deck.ctl.dock_themes.changed.connect(self._on_theme)

        self.anim = QVariantAnimation(self)
        self.anim.valueChanged.connect(self._on_anim)
        self.anim.finished.connect(self._anim_done)
        self.poll = QTimer(self)
        self.poll.setInterval(50)
        self.poll.timeout.connect(self._check_cursor)

    def _on_theme(self):
        if self.isVisible():
            self.update()

    @property
    def shown(self) -> bool:
        return self.isVisible() and not self.closing

    # ---------------------------------------------------------------- yerleşim
    def _w(self, it: dict) -> float:
        """Öğenin şerit boyunca kapladığı yer: arama çubuğu yatayda geniştir."""
        return self.cell * 2.9 if it.get("kind") == "search" and not self.vertical else self.cell

    def _side_len(self, items: list[dict]) -> float:
        if not items:
            return 0.0
        seps = sum(1 for a, b in zip(items, items[1:]) if a["group"] != b["group"])
        return 8 * 2 + sum(self._w(it) for it in items) + seps * self.SEP

    def _layout(self) -> bool:
        self.items = [{"kind": "search", "data": {"name": "Uygulama ara"}, "group": -1, "windows": [],
                       "pinned": False}] + _collect(self.ctl, self.cfg)
        btn = self.deck.button_rect()
        c = QPointF(btn.center().x() + 0.5, btn.center().y() + 0.5)
        scr = QGuiApplication.screenAt(btn.center()) or QGuiApplication.primaryScreen()
        g = QRectF(scr.geometry())
        edge = g.width() * 0.12
        self.vertical = c.x() < g.left() + edge or c.x() > g.right() - edge
        half = btn.width() / 2 + self.GAP
        if self.vertical:
            room_a = c.y() - g.top() - half - 8          # yukarı
            room_b = g.bottom() - c.y() - half - 8       # aşağı
        else:
            room_a = c.x() - g.left() - half - 8         # sol
            room_b = g.right() - c.x() - half - 8        # sağ

        def fits(items, room):
            return self._side_len(items) <= room

        items = list(self.items)

        def split(its):
            """İki tarafa sığan, dengeye en yakın bölme noktası (yoksa None)."""
            n = len(its)
            mid = (n + 1) // 2
            for k in sorted(range(n + 1), key=lambda k: abs(k - mid)):
                if fits(its[:k], room_a) and fits(its[k:], room_b):
                    return k
            return None

        # sığmazsa önce simgeleri küçült; yine sığmazsa sırayla klasörleri, açık olmayan sabitli
        # uygulamaları çıkar. Arama çubuğu ve açık uygulamalar her zaman kalır.
        self.cell = self.CELL
        min_cell = 40 if self.vertical else 46
        while self.cell > min_cell and split(items) is None:
            self.cell -= 1
        for drop in (lambda it: it["group"] == 2, lambda it: it["group"] == 0 and not it["windows"],
                     lambda it: it["group"] == 0):
            while split(items) is None:
                j = next((j for j in range(len(items) - 1, -1, -1) if drop(items[j])), None)
                if j is None:
                    break
                items.pop(j)
        while split(items) is None and len(items) > 1:  # son çare: en sondakini çıkar (arama hariç)
            items.pop()
        k = split(items) or 0
        a, b = items[:k], items[k:]
        self.items = a + b

        # kapsüller (global koordinatta)
        th = self.thick = self.cell + 12
        caps = []
        la, lb = self._side_len(a), self._side_len(b)
        if self.vertical:
            if a:
                caps.append((QRectF(c.x() - th / 2, c.y() - half - la, th, la), a, -1))
            if b:
                caps.append((QRectF(c.x() - th / 2, c.y() + half, th, lb), b, +1))
        else:
            if a:
                caps.append((QRectF(c.x() - half - la, c.y() - th / 2, la, th), a, -1))
            if b:
                caps.append((QRectF(c.x() + half, c.y() - th / 2, lb, th), b, +1))

        hull = QRectF(btn)
        for r, _it, _d in caps:
            hull = hull.united(r)
        ml = mt = mr = mb = float(self.M)
        if self.vertical:
            self.label_side = "left" if c.x() > g.center().x() else "right"
            if self.label_side == "left":
                ml = self.LABEL_W
            else:
                mr = self.LABEL_W
        else:
            self.label_side = "top" if c.y() > g.top() + 120 else "bottom"
            if self.label_side == "top":
                mt = self.LABEL
            else:
                mb = self.LABEL
        win = hull.adjusted(-ml, -mt, mr, mb).toAlignedRect()
        self.setGeometry(win)
        off = QPointF(win.topLeft())
        self.center = c - off
        self.hull = QRectF(hull).translated(-off)
        self.hull_global = QRectF(hull)

        # hücreler
        self.sides = []
        for r, its, d in caps:
            r = r.translated(-off)
            cells = []
            # a tarafında öğeler dışarıdan içe sıralı; konumlar kapsülün başından itibaren
            pos = 8.0
            for i, it in enumerate(its):
                if i and its[i - 1]["group"] != it["group"]:
                    pos += self.SEP
                w = self._w(it)
                if self.vertical:
                    cell = QRectF(r.x() + (th - self.cell) / 2, r.y() + pos, self.cell, self.cell)
                else:
                    cell = QRectF(r.x() + pos, r.y() + (th - self.cell) / 2, w, self.cell)
                cells.append(cell)
                pos += w
            seps = []
            pos = 8.0
            for i, it in enumerate(its):
                if i and its[i - 1]["group"] != it["group"]:
                    seps.append(pos + self.SEP / 2)
                    pos += self.SEP
                pos += self._w(it)
            self.sides.append({"rect": r, "dir": d, "items": its, "cells": cells, "seps": seps})
        # logoları açılış animasyonundan önce hazırla (takılma olmasın)
        px = max(16, round(self.cell * dock_theme.ICON / self.CELL * dock_theme.HOVER * self.devicePixelRatioF()))
        px = int((px + 7) // 8 * 8)
        for it in self.items:
            if it.get("kind") != "search":
                dock_theme.logo(it["data"], self.ctl.dock_themes.name, px)
        self.hv.clear()
        return True

    # ---------------------------------------------------------------- aç / kapa
    def open(self):
        if self.deck._dragging or self.deck.fullscreen or self.deck.panel.isVisible():
            return
        if self.isVisible() and not self.closing:
            return
        if not self.isVisible():
            if not self._layout():
                return
            self.t = 0.0
            self.hover = -1
        self.closing = False
        self._outside_since = 0.0
        self.show()
        self.deck.raise_()
        self._run(1.0, 260)
        self.poll.start()
        self.deck.update()

    def close_fan(self, fast=False):
        if not self.isVisible() or self.closing:
            return
        self.closing = True
        self.hover = -1
        self._pv_timer.stop()
        if self._preview is not None and self._preview.isVisible():
            self._preview.hide()
        self._run(0.0, 90 if fast else 170)
        self.deck.update()

    def _run(self, end: float, ms: int):
        self.anim.stop()
        self.anim.setStartValue(self.t)
        self.anim.setEndValue(end)
        self.anim.setDuration(max(1, round(ms * abs(end - self.t))))
        self.anim.setEasingCurve(QEasingCurve.Type.Linear)
        self.anim.start()

    def _on_anim(self, v):
        self.t = float(v)
        self.update()

    def _anim_done(self):
        if self.closing and self.t <= 0.001:
            self.closing = False
            self.poll.stop()
            self.hide()
            self.deck.update()

    def _check_cursor(self):
        if self.menu_open or self.deck._dragging:
            return
        pos = QPointF(QCursor.pos())
        inside = self.hull_global.adjusted(-10, -10, 10, 10).contains(pos)
        pv = self._preview if (self._preview is not None and self._preview.isVisible()) else None
        if pv is not None:
            pg = QRectF(pv.geometry()).adjusted(-8, -8, 8, 8)
            cell = self._cell_global(self._pv_index) if self._pv_index >= 0 else QRectF()
            bridge = pg.united(cell) if not cell.isNull() else pg  # hücre ile önizleme arasındaki boşluk
            over_pv = pg.contains(pos) or (bridge.contains(pos) and not inside)
            on_item = cell.adjusted(-4, -4, 4, 4).contains(pos) if not cell.isNull() else False
            if over_pv or on_item:
                self._pv_outside = 0.0
            else:
                now = time.monotonic()
                if not self._pv_outside:
                    self._pv_outside = now
                elif now - self._pv_outside > 0.25:
                    pv.hide()
            inside = inside or over_pv
        if inside:
            self._outside_since = 0.0
            if self.closing:
                self.open()
            return
        now = time.monotonic()
        if not self._outside_since:
            self._outside_since = now
        elif now - self._outside_since > 0.28:
            self.close_fan()

    # ---------------------------------------------------------------- çizim
    def _geom(self, side: dict, i: int) -> tuple[QRectF, float]:
        """Animasyon anındaki hücre ve görünürlük: içten dışa doğru açılır."""
        cells = side["cells"]
        n = len(cells)
        # i'nin deck'e uzaklık sırası
        order = (n - 1 - i) if side["dir"] < 0 else i
        delay = order * 0.035
        tt = max(0.0, min(1.0, (self.t - delay) / max(0.3, 1 - delay)))
        e = _ease_out(tt)
        cell = cells[i]
        # hücre merkezini deck merkezinden hedefe kaydır
        target = cell.center()
        cur = self.center + (target - self.center) * e
        return QRectF(cur.x() - cell.width() / 2, cur.y() - cell.height() / 2, cell.width(), cell.height()), tt

    def _cap_rect(self, side: dict) -> QRectF:
        r = side["rect"]
        e = _ease_out(min(1.0, self.t * 1.15))
        if self.vertical:
            L = r.height() * e
            return QRectF(r.x(), r.bottom() - L, r.width(), L) if side["dir"] < 0 else QRectF(r.x(), r.y(), r.width(), L)
        L = r.width() * e
        return QRectF(r.right() - L, r.y(), L, r.height()) if side["dir"] < 0 else QRectF(r.x(), r.y(), L, r.height())

    def paintEvent(self, _e):
        if not self.sides:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
                         | QPainter.RenderHint.TextAntialiasing)
        themes = self.ctl.dock_themes
        T = themes.spec()
        dpr = self.devicePixelRatioF()
        rad = self.thick / 2
        origin = QPointF(self.mapToGlobal(QPoint(0, 0)))
        p.setOpacity(min(1.0, self.t * 1.6))
        for side in self.sides:
            cap = self._cap_rect(side)
            if cap.width() < 2 or cap.height() < 2:
                continue
            dock_theme.paint_dock(p, cap, T, getattr(self.ctl, "wallblur", None), origin)
        p.setOpacity(1.0)
        base = self.cell * dock_theme.ICON / self.CELL   # 56'lık hücrede 48 px
        idx = 0
        hover_info = None
        for side in self.sides:
            cap = self._cap_rect(side)
            p.save()
            p.setClipPath(soft.rounded(cap, rad))
            # grup ayraçları
            if self.t > 0.6:
                p.setPen(QPen(T["sep"], 1.0))
                for sp in side["seps"]:
                    r = side["rect"]
                    if self.vertical:
                        y = r.y() + sp
                        p.drawLine(QPointF(r.x() + 18, y), QPointF(r.right() - 18, y))
                    else:
                        x = r.x() + sp
                        p.drawLine(QPointF(x, r.y() + 18), QPointF(x, r.bottom() - 18))
            for i, it in enumerate(side["items"]):
                cell, tt = self._geom(side, i)
                if tt <= 0:
                    idx += 1
                    continue
                p.setOpacity(min(1.0, tt * 1.4))
                h = self.hv.get(idx, 0.0)
                if it.get("kind") == "search":
                    self._paint_search(p, T, cell, base, h, tt)
                    idx += 1
                    continue
                grow = 1 + (dock_theme.HOVER - 1) * _ease_out(h)
                size = base * grow * (0.6 + 0.4 * _ease_out(tt))
                c = cell.center()
                ir = QRectF(c.x() - size / 2, c.y() - size / 2, size, size)
                dock_theme.paint_icon(p, ir, it["data"], themes, dpr, base)
                if it["windows"]:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(T["accent"])
                    if self.vertical:
                        dot = QPointF(cell.left() - 2.6, c.y())
                    else:
                        dot = QPointF(c.x(), cell.bottom() + 3.2)
                    p.drawEllipse(dot, 2.2, 2.2)
                if idx == self.hover and not self.closing:
                    hover_info = (cell, it)
                    if it.get("kind") == "search" and not self.vertical:
                        hover_info = None
                idx += 1
            p.restore()
        p.setOpacity(1.0)
        if hover_info:
            self._label(p, T, *hover_info)

    def _paint_search(self, p: QPainter, T: dict, cell: QRectF, base: float, h: float, tt: float):
        """Arama çubuğu: yatayda geniş hap, dikeyde kare; büyüme hücreden taşmaz."""
        k = (1 + 0.05 * _ease_out(h)) * (0.6 + 0.4 * _ease_out(tt))
        c = cell.center()
        hgt = base * k
        w = (cell.width() - 8) * k if not self.vertical else hgt
        r = QRectF(c.x() - w / 2, c.y() - hgt / 2, w, hgt)
        rad = dock_theme.RADIUS * hgt / dock_theme.ICON if self.vertical else hgt / 2
        path = soft.rounded(r, rad)
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, T["plate_top"])
        g.setColorAt(1, T["plate_bot"])
        p.fillPath(path, g)
        p.setPen(QPen(T["accent"] if h > 0.5 else T["plate_border"], 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad - 0.5, rad - 0.5)
        # büyüteç
        s = hgt / 48
        gx = r.left() + (hgt * 0.55 if not self.vertical else w / 2 - 2 * s)
        gc = QPointF(gx, c.y() - 2 * s)
        col = QColor(T["text"])
        p.setPen(QPen(col, 2.2 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawEllipse(gc, 7.5 * s, 7.5 * s)
        p.drawLine(gc + QPointF(5.4 * s, 5.4 * s), gc + QPointF(10.5 * s, 10.5 * s))
        if not self.vertical:
            col.setAlphaF(0.62)
            p.setPen(col)
            p.setFont(self.theme.font(12))
            p.drawText(QRectF(gx + 16 * s, r.top(), r.right() - gx - 20 * s, r.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Uygulama ara")

    def _label(self, p: QPainter, T: dict, cell: QRectF, it: dict):
        name = it["data"].get("name", "")
        if not name:
            return
        f = self.theme.font(11, QFont.Weight.Medium)
        fm = QFontMetricsF(f)
        name = fm.elidedText(name, Qt.TextElideMode.ElideRight, self.LABEL_W - 40)
        w, h = fm.horizontalAdvance(name) + 22, 26
        if self.label_side == "top":
            r = QRectF(cell.center().x() - w / 2, self.hull.top() - h - 8, w, h)
        elif self.label_side == "bottom":
            r = QRectF(cell.center().x() - w / 2, self.hull.bottom() + 8, w, h)
        elif self.label_side == "left":
            r = QRectF(self.hull.left() - w - 10, cell.center().y() - h / 2, w, h)
        else:
            r = QRectF(self.hull.right() + 10, cell.center().y() - h / 2, w, h)
        r.moveLeft(max(2.0, min(r.left(), self.width() - w - 2)))
        dock_theme._shadow(p, r, h / 2, T["shadow_col"], 0.9 * max(0.35, T["dock_shadow"]))
        path = soft.rounded(r, h / 2)
        p.fillPath(path, T["label_bg"])
        p.setPen(QPen(T["label_border"], 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), h / 2 - 0.5, h / 2 - 0.5)
        p.setFont(f)
        p.setPen(T["label_text"])
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, name)

    # ---------------------------------------------------------------- hover büyümesi
    def _set_hover(self, i: int):
        if i == self.hover:
            return
        self.hover = i
        self.setCursor(Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor)
        # açık penceresi olan uygulamanın üstünde bekleyince pencere önizlemeleri
        it = self._item(i) if i >= 0 else {}
        if it.get("windows") and it.get("kind") != "search":
            pv_on = self._preview is not None and self._preview.isVisible()
            if not (pv_on and self._pv_index == i):
                self._pv_timer.start(140 if pv_on else 420)
        else:
            self._pv_timer.stop()
        self._hv_last = time.monotonic()
        if not self._hv_timer.isActive():
            self._hv_timer.start()
        self.update()

    def _hv_step(self):
        now = time.monotonic()
        dt = min(0.05, now - self._hv_last)
        self._hv_last = now
        moving = False
        keys = set(self.hv) | ({self.hover} if self.hover >= 0 else set())
        for k in keys:
            target = 1.0 if (k == self.hover and not self.closing) else 0.0
            v = self.hv.get(k, 0.0)
            if v != target:
                v = min(target, v + dt / 0.14) if target > v else max(target, v - dt / 0.18)
                moving = True
            if v <= 0 and target == 0:
                self.hv.pop(k, None)
            else:
                self.hv[k] = v
        if not moving:
            self._hv_timer.stop()
        self.update()

    # ---------------------------------------------------------------- fare
    def _index_at(self, pos: QPointF) -> int:
        idx = 0
        for side in self.sides:
            for cell in side["cells"]:
                if cell.contains(pos):
                    return idx
                idx += 1
        return -1

    def _item(self, i: int) -> dict:
        for side in self.sides:
            if i < len(side["items"]):
                return side["items"][i]
            i -= len(side["items"])
        return {}

    def mouseMoveEvent(self, e):
        self._set_hover(self._index_at(e.position()) if self.t > 0.5 else -1)

    def leaveEvent(self, _e):
        self._set_hover(-1)

    def mousePressEvent(self, e):
        self.press = self._index_at(e.position())
        if self.press < 0 and not self.hull.contains(e.position()):
            self.close_fan(fast=True)

    def mouseReleaseEvent(self, e):
        i = self._index_at(e.position())
        pressed, self.press = self.press, -1
        if i < 0 or i != pressed:
            return
        it = self._item(i)
        if it.get("kind") == "search":
            if e.button() == Qt.MouseButton.LeftButton:
                self._open_popup("search", i)
            return
        if e.button() == Qt.MouseButton.RightButton:
            self.menu_open = True
            try:
                m = app_menu(self.ctl, self, it["data"], it["windows"], it["pinned"])
                m.exec(e.globalPosition().toPoint())
            finally:
                self.menu_open = False
            if self.isVisible():
                self._layout()
                self.update()
        elif e.button() == Qt.MouseButton.LeftButton:
            if len(it["windows"]) > 1:  # birden çok pencere: önizlemelerden seç
                self._open_popup("preview", i)
                return
            self.close_fan(fast=True)
            activate(self.ctl, it["data"], it["windows"])

    # ---------------------------------------------------------------- açılır pencereler
    def _cell_global(self, i: int) -> QRectF:
        idx = 0
        for side in self.sides:
            for cell in side["cells"]:
                if idx == i:
                    return cell.translated(QPointF(self.mapToGlobal(QPoint(0, 0))))
                idx += 1
        return QRectF()

    def _open_popup(self, kind: str, i: int):
        from .deck_popups import SearchPopup, WindowPreview
        side = self.label_side if not self.vertical else ("left" if self.label_side == "left" else "right")
        anchor = self._cell_global(i)
        # şeridin tamamının dışına açılsın
        hull = self.hull_global
        if side == "top":
            anchor.setTop(hull.top()); anchor.setBottom(hull.top())
        elif side == "bottom":
            anchor.setTop(hull.bottom()); anchor.setBottom(hull.bottom())
        elif side == "left":
            anchor.setLeft(hull.left()); anchor.setRight(hull.left())
        else:
            anchor.setLeft(hull.right()); anchor.setRight(hull.right())
        if kind == "search":
            self.menu_open = True
            self._set_hover(-1)
            if self._preview is not None:
                self._preview.hide()
            if self._search is None:
                self._search = SearchPopup(self.ctl)
                self._search.closed.connect(self._popup_closed)
            self._search.popup_at(anchor, side)
        else:
            if self._preview is None:
                self._preview = WindowPreview(self.ctl)
                self._preview.closed.connect(self._preview_closed)
            it = self._item(i)
            self._pv_index, self._pv_outside = i, 0.0
            self._preview.popup_for(it["data"], it["windows"], anchor, side)
            self.raise_()

    def _preview_closed(self):
        self._pv_index = -1

    def _hover_preview(self):
        i = self.hover
        if i < 0 or self.closing or self.menu_open:
            return
        it = self._item(i)
        if it.get("windows") and it.get("kind") != "search":
            self._open_popup("preview", i)

    def _popup_closed(self):
        self.menu_open = False
        self._outside_since = 0.0


# ---------------------------------------------------------------- simge
class Deck(QWidget):
    SIZE = 60
    PAD = 64  # gölge, buhar ve küfür balonu payı (saydam kısım tıklamayı geçirir)

    def __init__(self, ctl):
        flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.NoDropShadowWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.ctl, self.cfg, self.theme = ctl, ctl.cfg, ctl.theme
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setWindowTitle("Zarif Deck")
        self.setFixedSize(self.SIZE + 2 * self.PAD, self.SIZE + 2 * self.PAD)
        self.panel = DeckPanel(self)
        self.fan = DeckFan(self)
        self._dwell = QTimer(self)
        self._dwell.setSingleShot(True)
        self._dwell.setInterval(140)
        self._dwell.timeout.connect(self._dwell_done)
        self.hovered = False
        self.over = False          # imleç robotun üstünde mi
        self.mood = 0.0            # 0 mutlu, 1 sinirli
        self._last_tick = time.monotonic()
        self._next_blink = self._last_tick + random.uniform(2.0, 5.0)
        self._blink_start = 0.0
        self._tick = QTimer(self)
        self._tick.setInterval(80)
        self._tick.timeout.connect(self._animate)
        self._tick.start()
        self.fullscreen = False
        self._press_global: QPoint | None = None
        self._press_pos: QPoint | None = None
        self._dragging = False
        self.setWindowOpacity(0.86)

        self.theme.changed.connect(self.update)
        ctl.dock_themes.changed.connect(self.update)
        ctl.watcher.fullscreenChanged.connect(self._on_fullscreen)
        ctl.watcher.windowsChanged.connect(self._on_windows)
        scr = QGuiApplication.primaryScreen()
        scr.geometryChanged.connect(self._on_screen)
        self._restore_pos()
        # tema logolarını boşta, parça parça hazırla: ilk açılışta takılma olmasın
        self._warm: list = []
        self._warm_timer = QTimer(self)
        self._warm_timer.setInterval(40)
        self._warm_timer.timeout.connect(self._warm_step)
        QTimer.singleShot(2500, self._warm_start)
        ctl.dock_themes.changed.connect(self._warm_theme)

    def _on_windows(self, _m):
        self.update()

    def _warm_start(self):
        self._warm = [it["data"] for it in _collect(self.ctl, self.cfg)]
        self._warm_timer.start()

    def _warm_theme(self):
        if self.ctl.dock_themes.t >= 1:  # geçiş bitince yeni temanın logolarını hazırla
            self._warm_start()

    def _warm_step(self):
        if not self._warm:
            self._warm_timer.stop()
            return
        data = self._warm.pop(0)
        px = int((round(dock_theme.ICON * dock_theme.HOVER * self.devicePixelRatioF()) + 7) // 8 * 8)
        try:
            dock_theme.logo(data, self.ctl.dock_themes.name, px)
        except Exception:
            pass

    def _on_screen(self, *_):
        self._restore_pos()

    # Dock ile aynı arayüz (app.py bunları çağırır)
    def release(self):
        pass

    def update_reserve(self):
        pass

    # ---------------------------------------------------------------- konum
    def _restore_pos(self):
        g = QGuiApplication.primaryScreen().geometry()
        pos = self.cfg.get("deck_pos")
        if isinstance(pos, list) and len(pos) == 2:
            cx, cy = g.x() + pos[0] * g.width(), g.y() + pos[1] * g.height()
        else:  # ilk açılış: alt ortada, görev çubuğunun olduğu yerde
            cx, cy = g.center().x(), g.bottom() - 52
        self._move_center(QPoint(round(cx), round(cy)))

    def _move_center(self, c: QPoint):
        g = QGuiApplication.primaryScreen().geometry()
        half = self.width() // 2
        x = max(g.x() - self.PAD, min(c.x() - half, g.right() - self.width() + self.PAD + 1))
        y = max(g.y() - self.PAD, min(c.y() - half, g.bottom() - self.height() + self.PAD + 1))
        self.move(x, y)

    def _save_pos(self):
        g = QGuiApplication.primaryScreen().geometry()
        c = self.geometry().center()
        self.cfg.set("deck_pos", [round((c.x() - g.x()) / g.width(), 4), round((c.y() - g.y()) / g.height(), 4)])

    def button_rect(self) -> QRect:
        tl = self.mapToGlobal(QPoint(self.PAD, self.PAD))
        return QRect(tl.x(), tl.y(), self.SIZE, self.SIZE)

    # ---------------------------------------------------------------- animasyon
    def _animate(self):
        now = time.monotonic()
        dt = min(0.2, now - self._last_tick)
        self._last_tick = now
        target = 1.0 if (self.over and not self._dragging) else 0.0
        if self.mood != target:
            step = dt * (7.0 if target > self.mood else 4.0)
            self.mood = min(target, self.mood + step) if target > self.mood else max(target, self.mood - step)
        if now >= self._next_blink:
            self._blink_start = now
            self._next_blink = now + random.uniform(2.5, 6.0)
        # sinirliyken ya da geçişte akıcı, mutluyken sakin kare hızı
        busy = self.mood > 0 or target > 0 or now - self._blink_start < 0.3
        want = 30 if busy else 80
        if self._tick.interval() != want:
            self._tick.setInterval(want)
        self.update()

    def _blink(self) -> float:
        t = time.monotonic() - self._blink_start
        if t < 0 or t > 0.18:
            return 0.0
        return 1 - abs(t - 0.09) / 0.09

    def _bubble_side(self) -> str:
        g = QRectF(QGuiApplication.primaryScreen().geometry())
        c = QPointF(self.button_rect().center())
        edge = g.width() * 0.12
        if c.x() > g.right() - edge:
            return "left"
        if c.x() < g.left() + edge or c.y() < g.top() + 90:
            return "right"
        return "top"

    def showEvent(self, e):
        self._last_tick = time.monotonic()
        self._tick.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._tick.stop()
        self.over = False
        self.mood = 0.0
        super().hideEvent(e)

    # ---------------------------------------------------------------- çizim
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        themes = self.ctl.dock_themes
        T = themes.spec()
        pal = themes.robot_palette(soft.palette(self.theme.dark))  # yalnızca gövde/çerçeve/ışık renkleri
        r = QRectF(self.PAD, self.PAD, self.SIZE, self.SIZE)
        if self._dragging:
            r = r.adjusted(-2, -2, 2, 2)
        robot.draw(p, r, pal, self.mood, time.monotonic(), self._blink(), self._bubble_side(),
                   self.theme.font(10).family())
        # açık uygulama sayısı
        n = sum(1 for k in self.ctl.watcher.windows if k not in EXCLUDED)
        if n:
            b = QRectF(r.right() - 14, r.top() + 2, 19, 19)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(T["badge_bg"])
            p.drawEllipse(b)
            p.setPen(T["badge_text"])
            p.setFont(self.theme.font(10, QFont.Weight.DemiBold))
            p.drawText(b, Qt.AlignmentFlag.AlignCenter, str(min(n, 99)))

    def _on_robot(self, pos) -> bool:
        c = QPointF(self.PAD + self.SIZE / 2, self.PAD + self.SIZE / 2)
        d = QPointF(pos) - c
        return abs(d.x()) <= self.SIZE / 2 + 2 and abs(d.y()) <= self.SIZE / 2 + 2

    def _set_over(self, over: bool):
        if over == self.over:
            return
        self.over = over
        self.hovered = over
        if over:
            self.setWindowOpacity(1.0)
            self._tick.setInterval(30)
            if not self._dragging and not self.panel.isVisible():
                self._dwell.start()
        elif not self._dragging:
            self.setWindowOpacity(0.86)

    # ---------------------------------------------------------------- fare
    def enterEvent(self, e):
        self._set_over(self._on_robot(e.position()))

    def _dwell_done(self):
        if self.button_rect().adjusted(-4, -4, 4, 4).contains(QCursor.pos()) and self._press_global is None:
            self.fan.open()

    def leaveEvent(self, _e):
        if not self._dragging:
            self._set_over(False)

    def mousePressEvent(self, e):
        if not self._on_robot(e.position()):
            e.ignore()
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self._press_global = e.globalPosition().toPoint()
            self._press_pos = self.pos()
            self._dragging = False

    def mouseMoveEvent(self, e):
        if self._press_global is None:
            self._set_over(self._on_robot(e.position()))
            return
        d = e.globalPosition().toPoint() - self._press_global
        if not self._dragging and d.manhattanLength() > 5:
            self._dragging = True
            self.panel.hide()
            self.fan.close_fan(fast=True)
            self._dwell.stop()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        if self._dragging:
            new = self._press_pos + d
            self._move_center(new + QPoint(self.width() // 2, self.height() // 2))
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.RightButton:
            if self._on_robot(e.position()):
                self._menu(e.globalPosition().toPoint())
            return
        if self._press_global is None:
            return
        self._press_global = None
        if self._dragging:
            self._dragging = False
            self.unsetCursor()
            self._set_over(self._on_robot(e.position()))
            self._save_pos()
            self.update()
            return
        if self.panel.isVisible():
            self.panel.hide()
        else:
            self.fan.open()
        self.update()

    def show_panel(self):
        self.fan.close_fan(fast=True)
        self.panel.popup_near(self.button_rect())

    def _menu(self, gpos: QPoint):
        m = self.theme.make_menu(self)
        m.addAction("Uygulama Paneli", self.show_panel)
        m.addAction("Tüm Uygulamalar", self.ctl.open_launchpad)
        m.addAction("Dosya Gezgini", lambda: winapi.launch("explorer.exe"))
        m.addAction("Görev Yöneticisi", lambda: winapi.launch("taskmgr.exe"))
        m.addSeparator()
        m.addAction("Konumu Sıfırla", self._reset_pos)
        m.addAction("Çubuk Dock'a Geç", lambda: self.cfg.set("dock_style", "bar"))
        m.addAction("Deck Ayarları…", lambda: self.ctl.open_settings("dock"))
        m.exec(gpos)

    def _reset_pos(self):
        self.cfg.set("deck_pos", None)
        self._restore_pos()

    def closeEvent(self, e):
        self.panel.hide()
        self.panel.deleteLater()
        self.fan.poll.stop()
        self.fan.hide()
        self.fan.deleteLater()
        super().closeEvent(e)

    def _on_fullscreen(self, fs: bool):
        self.fullscreen = fs
        if fs:
            self.panel.hide()
            self.fan.anim.stop()
            self.fan.poll.stop()
            self.fan.closing = False
            self.fan.hide()
        self.setVisible(not fs)

    # ---------------------------------------------------------------- sürükle-bırak ile sabitleme
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        apps = list(self.cfg.get("dock_apps") or [])
        existing = {d.get("target", "").lower() for d in apps}
        for url in e.mimeData().urls():
            if not url.toLocalFile():
                continue
            path = os.path.normpath(url.toLocalFile())
            if path.lower() in existing:
                continue
            item = Dock._item_from_path(path)
            if is_stack(item):
                last_is_trash = apps and apps[-1].get("target") == "builtin:trash"
                apps.insert(len(apps) - 1 if last_is_trash else len(apps), item)
            else:
                first_stack = next((i for i, d in enumerate(apps) if is_stack(d)), len(apps))
                apps.insert(first_stack, item)
        self.cfg.set("dock_apps", apps)
