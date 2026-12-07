"""Kameranın altına gömülü çentik (Dynamic Island tarzı üst çubuk).

Kapalıyken ekranın üst ortasında küçük, simsiyah bir çentiktir. Fare yaklaşınca
yumuşak bir animasyonla siyah bir ovale açılır: solda Zarif menüsü ve öndeki
uygulama, sağda hava durumu, pil, Wi‑Fi, Denetim Merkezi ve saat.

Pencere hiçbir zaman ekran alanı ayırmaz; büyütülmüş pencereler ekranı tam kaplar.
Bulanıklık kullanılmaz (Windows bulanıklığı oval şekle kırpılamıyor); yüzey dolu
siyah ve kenarları yumuşatılmış olarak çizilir, köşelerde hiçbir şey kalmaz.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from PySide6.QtCore import QDateTime, QLocale, QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QMessageBox, QWidget

from . import icons, weather, winapi
from .system import run_async

BLACK = QColor(0, 0, 0)
WHITE = QColor(255, 255, 255)
DIM = QColor(255, 255, 255, 150)


@dataclass
class Seg:
    key: str
    width: float
    draw: object  # callable(p, rect)
    action: object = None  # callable()
    tip: str = ""
    rect: QRectF = field(default_factory=QRectF)


class Notch(QWidget):
    # kapalı çentik
    CW, CH = 150, 10
    # açık hali
    EH = 38
    PADX = 12
    EAR = 9  # üst köşelerdeki içbükey kavis
    SHADOW = 12
    WIN_W = 1000

    def __init__(self, ctl):
        flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.NoDropShadowWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.ctl, self.cfg, self.theme = ctl, ctl.cfg, ctl.theme
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setWindowTitle("Zarif Çentik")

        self.t = 0.0  # 0 kapalı → 1 açık
        self.target = 0.0
        self.hover = -1
        self.press = -1
        self.menu_open = False
        self.fullscreen = False
        self._fg: dict | None = None
        self._battery = None
        self._ssid: str | None = None
        self._dwell = 0
        self._locale = QLocale(QLocale.Language.Turkish, QLocale.Country.Turkey)
        self._clock_text = ""
        self.segs: list[Seg] = []
        self._ew = 400.0
        self._pm_cache: dict = {}

        self._anim = QTimer(self)
        self._anim.setInterval(14)
        self._anim.timeout.connect(self._tick)
        self._poll = QTimer(self)
        self._poll.setInterval(45)
        self._poll.timeout.connect(self._check_cursor)
        self._poll.start()
        self._close_delay = QTimer(self)
        self._close_delay.setSingleShot(True)
        self._close_delay.setInterval(380)
        self._close_delay.timeout.connect(lambda: self._open(False))
        self._clock = QTimer(self)
        self._clock.timeout.connect(self._tick_clock)
        self._clock.start(1000)
        self._slow = QTimer(self)
        self._slow.timeout.connect(self._refresh_status)
        self._slow.start(20000)

        ctl.watcher.foregroundChanged.connect(self._on_foreground)
        ctl.watcher.fullscreenChanged.connect(self._on_fullscreen)
        ctl.weather.updated.connect(self._relayout)
        self.cfg.changed.connect(self._on_cfg)
        scr = QGuiApplication.primaryScreen()
        scr.geometryChanged.connect(self._on_screen)

        self._place()
        self._tick_clock()
        self._refresh_status()
        if ctl.watcher.fg:
            self._on_foreground(ctl.watcher.fg)
        self._relayout()

    # ---------------------------------------------------------------- uyumluluk (eski menü çubuğu API'si)
    def release(self):
        pass

    def reregister(self):
        self._place()

    # ---------------------------------------------------------------- yerleşim
    def _on_screen(self, *_):
        self._place()

    def _place(self):
        g = QGuiApplication.primaryScreen().geometry()
        w = min(self.WIN_W, g.width())
        h = self.EH + self.SHADOW
        self.setGeometry(g.x() + (g.width() - w) // 2, g.y(), w, h)
        self.update()

    def _font(self, px: int, weight=QFont.Weight.Normal) -> QFont:
        f = self.theme.font(px, weight)
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        return f

    def _icon(self, key, maker) -> QPixmap:
        dpr = self.devicePixelRatioF() or 1.0
        k = (key, dpr)
        pm = self._pm_cache.get(k)
        if pm is None:
            pm = maker(dpr)
            if len(self._pm_cache) > 64:
                self._pm_cache.clear()
            self._pm_cache[k] = pm
        return pm

    def _relayout(self):
        """Açık haldeki bölümleri ve genişliği hesaplar."""
        segs: list[Seg] = []
        bold = QFontMetricsF(self._font(13, QFont.Weight.DemiBold))
        reg = QFontMetricsF(self._font(13))
        small = QFontMetricsF(self._font(12))

        segs.append(Seg("logo", 30, self._draw_logo, self._logo_menu, "Zarif"))
        name = (self._fg or {}).get("name") or "Masaüstü"
        name = bold.elidedText(name, Qt.TextElideMode.ElideRight, 190)
        self._app_name = name
        segs.append(Seg("app", bold.horizontalAdvance(name) + 18, self._draw_app, self._app_menu))
        segs.append(Seg("gap", 26, None))

        if self.cfg.get("menubar_show_weather"):
            c = self.ctl.weather.primary()
            d = self.ctl.weather.get(c)
            now = (d or {}).get("now") or {}
            if c is None:
                segs.append(Seg("weather", 30, self._draw_weather_empty, self._weather_panel,
                                "Hava durumu: şehir ekle"))
            else:
                t = weather.fmt_temp(now.get("sicaklik")) if now else "…"
                self._w_text = t
                segs.append(Seg("weather", 22 + 6 + reg.horizontalAdvance(t) + 16, self._draw_weather,
                                self._weather_panel, weather.city_label(c)))
        if self._battery and self.cfg.get("menubar_show_battery"):
            pct, _ch = self._battery
            self._bat_text = f"%{pct}"
            segs.append(Seg("battery", small.horizontalAdvance(self._bat_text) + 6 + 25 + 16, self._draw_battery,
                            lambda: os.startfile("ms-settings:batterysaver")))
        segs.append(Seg("wifi", 30, self._draw_wifi, self._control_center,
                        f"Wi‑Fi: {self._ssid}" if self._ssid else "Wi‑Fi bağlı değil"))
        segs.append(Seg("cc", 30, self._draw_cc, self._control_center, "Denetim Merkezi"))
        segs.append(Seg("clock", reg.horizontalAdvance(self._clock_text) + 18, self._draw_clock,
                        winapi.open_notification_center, "Bildirimler ve takvim"))

        total = sum(s.width for s in segs) + 2 * self.PADX
        self._ew = min(float(self.width() - 2 * self.EAR - 4), total)
        x = (self.width() - self._ew) / 2 + self.PADX
        for s in segs:
            s.rect = QRectF(x, 0, s.width, self.EH)
            x += s.width
        self.segs = segs
        self.setToolTip("")
        self.update()

    # ---------------------------------------------------------------- şekil
    def _shape(self, t: float) -> tuple[QPainterPath, QRectF]:
        e = t * t * (3 - 2 * t)  # yumuşak geçiş
        w = self.CW + (self._ew - self.CW) * e
        h = self.CH + (self.EH - self.CH) * e
        r = min(h / 2, 6 + (self.EH / 2 - 6) * e)
        ear = 5 + (self.EAR - 5) * e
        x = (self.width() - w) / 2
        body = QRectF(x, 0, w, h)
        path = QPainterPath()
        path.moveTo(x - ear, 0)
        path.quadTo(x, 0, x, ear)
        path.lineTo(x, h - r)
        path.arcTo(QRectF(x, h - 2 * r, 2 * r, 2 * r), 180, 90)
        path.lineTo(x + w - r, h)
        path.arcTo(QRectF(x + w - 2 * r, h - 2 * r, 2 * r, 2 * r), 270, 90)
        path.lineTo(x + w, ear)
        path.quadTo(x + w, 0, x + w + ear, 0)
        path.closeSubpath()
        return path, body

    # ---------------------------------------------------------------- çizim
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
                         | QPainter.RenderHint.TextAntialiasing)
        path, body = self._shape(self.t)
        # yumuşak gölge — açık zeminlerde çentiğe derinlik verir
        if self.t > 0.02:
            p.setPen(Qt.PenStyle.NoPen)
            for i, a in enumerate((26, 16, 9, 4)):
                sh = path.translated(0, 1.5 + i * 1.6)
                c = QColor(0, 0, 0, int(a * min(1.0, self.t * 1.5)))
                p.fillPath(sh, c)
        p.fillPath(path, BLACK)
        op = max(0.0, min(1.0, (self.t - 0.55) / 0.45))
        if op <= 0:
            return
        p.save()
        p.setClipPath(path)
        p.setOpacity(op)
        for i, s in enumerate(self.segs):
            if s.draw is None:
                continue
            if i == self.hover and s.action is not None:
                hl = QRectF(s.rect.x() + 1, (self.EH - 28) / 2, s.rect.width() - 2, 28)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 40 if i == self.press else 26))
                p.drawRoundedRect(hl, 14, 14)
            s.draw(p, s.rect)
        p.restore()

    def _pix_center(self, p: QPainter, pm: QPixmap, cx: float, cy: float):
        dpr = pm.devicePixelRatio() or 1.0
        w, h = pm.width() / dpr, pm.height() / dpr
        p.drawPixmap(QPointF(round(cx - w / 2), round(cy - h / 2)), pm)

    def _draw_logo(self, p, r):
        pm = self._icon("logo", lambda d: icons.glyph("logo", WHITE, 15, 15, d))
        self._pix_center(p, pm, r.center().x(), r.center().y())

    def _draw_app(self, p, r):
        p.setFont(self._font(13, QFont.Weight.DemiBold))
        p.setPen(WHITE)
        p.drawText(r.adjusted(4, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._app_name)

    def _draw_weather_empty(self, p, r):
        pm = self._icon("w-empty", lambda d: icons.weather_icon("partly", 20, d))
        p.setOpacity(p.opacity() * 0.55)
        self._pix_center(p, pm, r.center().x(), r.center().y())
        p.setOpacity(p.opacity() / 0.55)

    def _draw_weather(self, p, r):
        c = self.ctl.weather.primary()
        d = self.ctl.weather.get(c) or {}
        now = d.get("now") or {}
        _label, kind = weather.describe(now.get("hadiseKodu"))
        night = weather.is_night(c.get("enlem"), c.get("boylam"))
        pm = self._icon(("w", kind, night), lambda dd: icons.weather_icon(kind, 20, dd, night))
        self._pix_center(p, pm, r.x() + 8 + 10, r.center().y())
        p.setFont(self._font(13))
        p.setPen(WHITE)
        p.drawText(QRectF(r.x() + 8 + 22 + 5, r.y(), r.width() - 35, r.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._w_text)

    def _draw_battery(self, p, r):
        pct, charging = self._battery
        p.setFont(self._font(12))
        p.setPen(DIM)
        tw = QFontMetricsF(p.font()).horizontalAdvance(self._bat_text)
        p.drawText(QRectF(r.x() + 8, r.y(), tw + 2, r.height()), Qt.AlignmentFlag.AlignVCenter, self._bat_text)
        pm = self._icon(("bat", pct, charging), lambda d: icons.glyph("battery", WHITE, 25, 12, d,
                                                                         pct=pct, charging=charging))
        self._pix_center(p, pm, r.x() + 8 + tw + 6 + 12.5, r.center().y())

    def _draw_wifi(self, p, r):
        on = bool(self._ssid)
        pm = self._icon(("wifi", on), lambda d: icons.glyph("wifi", WHITE, 17, 13, d, on=on))
        self._pix_center(p, pm, r.center().x(), r.center().y())

    def _draw_cc(self, p, r):
        pm = self._icon("cc", lambda d: icons.glyph("cc", WHITE, 17, 14, d))
        self._pix_center(p, pm, r.center().x(), r.center().y())

    def _draw_clock(self, p, r):
        p.setFont(self._font(13))
        p.setPen(WHITE)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self._clock_text)

    # ---------------------------------------------------------------- animasyon
    def _open(self, on: bool):
        self.target = 1.0 if on else 0.0
        if not on:
            self.hover = -1
        if not self._anim.isActive():
            self._anim.start()

    def _tick(self):
        d = self.target - self.t
        if abs(d) < 0.003:
            self.t = self.target
            self._anim.stop()
        else:
            self.t += d * (0.24 if d > 0 else 0.3)
        self.update()

    def _busy(self) -> bool:
        """Menü ya da çentikten açılan bir panel açıkken çentik kapanmaz."""
        if self.menu_open:
            return True
        for w in (self.ctl.cc, getattr(self.ctl, "weather_panel", None)):
            if w is not None and w.isVisible():
                return True
        return False

    def _check_cursor(self):
        if self.fullscreen or not self.isVisible():
            return
        pos = QCursor.pos()
        g = self.geometry()
        cx = g.x() + self.width() / 2
        dx, y = abs(pos.x() - cx), pos.y() - g.y()
        if self.target < 1.0:
            near = y <= self.CH + 8 and dx <= self.CW / 2 + 36
            self._dwell = self._dwell + 1 if near else 0
            if self._dwell >= 2:  # ~90 ms: geçerken yanlışlıkla açılmasın
                self._dwell = 0
                self._close_delay.stop()
                self._open(True)
            return
        inside = y <= self.EH + 14 and dx <= self._ew / 2 + 18
        if inside or self._busy():
            self._close_delay.stop()
        elif not self._close_delay.isActive():
            self._close_delay.start()

    # ---------------------------------------------------------------- fare
    def _seg_at(self, pos) -> int:
        if self.t < 0.9:
            return -1
        for i, s in enumerate(self.segs):
            if s.action is not None and s.rect.contains(pos):
                return i
        return -1

    def enterEvent(self, _e):
        self._close_delay.stop()
        self._open(True)

    def mouseMoveEvent(self, e):
        i = self._seg_at(e.position())
        if i != self.hover:
            self.hover = i
            tip = self.segs[i].tip if i >= 0 else ""
            self.setToolTip(tip)
            self.update()

    def leaveEvent(self, _e):
        if self.hover != -1:
            self.hover = -1
            self.update()

    def mousePressEvent(self, e):
        if self.t < 0.9:
            self._open(True)
            return
        self.press = self._seg_at(e.position())
        self.update()

    def mouseReleaseEvent(self, e):
        i = self._seg_at(e.position())
        pressed, self.press = self.press, -1
        self.update()
        if e.button() == Qt.MouseButton.LeftButton and i >= 0 and i == pressed:
            self.segs[i].action()

    # ---------------------------------------------------------------- durum
    def _on_fullscreen(self, fs: bool):
        self.fullscreen = fs
        if fs:
            self.t = self.target = 0.0
        self.setVisible(not fs)

    def _on_cfg(self, key: str):
        if key in ("menubar_show_date", "menubar_show_battery", "menubar_show_weather"):
            self._tick_clock(force=True)
            self._relayout()

    def _tick_clock(self, force: bool = False):
        now = QDateTime.currentDateTime()
        fmt = "ddd d MMM  HH:mm" if self.cfg.get("menubar_show_date") else "HH:mm"
        text = self._locale.toString(now, fmt)
        if force or text != self._clock_text:
            self._clock_text = text
            self._relayout()

    def _refresh_status(self):
        self._battery = winapi.battery()
        run_async(winapi.wifi_ssid, self._got_ssid)
        self._relayout()

    def _got_ssid(self, ssid):
        if ssid != self._ssid:
            self._ssid = ssid
            self._relayout()

    def _on_foreground(self, fg: dict):
        self._fg = fg
        self._relayout()

    # ---------------------------------------------------------------- menüler ve paneller
    def _below(self) -> QPoint:
        """Çentiğin hemen altı, ekran koordinatı (yatayda ortada)."""
        g = self.mapToGlobal(QPoint(0, 0))
        return QPoint(round(g.x() + self.width() / 2), g.y() + self.EH + 8)

    def _seg_below(self, key: str) -> QPoint:
        s = next((s for s in self.segs if s.key == key), None)
        r = s.rect if s else QRectF(0, 0, 0, 0)
        return self.mapToGlobal(QPoint(round(r.x()), self.EH + 8))

    def _exec_menu(self, m, key: str):
        self.menu_open = True
        try:
            m.exec(self._seg_below(key))
        finally:
            self.menu_open = False

    def _control_center(self):
        self.ctl.toggle_control_center(self._below())

    def _weather_panel(self):
        self.ctl.toggle_weather(self._below())

    def _logo_menu(self):
        m = self.theme.make_menu(self)
        m.addAction("Bu Bilgisayar Hakkında", lambda: os.startfile("ms-settings:about"))
        m.addSeparator()
        m.addAction("Uygulamalar", self.ctl.open_launchpad)
        m.addAction("Sistem Ayarları…", lambda: os.startfile("ms-settings:"))
        m.addAction("Zarif Görünüm Ayarları…", self.ctl.open_settings)
        m.addAction("Görev Yöneticisi", lambda: winapi.launch("taskmgr.exe"))
        hidden = bool(self.cfg.get("hide_taskbar"))
        m.addAction("Windows Görev Çubuğunu Göster" if hidden else "Windows Görev Çubuğunu Gizle",
                    lambda: self.cfg.set("hide_taskbar", not hidden))
        m.addSeparator()
        m.addAction("Uyku", winapi.sleep)
        m.addAction("Yeniden Başlat…", lambda: self._confirm_power("restart", "Bilgisayar yeniden başlatılsın mı?"))
        m.addAction("Bilgisayarı Kapat…", lambda: self._confirm_power("shutdown", "Bilgisayar kapatılsın mı?"))
        m.addSeparator()
        m.addAction("Ekranı Kilitle", winapi.lock_screen)
        m.addAction("Oturumu Kapat…", lambda: self._confirm_power("logoff", "Oturum kapatılsın mı?"))
        m.addSeparator()
        m.addAction("Zarif'ten Çık", self.ctl.quit)
        self._exec_menu(m, "logo")

    def _confirm_power(self, kind: str, question: str):
        box = QMessageBox(QMessageBox.Icon.Question, "Zarif", question,
                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.button(QMessageBox.StandardButton.Yes).setText("Evet")
        box.button(QMessageBox.StandardButton.No).setText("Vazgeç")
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        if box.exec() == QMessageBox.StandardButton.Yes:
            winapi.shutdown(kind)

    def _app_menu(self):
        fg = self._fg
        m = self.theme.make_menu(self)
        if not fg or fg.get("name") == "Masaüstü":
            m.addAction("Yeni Dosya Gezgini Penceresi", lambda: winapi.launch("explorer.exe"))
            m.addAction("Masaüstü ve Duvar Kâğıdı…", lambda: self.ctl.open_settings("wallpaper"))
        else:
            hwnd = fg["hwnd"]
            title = m.addAction(fg.get("title") or fg.get("name"))
            title.setEnabled(False)
            m.addSeparator()
            m.addAction("Simge Durumuna Küçült", lambda: winapi.minimize_window(hwnd))
            m.addAction("Ekranı Kapla / Eski Boyut", lambda: winapi.toggle_maximize(hwnd))
            m.addSeparator()
            m.addAction(f"{fg.get('name')} Penceresini Kapat", lambda: winapi.close_window(hwnd))
        self._exec_menu(m, "app")
