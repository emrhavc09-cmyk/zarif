"""Dock temaları: Füme Cam, Monokrom Minimalist, Soft Minimal.

Tek bir merkezden yönetilir: bileşenler (yelpaze şeridi, robot simgesi, önizleme kartları)
görsel değerleri yalnızca `DockThemes.spec()` sözlüğünden okur. Tema değişince ~250 ms
boyunca eski ve yeni değerler arasında renk/sayı geçişi yapılır; ikon logoları çapraz
geçişle değişir. Seçim `dock_theme` anahtarıyla kalıcı olarak saklanır.

İkonlar: uygulama simgesi bir kez çözümlenir (kendi zemini var mı, marka rengi ne),
sonra her tema için ayrı bir logo varyantı üretilip önbelleğe alınır:
- Füme Cam: özgün renkler korunur; beyaz/uyumsuz zeminler ayıklanır.
- Monokrom: logo açık gri tonlara çevrilir.
- Soft Minimal: özgün renkler hafif yumuşatılır; zemin, uygulamanın marka renginin pastelidir.
"""
from __future__ import annotations

import colorsys

import numpy as np
from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from . import icons

C = QColor

ORDER = ("fume", "mono", "pastel")
NAMES = {"fume": "Füme Cam", "mono": "Monokrom Minimalist", "pastel": "Soft Minimal"}

ICON = 48          # referans ikon boyu
RADIUS = 13        # referans köşe yarıçapı
HOVER = 1.15       # üzerine gelince büyüme


def _c(hex_: str, a: float = 1.0) -> QColor:
    c = QColor(hex_)
    c.setAlphaF(a)
    return c


THEMES: dict[str, dict] = {
    "fume": {
        # Dock zemini
        "dock": _c("#181C24", 0.78), "dock_blur": 1.0, "dock_border": _c("#414957", 0.95),
        "dock_gloss": 0.11, "dock_shadow": 0.9, "shadow_col": C(0, 0, 0),
        # ikon zemini
        "plate_top": _c("#303746"), "plate_bot": _c("#252A35"), "plate_border": _c("#414957"),
        "plate_gloss": 0.09, "plate_shadow": 0.0, "pastel": 0.0,
        # metin / vurgu
        "text": _c("#E2E8F0"), "accent": _c("#8B9CF4"), "sep": _c("#414957"),
        "label_bg": _c("#181C24", 0.94), "label_border": _c("#414957"), "label_text": _c("#E2E8F0"),
        # robot
        "bot_top": _c("#2E3442"), "bot_bot": _c("#1A1E27"), "bot_border": _c("#4A5263"), "bot_gloss": 0.18,
        "bot_ear_top": _c("#343B4A"), "bot_ear_bot": _c("#242934"), "bot_stem": _c("#9AA3B5"),
        "bot_shadow": 1.3, "bot_dark": 1.0,
        "bubble_top": _c("#232835"), "bubble_bot": _c("#181C24"),
        "badge_bg": _c("#8B9CF4"), "badge_text": _c("#141821"),
    },
    "mono": {
        "dock": _c("#141414", 0.97), "dock_blur": 0.0, "dock_border": _c("#383838"),
        "dock_gloss": 0.0, "dock_shadow": 0.25, "shadow_col": C(0, 0, 0),
        "plate_top": _c("#262626"), "plate_bot": _c("#262626"), "plate_border": _c("#383838"),
        "plate_gloss": 0.0, "plate_shadow": 0.0, "pastel": 0.0,
        "text": _c("#E5E5E5"), "accent": _c("#A3A3A3"), "sep": _c("#383838"),
        "label_bg": _c("#262626", 0.98), "label_border": _c("#383838"), "label_text": _c("#E5E5E5"),
        "bot_top": _c("#202020"), "bot_bot": _c("#141414"), "bot_border": _c("#383838"), "bot_gloss": 0.0,
        "bot_ear_top": _c("#2B2B2B"), "bot_ear_bot": _c("#222222"), "bot_stem": _c("#A3A3A3"),
        "bot_shadow": 0.45, "bot_dark": 1.0,
        "bubble_top": _c("#1E1E1E"), "bubble_bot": _c("#161616"),
        "badge_bg": _c("#E5E5E5"), "badge_text": _c("#141414"),
    },
    "pastel": {
        "dock": _c("#F0F2F5", 0.95), "dock_blur": 0.0, "dock_border": _c("#D5DAE3"),
        "dock_gloss": 0.55, "dock_shadow": 1.0, "shadow_col": C(71, 85, 105),
        "plate_top": _c("#ECEFF4"), "plate_bot": _c("#E4E8EF"), "plate_border": _c("#D5DAE3"),
        "plate_gloss": 0.35, "plate_shadow": 0.55, "pastel": 1.0,
        "text": _c("#475569"), "accent": _c("#A5B4FC"), "sep": _c("#D5DAE3"),
        "label_bg": _c("#F8FAFC", 0.98), "label_border": _c("#D5DAE3"), "label_text": _c("#475569"),
        "bot_top": _c("#FBFCFE"), "bot_bot": _c("#E4E8EF"), "bot_border": _c("#D5DAE3"), "bot_gloss": 0.5,
        "bot_ear_top": _c("#DDE2EA"), "bot_ear_bot": _c("#CDD4DF"), "bot_stem": _c("#94A3B8"),
        "bot_shadow": 0.8, "bot_dark": 0.0,
        "bubble_top": _c("#FFFFFF"), "bubble_bot": _c("#F0F2F5"),
        "badge_bg": _c("#A5B4FC"), "badge_text": _c("#1E293B"),
    },
}


