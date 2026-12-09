"""Simgeler: uygulama simgelerini yükler, yerleşik simgeleri vektörel olarak çizer."""
from __future__ import annotations

import os

from PySide6.QtCore import QFileInfo, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (QColor, QFont, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QTransform)
from PySide6.QtWidgets import QFileIconProvider

from .theme import icon_font_family, ui_font_family

S = 256
TILE = QRectF(16, 16, 224, 224)
_cache: dict = {}
_provider: QFileIconProvider | None = None

_HINTS = (QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
          | QPainter.RenderHint.TextAntialiasing)


def _canvas(w: int = S, h: int | None = None):
    pm = QPixmap(w, h or w)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHints(_HINTS)
    return pm, p


def squircle(rect: QRectF, k: float = 0.235) -> QPainterPath:
    path = QPainterPath()
    r = rect.width() * k
    path.addRoundedRect(rect, r, r)
    return path


def _tile(p: QPainter, top: str, bottom: str, border=QColor(0, 0, 0, 38), rect: QRectF = TILE):
    for spread, alpha in ((6, 10), (4, 16), (2, 24)):  # yumuşak gölge
        p.fillPath(squircle(rect.adjusted(-spread / 2, spread / 2, spread / 2, spread)), QColor(0, 0, 0, alpha))
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0, QColor(top))
    g.setColorAt(1, QColor(bottom))
    path = squircle(rect)
    p.fillPath(path, g)
    hl = QLinearGradient(rect.topLeft(), rect.center())
    hl.setColorAt(0, QColor(255, 255, 255, 55))
    hl.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillPath(path, hl)
    p.setPen(QPen(border, 2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(squircle(rect.adjusted(1, 1, -1, -1)))


# ------------------------------------------------------------------ yerleşik simgeler
def _start():
    pm, p = _canvas()
    _tile(p, "#4A4A55", "#24242C")
    colors = ["#FF5F57", "#FEBC2E", "#28C840", "#0A84FF", "#BF5AF2", "#FF9F0A", "#64D2FF", "#FF375F", "#30D158"]
    cell, gap = 40, 20
    off = TILE.x() + (TILE.width() - (3 * cell + 2 * gap)) / 2
    for i, c in enumerate(colors):
        x = off + (i % 3) * (cell + gap)
        y = off + (i // 3) * (cell + gap)
        p.fillPath(squircle(QRectF(x, y, cell, cell), 0.28), QColor(c))
    p.end()
    return pm


def _settings():
    pm, p = _canvas()
    _tile(p, "#A3A3AA", "#5E5E67")
    c = TILE.center()
    gear = QPainterPath()
    gear.addEllipse(c, 62, 62)
    tooth = QPainterPath()
    tooth.addRoundedRect(QRectF(-13, -86, 26, 34), 6, 6)
    for i in range(12):
        t = QTransform()
        t.translate(c.x(), c.y())
        t.rotate(i * 30)
        gear = gear.united(t.map(tooth))
    hole = QPainterPath()
    hole.addEllipse(c, 24, 24)
    gear = gear.subtracted(hole)
    g = QLinearGradient(0, c.y() - 90, 0, c.y() + 90)
    g.setColorAt(0, QColor("#F4F4F7"))
    g.setColorAt(1, QColor("#C2C2CA"))
    p.fillPath(gear, g)
    p.setPen(QPen(QColor(0, 0, 0, 55), 2))
    p.drawPath(gear)
    p.setPen(QPen(QColor(0, 0, 0, 38), 6))
    p.drawEllipse(c, 44, 44)
    p.end()
    return pm


def _trash():
    pm, p = _canvas()
    body = QPainterPath()
    body.moveTo(66, 74)
    body.lineTo(190, 74)
    body.lineTo(178, 226)
    body.quadTo(176, 238, 164, 238)
    body.lineTo(92, 238)
    body.quadTo(80, 238, 78, 226)
    body.closeSubpath()
    p.fillPath(body.translated(0, 5), QColor(0, 0, 0, 45))
    g = QLinearGradient(66, 0, 190, 0)
    g.setColorAt(0, QColor(214, 214, 222, 238))
    g.setColorAt(0.5, QColor(250, 250, 252, 245))
    g.setColorAt(1, QColor(196, 196, 206, 238))
    p.fillPath(body, g)
    p.setPen(QPen(QColor(120, 120, 132), 3))
    p.drawPath(body)
    pen = QPen(QColor(150, 150, 162, 190), 5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    for x0, x1 in ((100, 104), (128, 128), (156, 152)):
        p.drawLine(QPointF(x0, 96), QPointF(x1, 216))
    lid = QRectF(52, 54, 152, 22)
    lg = QLinearGradient(lid.topLeft(), lid.bottomLeft())
    lg.setColorAt(0, QColor("#F7F7FA"))
    lg.setColorAt(1, QColor("#C9C9D2"))
    p.setPen(QPen(QColor(120, 120, 132), 3))
    p.setBrush(lg)
    p.drawRoundedRect(lid, 10, 10)
    p.drawRoundedRect(QRectF(104, 40, 48, 16), 7, 7)
    p.end()
    return pm


def _terminal():
    pm, p = _canvas()
    _tile(p, "#3A3A3E", "#151517", border=QColor(255, 255, 255, 40))
    f = QFont("Consolas")
    f.setPixelSize(92)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#E9E9EE"))
    p.drawText(TILE.adjusted(34, 22, -10, -10), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, ">_")
    p.end()
    return pm


def _folder(arrow: bool = False):
    pm, p = _canvas()
    back = QPainterPath()
    back.addRoundedRect(QRectF(24, 56, 208, 168), 18, 18)
    tab = QPainterPath()
    tab.addRoundedRect(QRectF(24, 42, 92, 40), 14, 14)
    back = back.united(tab)
    p.fillPath(back.translated(0, 5), QColor(0, 0, 0, 40))
    gb = QLinearGradient(0, 42, 0, 224)
    gb.setColorAt(0, QColor("#5AB6F4"))
    gb.setColorAt(1, QColor("#2D8AD6"))
    p.fillPath(back, gb)
    front = QPainterPath()
    front.addRoundedRect(QRectF(24, 82, 208, 144), 18, 18)
    gf = QLinearGradient(0, 82, 0, 226)
    gf.setColorAt(0, QColor("#92D5FF"))
    gf.setColorAt(1, QColor("#4BA8EE"))
    p.fillPath(front, gf)
    p.setPen(QPen(QColor(255, 255, 255, 130), 3))
    p.drawLine(QPointF(40, 85), QPointF(216, 85))
    if arrow:
        col = QColor(28, 104, 178, 200)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(118, 110, 20, 52), 6, 6)
        tri = QPainterPath()
        tri.moveTo(94, 154)
        tri.lineTo(162, 154)
        tri.lineTo(128, 196)
        tri.closeSubpath()
        p.fillPath(tri, col)
    p.end()
    return pm


def _letter(name: str, color: str = "#8E8E93"):
    pm, p = _canvas()
    c = QColor(color)
    _tile(p, c.lighter(125).name(), c.darker(130).name())
    f = QFont(ui_font_family())
    f.setPixelSize(110)
    f.setWeight(QFont.Weight.DemiBold)
    p.setFont(f)
    p.setPen(QColor("white"))
    p.drawText(TILE, Qt.AlignmentFlag.AlignCenter, (name or "?")[:1].upper())
    p.end()
    return pm


BUILTINS = {
    "start": _start, "settings": _settings, "trash": _trash, "terminal": _terminal,
    "folder": _folder, "downloads": lambda: _folder(True),
}


def _logo_start():
    pm, p = _canvas()
    colors = ["#FF5F57", "#FEBC2E", "#28C840", "#0A84FF", "#BF5AF2", "#FF9F0A", "#64D2FF", "#FF375F", "#30D158"]
    cell, gap = 56, 22
    off = (S - (3 * cell + 2 * gap)) / 2
    for i, c in enumerate(colors):
        p.fillPath(squircle(QRectF(off + (i % 3) * (cell + gap), off + (i // 3) * (cell + gap), cell, cell), 0.3),
                   QColor(c))
    p.end()
    return pm


def _logo_settings():
    pm, p = _canvas()
    c = QPointF(S / 2, S / 2)
    gear = QPainterPath()
    gear.addEllipse(c, 74, 74)
    tooth = QPainterPath()
    tooth.addRoundedRect(QRectF(-16, -104, 32, 40), 7, 7)
    for i in range(12):
        t = QTransform()
        t.translate(c.x(), c.y())
        t.rotate(i * 30)
        gear = gear.united(t.map(tooth))
    hole = QPainterPath()
    hole.addEllipse(c, 30, 30)
    p.fillPath(gear.subtracted(hole), QColor("#C9CDD4"))
    p.end()
    return pm


def _logo_terminal():
    pm, p = _canvas()
    pen = QPen(QColor("#F2F2F5"), 20, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    chev = QPainterPath()
    chev.moveTo(58, 72)
    chev.lineTo(118, 128)
    chev.lineTo(58, 184)
    p.drawPath(chev)
    p.drawLine(QPointF(138, 184), QPointF(200, 184))
    p.end()
    return pm


def _logo_letter(name: str):
    pm, p = _canvas()
    f = QFont(ui_font_family())
    f.setPixelSize(170)
    f.setWeight(QFont.Weight.DemiBold)
    p.setFont(f)
    p.setPen(QColor("#F2F2F5"))
    p.drawText(QRectF(0, 0, S, S), Qt.AlignmentFlag.AlignCenter, (name or "?")[:1].upper())
    p.end()
    return pm


LOGOS = {
    "start": _logo_start, "settings": _logo_settings, "terminal": _logo_terminal, "trash": _trash,
    "folder": _folder, "downloads": lambda: _folder(True),
}


def builtin_logo(name: str) -> QPixmap:
    """Yerleşik simgelerin zeminsiz (yalnızca logo) hâli — Dock temaları için."""
    key = ("logo", name)
    if key not in _cache:
        fn = LOGOS.get(name)
        _cache[key] = fn() if fn else _logo_letter(name)
    return _cache[key]


def source_logo(data: dict) -> QPixmap:
    """Bir Dock öğesinin ham simgesi: yerleşikse zeminsiz logo, değilse dosyanın kendi simgesi."""
    spec = data.get("icon") or data.get("target", "")
    if spec.startswith("builtin:"):
        return builtin_logo(spec.split(":", 1)[1])
    src = _file_icon(spec)
    return src if src is not None else _logo_letter(data.get("name") or "?")


def builtin(name: str) -> QPixmap:
    key = ("builtin", name)
    if key not in _cache:
        fn = BUILTINS.get(name)
        _cache[key] = fn() if fn else _letter(name)
    return _cache[key]


# ------------------------------------------------------------------ dosya simgeleri
def _alpha_bbox(img: QImage):
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    data = bytes(img.constBits())
    top = bottom = None
    left, right = w, -1
    for y in range(h):
        row = data[y * bpl + 3: y * bpl + w * 4: 4]
        if row.count(0) == w:
            continue
        left = min(left, len(row) - len(row.lstrip(b"\x00")))
        right = max(right, len(row.rstrip(b"\x00")))
        if top is None:
            top = y
        bottom = y + 1
    return None if top is None else (left, top, right, bottom)


def _shell_icon(spec: str) -> QPixmap | None:
    from .shell import shell_icon
    img = shell_icon(spec, 256)
    if img is None or _alpha_bbox(img) is None:
        return None
    return QPixmap.fromImage(img)


def _file_icon(path: str) -> QPixmap | None:
    global _provider
    if path.lower().startswith("shell:"):  # Başlat menüsü / Store uygulaması
        return _shell_icon(path)
    if not (os.path.exists(path) or os.path.lexists(path)):
        return None
    if _provider is None:
        _provider = QFileIconProvider()
    ic: QIcon = _provider.icon(QFileInfo(path))
    big = QPixmap() if ic.isNull() else ic.pixmap(QSize(256, 256), 1.0)
    if big.isNull() or _alpha_bbox(big.toImage().convertToFormat(QImage.Format.Format_ARGB32)) is None:
        # ör. WindowsApps içindeki bir .exe: Explorer'ın kabuk simgesini dene
        return _shell_icon(path)
    img = big.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    bbox = _alpha_bbox(img)
    if bbox is None:
        return None
    bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
    if max(bw, bh) <= img.width() * 0.3:
        # büyük boy simgesi olmayan uygulama: 256'lık tuvalin köşesinde küçük simge döner
        return ic.pixmap(QSize(48, 48), 1.0)
    return big


def _wrap(src: QPixmap, tiles: bool, dark: bool = False) -> QPixmap:
    pm, p = _canvas()
    if tiles:
        if dark:
            _tile(p, "#3B3B41", "#1E1E22", border=QColor(255, 255, 255, 34))
        else:
            _tile(p, "#FFFFFF", "#ECECF1", border=QColor(0, 0, 0, 26))
        m = TILE.width() * 0.15
        inner = TILE.adjusted(m, m, -m, -m)
    else:
        inner = QRectF(12, 12, 232, 232)
    p.drawPixmap(inner, src, QRectF(src.rect()))
    p.end()
    return pm


def app_pixmap(data: dict, tiles: bool, dark: bool = False) -> QPixmap:
    spec = data.get("icon") or data.get("target", "")
    key = (spec.lower(), bool(tiles), bool(dark) and bool(tiles))
    if key in _cache:
        return _cache[key]
    if spec.startswith("builtin:"):
        pm = builtin(spec.split(":", 1)[1])
    else:
        src = _file_icon(spec)
        pm = _wrap(src, tiles, dark) if src is not None else _letter(data.get("name") or "?")
    _cache[key] = pm
    return pm


def has_cached(data: dict, tiles: bool, dark: bool = False) -> bool:
    spec = data.get("icon") or data.get("target", "")
    return (spec.lower(), bool(tiles), bool(dark) and bool(tiles)) in _cache


def clear_cache():
    _cache.clear()


# ------------------------------------------------------------------ küçük çizimler (menü çubuğu vb.)
def _bolt(cx: float, cy: float, h: float) -> QPainterPath:
    """İnce bir şimşek (şarj / fırtına)."""
    w = h * 0.62
    path = QPainterPath()
    path.moveTo(cx + w * 0.10, cy - h / 2)
    path.lineTo(cx - w * 0.50, cy + h * 0.08)
    path.lineTo(cx - w * 0.02, cy + h * 0.08)
    path.lineTo(cx - w * 0.10, cy + h / 2)
    path.lineTo(cx + w * 0.50, cy - h * 0.08)
    path.lineTo(cx + w * 0.02, cy - h * 0.08)
    path.closeSubpath()
    return path


def glyph(kind: str, color: QColor, w: float, h: float, dpr: float = 1.0, **kw) -> QPixmap:
    """Menü çubuğu simgeleri — SF Symbols ölçülerinde ince çizgili vektörler."""
    pm = QPixmap(max(1, round(w * dpr)), max(1, round(h * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHints(_HINTS)
    col = QColor(color)
    if kind == "cc":  # Denetim Merkezi: iki küçük anahtar
        pen = QPen(col, 1.15)
        ph = min(h * 0.38, 6.4)
        gap = (h - 2 * ph) / 3
        for i in range(2):
            y = gap + i * (ph + gap)
            r = QRectF(1.2, y, w - 2.4, ph)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, ph / 2, ph / 2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            d = ph + 1.6
            cx = r.left() + ph / 2 if i == 0 else r.right() - ph / 2
            p.drawEllipse(QPointF(cx, r.center().y()), d / 2, d / 2)
    elif kind == "wifi":  # üç yay + nokta
        on = kw.get("on", True)
        dim = QColor(col)
        dim.setAlpha(80)
        cx, cy = w / 2, h * 0.9
        sw = max(1.4, w * 0.105)
        for i, k in enumerate((0.92, 0.62, 0.32)):
            r = (w / 2 - sw / 2) * k
            pen = QPen(col if on else dim, sw)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), 47 * 16, 86 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col if on else dim)
        p.drawEllipse(QPointF(cx, cy - sw * 0.35), sw * 0.62, sw * 0.62)
    elif kind == "battery":
        pct = max(0, min(100, int(kw.get("pct", 100))))
        charging = kw.get("charging", False)
        bh = min(h, w * 0.46)
        body = QRectF(0.5, (h - bh) / 2 + 0.5, w - 3.4, bh - 1)
        rad = body.height() * 0.3
        rim = QColor(col)
        rim.setAlpha(105)
        p.setPen(QPen(rim, 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(body, rad, rad)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(rim)
        nub = QRectF(body.right() + 0.9, body.center().y() - bh * 0.17, 1.6, bh * 0.34)
        p.drawRoundedRect(nub, 0.8, 0.8)
        if charging:
            fill = QColor(52, 199, 89)
        elif pct <= 15:
            fill = QColor(255, 69, 58)
        else:
            fill = col
        inner = body.adjusted(1.7, 1.7, -1.7, -1.7)
        inner.setWidth(max(1.6, inner.width() * pct / 100))
        p.setBrush(fill)
        p.drawRoundedRect(inner, rad * 0.55, rad * 0.55)
        if charging:  # şimşek: etrafı oyuk, içi dolu
            bolt = _bolt(body.center().x(), body.center().y(), body.height() * 1.02)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            p.setPen(QPen(Qt.GlobalColor.black, 1.6))
            p.setBrush(Qt.GlobalColor.black)
            p.drawPath(bolt)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawPath(bolt)
    elif kind == "logo":  # Zarif: eğik bir yaprak
        path = QPainterPath()
        cx, cy = w / 2, h / 2
        r = w * 0.44
        path.moveTo(cx - r * 0.72, cy + r * 0.72)
        path.cubicTo(cx - r * 0.95, cy - r * 0.35, cx - r * 0.1, cy - r * 1.0, cx + r * 0.78, cy - r * 0.78)
        path.cubicTo(cx + r * 1.0, cy + r * 0.1, cx + r * 0.35, cy + r * 0.95, cx - r * 0.72, cy + r * 0.72)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawPath(path)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        vein = QPen(Qt.GlobalColor.black, w * 0.07)
        vein.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(vein)
        p.drawLine(QPointF(cx - r * 0.45, cy + r * 0.45), QPointF(cx + r * 0.4, cy - r * 0.4))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    elif kind == "plus":
        pen = QPen(col, 1.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(w / 2, h * 0.2), QPointF(w / 2, h * 0.8))
        p.drawLine(QPointF(w * 0.2, h / 2), QPointF(w * 0.8, h / 2))
    p.end()
    return pm


# ------------------------------------------------------------------ hava durumu simgeleri
SUN = QColor(255, 204, 0)
RAIN = QColor(90, 200, 250)
CLOUD = QColor(242, 242, 247)
CLOUD_DARK = QColor(174, 174, 182)


def _cloud_path(r: QRectF) -> QPainterPath:
    x, y, w, h = r.x(), r.y(), r.width(), r.height()
    path = QPainterPath()
    path.addRoundedRect(QRectF(x + w * 0.04, y + h * 0.48, w * 0.92, h * 0.46), h * 0.23, h * 0.23)
    for cx, cy, rr in ((0.56, 0.44, 0.27), (0.31, 0.6, 0.19), (0.77, 0.63, 0.17)):
        c = QPainterPath()
        c.addEllipse(QPointF(x + w * cx, y + h * cy), w * rr, w * rr)
        path = path.united(c)
    return path.simplified()


def _sun(p: QPainter, c: QPointF, r: float, color: QColor = SUN, rays: bool = True):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawEllipse(c, r, r)
    if rays:
        import math
        pen = QPen(color, max(1.2, r * 0.26))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        for i in range(8):
            a = math.pi / 4 * i
            p.drawLine(QPointF(c.x() + math.cos(a) * r * 1.45, c.y() + math.sin(a) * r * 1.45),
                       QPointF(c.x() + math.cos(a) * r * 1.85, c.y() + math.sin(a) * r * 1.85))


def _moon(p: QPainter, c: QPointF, r: float, color: QColor = QColor(235, 235, 245)):
    full = QPainterPath()
    full.addEllipse(c, r, r)
    cut = QPainterPath()
    cut.addEllipse(QPointF(c.x() + r * 0.55, c.y() - r * 0.45), r * 0.85, r * 0.85)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawPath(full.subtracted(cut))


def _drops(p: QPainter, r: QRectF, n: int, color: QColor = RAIN, length: float = 0.16):
    pen = QPen(color, max(1.3, r.width() * 0.07))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    step = r.width() * 0.6 / max(1, n - 1) if n > 1 else 0
    x0 = r.x() + r.width() * (0.5 if n == 1 else 0.24)
    for i in range(n):
        x = x0 + i * step
        y = r.y() + r.height() * 1.02
        p.drawLine(QPointF(x, y), QPointF(x - r.width() * 0.06, y + r.height() * length))


def _flakes(p: QPainter, r: QRectF, n: int, color: QColor = CLOUD):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    step = r.width() * 0.6 / max(1, n - 1) if n > 1 else 0
    x0 = r.x() + r.width() * (0.5 if n == 1 else 0.24)
    for i in range(n):
        y = r.y() + r.height() * (1.1 + (0.14 if i % 2 else 0))
        p.drawEllipse(QPointF(x0 + i * step, y), r.width() * 0.05, r.width() * 0.05)


def weather_icon(kind: str, size: float, dpr: float = 1.0, night: bool = False,
                 on_light: bool = False) -> QPixmap:
    """Çok renkli hava durumu simgesi. on_light: açık zeminde bulutlar gri-mavi olur."""
    cloud = QColor(184, 192, 208) if on_light else CLOUD
    cloud_dark = QColor(128, 136, 152) if on_light else CLOUD_DARK
    flake = QColor(150, 170, 200) if on_light else CLOUD
    moon = QColor(150, 160, 192) if on_light else QColor(235, 235, 245)
    pm = QPixmap(max(1, round(size * dpr)), max(1, round(size * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHints(_HINTS)
    s = size
    full = QRectF(0, 0, s, s)
    if kind in ("clear", "hot"):
        if night:
            _moon(p, QPointF(s * 0.5, s * 0.5), s * 0.32, moon)
        else:
            _sun(p, QPointF(s * 0.5, s * 0.5), s * 0.2, QColor(255, 149, 0) if kind == "hot" else SUN)
    elif kind == "partly":
        if night:
            _moon(p, QPointF(s * 0.36, s * 0.34), s * 0.2, moon)
        else:
            _sun(p, QPointF(s * 0.36, s * 0.34), s * 0.13)
        cl = _cloud_path(QRectF(s * 0.2, s * 0.3, s * 0.78, s * 0.56))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.setPen(QPen(Qt.GlobalColor.black, s * 0.06))
        p.drawPath(cl)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setPen(Qt.PenStyle.NoPen)
        p.fillPath(cl, cloud)
    elif kind == "wind":
        pen = QPen(cloud, max(1.4, s * 0.07))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for y, l, curl in ((0.36, 0.62, 1), (0.52, 0.78, 1), (0.68, 0.5, -1)):
            path = QPainterPath(QPointF(s * 0.12, s * y))
            end = QPointF(s * (0.12 + l), s * y)
            path.lineTo(end)
            path.arcTo(QRectF(end.x() - s * 0.08, end.y() - (s * 0.16 if curl > 0 else 0), s * 0.16, s * 0.16),
                       270 if curl > 0 else 90, 180 * curl)
            p.drawPath(path)
    elif kind == "cold":
        pen = QPen(RAIN, max(1.3, s * 0.07))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        import math
        c = QPointF(s / 2, s / 2)
        for i in range(3):
            a = math.pi / 3 * i + math.pi / 2
            dx, dy = math.cos(a) * s * 0.34, math.sin(a) * s * 0.34
            p.drawLine(QPointF(c.x() - dx, c.y() - dy), QPointF(c.x() + dx, c.y() + dy))
    else:
        top = kind in ("rain", "showers", "snow", "sleet", "hail", "storm", "fog")
        cr = QRectF(s * 0.08, s * (0.08 if top else 0.18), s * 0.84, s * 0.6)
        color = cloud_dark if kind == "storm" else cloud
        if kind == "showers":
            if night:
                _moon(p, QPointF(s * 0.3, s * 0.24), s * 0.16, moon)
            else:
                _sun(p, QPointF(s * 0.3, s * 0.24), s * 0.1)
        cl = _cloud_path(cr)
        if kind == "showers":
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            p.setPen(QPen(Qt.GlobalColor.black, s * 0.06))
            p.drawPath(cl)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setPen(Qt.PenStyle.NoPen)
        p.fillPath(cl, color)
        if kind == "rain":
            _drops(p, cr, 3)
        elif kind == "showers":
            _drops(p, cr, 3, length=0.24)
        elif kind == "snow":
            _flakes(p, cr, 3, flake)
        elif kind == "sleet":
            _drops(p, cr, 2)
            _flakes(p, QRectF(cr.x() + cr.width() * 0.3, cr.y(), cr.width() * 0.4, cr.height()), 1, flake)
        elif kind == "hail":
            _flakes(p, cr, 3, QColor(200, 230, 255))
        elif kind == "storm":
            p.setBrush(SUN)
            p.drawPath(_bolt(s * 0.52, s * 0.8, s * 0.36))
        elif kind == "fog":
            pen = QPen(cloud_dark, max(1.3, s * 0.07))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            for y, a, b in ((0.8, 0.14, 0.78), (0.93, 0.26, 0.88)):
                p.drawLine(QPointF(s * a, s * y), QPointF(s * b, s * y))
    p.end()
    return pm


def font_glyph(code: int, color: QColor, size: float, dpr: float = 1.0) -> QPixmap:
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHints(_HINTS)
    f = QFont(icon_font_family())
    f.setPixelSize(int(size * 0.8))
    p.setFont(f)
    p.setPen(color)
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, chr(code))
    p.end()
    return pm


def sidebar_icon(color: str, symbol: str, size: int = 44) -> QPixmap:
    pm, p = _canvas(size)
    r = QRectF(1, 1, size - 2, size - 2)
    c = QColor(color)
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, c.lighter(115))
    g.setColorAt(1, c.darker(110))
    p.fillPath(squircle(r, 0.25), g)
    f = QFont("Segoe UI Symbol")
    f.setPixelSize(int(size * 0.56))
    p.setFont(f)
    p.setPen(QColor("white"))
    p.drawText(r, Qt.AlignmentFlag.AlignCenter, symbol)
    p.end()
    return pm


def app_logo(accent: str = "#007AFF", size: int = 256) -> QPixmap:
    pm, p = _canvas()
    c = QColor(accent)
    _tile(p, c.lighter(130).name(), c.darker(135).name(), border=QColor(0, 0, 0, 40))
    bar = QRectF(48, 150, 160, 44)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 205))
    p.drawRoundedRect(bar, 16, 16)
    for i, col in enumerate(("#FF5F57", "#FEBC2E", "#28C840", "#0A84FF")):
        p.fillPath(squircle(QRectF(60 + i * 36, 140, 28, 28), 0.3), QColor(col))
    p.setBrush(QColor(255, 255, 255, 235))
    p.drawEllipse(QRectF(100, 62, 56, 56))
    p.end()
    if size != S:
        return pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return pm
