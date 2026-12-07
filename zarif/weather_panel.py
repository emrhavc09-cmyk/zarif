"""Çentikten açılan hava durumu paneli (veri: MGM)."""
from __future__ import annotations

import time
from datetime import datetime

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from . import icons, soft, weather
from .weather import fmt_temp, ok

BG = QColor(22, 22, 24, 252)
BORDER = QColor(255, 255, 255, 22)
TEXT = QColor(245, 245, 247)
TEXT2 = QColor(255, 255, 255, 140)
TEXT3 = QColor(255, 255, 255, 95)
LINE = QColor(255, 255, 255, 22)
ROW_HOVER = QColor(255, 255, 255, 18)
TRACK = QColor(255, 255, 255, 30)


def _set_colors(pal: dict):
    """Renkleri yumuşak paletten al (açık/koyu moda göre)."""
    global BG, BORDER, TEXT, TEXT2, TEXT3, LINE, ROW_HOVER, TRACK
    BG = pal["panel_bot"]
    BORDER = pal["sep"]
    TEXT = pal["text"]
    TEXT2 = pal["text2"]
    TEXT3 = QColor(pal["text2"])
    TEXT3.setAlpha(170)
    LINE = pal["sep"]
    ROW_HOVER = pal["tile_hover"]
    TRACK = pal["slider_track"]


def _temp_color(t: float) -> QColor:
    """Sıcaklık çubuğu rengi: soğuk mavi → ılık yeşil → sıcak turuncu/kırmızı."""
    stops = [(-10, QColor(94, 92, 230)), (0, QColor(90, 200, 250)), (12, QColor(52, 199, 89)),
             (22, QColor(255, 204, 0)), (30, QColor(255, 149, 0)), (38, QColor(255, 59, 48))]
    if t <= stops[0][0]:
        return stops[0][1]
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if t <= b:
            k = (t - a) / (b - a)
            return QColor(round(ca.red() + (cb.red() - ca.red()) * k), round(ca.green() + (cb.green() - ca.green()) * k),
                          round(ca.blue() + (cb.blue() - ca.blue()) * k))
    return stops[-1][1]