def _lerp_c(a: QColor, b: QColor, t: float) -> QColor:
    return QColor.fromRgbF(a.redF() + (b.redF() - a.redF()) * t, a.greenF() + (b.greenF() - a.greenF()) * t,
                           a.blueF() + (b.blueF() - a.blueF()) * t, a.alphaF() + (b.alphaF() - a.alphaF()) * t)


def mix(a: dict, b: dict, t: float) -> dict:
    if t <= 0:
        return a
    if t >= 1:
        return b
    out = {}
    for k, va in a.items():
        vb = b[k]
        out[k] = _lerp_c(va, vb, t) if isinstance(va, QColor) else va + (vb - va) * t
    return out


# ====================================================================== yönetici
class DockThemes(QObject):
    """Merkezi tema durumu. `changed` geçiş boyunca her karede yayınlanır."""
    changed = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        name = cfg.get("dock_theme")
        self.name = name if name in THEMES else "fume"
        self.prev = self.name
        self.t = 1.0
        self._spec = THEMES[self.name]
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(250)
        self.anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.anim.valueChanged.connect(self._step)
        cfg.changed.connect(self._on_cfg)

    def _on_cfg(self, key):
        if key == "dock_theme":
            self.apply(self.cfg.get("dock_theme"))

    def set(self, name: str):
        if name in THEMES:
            self.cfg.set("dock_theme", name)  # _on_cfg → apply

    def apply(self, name: str):
        if name not in THEMES or name == self.name:
            return
        # geçiş yarıdayken yeni tema seçilirse, o anki görünümden devam et
        self.prev = self.name if self.t >= 1 else self.prev
        self.name = name
        self.anim.stop()
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()

    def _step(self, v):
        self.t = float(v)
        self._spec = mix(THEMES[self.prev], THEMES[self.name], self.t)
        if self.t >= 1:
            self.prev = self.name
        self.changed.emit()

    def spec(self) -> dict:
        return self._spec

    def in_transition(self) -> bool:
        return self.t < 1 and self.prev != self.name

    # ---------------------------------------------------------------- robot
    def robot_palette(self, base: dict) -> dict:
        return robot_palette(self._spec, base)


def robot_palette(s: dict, base: dict) -> dict:
    """Robotun gövde/çerçeve/ışık renkleri; yüz ve animasyon değerlerine dokunmaz."""
    pal = dict(base)
    pal.update({
        "tile_top": s["bot_top"], "tile_bot": s["bot_bot"],
        "tile_hi": _lerp_c(C(255, 255, 255, 30), C(255, 255, 255, 235), 1 - s["bot_dark"]),
        "well_top": s["bot_ear_top"], "well_bot": s["bot_ear_bot"],
        "panel_top": s["bubble_top"], "panel_bot": s["bubble_bot"],
        "shadow": s["shadow_col"], "shadow_k": s["bot_shadow"],
        "icon": s["bot_stem"], "text2": s["bot_stem"],
        "dark": s["bot_dark"] >= 0.5,
        "head_border": s["bot_border"], "head_gloss": s["bot_gloss"],
    })
    return pal


