"""Yumuşak tasarım dili: sisli gri yüzeyler, hafif degradeler, yumuşak gölgeler.

Açık modda kâğıt beyazı/gri, koyu modda grafit tonlar. Vurgu rengi yerine
yumuşak bir grafit kullanılır: açık kutucuklar koyulaşır (koyu modda açılır).
Bütün yüzeyler QPainter ile kenarları yumuşatılarak çizilir; Windows bulanıklığı yok.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

from .theme import icon_font_family

C = QColor


def palette(dark: bool) -> dict:
    if dark:
        return {
            "dark": True,
            "panel_top": C(40, 41, 46), "panel_bot": C(31, 32, 36), "panel_edge": C(255, 255, 255, 16),
            "tile_top": C(52, 53, 59), "tile_bot": C(44, 45, 50), "tile_hi": C(255, 255, 255, 18),
            "tile_lo": C(0, 0, 0, 60), "tile_hover": C(255, 255, 255, 10),
            "well_top": C(61, 62, 68), "well_bot": C(50, 51, 57),  # simge yuvaları
            "active_top": C(222, 223, 228), "active_bot": C(196, 197, 203), "active_text": C(30, 31, 35),
            "text": C(236, 237, 241), "text2": C(150, 152, 160), "icon": C(226, 227, 232),
            "sep": C(255, 255, 255, 18),
            "track_off": C(66, 67, 74), "track_on": C(214, 215, 220), "knob": C(255, 255, 255),
            "knob_on": C(46, 47, 52),
            "slider_track": C(64, 65, 72), "slider_fill": C(206, 207, 213),
            "shadow": C(0, 0, 0), "shadow_k": 1.7,
            "dot": C(110, 112, 120), "dot_on": C(220, 221, 226),
        }
    return {
        "dark": False,
        "panel_top": C(241, 242, 245), "panel_bot": C(229, 230, 234), "panel_edge": C(255, 255, 255, 200),
        "tile_top": C(250, 250, 252), "tile_bot": C(240, 241, 244), "tile_hi": C(255, 255, 255, 230),
        "tile_lo": C(0, 0, 0, 14), "tile_hover": C(0, 0, 0, 6),
        "well_top": C(233, 234, 238), "well_bot": C(222, 223, 228),
        "active_top": C(92, 94, 101), "active_bot": C(66, 68, 74), "active_text": C(255, 255, 255),
        "text": C(30, 31, 36), "text2": C(118, 120, 128), "icon": C(44, 46, 52),
        "sep": C(0, 0, 0, 18),
        "track_off": C(214, 215, 221), "track_on": C(78, 80, 87), "knob": C(255, 255, 255),
        "knob_on": C(255, 255, 255),
        "slider_track": C(212, 213, 219), "slider_fill": C(84, 86, 93),
        "shadow": C(40, 44, 60), "shadow_k": 1.0,
        "dot": C(190, 191, 198), "dot_on": C(96, 98, 105),
    }


def rounded(r: QRectF, rad: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    return path


def shadow(p: QPainter, r: QRectF, rad: float, pal: dict, depth: float = 1.0):
    """Yumuşak, dağınık gölge: büyüyen saydam katmanlar."""
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    base = pal["shadow"]
    k = pal["shadow_k"] * depth
    steps = 7
    for i in range(steps, 0, -1):
        grow = i * 1.6 * depth
        c = QColor(base)
        c.setAlpha(max(0, min(255, round(5 * k * (steps - i + 1) / steps * 2.2))))
        p.setBrush(c)
        rr = r.adjusted(-grow * 0.6, -grow * 0.3 + 1.5 * depth, grow * 0.6, grow + 1.5 * depth)
        p.drawRoundedRect(rr, rad + grow * 0.6, rad + grow * 0.6)
    p.restore()


def surface(p: QPainter, r: QRectF, rad: float, pal: dict, kind: str = "tile", hover: bool = False,
            raised: bool = True):
    """Degrade dolgu + üstte ince ışık çizgisi. kind: panel / tile / well / active."""
    if raised and kind in ("tile", "active", "well"):
        shadow(p, r, rad, pal, 0.55 if kind != "well" else 0.4)
    top, bot = {"panel": ("panel_top", "panel_bot"), "tile": ("tile_top", "tile_bot"),
                "well": ("well_top", "well_bot"), "active": ("active_top", "active_bot")}[kind]
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, pal[top])
    g.setColorAt(1, pal[bot])
    path = rounded(r, rad)
    p.fillPath(path, g)
    if hover:
        p.fillPath(path, pal["tile_hover"] if kind != "active" else QColor(255, 255, 255, 18))
    # üst kenarda yumuşak ışık, alt kenarda hafif koyuluk
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    hi = QLinearGradient(r.topLeft(), r.bottomLeft())
    edge = pal["panel_edge"] if kind == "panel" else pal["tile_hi"]
    if kind == "active":
        edge = QColor(255, 255, 255, 40 if not pal["dark"] else 120)
    hi.setColorAt(0, edge)
    hi.setColorAt(0.5, QColor(edge.red(), edge.green(), edge.blue(), 0))
    hi.setColorAt(1, pal["tile_lo"])
    p.setPen(QPen(hi, 1))
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad - 0.5, rad - 0.5)
    p.restore()


def glyph(p: QPainter, r: QRectF, code: int, color: QColor, px: float):
    f = QFont(icon_font_family())
    f.setPixelSize(max(1, round(px)))
    p.setFont(f)
    p.setPen(color)
    p.drawText(r, Qt.AlignmentFlag.AlignCenter, chr(code))


def pin(p: QPainter, r: QRectF, color: QColor, px: float):
    """Konum iğnesi (yazı tipinde ince bir karşılığı yok)."""
    p.save()
    cx, cy = r.center().x(), r.center().y()
    w = px * 0.62
    top = cy - px * 0.46
    path = QPainterPath()
    path.moveTo(cx, cy + px * 0.46)
    path.cubicTo(cx - w * 0.2, cy + px * 0.2, cx - w / 2, cy, cx - w / 2, top + w / 2)
    path.arcTo(QRectF(cx - w / 2, top, w, w), 180, -180)
    path.cubicTo(cx + w / 2, cy, cx + w * 0.2, cy + px * 0.2, cx, cy + px * 0.46)
    pen = QPen(color, max(1.2, px * 0.075))
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    p.drawEllipse(QPointF(cx, top + w / 2), w * 0.2, w * 0.2)
    p.restore()


def toggle(p: QPainter, r: QRectF, on: float, pal: dict):
    """iOS tarzı anahtar. on: 0..1 (animasyon için)."""
    rad = r.height() / 2
    off_c, on_c = pal["track_off"], pal["track_on"]
    c = QColor(round(off_c.red() + (on_c.red() - off_c.red()) * on),
               round(off_c.green() + (on_c.green() - off_c.green()) * on),
               round(off_c.blue() + (on_c.blue() - off_c.blue()) * on))
    inner = QLinearGradient(r.topLeft(), r.bottomLeft())
    inner.setColorAt(0, c.darker(108))
    inner.setColorAt(1, c)
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(inner)
    p.drawRoundedRect(r, rad, rad)
    d = r.height() - 5
    x = r.left() + 2.5 + (r.width() - d - 5) * on
    knob = QRectF(x, r.top() + 2.5, d, d)
    sh = QColor(0, 0, 0, 50)
    p.setBrush(sh)
    p.drawEllipse(knob.translated(0, 1.2))
    kc = pal["knob"] if on < 0.5 or not pal["dark"] else pal["knob_on"]
    kg = QRadialGradient(knob.center() - QPointF(0, d * 0.2), d * 0.7)
    kg.setColorAt(0, kc.lighter(104))
    kg.setColorAt(1, kc.darker(103))
    p.setBrush(kg)
    p.drawEllipse(knob)
    p.restore()


def slider(p: QPainter, r: QRectF, value: float, pal: dict, hover: bool = False):
    """Yumuşak kaydırıcı: ince yiv, dolu kısım ve gölgeli düğme. r: tüm etkileşim alanı."""
    h = 8.0
    track = QRectF(r.left() + 9, r.center().y() - h / 2, r.width() - 18, h)
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(pal["slider_track"])
    p.drawRoundedRect(track, h / 2, h / 2)
    fill = QRectF(track.left(), track.top(), max(h, track.width() * value), h)
    g = QLinearGradient(fill.topLeft(), fill.topRight())
    g.setColorAt(0, pal["slider_fill"].lighter(112) if not pal["dark"] else pal["slider_fill"].darker(112))
    g.setColorAt(1, pal["slider_fill"])
    p.setBrush(g)
    p.drawRoundedRect(fill, h / 2, h / 2)
    d = 22.0 if not hover else 24.0
    cx = track.left() + track.width() * value
    knob = QRectF(cx - d / 2, track.center().y() - d / 2, d, d)
    for i, a in enumerate((26, 14, 6)):
        p.setBrush(QColor(0, 0, 0, a))
        p.drawEllipse(knob.adjusted(-i, -i + 1.5, i, i + 1.5))
    kg = QRadialGradient(knob.center() - QPointF(0, d * 0.25), d * 0.75)
    kg.setColorAt(0, QColor(255, 255, 255))
    kg.setColorAt(1, QColor(236, 237, 241))
    p.setBrush(kg)
    p.drawEllipse(knob)
    p.restore()
    return track


def slider_value(r: QRectF, x: float) -> float:
    track_l, track_w = r.left() + 9, r.width() - 18
    return max(0.0, min(1.0, (x - track_l) / max(1.0, track_w)))


def menu_qss(dark: bool, font_family: str) -> str:
    pal = palette(dark)

    def rgba(c):
        return f"rgba({c.red()},{c.green()},{c.blue()},{c.alpha()})"
    bg = pal["panel_top"]
    return f"""
    QMenu {{ background-color: {rgba(bg)}; border: 1px solid {rgba(pal['sep'])};
             border-radius: 12px; padding: 6px; color: {rgba(pal['text'])};
             font-family: "{font_family}"; font-size: 13px; }}
    QMenu::item {{ padding: 5px 26px 5px 12px; border-radius: 7px; background: transparent; }}
    QMenu::item:selected {{ background-color: {rgba(pal['active_bot'])}; color: {rgba(pal['active_text'])}; }}
    QMenu::item:disabled {{ color: {rgba(pal['text2'])}; }}
    QMenu::separator {{ height: 1px; background: {rgba(pal['sep'])}; margin: 5px 8px; }}
    QMenu::indicator {{ width: 14px; height: 14px; margin-left: 4px; }}
    """
