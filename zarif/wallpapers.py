"""Özgün, kodla üretilen soyut duvar kâğıtları (dalgalı renk geçişleri)."""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QRadialGradient

from .config import WALLPAPER_DIR

PRESETS: dict[str, list[str]] = {
    "Okyanus": ["#0B1D51", "#1E4FA8", "#3AA0E8", "#9AE3F5"],
    "Kumul": ["#3A1C4A", "#B4436C", "#F28F3B", "#FFD9A0"],
    "Lavanta": ["#2B1055", "#7A3FD1", "#C86DD7", "#F6C1E9"],
    "Gece": ["#05060F", "#1A1F4A", "#4B2A7A", "#C04A9A"],
    "Orman": ["#06261E", "#0F5B46", "#2FA37C", "#BFF0C8"],
    "Grafit": ["#141416", "#2C2C30", "#56565E", "#A8A8B3"],
}

# (genlik, frekans, faz, taban y, renk indeksi, opaklık)
_LAYERS = [
    (0.06, 0.8, 0.3, 0.46, 3, 110),
    (0.07, 0.6, 1.9, 0.58, 2, 170),
    (0.05, 1.1, 3.4, 0.71, 2, 205),
    (0.04, 0.9, 5.0, 0.84, 1, 235),
]


def render(name: str, w: int, h: int) -> QImage:
    c = [QColor(x) for x in PRESETS[name]]
    img = QImage(w, h, QImage.Format.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, c[0])
    g.setColorAt(1, c[1])
    p.fillRect(img.rect(), g)

    glow = QRadialGradient(w * 0.72, h * 0.22, max(w, h) * 0.55)
    a, b = QColor(c[2]), QColor(c[2])
    a.setAlpha(150)
    b.setAlpha(0)
    glow.setColorAt(0, a)
    glow.setColorAt(1, b)
    p.fillRect(img.rect(), glow)

    step = max(3, w // 300)
    for i, (amp, freq, phase, base, ci, alpha) in enumerate(_LAYERS):
        path = QPainterPath()
        path.moveTo(0, h)
        for x in range(0, w + step, step):
            t = 2 * math.pi * x / w
            y = (base + amp * math.sin(freq * t + phase) + amp * 0.45 * math.sin(2.3 * freq * t + phase * 1.7)) * h
            path.lineTo(x, y)
        path.lineTo(w, h)
        path.closeSubpath()
        lg = QLinearGradient(0, (base - amp) * h, 0, h)
        top = QColor(c[ci])
        top.setAlpha(alpha)
        bottom = QColor(c[1]).darker(125 + i * 18)
        lg.setColorAt(0, top)
        lg.setColorAt(1, bottom)
        p.fillPath(path, lg)
    p.end()
    return img


def ensure(name: str, w: int, h: int) -> Path:
    WALLPAPER_DIR.mkdir(parents=True, exist_ok=True)
    path = WALLPAPER_DIR / f"{name}-{w}x{h}.png"
    if not path.exists():
        render(name, w, h).save(str(path), "PNG")
    return path


def thumbnail(name: str, w: int = 176, h: int = 110):
    from PySide6.QtGui import QPixmap
    src = QPixmap.fromImage(render(name, w * 2, h * 2))
    out = QPixmap(w * 2, h * 2)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, w * 2, h * 2), 18, 18)
    p.setClipPath(clip)
    p.drawPixmap(0, 0, src)
    p.end()
    out.setDevicePixelRatio(2)
    return out
