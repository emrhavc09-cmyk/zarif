"""macOS tarzı Dock: bulanık duvar kâğıdı zemini, akıllı gizleme, büyütme, zıplama, açık uygulama noktaları, sürükle-bırak."""
from __future__ import annotations

import math
import os

from PySide6.QtCore import QFileInfo, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import icons, winapi
from .apps import running_entry

STACK_TARGETS = {"builtin:trash", "builtin:downloads"}
EXCLUDED = {"applicationframehost.exe", "textinputhost.exe", "shellexperiencehost.exe", "searchhost.exe",
            "startmenuexperiencehost.exe", "lockapp.exe", "searchapp.exe"}


def is_stack(d: dict) -> bool:
    return bool(d.get("stack")) or d.get("target") in STACK_TARGETS


# Store sürümüyle çalışan Windows uygulamaları: sabitli kısayol ↔ açık pencerenin kimliği
ALIASES = {
    "calc.exe": "aumid:microsoft.windowscalculator_8wekyb3d8bbwe!app",
    "calculatorapp.exe": "aumid:microsoft.windowscalculator_8wekyb3d8bbwe!app",
    "builtin:settings": "aumid:windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel",
    "systemsettings.exe": "aumid:windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel",
}


def match_of(d: dict) -> str:
    if d.get("match"):
        m = d["match"].lower()
        return ALIASES.get(m, m)
    t = d.get("target", "")
    if t.lower() in ALIASES:
        return ALIASES[t.lower()]
    if t.lower().startswith("shell:appsfolder\\"):
        return "aumid:" + t[len("shell:AppsFolder\\"):].lower()
    if t.startswith("builtin:"):
        return ""
    base = os.path.basename(t).lower()
    return ALIASES.get(base, base)


class DockItem:
    def __init__(self, key: str, data: dict | None, kind: str = "app", pinned: bool = True):
        self.key, self.data, self.kind, self.pinned = key, data or {}, kind, pinned
        self.scale = self.target = 1.0
        self.appear = 1.0
        self.bounce = -1.0
        self.running = False
        self.windows: list = []
        self.rect = QRectF()
        self.pixmap = None

    @property
    def name(self) -> str:
        return self.data.get("name", "")

    @property
    def match(self) -> str:
        return match_of(self.data)