# ====================================================================== ikon işleme
_info: dict = {}
_variants: dict = {}
_recolored: dict = {}


def _to_arr(img: QImage) -> np.ndarray:
    img = img.convertToFormat(QImage.Format.Format_ARGB32)
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    buf = np.frombuffer(bytes(img.constBits()), dtype=np.uint8).reshape(h, bpl // 4, 4)[:, :w, :]
    # BGRA → RGBA (0..1)
    return buf[..., [2, 1, 0, 3]].astype(np.float32) / 255.0


def _to_img(arr: np.ndarray) -> QImage:
    a = np.clip(arr * 255.0 + 0.5, 0, 255).astype(np.uint8)
    bgra = np.ascontiguousarray(a[..., [2, 1, 0, 3]])
    h, w = bgra.shape[:2]
    return QImage(bgra.tobytes(), w, h, w * 4, QImage.Format.Format_ARGB32).copy()


def _sat_lum(rgb: np.ndarray):
    mx, mn = rgb.max(-1), rgb.min(-1)
    sat = np.where(mx > 1e-3, (mx - mn) / np.maximum(mx, 1e-3), 0)
    lum = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    return sat, lum, mx


def _crop(arr: np.ndarray, thr: float = 0.04):
    ys, xs = np.nonzero(arr[..., 3] > thr)
    if len(xs) == 0:
        return arr
    return arr[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _analyze(data: dict) -> dict:
    spec = (data.get("icon") or data.get("target", "")).lower()
    if spec in _info:
        return _info[spec]
    pm = icons.source_logo(data)
    img = pm.toImage().scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
    arr = _crop(_to_arr(img))
    H, W = arr.shape[:2]
    a = arr[..., 3]
    kind, plate = "logo", None
    side = max(H, W)
    builtin = spec.startswith("builtin:")  # yerleşik logolar zaten zeminsiz
    if not builtin and H >= 0.72 * side and W >= 0.72 * side and side >= 0.6 * 256 and (a > 0.9).mean() > 0.80:
        # kendi zemini olan simge: kenar bandından zemin rengini bul
        b0, b1 = int(min(H, W) * 0.06), int(min(H, W) * 0.13)
        band = np.concatenate([arr[b0:b1, b0:W - b0].reshape(-1, 4), arr[H - b1:H - b0, b0:W - b0].reshape(-1, 4),
                               arr[b0:H - b0, b0:b1].reshape(-1, 4), arr[b0:H - b0, W - b1:W - b0].reshape(-1, 4)])
        band = band[band[:, 3] > 0.9][:, :3]
        if len(band) and band.std(0).max() < 0.14:
            plate = np.median(band, 0)
            d = np.sqrt(((arr[..., :3] - plate) ** 2).sum(-1))
            la = np.clip((d - 0.11) / 0.22, 0, 1) * a
            ins = int(min(H, W) * 0.035)  # kenardaki çerçeve çizgilerini at
            la[:ins], la[H - ins:], la[:, :ins], la[:, W - ins:] = 0, 0, 0, 0
            if la.mean() > 0.02:
                kind = "plate"
                arr = arr.copy()
                arr[..., 3] = la
                arr = _crop(arr, 0.08)
    a = arr[..., 3]
    rgb = arr[..., :3]
    sat, lum, mx = _sat_lum(rgb)
    w = a * (a > 0.5)
    tw = max(float(w.sum()), 1e-3)
    mean_sat = float((sat * w).sum() / tw)
    mean_lum = float((lum * w).sum() / tw)
    brand = None
    if plate is not None:
        ps = colorsys.rgb_to_hsv(*plate)
        if ps[1] > 0.25 and ps[2] > 0.2:
            brand = tuple(float(x) for x in plate)
    if brand is None:
        m = (sat > 0.35) & (mx > 0.25) & (a > 0.5)
        if m.sum() > 20:
            hsv = np.array([colorsys.rgb_to_hsv(*px) for px in rgb[m][:: max(1, int(m.sum() // 1500))]])
            hist, edges = np.histogram(hsv[:, 0], bins=24, range=(0, 1), weights=hsv[:, 1])
            k = int(hist.argmax())
            sel = (hsv[:, 0] >= edges[k]) & (hsv[:, 0] < edges[k + 1])
            hh = float(hsv[sel, 0].mean())
            brand = colorsys.hsv_to_rgb(hh, float(hsv[sel, 1].mean()), float(hsv[sel, 2].mean()))
    info = {"arr": arr, "kind": kind, "achrom": mean_sat < 0.16, "lum": mean_lum, "brand": brand}
    _info[spec] = info
    return info


def _hsl(rgb, l=None, s=None) -> tuple:
    h, ll, ss = colorsys.rgb_to_hls(*rgb)
    return colorsys.hls_to_rgb(h, ll if l is None else l, ss if s is None else s)


def plate_color(data: dict) -> QColor:
    """Soft Minimal için marka renginin pastel tonu."""
    info = _analyze(data)
    if info["brand"] is None:
        return _c("#E4E8EF")
    h, _l, s = colorsys.rgb_to_hls(*info["brand"])
    r, g, b = colorsys.hls_to_rgb(h, 0.885, min(0.62, 0.35 + s * 0.35))
    return QColor.fromRgbF(r, g, b)


def _recolor(info: dict, theme: str) -> np.ndarray:
    arr = info["arr"].copy()
    rgb = arr[..., :3]
    sat, lum, _mx = _sat_lum(rgb)
    if theme == "mono":
        g = (0.40 + 0.60 * lum) * (229 / 255)
        arr[..., :3] = g[..., None]
        return arr
    if theme == "fume":
        if info["achrom"] and info["lum"] < 0.42:  # koyu logo koyu zeminde kaybolmasın
            arr[..., :3] = np.array([0xE2, 0xE8, 0xF0], dtype=np.float32) / 255
        elif info["achrom"] and info["kind"] == "plate" and info["brand"] is not None:
            # renkli zeminden ayıklanan beyaz sembol: markanın açık tonuyla
            c = np.array(_hsl(info["brand"], l=0.66, s=0.75), dtype=np.float32)
            arr[..., :3] = c * (0.55 + 0.45 * lum[..., None])
        return arr
    # pastel
    if info["achrom"] and info["lum"] > 0.62:  # açık zeminde beyaz logo görünmez
        base = _hsl(info["brand"], l=0.42, s=0.45) if info["brand"] is not None else (0x47 / 255, 0x55 / 255, 0x69 / 255)
        c = np.array(base, dtype=np.float32)
        arr[..., :3] = c * (0.75 + 0.25 * (1 - lum[..., None]))
    else:
        gray = lum[..., None]
        arr[..., :3] = rgb * 0.85 + gray * 0.15  # aşırı doygunluğu kır
    return arr


def has_logo(data: dict, theme: str, px: int) -> bool:
    spec = (data.get("icon") or data.get("target", "")).lower()
    return (spec, theme, px) in _variants


def logo(data: dict, theme: str, px: int) -> QPixmap:
    """px×px tuvalde, optik olarak ortalanmış, zeminsiz tema logosu (ikon zemini ayrıca çizilir)."""
    spec = (data.get("icon") or data.get("target", "")).lower()
    key = (spec, theme, px)
    pm = _variants.get(key)
    if pm is not None:
        return pm
    info = _analyze(data)
    img = _recolored.get((spec, theme))
    if img is None:
        img = _recolored[(spec, theme)] = _to_img(_recolor(info, theme))
    box = px * (0.60 if info["kind"] == "plate" else 0.64)
    w, h = img.width(), img.height()
    k = box / max(w, h)
    # çok yassı logolar yükseklikte de makul kalsın (optik denge)
    if min(w, h) * k < box * 0.55:
        k = min(k * 1.12, px * 0.74 / max(w, h))
    sw, sh = w * k, h * k
    out = QPixmap(px, px)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    p.drawImage(QRectF((px - sw) / 2, (px - sh) / 2, sw, sh), img)
    p.end()
    if len(_variants) > 600:
        _variants.clear()
    _variants[key] = out
    return out


def clear():
    _info.clear()
    _variants.clear()
    _recolored.clear()


# ====================================================================== çizim yardımcıları
def _shadow(p: QPainter, r: QRectF, rad: float, col: QColor, k: float):
    if k <= 0.01:
        return
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    steps = 6
    for i in range(steps, 0, -1):
        grow = i * 1.5
        c = QColor(col)
        c.setAlpha(max(0, min(255, round(5.5 * k * (steps - i + 1) / steps * 2.2))))
        p.setBrush(c)
        p.drawRoundedRect(r.adjusted(-grow * 0.6, -grow * 0.2 + 1.5, grow * 0.6, grow + 1.5),
                          rad + grow * 0.6, rad + grow * 0.6)
    p.restore()


def paint_dock(p: QPainter, r: QRectF, s: dict, wallblur=None, global_origin: QPointF | None = None):
    """Yelpaze kapsülü (Dock zemini)."""
    rad = r.height() / 2 if r.height() < r.width() else r.width() / 2
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    _shadow(p, r, rad, s["shadow_col"], 1.6 * s["dock_shadow"])
    if s["dock_blur"] > 0.01 and wallblur is not None and global_origin is not None:
        p.save()
        p.setOpacity(p.opacity() * s["dock_blur"])
        wallblur.paint(p, path, global_origin)
        p.restore()
    p.fillPath(path, s["dock"])
    if s["dock_gloss"] > 0.01:
        g = QLinearGradient(r.topLeft(), QPointF(r.left(), r.top() + r.height() * 0.55))
        g.setColorAt(0, QColor(255, 255, 255, round(255 * s["dock_gloss"])))
        g.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillPath(path, g)
    p.setPen(QPen(s["dock_border"], 1.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad - 0.5, rad - 0.5)


def paint_plate(p: QPainter, r: QRectF, s: dict, pastel: QColor | None = None):
    """İkon zemini: 48 px referansta 13 px köşe."""
    rad = RADIUS * r.width() / ICON
    top, bot = s["plate_top"], s["plate_bot"]
    if pastel is not None and s["pastel"] > 0.001:
        pt = pastel.lighter(104)
        top = _lerp_c(top, pt, s["pastel"])
        bot = _lerp_c(bot, pastel, s["pastel"])
    _shadow(p, r, rad, s["shadow_col"], 0.7 * s["plate_shadow"])
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, top)
    g.setColorAt(1, bot)
    p.fillPath(path, g)
    if s["plate_gloss"] > 0.01:
        hl = QLinearGradient(r.topLeft(), QPointF(r.left(), r.center().y()))
        hl.setColorAt(0, QColor(255, 255, 255, round(255 * s["plate_gloss"])))
        hl.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillPath(path, hl)
    border = s["plate_border"]
    if pastel is not None and s["pastel"] > 0.001:
        border = _lerp_c(border, pastel.darker(112), s["pastel"] * 0.6)
    p.setPen(QPen(border, 1.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad - 0.5, rad - 0.5)


def paint_icon(p: QPainter, r: QRectF, data: dict, themes: DockThemes, dpr: float = 1.0,
               base: float | None = None):
    """Zemin + logo; tema geçişi sırasında logolar çapraz geçer. base: büyümesiz ikon boyu."""
    s = themes.spec()
    pastel = plate_color(data) if (s["pastel"] > 0.001) else None
    paint_plate(p, r, s, pastel)
    px = max(16, round((base or r.width()) * HOVER * dpr))
    px = int((px + 7) // 8 * 8)  # önbellek boyutlarını sınırlı tut
    op = p.opacity()
    if themes.in_transition():
        p.setOpacity(op * (1 - themes.t))
        p.drawPixmap(r, logo(data, themes.prev, px), QRectF(0, 0, px, px))
        p.setOpacity(op * themes.t)
    p.drawPixmap(r, logo(data, themes.name, px), QRectF(0, 0, px, px))
    p.setOpacity(op)