class WeatherPanel(QWidget):
    W = 360
    PAD = 18
    M = 20  # gölge payı

    def __init__(self, ctl):
        flags = Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
        super().__init__(None, flags)
        self.ctl, self.cfg, self.theme = ctl, ctl.cfg, ctl.theme
        self.svc = ctl.weather
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.hidden_at = 0.0
        self.hover = None
        self.hits: list[tuple[QRectF, str, object]] = []
        self.IW, self.IH = self.W, 200
        self._pal = soft.palette(False)
        self.svc.updated.connect(self._data_changed)

    # ---------------------------------------------------------------- açma
    def popup_at(self, top_center: QPoint):
        if time.monotonic() - self.hidden_at < 0.25:
            return
        self.svc.refresh()
        self._resize()
        scr = QGuiApplication.screenAt(top_center) or QGuiApplication.primaryScreen()
        sg = scr.geometry()
        x = max(sg.x(), min(top_center.x() - self.width() // 2, sg.right() - self.width()))
        self.move(x, top_center.y() - self.M + 2)
        self.show()

    def hideEvent(self, e):
        self.hidden_at = time.monotonic()
        super().hideEvent(e)

    def _data_changed(self):
        if self.isVisible():
            self._resize()
            self.update()

    # ---------------------------------------------------------------- ölçüler
    def _others(self) -> list[dict]:
        p = self.svc.primary()
        return [c for c in self.svc.cities if p is None or c["merkezId"] != p["merkezId"]]

    def _resize(self):
        if not self.svc.cities:
            h = 200
        else:
            d = self.svc.get(self.svc.primary()) or {}
            n_days = len(d.get("days") or []) or 5
            h = self.PAD + 128 + 14 + 22 + n_days * 34 + 10
            if self._others():
                h += 14 + 22 + len(self._others()) * 46
            h += 44
        self.IW, self.IH = self.W, h
        self.setFixedSize(self.W + 2 * self.M, h + 2 * self.M)

    def _font(self, px: int, weight=QFont.Weight.Normal) -> QFont:
        return self.theme.font(px, weight)

    # ---------------------------------------------------------------- çizim
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
                         | QPainter.RenderHint.TextAntialiasing)
        pal = soft.palette(self.theme.dark)
        _set_colors(pal)
        self._pal = pal
        r = QRectF(self.M, self.M, self.IW, self.IH)
        soft.shadow(p, r, 26, pal, 2.0)
        soft.surface(p, r, 26, pal, "panel", raised=False)
        p.translate(self.M, self.M)
        self.hits = []
        if not self.svc.cities:
            self._paint_empty(p)
        else:
            self._paint_cities(p)

    def _text(self, p, rect, text, px=13, color=None, weight=QFont.Weight.Normal,
              align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter):
        p.setFont(self._font(px, weight))
        p.setPen(color if color is not None else TEXT)
        p.drawText(rect, align, text)

    def _icon(self, p, kind, size, cx, cy, night=False):
        dpr = self.devicePixelRatioF() or 1.0
        pm = icons.weather_icon(kind, size, dpr, night, on_light=not self.theme.dark)
        p.drawPixmap(QPointF(round(cx - size / 2), round(cy - size / 2)), pm)

    def _button(self, p, rect: QRectF, text: str, key: str, action, primary=False):
        hov = self.hover == key
        soft.surface(p, rect, rect.height() / 2, self._pal, "active" if primary else "tile", hover=hov)
        self._text(p, rect, text, 12, self._pal["active_text"] if primary else TEXT,
                   QFont.Weight.DemiBold if primary else QFont.Weight.Normal, Qt.AlignmentFlag.AlignCenter)
        self.hits.append((rect, key, action))

    def _paint_empty(self, p: QPainter):
        w = self.IW
        self._icon(p, "partly", 54, w / 2, 58)
        self._text(p, QRectF(0, 96, w, 24), "Henüz şehir eklenmedi", 15, TEXT, QFont.Weight.DemiBold,
                   Qt.AlignmentFlag.AlignCenter)
        self._text(p, QRectF(24, 120, w - 48, 20), "Veriler Meteoroloji Genel Müdürlüğü'nden alınır.", 12, TEXT2,
                   align=Qt.AlignmentFlag.AlignCenter)
        bw = 130
        self._button(p, QRectF((w - bw) / 2, 152, bw, 30), "Şehir Ekle…", "add", self._edit, primary=True)

    def _paint_cities(self, p: QPainter):
        pad, w = self.PAD, self.IW
        c = self.svc.primary()
        d = self.svc.get(c) or {}
        now = d.get("now") or {}
        days = d.get("days") or []
        night = weather.is_night(c.get("enlem"), c.get("boylam"))
        label, kind = weather.describe(now.get("hadiseKodu")) if now else ("Yükleniyor…", "cloud")

        # ---- başlık: şehir, sıcaklık, durum
        y = pad
        self._text(p, QRectF(pad, y, w - 2 * pad - 80, 22), weather.city_label(c), 15, TEXT, QFont.Weight.DemiBold)
        self._text(p, QRectF(pad, y + 22, w - 2 * pad, 56), fmt_temp(now.get("sicaklik")) if now else "…",
                   46, TEXT, QFont.Weight.Light)
        self._icon(p, kind, 64, w - pad - 36, y + 46, night)
        self._text(p, QRectF(pad, y + 80, w - 2 * pad, 20), label, 13, TEXT)
        info = []
        if days:
            info.append(f"En yüksek {fmt_temp(days[0]['max'])}  En düşük {fmt_temp(days[0]['min'])}")
        self._text(p, QRectF(pad, y + 100, w - 2 * pad, 18), "  ".join(info), 12, TEXT2)
        det = []
        if ok(now.get("hissedilenSicaklik")):
            det.append(f"Hissedilen {fmt_temp(now['hissedilenSicaklik'])}")
        if ok(now.get("nem")):
            det.append(f"Nem %{round(now['nem'])}")
        if ok(now.get("ruzgarHiz")):
            det.append(f"Rüzgâr {round(now['ruzgarHiz'])} km/sa {weather.wind_dir(now.get('ruzgarYon'))}".rstrip())
        if ok(now.get("yagis24Saat")) and now["yagis24Saat"] > 0:
            det.append(f"Yağış {now['yagis24Saat']:g} mm")
        self._text(p, QRectF(pad, y + 116, w - 2 * pad, 18), "  ·  ".join(det), 12, TEXT2)
        y += 128 + 14

        # ---- 5 günlük tahmin
        p.setPen(QPen(LINE, 1))
        p.drawLine(QPointF(pad, y - 6), QPointF(w - pad, y - 6))
        self._text(p, QRectF(pad, y, w, 22), "5 GÜNLÜK TAHMİN", 11, TEXT3, QFont.Weight.DemiBold)
        y += 22
        if days:
            lo = min(dd["min"] for dd in days if ok(dd["min"])) if any(ok(dd["min"]) for dd in days) else 0
            hi = max(dd["max"] for dd in days if ok(dd["max"])) if any(ok(dd["max"]) for dd in days) else 1
            span = max(1.0, hi - lo)
            bar_x0, bar_x1 = pad + 132, w - pad - 44
            for i, dd in enumerate(days):
                cy = y + 17
                self._text(p, QRectF(pad, y, 60, 34), weather.day_name(dd["date"], i), 13, TEXT,
                           QFont.Weight.DemiBold if i == 0 else QFont.Weight.Normal)
                self._icon(p, weather.describe(dd["code"])[1], 24, pad + 78, cy)
                self._text(p, QRectF(bar_x0 - 40, y, 34, 34), fmt_temp(dd["min"]), 13, TEXT2,
                           align=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self._text(p, QRectF(bar_x1 + 8, y, 36, 34), fmt_temp(dd["max"]), 13, TEXT,
                           align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                track = QRectF(bar_x0, cy - 2.5, bar_x1 - bar_x0, 5)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(TRACK)
                p.drawRoundedRect(track, 2.5, 2.5)
                if ok(dd["min"]) and ok(dd["max"]):
                    a = track.x() + track.width() * (dd["min"] - lo) / span
                    b = track.x() + track.width() * (dd["max"] - lo) / span
                    seg = QRectF(a, track.y(), max(5.0, b - a), 5)
                    g = QLinearGradient(seg.topLeft(), seg.topRight())
                    g.setColorAt(0, _temp_color(dd["min"]))
                    g.setColorAt(1, _temp_color(dd["max"]))
                    p.setBrush(g)
                    p.drawRoundedRect(seg, 2.5, 2.5)
                    if i == 0 and now and ok(now.get("sicaklik")):  # şu anki sıcaklık noktası
                        t = max(lo, min(hi, now["sicaklik"]))
                        x = track.x() + track.width() * (t - lo) / span
                        p.setBrush(QColor(255, 255, 255))
                        p.setPen(QPen(BG, 1.5))
                        p.drawEllipse(QPointF(x, cy), 3.6, 3.6)
                y += 34
        else:
            self._text(p, QRectF(pad, y, w - 2 * pad, 34), "Tahmin alınamadı." if d.get("error") else "Yükleniyor…",
                       12, TEXT2)
            y += 34 * 5
        y += 10

        # ---- diğer şehirler
        others = self._others()
        if others:
            p.setPen(QPen(LINE, 1))
            p.drawLine(QPointF(pad, y), QPointF(w - pad, y))
            y += 14
            self._text(p, QRectF(pad, y, w, 22), "DİĞER ŞEHİRLER", 11, TEXT3, QFont.Weight.DemiBold)
            y += 22
            for oc in others:
                od = self.svc.get(oc) or {}
                on = od.get("now") or {}
                lbl, kd = weather.describe(on.get("hadiseKodu")) if on else ("…", "cloud")
                row = QRectF(pad - 8, y, w - 2 * pad + 16, 42)
                key = f"city:{oc['merkezId']}"
                if self.hover == key:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(ROW_HOVER)
                    p.drawRoundedRect(row, 12, 12)
                self._text(p, QRectF(pad, y + 3, w - 2 * pad - 110, 20), weather.city_label(oc), 13, TEXT,
                           QFont.Weight.DemiBold)
                self._text(p, QRectF(pad, y + 21, w - 2 * pad - 110, 18), lbl, 12, TEXT2)
                self._icon(p, kd, 26, w - pad - 76, y + 21,
                           weather.is_night(oc.get("enlem"), oc.get("boylam")))
                self._text(p, QRectF(w - pad - 56, y, 56, 42), fmt_temp(on.get("sicaklik")) if on else "…", 20,
                           TEXT, QFont.Weight.Light, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                idx = self.svc.cities.index(oc)
                self.hits.append((row, key, lambda i=idx: self.cfg.set("weather_primary", i)))
                y += 46

        # ---- alt bilgi
        y = self.IH - 40
        t = d.get("time")
        stamp = datetime.fromtimestamp(t).strftime("%H:%M") if t else "—"
        src = "Kaynak: MGM · " + (f"{stamp} güncellendi" if not d.get("error") else "bağlantı yok")
        self._text(p, QRectF(pad, y, w - 2 * pad - 110, 28), src, 11, TEXT3)
        self._button(p, QRectF(w - pad - 104, y + 2, 104, 24), "Şehirleri Düzenle", "edit", self._edit)

    # ---------------------------------------------------------------- fare
    def _hit(self, pos):
        pos = pos - QPointF(self.M, self.M)
        for r, key, act in self.hits:
            if r.contains(pos):
                return key, act
        return None, None

    def mouseMoveEvent(self, e):
        key, _ = self._hit(e.position())
        if key != self.hover:
            self.hover = key
            self.setCursor(Qt.CursorShape.PointingHandCursor if key else Qt.CursorShape.ArrowCursor)
            self.update()

    def mousePressEvent(self, e):
        if not QRectF(self.M, self.M, self.IW, self.IH).contains(e.position()):
            self.hide()

    def mouseReleaseEvent(self, e):
        key, act = self._hit(e.position())
        if act is not None and e.button() == Qt.MouseButton.LeftButton:
            act()
            self.update()

    def _edit(self):
        self.hide()
        self.ctl.open_settings("weather")