class Dock(QWidget):
    MARGIN = 8
    LABEL_SPACE = 44

    def __init__(self, ctl):
        flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.NoDropShadowWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.ctl, self.cfg, self.theme = ctl, ctl.cfg, ctl.theme
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setWindowTitle("Zarif Dock")

        self.items: list[DockItem] = []
        self.mouse_x: float | None = None
        self.press_index = -1
        self.menu_open = False
        self.fullscreen = False
        self.hidden = self.hidden_target = 0.0
        self.bar_rect = QRectF()
        self._windows = ctl.watcher.windows
        self._appbar = False
        self.wall = ctl.wallblur
        self.wall.changed.connect(self.update)
        self._overlap = False

        self._anim = QTimer(self)
        self._anim.setInterval(15)
        self._anim.timeout.connect(self._tick)
        self._auto = QTimer(self)
        self._auto.setInterval(120)
        self._auto.timeout.connect(self._autohide_check)
        self._hide_delay = QTimer(self)
        self._hide_delay.setSingleShot(True)
        self._hide_delay.setInterval(700)
        self._hide_delay.timeout.connect(lambda: self._set_hidden(True))

        self.cfg.changed.connect(self._on_cfg)
        self.theme.changed.connect(self._on_theme)
        ctl.watcher.windowsChanged.connect(self._on_windows)
        ctl.watcher.fullscreenChanged.connect(self._on_fullscreen)
        scr = QGuiApplication.primaryScreen()
        scr.availableGeometryChanged.connect(self._on_screen)
        scr.geometryChanged.connect(self._on_screen)

        self.rebuild(initial=True)
        self._on_cfg("dock_autohide")
        self._auto.start()

    # ---------------------------------------------------------------- ölçüler
    @property
    def base(self) -> float:
        return float(self.cfg.get("dock_size"))

    @property
    def mag(self) -> float:
        return float(self.cfg.get("dock_magnify")) if self.cfg.get("dock_magnification") else 1.0

    @property
    def pad(self) -> float:
        return round(self.base * 0.17)

    @property
    def gap(self) -> float:
        return round(self.base * 0.12)

    @property
    def bar_h(self) -> float:
        return self.base + 2 * self.pad

    @property
    def radius(self) -> float:
        return round(self.bar_h * 0.32)

    # ---------------------------------------------------------------- içerik
    def rebuild(self, initial: bool = False):
        pinned = self.cfg.get("dock_apps") or []
        apps = [d for d in pinned if not is_stack(d)]
        stacks = [d for d in pinned if is_stack(d)]
        pinned_matches = {match_of(d) for d in pinned}
        running = []
        if self.cfg.get("dock_show_running"):
            for base, wins in sorted(self._windows.items()):
                if base in pinned_matches or base in EXCLUDED:
                    continue
                running.append(running_entry(getattr(self.ctl, "apps", None), base, wins))

        spec = [("app", d, True) for d in apps]
        if running:
            spec.append(("sep", None, False))
            spec += [("app", d, False) for d in running]
        if stacks:
            spec.append(("sep", None, False))
            spec += [("app", d, True) for d in stacks]

        old = {it.key: it for it in self.items}
        new, seps = [], 0
        for kind, d, pin in spec:
            if kind == "sep":
                seps += 1
                key = f"sep:{seps}"
            else:
                key = ("pin:" if pin else "run:") + d.get("target", "").lower()
            it = old.get(key)
            if it is None:
                it = DockItem(key, d, kind, pin)
                it.appear = 1.0 if initial else 0.0
            else:
                it.data = d or {}
            new.append(it)
        self.items = new
        self._load_pixmaps()
        self._update_running()
        self._place()
        self._kick()

    def _load_pixmaps(self):
        tiles, dark = bool(self.cfg.get("dock_tiles")), self.theme.dark
        for it in self.items:
            if it.kind == "app":
                it.pixmap = icons.app_pixmap(it.data, tiles, dark)

    def _on_theme(self):
        self._load_pixmaps()
        self.update()

    def _running_keys(self) -> set[str]:
        return {it.key for it in self.items if it.kind == "app" and not it.pinned}

    def _update_running(self):
        for it in self.items:
            wins = self._windows.get(it.match, []) if it.match else []
            it.windows, it.running = wins, bool(wins)

    def _on_windows(self, mapping):
        self._windows = mapping
        pinned_matches = {match_of(d) for d in self.cfg.get("dock_apps") or []}
        want = set()
        if self.cfg.get("dock_show_running"):
            want = {"run:" + v[0].exe.lower() for k, v in mapping.items()
                    if k not in pinned_matches and k not in EXCLUDED}
        if want != self._running_keys():
            self.rebuild()
        else:
            self._update_running()
            self.update()

    def _on_cfg(self, key: str):
        if key in ("dock_apps", "dock_show_running", "dock_tiles"):
            self.rebuild()
        elif key in ("dock_size", "dock_magnify", "dock_magnification"):
            self._place()
            self.update_reserve()
            self._kick()
        elif key in ("dock_autohide", "dock_smart_hide"):
            self._set_hidden(bool(self.cfg.get("dock_autohide")))
            self.update_reserve()
        elif key in ("hide_taskbar", "dock_reserve"):
            QTimer.singleShot(600, self.update_reserve)
        elif key == "blur":
            self.update()

    def _on_fullscreen(self, fs: bool):
        self.fullscreen = fs
        self.setVisible(not fs)

    # ---------------------------------------------------------------- ekran alanı
    def _on_screen(self, *_):
        self._place()

    def _area(self) -> QRect:
        scr = QGuiApplication.primaryScreen()
        geo = scr.geometry()
        # Qt'nin availableGeometry'si görev çubuğu gizlendikten sonra eski değerde kalabiliyor;
        # çalışma alanını doğrudan Windows'tan oku.
        wa = winapi.primary_work_area()
        if wa:
            dpr = scr.devicePixelRatio() or 1.0
            avail = QRect(geo.x() + round(wa[0] / dpr), geo.y() + round(wa[1] / dpr),
                          round((wa[2] - wa[0]) / dpr), round((wa[3] - wa[1]) / dpr)).intersected(geo)
        else:
            avail = scr.availableGeometry()
        if self._appbar:  # kendi ayırdığımız alt şeridi hesaba katma
            return QRect(avail.x(), avail.y(), avail.width(), geo.y() + geo.height() - avail.y())
        return avail

    def _wants_reserve(self) -> bool:
        return (bool(self.cfg.get("hide_taskbar")) and bool(self.cfg.get("dock_reserve"))
                and not self.cfg.get("dock_autohide") and self.isVisible())

    def update_reserve(self):
        """Görev çubuğu gizliyken pencerelerin Dock'un altına girmemesi için alt şeridi ayırır."""
        self.release()
        if not self._wants_reserve():
            self._place()
            return
        scr = QGuiApplication.primaryScreen()
        dpr = scr.devicePixelRatio()
        g = scr.geometry()
        thick = round((self.bar_h + 2 * self.MARGIN) * dpr)
        winapi.appbar_reserve(int(self.winId()), winapi.ABE_BOTTOM, round(g.x() * dpr), round(g.y() * dpr),
                              round((g.x() + g.width()) * dpr), round((g.y() + g.height()) * dpr), thick)
        self._appbar = True
        self._place()

    def release(self):
        if self._appbar:
            winapi.appbar_remove(int(self.winId()))
            self._appbar = False

    def closeEvent(self, e):
        self.release()
        super().closeEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        if not self._appbar and self._wants_reserve():
            QTimer.singleShot(0, self.update_reserve)

    # ---------------------------------------------------------------- yerleşim
    def _place(self):
        area = self._area()
        n_app = sum(1 for it in self.items if it.kind == "app")
        n_sep = len(self.items) - n_app
        content = n_app * self.base + n_sep * self.gap + max(0, len(self.items) - 1) * self.gap
        w = int(content + 2 * self.pad + self.base * (self.mag - 1) * 2.4 + 60)
        w = min(w, area.width())
        h = int(max(self.base * self.mag, self.base * 1.5) + self.pad + self.LABEL_SPACE + self.MARGIN)
        x = area.x() + (area.width() - w) // 2
        y = area.y() + area.height() - h
        if self.geometry().getRect() != (x, y, w, h):
            self.setGeometry(x, y, w, h)
        self.update()

    def _layout(self, rest: bool = False):
        """Öğelerin dikdörtgenlerini hesaplar. rest=True: büyütmesiz durum."""
        base, gap, pad = self.base, self.gap, self.pad
        shift = self.hidden * (self.bar_h + self.MARGIN + 8)
        bar_bottom = self.height() - self.MARGIN + shift
        bar_top = bar_bottom - self.bar_h
        widths = []
        for it in self.items:
            if it.kind == "sep":
                widths.append(gap * it.appear)
            else:
                s = 1.0 if rest else it.scale
                widths.append(base * s * it.appear)
        total = sum(widths) + gap * max(0, len(widths) - 1)
        x = self.width() / 2 - total / 2
        out = []
        for it, w in zip(self.items, widths):
            if it.kind == "sep":
                r = QRectF(x, bar_top + pad * 0.9, w, self.bar_h - pad * 1.8)
            else:
                lift = 0.0
                if it.bounce >= 0 and not rest:
                    lift = base * 0.5 * abs(math.sin(it.bounce * 2 * math.pi)) * (1 - it.bounce * 0.5)
                r = QRectF(x, bar_bottom - pad - w - lift, w, w)
            out.append(r)
            if not rest:
                it.rect = r
            x += w + gap
        bar = QRectF(self.width() / 2 - total / 2 - pad, bar_top, total + 2 * pad, self.bar_h)
        if not rest:
            self.bar_rect = bar
        return out, bar

    def _update_targets(self):
        if self.mouse_x is None or self.mag <= 1.0:
            for it in self.items:
                it.target = 1.0
            return
        rects, _ = self._layout(rest=True)
        radius = self.base * 2.6
        for it, r in zip(self.items, rects):
            if it.kind != "app":
                it.target = 1.0
                continue
            d = abs(self.mouse_x - r.center().x())
            it.target = 1.0 + (self.mag - 1.0) * (math.cos(math.pi / 2 * d / radius) ** 2) if d < radius else 1.0

    def _kick(self):
        if not self._anim.isActive():
            self._anim.start()

    def _tick(self):
        self._update_targets()
        moving = False
        for it in self.items:
            ds = it.target - it.scale
            if abs(ds) > 0.002:
                it.scale += ds * 0.3
                moving = True
            else:
                it.scale = it.target
            if it.appear < 1.0:
                it.appear = min(1.0, it.appear + 0.1)
                moving = True
            if it.bounce >= 0:
                it.bounce += 0.015
                if it.bounce >= 1.0:
                    it.bounce = -1.0
                moving = True
        dh = self.hidden_target - self.hidden
        if abs(dh) > 0.004:
            self.hidden += dh * 0.25
            moving = True
        else:
            self.hidden = self.hidden_target
        self.update()
        if not moving:
            self._anim.stop()

    # ---------------------------------------------------------------- çizim
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
                         | QPainter.RenderHint.TextAntialiasing)
        self._layout()
        if self.hidden >= 0.999:
            p.fillRect(QRectF(self.bar_rect.left(), self.height() - 2, self.bar_rect.width(), 2), QColor(0, 0, 0, 2))
            return
        pal = self.theme.pal()
        bar = self.bar_rect
        rad = self.radius
        blur = self.theme.blur
        p.setPen(Qt.PenStyle.NoPen)
        if not blur:  # bulanıklık yokken hafif gölge
            for i, a in enumerate((16, 9)):
                s = (i + 1) * 2.0
                p.setBrush(QColor(0, 0, 0, a))
                p.drawRoundedRect(bar.adjusted(-s, -s + 2, s, s + 2), rad + s, rad + s)
        shape = QPainterPath()
        shape.addRoundedRect(bar, rad, rad)
        if blur:  # duvar kâğıdının bulanık kesiti, yalnızca ovalin içinde
            self.wall.paint(p, shape, QPointF(self.mapToGlobal(QPoint(0, 0))))
        fill = QColor(pal["dock_blur"] if blur else pal["dock"])
        top = QColor(fill)
        top.setAlpha(min(255, fill.alpha() + 22))
        g = QLinearGradient(bar.topLeft(), bar.bottomLeft())
        g.setColorAt(0, top)
        g.setColorAt(1, fill)
        p.fillPath(shape, g)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(pal["dock_border"], 1))
        p.drawRoundedRect(bar.adjusted(0.5, 0.5, -0.5, -0.5), rad - 0.5, rad - 0.5)

        for it in self.items:
            if it.kind == "sep":
                if it.appear > 0.05:
                    p.setPen(QPen(pal["sep"], 1))
                    cx = round(it.rect.center().x()) + 0.5
                    p.drawLine(QRectF(cx, it.rect.top(), 0, it.rect.height()).topLeft(),
                               QRectF(cx, it.rect.top(), 0, it.rect.height()).bottomLeft())
                continue
            if it.pixmap is not None and it.rect.width() > 1:
                p.setOpacity(it.appear)
                p.drawPixmap(it.rect, it.pixmap, QRectF(it.pixmap.rect()))
                p.setOpacity(1.0)
            if it.running:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(pal["dot"])
                cy = bar.bottom() - self.pad * 0.45
                p.drawEllipse(QRectF(it.rect.center().x() - 1.9, cy - 1.9, 3.8, 3.8))

        hi = self._index_at_x(self.mouse_x) if self.mouse_x is not None and not self.menu_open else -1
        if hi >= 0:
            self._draw_label(p, self.items[hi], pal)

    def _draw_label(self, p: QPainter, it: DockItem, pal):
        text = it.name
        if not text:
            return
        f = self.theme.font(12)
        p.setFont(f)
        fm = QFontMetricsF(f)
        tw, th = fm.horizontalAdvance(text) + 22, fm.height() + 9
        cx = it.rect.center().x()
        x = max(2.0, min(self.width() - tw - 2, cx - tw / 2))
        r = QRectF(x, it.rect.top() - th - 10, tw, th)
        path = QPainterPath()
        path.addRoundedRect(r, th / 2, th / 2)
        p.setPen(QPen(pal["border"], 1))
        p.setBrush(pal["bubble"])
        p.drawPath(path)
        p.setPen(pal["text"])
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

    # ---------------------------------------------------------------- fare
    def _index_at_x(self, x: float | None) -> int:
        if x is None:
            return -1
        for i, it in enumerate(self.items):
            if it.kind == "app" and it.rect.left() - self.gap / 2 <= x <= it.rect.right() + self.gap / 2:
                return i
        return -1

    def _index_at(self, pos) -> int:
        i = self._index_at_x(pos.x())
        if i >= 0 and pos.y() >= self.items[i].rect.top() - 4:
            return i
        return -1

    def mouseMoveEvent(self, e):
        self.mouse_x = e.position().x()
        self._hide_delay.stop()
        self._kick()

    def leaveEvent(self, _e):
        self.mouse_x = None
        self._kick()

    def mousePressEvent(self, e):
        self.press_index = self._index_at(e.position())

    def mouseReleaseEvent(self, e):
        idx = self._index_at(e.position())
        pressed, self.press_index = self.press_index, -1
        if e.button() == Qt.MouseButton.RightButton:
            self._context_menu(idx, e.globalPosition().toPoint())
        elif e.button() == Qt.MouseButton.LeftButton and idx >= 0 and idx == pressed:
            self._activate(self.items[idx])

    # ---------------------------------------------------------------- eylemler
    def _activate(self, it: DockItem):
        target = it.data.get("target", "")
        try:
            if target == "builtin:start":
                self.ctl.open_launchpad()
                return
            if target == "builtin:trash":
                winapi.launch("shell:RecycleBinFolder")
                return
            if it.running and it.windows:
                winapi.activate_window(it.windows[0].hwnd)
                return
            it.bounce = 0.0
            self._kick()
            if target == "builtin:settings":
                os.startfile("ms-settings:")
                return
            winapi.launch(target, it.data.get("args"))
        except OSError as ex:
            self.ctl.notify("Açılamadı", f"{it.name}: {ex.strerror or ex}")

    def _context_menu(self, idx: int, gpos: QPoint):
        m = self.theme.make_menu(self)
        if idx >= 0:
            it = self.items[idx]
            if it.windows:
                for w in it.windows[:10]:
                    title = w.title if len(w.title) <= 48 else w.title[:45] + "…"
                    m.addAction(title, lambda h=w.hwnd: winapi.activate_window(h))
                m.addSeparator()
            target = it.data.get("target", "")
            if not target.startswith("builtin:") and os.path.exists(target):
                m.addAction("Dosya Gezgini'nde Göster", lambda t=target: winapi.reveal_in_explorer(t))
            if it.pinned:
                if target != "builtin:trash":
                    m.addAction("Dock'tan Kaldır", lambda i=it: self._unpin(i))
            else:
                m.addAction("Dock'ta Tut", lambda i=it: self._pin(i))
            if it.windows:
                m.addSeparator()
                m.addAction("Kapat", lambda ws=list(it.windows): [winapi.close_window(w.hwnd) for w in ws])
            m.addSeparator()
        mag = m.addAction("Büyütme")
        mag.setCheckable(True)
        mag.setChecked(bool(self.cfg.get("dock_magnification")))
        mag.toggled.connect(lambda v: self.cfg.set("dock_magnification", v))
        hide = m.addAction("Otomatik Gizle")
        hide.setCheckable(True)
        hide.setChecked(bool(self.cfg.get("dock_autohide")))
        hide.toggled.connect(lambda v: self.cfg.set("dock_autohide", v))
        m.addAction("Dock Ayarları…", lambda: self.ctl.open_settings("dock"))
        self.menu_open = True
        self.update()
        m.exec(gpos)
        self.menu_open = False
        self.mouse_x = None
        self._kick()

    def _pin(self, it: DockItem):
        apps = list(self.cfg.get("dock_apps") or [])
        first_stack = next((i for i, d in enumerate(apps) if is_stack(d)), len(apps))
        apps.insert(first_stack, dict(it.data))
        self.cfg.set("dock_apps", apps)

    def _unpin(self, it: DockItem):
        t = it.data.get("target", "").lower()
        self.cfg.set("dock_apps", [d for d in (self.cfg.get("dock_apps") or []) if d.get("target", "").lower() != t])

    # ---------------------------------------------------------------- sürükle-bırak ile ekleme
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
            item = self._item_from_path(path)
            if is_stack(item):
                last_is_trash = apps and apps[-1].get("target") == "builtin:trash"
                apps.insert(len(apps) - 1 if last_is_trash else len(apps), item)
            else:
                first_stack = next((i for i, d in enumerate(apps) if is_stack(d)), len(apps))
                apps.insert(first_stack, item)
        self.cfg.set("dock_apps", apps)

    @staticmethod
    def _item_from_path(path: str) -> dict:
        fi = QFileInfo(path)
        if fi.isDir():
            return {"name": fi.fileName() or path, "target": path, "icon": "builtin:folder", "stack": True}
        if path.lower().endswith(".lnk"):
            tgt = fi.symLinkTarget()
            item = {"name": fi.completeBaseName(), "target": path}
            if tgt:
                item["match"] = os.path.basename(tgt).lower()
                if os.path.exists(tgt):
                    item["icon"] = tgt
            return item
        if path.lower().endswith(".exe"):
            return {"name": winapi.file_description(path) or fi.completeBaseName(), "target": path}
        return {"name": fi.fileName(), "target": path}

    # ---------------------------------------------------------------- otomatik gizleme
    def _set_hidden(self, hidden: bool):
        self.hidden_target = 1.0 if hidden else 0.0
        self._kick()

    def _bar_global(self) -> QRectF:
        g = self.geometry()
        bar = QRectF(self._layout(rest=True)[1]).translated(g.x(), g.y())
        bar.moveTop(g.y() + self.height() - self.MARGIN - self.bar_h)
        return bar

    def _overlapped(self) -> bool:
        """Ön plandaki pencere büyütülmüş mü ya da Dock'un altına giriyor mu?"""
        hwnd = winapi.user32.GetForegroundWindow()
        if not hwnd:
            return False
        if winapi.window_pid(hwnd) == os.getpid():
            return self._overlap  # kendi menü/pencerelerimiz durumu değiştirmesin
        if winapi.class_name(hwnd) in winapi.SHELL_CLASSES or winapi.user32.IsIconic(hwnd):
            return False
        if winapi.is_maximized(hwnd):
            return True
        geo = winapi.window_geometry(hwnd)
        if not geo:
            return False
        dpr = self.devicePixelRatioF()
        bar = self._bar_global()
        l, t, r, b = geo[0]
        return (l < bar.right() * dpr and r > bar.left() * dpr
                and t < (bar.bottom() + self.MARGIN) * dpr and b > (bar.top() - 4) * dpr)

    def _autohide_check(self):
        if self.fullscreen or self.menu_open or not self.isVisible():
            return
        self._area_tick = getattr(self, "_area_tick", 0) + 1
        if self._area_tick % 16 == 0:  # ~2 sn'de bir: çalışma alanı değiştiyse yeniden yerleş
            self._place()
        if self.cfg.get("dock_autohide"):
            want_hide = True
        elif self.cfg.get("dock_smart_hide") and not self._appbar:
            self._overlap = self._overlapped()
            want_hide = self._overlap
        else:
            want_hide = False
        if not want_hide:
            self._hide_delay.stop()
            if self.hidden_target:
                self._set_hidden(False)
            return
        pos = QCursor.pos()
        g = self.geometry()
        bar = self._bar_global()
        screen_bottom = QGuiApplication.primaryScreen().geometry().bottom()
        at_edge = pos.y() >= min(g.bottom(), screen_bottom) - 2 and bar.left() <= pos.x() <= bar.right()
        over = bar.adjusted(-12, -self.base * (self.mag - 1) - 16, 12, self.MARGIN + 2).contains(pos)
        if self.hidden_target >= 1.0:
            if at_edge:
                self._set_hidden(False)
        elif over:
            self._hide_delay.stop()
        elif not self._hide_delay.isActive():
            self._hide_delay.start()
