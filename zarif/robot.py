"""Deck simgesi: küçük robot kafası.

mood 0 → mutlu (yuvarlak parlayan gözler, gülümseme, pembe yanaklar, ara ara göz kırpar)
mood 1 → sinirli (çatık kırmızı gözler, konuşan dişli ağız, kızaran kafa, kulaklardan
buhar, titreme ve "#@$%!" küfür balonu). Ara değerler yumuşak geçiş içindir.
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

from . import soft

HAPPY = QColor(110, 226, 255)
ANGRY = QColor(255, 84, 72)
GRAWLIX = "#@$%&!*?"


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t), round(a.alpha() + (b.alpha() - a.alpha()) * t))


def _alpha(c: QColor, a: float) -> QColor:
    c = QColor(c)
    c.setAlphaF(max(0.0, min(1.0, c.alphaF() * a)))
    return c


def _glow(p: QPainter, c: QPointF, rad: float, col: QColor, strength: float = 1.0):
    g = QRadialGradient(c, rad)
    g.setColorAt(0, _alpha(col, 0.55 * strength))
    g.setColorAt(1, _alpha(col, 0.0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(c, rad, rad)


def grawlix(phase: float, n: int = 5) -> str:
    rnd = random.Random(int(phase * 7))  # saniyede ~7 kez değişir
    out = []
    for _ in range(n):
        ch = rnd.choice(GRAWLIX)
        while out and ch == out[-1]:
            ch = rnd.choice(GRAWLIX)
        out.append(ch)
    out[-1] = "!"
    return "".join(out)


def bubble_rect(r: QRectF, side: str) -> QRectF:
    """Küfür balonunun yeri (simge kutusu r'ye göre). side: top / left / right."""
    w, h = 58.0, 26.0
    c = r.center()
    if side == "left":
        return QRectF(r.left() - 4 - w, r.top() - 4, w, h)
    if side == "right":
        return QRectF(r.right() + 4, r.top() - 4, w, h)
    return QRectF(c.x() + 2 - w, r.top() - 12 - h, w, h)


def draw(p: QPainter, r: QRectF, pal: dict, mood: float, phase: float, blink: float = 0.0,
         bubble_side: str = "top", font_family: str = "Segoe UI"):
    """r: 60×60 civarı simge kutusu. blink 0..1 (1 = göz kapalı)."""
    m = max(0.0, min(1.0, mood))
    dark = pal["dark"]
    p.save()
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)

    s = r.width() / 60.0
    # sinirliyken titreme, mutluyken hafif nefes alma
    shake = math.sin(phase * 47) * 1.3 * s * m
    bob = math.sin(phase * 2.2) * 0.8 * s * (1 - m)
    cx, cy = r.center().x() + shake, r.center().y() + bob

    head = QRectF(cx - 26 * s, cy - 15 * s, 52 * s, 42 * s)
    rad = 15 * s

    # ---- anten
    stem_top = QPointF(cx, head.top() - 9 * s)
    p.setPen(QPen(pal["icon"] if not dark else pal["text2"], 2.2 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(cx, head.top() + 1), stem_top)
    bulb_on = 1.0
    if m > 0.5:  # sinirliyken hızlı yanıp söner
        bulb_on = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(phase * 22))
    else:
        bulb_on = 0.75 + 0.25 * math.sin(phase * 2.6)
    bulb_col = _mix(HAPPY, ANGRY, m)
    _glow(p, stem_top, 8 * s, bulb_col, bulb_on)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(_mix(bulb_col, QColor(255, 255, 255), 0.25 * bulb_on))
    p.drawEllipse(stem_top, 3.6 * s, 3.6 * s)

    # ---- kulaklar
    for sx in (-1, 1):
        ear = QRectF(cx + sx * 26 * s - (4.5 * s if sx > 0 else 0) - (0 if sx > 0 else 0),
                     head.center().y() - 8 * s, 4.5 * s, 16 * s)
        if sx < 0:
            ear.moveRight(head.left() + 1.5 * s)
        else:
            ear.moveLeft(head.right() - 1.5 * s)
        soft.surface(p, ear, 2.2 * s, pal, "well", raised=False)

    # ---- kafa (gölge + yumuşak yüzey, sinirlenince kızarır)
    soft.shadow(p, head, rad, pal, 1.0 + 0.5 * m)
    soft.surface(p, head, rad, pal, "tile", raised=False)
    # Dock temasından gelen çerçeve ve cam yansıması (yalnızca görünüm)
    if pal.get("head_gloss", 0) > 0.01:
        gl = QLinearGradient(head.topLeft(), QPointF(head.left(), head.top() + head.height() * 0.5))
        gl.setColorAt(0, QColor(255, 255, 255, round(255 * pal["head_gloss"])))
        gl.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillPath(soft.rounded(head, rad), gl)
    if pal.get("head_border") is not None:
        p.setPen(QPen(pal["head_border"], 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(head.adjusted(0.5, 0.5, -0.5, -0.5), rad - 0.5, rad - 0.5)
    if m > 0.01:
        path = soft.rounded(head, rad)
        g = QLinearGradient(head.topLeft(), head.bottomLeft())
        g.setColorAt(0, QColor(255, 70, 50, round(70 * m)))
        g.setColorAt(1, QColor(255, 40, 30, round(30 * m)))
        p.fillPath(path, g)

    # ---- yüz ekranı
    visor = head.adjusted(6 * s, 7 * s, -6 * s, -7 * s)
    vg = QLinearGradient(visor.topLeft(), visor.bottomLeft())
    vg.setColorAt(0, QColor(46, 50, 58) if not dark else QColor(22, 24, 28))
    vg.setColorAt(1, QColor(26, 28, 33) if not dark else QColor(12, 13, 16))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(vg)
    p.drawRoundedRect(visor, 9 * s, 9 * s)
    # ekran parıltısı
    p.setBrush(QColor(255, 255, 255, 16))
    p.drawRoundedRect(QRectF(visor.x() + 3 * s, visor.y() + 2 * s, visor.width() - 6 * s, visor.height() * 0.38),
                      6 * s, 6 * s)

    eye_col = _mix(HAPPY, ANGRY, m)
    ey = visor.center().y() - 3 * s
    exs = (visor.center().x() - 8.5 * s, visor.center().x() + 8.5 * s)

    p.save()
    p.setClipPath(soft.rounded(visor, 9 * s))
    # ---- mutlu yüz
    if m < 0.999:
        a = 1 - m
        p.setOpacity(a)
        open_ = 1 - blink
        for ex in exs:
            _glow(p, QPointF(ex, ey), 8 * s, eye_col, 0.9)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(eye_col)
            h = max(1.2 * s, 7.6 * s * open_)
            p.drawRoundedRect(QRectF(ex - 3.8 * s, ey - h / 2, 7.6 * s, h), 3.8 * s, min(3.8 * s, h / 2))
            if open_ > 0.5:  # göz parıltısı
                p.setBrush(QColor(255, 255, 255, 190))
                p.drawEllipse(QPointF(ex + 1.3 * s, ey - 1.5 * s), 1.2 * s, 1.2 * s)
        # yanaklar
        for ex in exs:
            p.setBrush(QColor(255, 120, 160, 70))
            p.drawEllipse(QPointF(ex + (-3 if ex < cx else 3) * s, ey + 6.5 * s), 3.4 * s, 2.0 * s)
        # gülümseme
        mouth = QPainterPath()
        my = visor.center().y() + 5.5 * s
        mouth.moveTo(cx - 6 * s, my)
        mouth.quadTo(cx, my + 6 * s, cx + 6 * s, my)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(eye_col, 2.2 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(mouth)
        p.setOpacity(1.0)

    # ---- sinirli yüz
    if m > 0.001:
        p.setOpacity(m)
        for i, ex in enumerate(exs):
            sgn = -1 if i == 0 else 1  # içe doğru alçalan çatık kaş
            _glow(p, QPointF(ex, ey + 1 * s), 8.5 * s, eye_col, 1.1)
            eye = QPainterPath()
            outer, inner = ex - sgn * 4.6 * s, ex + sgn * 4.6 * s
            eye.moveTo(outer, ey - 3.2 * s)
            eye.lineTo(inner, ey + 0.8 * s)
            eye.lineTo(inner, ey + 3.6 * s)
            eye.lineTo(outer, ey + 3.6 * s)
            eye.closeSubpath()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(eye_col)
            p.drawPath(eye)
        # konuşan (küfreden) dişli ağız
        talk = 0.5 + 0.5 * math.sin(phase * 19)
        mh = (3.0 + 3.2 * talk) * s
        mw = 13 * s
        mr = QRectF(cx - mw / 2, visor.center().y() + 4.6 * s, mw, mh)
        p.setBrush(QColor(20, 6, 6))
        p.setPen(QPen(eye_col, 1.6 * s))
        p.drawRoundedRect(mr, 2 * s, 2 * s)
        # dişler: üstte ve altta zikzak
        teeth = QPainterPath()
        n = 5
        for k in range(n + 1):
            x = mr.left() + mw * k / n
            if k == 0:
                teeth.moveTo(x, mr.top())
            else:
                teeth.lineTo(x - mw / n / 2, mr.top() + min(2.4 * s, mh / 2))
                teeth.lineTo(x, mr.top())
        p.setPen(QPen(QColor(255, 255, 255, 220), 1.1 * s))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(teeth)
        p.setOpacity(1.0)
    p.restore()

    # ---- buhar
    if m > 0.05:
        for k in range(4):
            sx = -1 if k % 2 == 0 else 1
            t = (phase * 1.5 + k * 0.27) % 1.0
            pos = QPointF(cx + sx * (26 * s + t * 5 * s), head.top() + 2 * s - t * 16 * s)
            col = QColor(255, 255, 255) if dark else QColor(170, 176, 186)
            col.setAlphaF(max(0.0, (1 - t) * 0.75 * m))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            rr = (1.6 + t * 3.4) * s
            p.drawEllipse(pos, rr, rr)

    # ---- küfür balonu
    if m > 0.05:
        base = QRectF(r)
        br = bubble_rect(base, bubble_side)
        pop = min(1.0, m * 1.25)
        k = 0.4 + 0.6 * (1 - (1 - pop) ** 3) + 0.06 * math.sin(pop * math.pi)
        c = br.center()
        br = QRectF(c.x() - br.width() * k / 2, c.y() - br.height() * k / 2, br.width() * k, br.height() * k)
        p.save()
        p.setOpacity(pop)
        tail = QPainterPath()
        if bubble_side == "left":
            tail.moveTo(br.right() - 1, br.bottom() - 10 * k)
            tail.lineTo(head.left() + 2 * s, head.top() + 8 * s)
            tail.lineTo(br.right() - 1, br.bottom() - 4 * k)
        elif bubble_side == "right":
            tail.moveTo(br.left() + 1, br.bottom() - 10 * k)
            tail.lineTo(head.right() - 2 * s, head.top() + 8 * s)
            tail.lineTo(br.left() + 1, br.bottom() - 4 * k)
        else:
            tail.moveTo(br.right() - 18 * k, br.bottom() - 1)
            tail.lineTo(cx - 6 * s, head.top() - 2 * s)
            tail.lineTo(br.right() - 9 * k, br.bottom() - 1)
        tail.closeSubpath()
        soft.shadow(p, br, br.height() / 2, pal, 0.8)
        bubble = soft.rounded(br, br.height() / 2).united(tail)
        g = QLinearGradient(br.topLeft(), br.bottomLeft())
        g.setColorAt(0, pal["panel_top"])
        g.setColorAt(1, pal["panel_bot"])
        p.setPen(QPen(_alpha(ANGRY, 0.55), 1.2))
        p.setBrush(g)
        p.drawPath(bubble)
        f = QFont(font_family)
        f.setPixelSize(max(6, round(13 * k)))
        f.setWeight(QFont.Weight.Black)
        p.setFont(f)
        p.setPen(QColor(222, 52, 44) if not dark else QColor(255, 110, 96))
        p.drawText(br, Qt.AlignmentFlag.AlignCenter, grawlix(phase))
        p.restore()

    p.restore()
