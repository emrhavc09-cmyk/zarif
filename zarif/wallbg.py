"""Duvar kâğıdının bulanık kopyası.

Windows'un bulanıklık efektleri (acrylic, mica, blur-behind) pencere bölgesini
dikkate almaz ve her zaman dikdörtgen çizilir; oval yüzeylerin arkasında köşe
kalır. Bu yüzden Dock gibi masaüstüne oturan yüzeyler bulanık camı kendileri
çizer: duvar kâğıdının bulanık bir kopyasını yalnızca kendi şekillerinin içine
boyarlar.
"""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPixmap

from . import winapi

TRANSCODED = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Themes" / "TranscodedWallpaper"


def _source() -> str:
    """Masaüstünde şu an görünen resim. Spotlight ve slayt gösterisi de TranscodedWallpaper'a yazar."""
    for p in (str(TRANSCODED), winapi.get_wallpaper()):
        if p and os.path.isfile(p):
            return p
    return ""


def _blur(img: QImage, radius: int) -> QImage:
    """Küçült-büyüt zinciriyle ucuz ama yumuşak bir Gauss benzeri bulanıklık."""
    w, h = img.width(), img.height()
    small = img
    for _ in range(3):
        small = small.scaled(max(8, w // radius), max(8, h // radius),
                             Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        small = small.scaled(max(16, w // (radius // 2)), max(16, h // (radius // 2)),
                             Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return small.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


class WallpaperBlur(QObject):
    """Birincil ekran boyutunda bulanık duvar kâğıdı; resim değişince yenilenir."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._key = None
        self.pixmap: QPixmap | None = None
        self.avg = QColor(90, 90, 100)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(4000)
        self.refresh()

    def refresh(self):
        scr = QGuiApplication.primaryScreen()
        size = scr.geometry().size()
        src = _source()
        try:
            mtime = os.path.getmtime(src) if src else 0
        except OSError:
            mtime = 0
        key = (src, mtime, size.width(), size.height())
        if key == self._key:
            return
        self._key = key
        img = QImage(src) if src else QImage()
        if img.isNull():
            self.pixmap = None
            self.changed.emit()
            return
        # Ekranı dolduracak biçimde kırp (Windows'un "Doldur" kipi)
        w, h = max(1, size.width() // 2), max(1, size.height() // 2)  # yarım çözünürlük yeterli
        img = img.scaled(QSize(w, h), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                         Qt.TransformationMode.SmoothTransformation)
        img = img.copy((img.width() - w) // 2, (img.height() - h) // 2, w, h)
        img = _blur(img.convertToFormat(QImage.Format.Format_RGB32), 24)
        tiny = img.scaled(1, 1, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.avg = QColor(tiny.pixel(0, 0))
        pm = QPixmap.fromImage(img.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation))
        self.pixmap = pm
        self.changed.emit()

    def paint(self, p: QPainter, path: QPainterPath, global_origin: QPointF):
        """path (pencere koordinatları) içine, pencerenin ekran konumuna denk gelen bulanık kesiti çizer."""
        if self.pixmap is None:
            p.fillPath(path, self.avg)
            return
        scr = QGuiApplication.primaryScreen().geometry()
        p.save()
        p.setClipPath(path)
        b = path.boundingRect()
        src = QRectF(b.x() + global_origin.x() - scr.x(), b.y() + global_origin.y() - scr.y(),
                     b.width(), b.height())
        p.drawPixmap(b, self.pixmap, src)
        p.restore()
