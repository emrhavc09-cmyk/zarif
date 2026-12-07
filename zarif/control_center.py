"""Denetim Merkezi — yumuşak, sisli gri tasarım (koyu modda grafit).

Düzen:
  ağ kartı (Wi‑Fi, Bluetooth, Uçak Modu) | Koyu Mod, Şeffaflık
  hızlı kutucuklar (iki sayfa)
  parlaklık + ses
  medya oynatıcı (Windows'un ortak medya denetimi)
  Görünüm Ayarları / Sistem Ayarları

Her şey QPainter ile çizilir; dokunulabilir alanlar `hits` listesinde tutulur.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from . import soft, tweaks, winapi
from .system import run_async

G_WIFI, G_BT, G_AIR, G_MOON, G_SUN, G_PALETTE = 0xE701, 0xE702, 0xE709, 0xE708, 0xE706, 0xE790
G_VOL, G_MUTE, G_MIXER, G_GEAR, G_CHEV, G_UP = 0xE767, 0xE74F, 0xE9E9, 0xE713, 0xE76C, 0xE70E
G_SHUFFLE, G_REPEAT, G_REPEAT1 = 0xE8B1, 0xE8EE, 0xE8ED


@dataclass
class Quick:
    key: str
    label: str
    glyph: int | str
    action: object
    state: object = None  # callable -> bool | None


@dataclass
class Hit:
    rect: QRectF
    key: str
    action: object = None
    kind: str = "button"


class ControlCenter(QWidget):
    M = 22      # gölge payı
    P = 16      # panel iç boşluğu
    W = 612     # içerik genişliği
    GAP = 12
    COLS, ROWS = 8, 2

    def __init__(self, ctl):
        flags = Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
        super().__init__(None, flags)
        self.ctl, self.cfg, self.theme = ctl, ctl.cfg, ctl.theme
        self.rt = ctl.winrt
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.hidden_at = 0.0
        self.hits: list[Hit] = []
        self.hover: str | None = None
        self.press: str | None = None
        self.drag: str | None = None
        self.page = 0
        self._vol: winapi.Volume | None = None
        self.volume = 0.5
        self.muted = False
        self.brightness: int | None = None
        self._bri_supported: bool | None = None
        self._bri_pending: int | None = None
        self._bri_timer = QTimer(self)
        self._bri_timer.setSingleShot(True)
        self._bri_timer.setInterval(250)
        self._bri_timer.timeout.connect(self._push_brightness)
        self.ssid: str | None = None
        self.state: dict[str, bool | None] = {}
        self.anim: dict[str, float] = {}
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(14)
        self._anim_timer.timeout.connect(self._step_anim)
        self._art_key = None
        self._art: QPixmap | None = None

        self.quick = [
            # 1. sayfa
            Quick("dnd", "Rahatsız Etmeyin", 0xE7ED, lambda: self._open("ms-settings:notifications")),
            Quick("night", "Gece Işığı", 0xF08C, lambda: self._open("ms-settings:nightlight"), winapi.night_light_on),
            Quick("saver", "Pil Tasarrufu", 0xEBA6, lambda: self._open("ms-settings:batterysaver"),
                  winapi.battery_saver_on),
            Quick("hotspot", "Mobil Erişim Noktası", 0xE704, lambda: self._open("ms-settings:network-mobilehotspot")),
            Quick("cast", "Ekran Yansıtma", 0xEC15, lambda: self._keys(winapi.VK_LWIN, winapi.VK_K)),
            Quick("share", "Yakın Paylaşım", 0xE72D, lambda: self._open("ms-settings:crossdevice")),
            Quick("location", "Konum", "pin", lambda: self._open("ms-settings:privacy-location")),
            Quick("project", "Ekran Modu", 0xE7F4, lambda: self._keys(winapi.VK_LWIN, winapi.VK_P)),
            Quick("shot", "Ekran Görüntüsü", 0xE9A6, lambda: self._open("ms-screenclip:")),
            Quick("record", "Ekran Kaydı", 0xE81D,
                  lambda: self._keys(winapi.VK_LWIN, winapi.VK_SHIFT, winapi.VK_R)),
            Quick("focus", "Odak Modu", 0xF272, lambda: self._open("ms-settings:quiethours")),
            Quick("clip", "Pano Geçmişi", 0xE77F, lambda: self._keys(winapi.VK_LWIN, winapi.VK_V)),
            Quick("emoji", "Emoji", 0xE76E, lambda: self._keys(winapi.VK_LWIN, winapi.VK_PERIOD)),
            Quick("taskmgr", "Görev Yöneticisi", 0xE9D9, lambda: (self.hide(), winapi.launch("taskmgr.exe"))),
            Quick("lock", "Ekranı Kilitle", 0xE72E, lambda: (self.hide(), winapi.lock_screen())),
            Quick("notify", "Bildirimler", 0xEA8F, lambda: (self.hide(), winapi.open_notification_center())),
        ]

        self.rt.mediaChanged.connect(self._on_media)
        self.rt.radiosChanged.connect(self._on_radios)
        self.theme.changed.connect(self.update)
        self._resize()

    # ---------------------------------------------------------------- ölçüler
    @property
    def pal(self) -> dict:
        return soft.palette(self.theme.dark)

    def _heights(self):
        tile_h = 74
        grid = self.ROWS * tile_h + (self.ROWS - 1) * 8
        sliders = 104 if self._bri_supported else 60
        return {"top": 214, "grid": grid, "dots": 16, "sliders": sliders, "media": 88, "buttons": 52, "tile_h": tile_h}

    def _resize(self):
        h = self._heights()
        inner = h["top"] + h["grid"] + h["dots"] + h["sliders"] + h["media"] + h["buttons"] + 5 * self.GAP - 4
        self.setFixedSize(self.W + 2 * self.P + 2 * self.M, inner + 2 * self.P + 2 * self.M)

    def _font(self, px, weight=QFont.Weight.Normal):
        return self.theme.font(px, weight)

    # ---------------------------------------------------------------- açma / kapama
    def popup_at(self, top_center: QPoint):
        if time.monotonic() - self.hidden_at < 0.25:
            return  # düğmeye basış paneli az önce kapattı: tekrar açma
        self.refresh()
        self._resize()
        scr = QGuiApplication.screenAt(top_center) or QGuiApplication.primaryScreen()
        sg = scr.availableGeometry().united(scr.geometry())
        x = top_center.x() - self.width() // 2
        x = max(sg.x(), min(x, sg.right() - self.width()))
        y = top_center.y() - self.M + 2
        if y + self.height() > sg.bottom():
            y = max(sg.y(), sg.bottom() - self.height())
        self.move(x, y)
        self.show()
        self.rt.set_fast(True)
        self.rt.poll_media()
        self.rt.poll_radios()

    def hideEvent(self, e):
        self.hidden_at = time.monotonic()
        self.rt.set_fast(False)
        self.drag = None
        if self._vol:
            self._vol.close()
            self._vol = None
        super().hideEvent(e)

    def refresh(self):
        self._sync_states(animate=False)
        run_async(winapi.wifi_ssid, self._got_ssid)
        try:
            self._vol = winapi.Volume()
            self.volume = self._vol.get()
            self.muted = self._vol.muted()
        except Exception:
            self._vol = None
        if self._bri_supported is not False:
            run_async(winapi.get_brightness, self._got_brightness)

    def _sync_states(self, animate: bool = True):
        r = self.rt.radios
        st = {
            "wifi": r.get("wifi") if r.get("wifi") is not None else bool(self.ssid),
            "bluetooth": bool(r.get("bluetooth")),
            "airplane": bool(winapi.airplane_mode()),
            "dark": tweaks.is_dark(),
            "transp": tweaks.transparency(),
        }
        for q in self.quick:
            if q.state:
                try:
                    st["q:" + q.key] = bool(q.state())
                except Exception:
                    st["q:" + q.key] = False
        self.state = st
        for k, v in st.items():
            if not animate or k not in self.anim:
                self.anim[k] = 1.0 if v else 0.0
        if animate and not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def _on_radios(self, _r):
        self._sync_states()

    def _step_anim(self):
        moving = False
        for k, v in self.state.items():
            t = 1.0 if v else 0.0
            cur = self.anim.get(k, t)
            if abs(t - cur) > 0.01:
                self.anim[k] = cur + (t - cur) * 0.28
                moving = True
            else:
                self.anim[k] = t
        self.update()
        if not moving:
            self._anim_timer.stop()

    def _got_ssid(self, ssid):
        self.ssid = ssid
        self._sync_states()

    def _got_brightness(self, value):
        was = self._bri_supported
        self._bri_supported = value is not None
        self.brightness = value
        if was != self._bri_supported:
            self._resize()
        self.update()

    def _on_media(self, m):
        if m and m.get("key") != self._art_key:
            self._art_key = m.get("key")
            pm = QPixmap()
            self._art = pm if m.get("art") and pm.loadFromData(m["art"]) else None
        self.update()

    # ---------------------------------------------------------------- eylemler
    def _open(self, uri: str):
        self.hide()
        try:
            os.startfile(uri)
        except OSError:
            self.ctl.notify("Açılamadı", uri)

    def _keys(self, *vks):
        self.hide()
        QTimer.singleShot(120, lambda: winapi.send_keys(*vks))

    def _toggle_radio(self, kind: str):
        on = not self.state.get(kind)
        if self.rt.available:
            self.state[kind] = on
            self._anim_timer.start()
            self.rt.set_radio(kind, on)
        else:
            self._open("ms-settings:network-wifi" if kind == "wifi" else "ms-settings:bluetooth")

    def _toggle_dark(self):
        on = not tweaks.is_dark()
        tweaks.set_dark(on)
        self.theme._poll()
        self._sync_states()

    def _toggle_transparency(self):
        tweaks.set_transparency(not tweaks.transparency())
        self._sync_states()

    def _set_volume(self, v: float):
        self.volume = v
        if self._vol:
            try:
                self._vol.set(v)
                if v > 0 and self._vol.muted():
                    self._vol.set_muted(False)
                    self.muted = False
            except OSError:
                pass
        self.update()

    def _toggle_mute(self):
        if not self._vol:
            winapi.send_keys(winapi.VK_VOLUME_MUTE)
            return
        self.muted = not self._vol.muted()
        self._vol.set_muted(self.muted)
        self.update()

    def _set_brightness(self, v: float):
        self.brightness = round(v * 100)
        self._bri_pending = self.brightness
        self._bri_timer.start()
        self.update()

    def _push_brightness(self):
        v, self._bri_pending = self._bri_pending, None
        if v is not None:
            run_async(lambda: winapi.set_brightness(v), lambda _r: None)

    def _open_player(self):
        m = self.rt.media
        if m and m.get("app"):
            self.hide()
            try:
                winapi.launch("explorer.exe", [f"shell:AppsFolder\\{m['app']}"])
            except OSError:
                pass

    # ---------------------------------------------------------------- çizim
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                         | QPainter.RenderHint.SmoothPixmapTransform)
        pal = self.pal
        self.hits = []
        panel = QRectF(self.M, self.M, self.width() - 2 * self.M, self.height() - 2 * self.M)
        soft.shadow(p, panel, 30, pal, 2.2)
        soft.surface(p, panel, 30, pal, "panel", raised=False)

        x0, y = panel.x() + self.P, panel.y() + self.P
        W, G = self.W, self.GAP
        h = self._heights()

        # ---- üst sıra
        left_w = round(W * 0.56)
        self._network_card(p, QRectF(x0, y, left_w, h["top"]), pal)
        rx = x0 + left_w + G
        rw = W - left_w - G
        ch = (h["top"] - G) / 2
        self._switch_card(p, QRectF(rx, y, rw, ch), "dark", G_MOON, "Koyu Mod", self._toggle_dark, pal)
        self._switch_card(p, QRectF(rx, y + ch + G, rw, ch), "transp", G_PALETTE, "Şeffaflık",
                          self._toggle_transparency, pal)
        y += h["top"] + G

        # ---- hızlı kutucuklar
        self._grid_rect = QRectF(x0, y, W, h["grid"])
        self._quick_grid(p, self._grid_rect, h["tile_h"], pal)
        y += h["grid"] + 6
        self._page_dots(p, QRectF(x0, y, W, h["dots"]), pal)
        y += h["dots"] + G - 6

        # ---- kaydırıcılar
        self._sliders_card(p, QRectF(x0, y, W, h["sliders"]), pal)
        y += h["sliders"] + G

        # ---- medya
        self._media_card(p, QRectF(x0, y, W, h["media"]), pal)
        y += h["media"] + G

        # ---- alt düğmeler
        bw = (W - G) / 2
        self._wide_button(p, QRectF(x0, y, bw, h["buttons"]), "appearance", G_GEAR, "Görünüm Ayarları…",
                          lambda: (self.hide(), self.ctl.open_settings()), pal)
        self._wide_button(p, QRectF(x0 + bw + G, y, bw, h["buttons"]), "system", G_MIXER, "Sistem Ayarları…",
                          lambda: self._open("ms-settings:"), pal)

    def _text(self, p, r, text, px, color, weight=QFont.Weight.Normal,
              align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter):
        p.setFont(self._font(px, weight))
        p.setPen(color)
        fm = QFontMetricsF(p.font())
        if not align & Qt.TextFlag.TextWordWrap:
            text = fm.elidedText(text, Qt.TextElideMode.ElideRight, r.width())
        p.drawText(r, align, text)

    def _well(self, p, center: QPointF, d: float, glyph, pal, active=False):
        r = QRectF(center.x() - d / 2, center.y() - d / 2, d, d)
        soft.surface(p, r, d / 2, pal, "active" if active else "well")
        col = pal["active_text"] if active else pal["icon"]
        if glyph == "pin":
            soft.pin(p, r, col, d * 0.48)
        else:
            soft.glyph(p, r, glyph, col, d * 0.44)

    def _network_card(self, p, r, pal):
        soft.surface(p, r, 22, pal, "tile")
        rows = [
            ("wifi", G_WIFI, "Wi‑Fi",
             (f"Bağlı · {self.ssid}" if self.ssid else ("Açık" if self.state.get("wifi") else "Kapalı")),
             lambda: self._toggle_radio("wifi"), lambda: self._open("ms-settings:network-wifi")),
            ("bluetooth", G_BT, "Bluetooth", "Açık" if self.state.get("bluetooth") else "Kapalı",
             lambda: self._toggle_radio("bluetooth"), lambda: self._open("ms-settings:bluetooth")),
            ("airplane", G_AIR, "Uçak Modu", "Açık" if self.state.get("airplane") else "Kapalı",
             lambda: self._open("ms-settings:network-airplanemode"),
             lambda: self._open("ms-settings:network-airplanemode")),
        ]
        rh = (r.height() - 16) / 3
        for i, (key, g, title, sub, on_toggle, on_open) in enumerate(rows):
            ry = r.y() + 8 + i * rh
            row = QRectF(r.x() + 8, ry, r.width() - 16, rh)
            if self.hover == "row:" + key:
                p.fillPath(soft.rounded(row.adjusted(0, 2, 0, -2), 16), pal["tile_hover"])
            self._well(p, QPointF(r.x() + 16 + 24, ry + rh / 2), 48, g, pal)
            tx = r.x() + 16 + 48 + 14
            tw = r.width() - (tx - r.x()) - 100
            self._text(p, QRectF(tx, ry + rh / 2 - 21, tw, 22), title, 16, pal["text"], QFont.Weight.DemiBold)
            self._text(p, QRectF(tx, ry + rh / 2 + 1, tw, 18), sub, 12, pal["text2"])
            chev = QRectF(r.right() - 96, ry + rh / 2 - 12, 22, 24)
            soft.glyph(p, chev, G_CHEV, pal["text2"], 12)
            tg = QRectF(r.right() - 16 - 50, ry + rh / 2 - 15, 50, 30)
            soft.toggle(p, tg, self.anim.get(key, 0.0), pal)
            self.hits.append(Hit(tg.adjusted(-6, -6, 6, 6), "tg:" + key, on_toggle))
            self.hits.append(Hit(row, "row:" + key, on_open))
            if i < 2:
                p.setPen(QPen(pal["sep"], 1))
                p.drawLine(QPointF(tx, ry + rh), QPointF(r.right() - 16, ry + rh))

    def _switch_card(self, p, r, key, glyph, title, action, pal):
        soft.surface(p, r, 22, pal, "tile", hover=self.hover == "card:" + key)
        self._well(p, QPointF(r.x() + 18 + 27, r.center().y()), 54, glyph, pal)
        tx = r.x() + 18 + 54 + 14
        tw = r.width() - (tx - r.x()) - 76
        self._text(p, QRectF(tx, r.center().y() - 22, tw, 24), title, 16, pal["text"], QFont.Weight.DemiBold)
        self._text(p, QRectF(tx, r.center().y() + 2, tw, 18), "Açık" if self.state.get(key) else "Kapalı",
                   12, pal["text2"])
        tg = QRectF(r.right() - 16 - 50, r.center().y() - 15, 50, 30)
        soft.toggle(p, tg, self.anim.get(key, 0.0), pal)
        self.hits.append(Hit(r, "card:" + key, action))

    def _quick_grid(self, p, r, tile_h, pal):
        per = self.COLS * self.ROWS
        pages = max(1, (len(self.quick) + per - 1) // per)
        self.page = min(self.page, pages - 1)
        items = self.quick[self.page * per:(self.page + 1) * per]
        gap = 8
        tw = (r.width() - (self.COLS - 1) * gap) / self.COLS
        for i, q in enumerate(items):
            cx = r.x() + (i % self.COLS) * (tw + gap)
            cy = r.y() + (i // self.COLS) * (tile_h + gap)
            tr = QRectF(cx, cy, tw, tile_h)
            on = bool(self.state.get("q:" + q.key))
            key = "q:" + q.key
            soft.surface(p, tr, 18, pal, "active" if on else "tile", hover=self.hover == key)
            col = pal["active_text"] if on else pal["icon"]
            ir = QRectF(tr.x(), tr.y() + 8, tr.width(), 28)
            if q.glyph == "pin":
                soft.pin(p, ir, col, 24)
            else:
                soft.glyph(p, ir, q.glyph, col, 22)
            self._text(p, QRectF(tr.x() + 3, tr.y() + 38, tr.width() - 6, tile_h - 42), q.label, 11,
                       col if on else pal["text"], QFont.Weight.Normal,
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap)
            self.hits.append(Hit(tr, key, q.action))

    def _page_dots(self, p, r, pal):
        per = self.COLS * self.ROWS
        pages = max(1, (len(self.quick) + per - 1) // per)
        if pages < 2:
            return
        d, gap = 7.0, 9.0
        total = pages * d + (pages - 1) * gap
        x = r.center().x() - total / 2
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(pages):
            p.setBrush(pal["dot_on"] if i == self.page else pal["dot"])
            c = QPointF(x + d / 2, r.center().y())
            p.drawEllipse(c, d / 2, d / 2)
            self.hits.append(Hit(QRectF(c.x() - 9, r.y(), 18, r.height()), f"page:{i}",
                                 lambda i=i: self._set_page(i)))
            x += d + gap

    def _set_page(self, i):
        self.page = i
        self.update()

    def _sliders_card(self, p, r, pal):
        soft.surface(p, r, 22, pal, "tile")
        rows = []
        if self._bri_supported:
            rows.append(("bri", G_SUN, "Parlaklık", (self.brightness or 0) / 100, self._set_brightness,
                         G_SUN, lambda: self._open("ms-settings:display"), None))
        rows.append(("vol", G_MUTE if self.muted else G_VOL, "Ses", 0.0 if self.muted else self.volume,
                     self._set_volume, G_MIXER, lambda: self._open("ms-settings:apps-volume"), self._toggle_mute))
        rh = (r.height() - 12) / len(rows)
        for i, (key, g, label, val, setter, side_g, side_act, icon_act) in enumerate(rows):
            cy = r.y() + 6 + i * rh + rh / 2
            ic = QRectF(r.x() + 14, cy - 15, 30, 30)
            if icon_act is not None and self.hover == "icon:" + key:
                p.fillPath(soft.rounded(ic, 15), pal["tile_hover"])
            soft.glyph(p, ic, g, pal["icon"], 20)
            if icon_act is not None:
                self.hits.append(Hit(ic, "icon:" + key, icon_act))
            self._text(p, QRectF(r.x() + 52, cy - 12, 90, 24), label, 14, pal["text"])
            sr = QRectF(r.x() + 140, cy - 16, r.width() - 140 - 64, 32)
            soft.slider(p, sr, val, pal, hover=self.hover == "sl:" + key or self.drag == key)
            self.hits.append(Hit(sr, "sl:" + key, setter, "slider"))
            br = QRectF(r.right() - 14 - 38, cy - 19, 38, 38)
            soft.surface(p, br, 12, pal, "tile", hover=self.hover == "side:" + key)
            soft.glyph(p, br, side_g, pal["icon"], 16)
            self.hits.append(Hit(br, "side:" + key, side_act))

    def _media_card(self, p, r, pal):
        soft.surface(p, r, 22, pal, "tile")
        m = self.rt.media
        art = QRectF(r.x() + 14, r.y() + 12, r.height() - 24, r.height() - 24)
        path = soft.rounded(art, 14)
        if self._art is not None and m:
            p.save()
            p.setClipPath(path)
            pm = self._art
            s = min(pm.width(), pm.height())
            src = QRectF((pm.width() - s) / 2, (pm.height() - s) / 2, s, s)
            p.drawPixmap(art, pm, src)
            p.restore()
        else:
            soft.surface(p, art, 14, pal, "well", raised=False)
            soft.glyph(p, art, 0xEC4F, pal["text2"], 26)
        tx = art.right() + 16
        title = (m or {}).get("title") or ("Çalan bir şey yok" if not self.rt.available or not m else "Bilinmeyen parça")
        artist = (m or {}).get("artist") or ("" if m else "Bir şarkı ya da video başlatınca burada görünür")
        if not self.rt.available:
            artist = "Medya denetimi için winrt paketleri gerekli"
        tw = 190
        self._text(p, QRectF(tx, r.center().y() - 22, tw, 24), title, 16, pal["text"], QFont.Weight.DemiBold)
        self._text(p, QRectF(tx, r.center().y() + 2, tw, 20), artist, 13, pal["text2"])

        has = bool(m)
        cy = r.center().y()
        x = tx + tw + 10
        # karıştır
        sh = QRectF(x, cy - 18, 36, 36)
        self._small_btn(p, sh, "m:shuffle", G_SHUFFLE, pal, has and m.get("can_shuffle"),
                        active=bool(has and m.get("shuffle")), action=lambda: self.rt.media_command("shuffle"))
        x += 36 + 14
        # önceki
        pr = QRectF(x, cy - 18, 36, 36)
        self._icon_btn(p, pr, "m:prev", "prev", pal, has and m.get("can_prev"), lambda: self.rt.media_command("prev"))
        x += 36 + 10
        # oynat / duraklat
        pl = QRectF(x, cy - 27, 54, 54)
        en = has and m.get("can_play")
        soft.surface(p, pl, 27, pal, "active", hover=self.hover == "m:play")
        self._play_glyph(p, pl, pal["active_text"], playing=bool(has and m.get("playing")), dim=not en)
        if en:
            self.hits.append(Hit(pl, "m:play", lambda: self.rt.media_command("toggle")))
        x += 54 + 10
        nx = QRectF(x, cy - 18, 36, 36)
        self._icon_btn(p, nx, "m:next", "next", pal, has and m.get("can_next"), lambda: self.rt.media_command("next"))
        x += 36 + 14
        rp = QRectF(x, cy - 18, 36, 36)
        rep = (m or {}).get("repeat") or 0
        self._small_btn(p, rp, "m:repeat", G_REPEAT1 if rep == 1 else G_REPEAT, pal, has and m.get("can_repeat"),
                        active=bool(rep), action=lambda: self.rt.media_command("repeat"))
        up = QRectF(r.right() - 14 - 38, cy - 19, 38, 38)
        self._small_btn(p, up, "m:open", G_UP, pal, has, action=self._open_player)

    def _small_btn(self, p, r, key, glyph, pal, enabled, active=False, action=None):
        soft.surface(p, r, 11, pal, "active" if active else "tile", hover=enabled and self.hover == key)
        col = QColor(pal["active_text"] if active else pal["icon"])
        if not enabled:
            col.setAlpha(90)
        soft.glyph(p, r, glyph, col, 15)
        if enabled and action:
            self.hits.append(Hit(r, key, action))

    def _icon_btn(self, p, r, key, kind, pal, enabled, action):
        if enabled and self.hover == key:
            p.fillPath(soft.rounded(r, r.height() / 2), pal["tile_hover"])
        col = QColor(pal["icon"])
        if not enabled:
            col.setAlpha(90)
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        c = r.center()
        s = 11.0
        bar = QRectF(c.x() - s - 1, c.y() - s, 3.2, 2 * s) if kind == "prev" else QRectF(c.x() + s - 2.2, c.y() - s, 3.2, 2 * s)
        p.drawRoundedRect(bar, 1.4, 1.4)
        tri = QPainterPath()
        if kind == "prev":
            tri.moveTo(c.x() + s - 1, c.y() - s)
            tri.lineTo(c.x() - s + 3.5, c.y())
            tri.lineTo(c.x() + s - 1, c.y() + s)
        else:
            tri.moveTo(c.x() - s + 1, c.y() - s)
            tri.lineTo(c.x() + s - 3.5, c.y())
            tri.lineTo(c.x() - s + 1, c.y() + s)
        tri.closeSubpath()
        p.drawPath(tri)
        p.restore()
        if enabled:
            self.hits.append(Hit(r, key, action))

    def _play_glyph(self, p, r, col, playing, dim=False):
        col = QColor(col)
        if dim:
            col.setAlpha(110)
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        c = r.center()
        if playing:
            for dx in (-5.5, 5.5):
                p.drawRoundedRect(QRectF(c.x() + dx - 2.6, c.y() - 9, 5.2, 18), 2, 2)
        else:
            tri = QPainterPath()
            tri.moveTo(c.x() - 6, c.y() - 10)
            tri.lineTo(c.x() + 10, c.y())
            tri.lineTo(c.x() - 6, c.y() + 10)
            tri.closeSubpath()
            p.drawPath(tri)
        p.restore()

    def _wide_button(self, p, r, key, glyph, label, action, pal):
        soft.surface(p, r, 20, pal, "tile", hover=self.hover == key)
        f = self._font(15)
        tw = QFontMetricsF(f).horizontalAdvance(label)
        total = 26 + 12 + tw
        x = r.center().x() - total / 2
        soft.glyph(p, QRectF(x, r.y(), 26, r.height()), glyph, pal["icon"], 20)
        self._text(p, QRectF(x + 38, r.y(), tw + 4, r.height()), label, 15, pal["text"])
        self.hits.append(Hit(r, key, action))

    # ---------------------------------------------------------------- fare
    def _hit(self, pos) -> Hit | None:
        # en üstteki (en son eklenen) alan kazanır: anahtar, satırdan önce gelir
        for h in reversed(self.hits):
            if h.rect.contains(pos):
                if h.key.startswith("row:"):
                    tg = next((x for x in self.hits if x.key == "tg:" + h.key[4:]), None)
                    if tg and tg.rect.contains(pos):
                        return tg
                return h
        return None

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self.drag:
            h = next((x for x in self.hits if x.key == "sl:" + self.drag), None)
            if h:
                h.action(soft.slider_value(h.rect, pos.x()))
            return
        h = self._hit(pos)
        key = h.key if h else None
        if key != self.hover:
            self.hover = key
            self.setCursor(Qt.CursorShape.PointingHandCursor if key else Qt.CursorShape.ArrowCursor)
            self.update()

    def mousePressEvent(self, e):
        pos = e.position()
        if not QRectF(self.rect()).adjusted(self.M, self.M, -self.M, -self.M).contains(pos):
            self.hide()  # gölge payına tıklama: panel dışı say
            return
        h = self._hit(pos)
        self.press = h.key if h else None
        if h and h.kind == "slider":
            self.drag = h.key[3:]
            h.action(soft.slider_value(h.rect, pos.x()))

    def mouseReleaseEvent(self, e):
        if self.drag:
            self.drag = None
            self.update()
            return
        h = self._hit(e.position())
        pressed, self.press = self.press, None
        if h and h.key == pressed and e.button() == Qt.MouseButton.LeftButton and h.action:
            h.action()
            self.update()

    def wheelEvent(self, e):
        if getattr(self, "_grid_rect", None) is not None and self._grid_rect.adjusted(0, 0, 0, 20).contains(e.position()):
            per = self.COLS * self.ROWS
            pages = max(1, (len(self.quick) + per - 1) // per)
            d = -1 if e.angleDelta().y() > 0 else 1
            self._set_page(max(0, min(pages - 1, self.page + d)))
