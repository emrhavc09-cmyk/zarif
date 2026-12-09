"""Deck açılır pencereleri: uygulama araması ve pencere önizlemeleri.

Her ikisi de Dock temasının renklerini kullanır. Önizlemeler Windows'un canlı pencere küçük
resimleridir (DWM); bu yüzden pencereler opak çizilir, köşeleri Windows 11'de yuvarlatılır.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from . import dock_theme, shell, soft, winapi

POPUP = (Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)


def _opaque(c: QColor) -> QColor:
    c = QColor(c)
    c.setAlpha(255)
    return c


def _round(widget: QWidget):
    try:
        winapi.set_round_corners(int(widget.winId()))
    except Exception:
        pass


def place_near(widget: QWidget, anchor: QRectF, side: str, gap: int = 10):
    """anchor (global) dikdörtgeninin side ('top'/'bottom'/'left'/'right') tarafına yerleştirir."""
    scr = QGuiApplication.screenAt(anchor.center().toPoint()) or QGuiApplication.primaryScreen()
    g = scr.availableGeometry()
    w, h = widget.width(), widget.height()
    if side == "top":
        x, y = anchor.center().x() - w / 2, anchor.top() - gap - h
    elif side == "bottom":
        x, y = anchor.center().x() - w / 2, anchor.bottom() + gap
    elif side == "left":
        x, y = anchor.left() - gap - w, anchor.center().y() - h / 2
    else:
        x, y = anchor.right() + gap, anchor.center().y() - h / 2
    x = max(g.left() + 6, min(x, g.right() - w - 6))
    y = max(g.top() + 6, min(y, g.bottom() - h - 6))
    widget.move(round(x), round(y))


# ====================================================================== arama
class SearchField(QLineEdit):
    def __init__(self, popup):
        super().__init__(popup)
        self.popup = popup
        self.setFrame(False)
        self.setPlaceholderText("Uygulama ara")
        self.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key.Key_Down, Qt.Key.Key_Tab):
            self.popup.move_sel(1)
        elif k in (Qt.Key.Key_Up, Qt.Key.Key_Backtab):
            self.popup.move_sel(-1)
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.popup.launch_sel()
        elif k == Qt.Key.Key_Escape:
            self.popup.hide()
        else:
            super().keyPressEvent(e)


class SearchPopup(QWidget):
    """Başlat menüsündeki uygulamalarda arama (Store uygulamaları dahil)."""
    closed = Signal()
    W = 440
    PAD = 12
    FIELD_H = 46
    ROW_H = 48
    ICON = 30
    MAX = 8

    def __init__(self, ctl):
        super().__init__(None, POPUP)
        self.ctl = ctl
        self.setMouseTracking(True)
        self.field = SearchField(self)
        self.field.textChanged.connect(self._query)
        self.results: list[dict] = []
        self.rows: list[QRectF] = []
        self.sel = 0
        self.hover = -1
        self._pending: list[dict] = []
        self._warm = QTimer(self)
        self._warm.setInterval(12)
        self._warm.timeout.connect(self._warm_step)
        ctl.apps.ready.connect(self._apps_ready)
        self._style()

    # ---------------------------------------------------------------- görünüm
    def _T(self) -> dict:
        return self.ctl.dock_themes.spec()

    def _style(self):
        T = self._T()
        f = self.ctl.theme.font(14)
        self.field.setFont(f)
        t, ph = T["text"], QColor(T["text"])
        ph.setAlphaF(0.55)
        self.field.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; color: {t.name()}; "
            f"selection-background-color: {T['accent'].name()}; }}")
        pal = self.field.palette()
        pal.setColor(pal.ColorRole.PlaceholderText, ph)
        self.field.setPalette(pal)

    def _px(self) -> int:
        return int((round(self.ICON * dock_theme.HOVER * self.devicePixelRatioF()) + 7) // 8 * 8)

    # ---------------------------------------------------------------- içerik
    def _suggestions(self) -> list[dict]:
        from .dock import is_stack
        out = []
        for d in self.ctl.cfg.get("dock_apps") or []:
            if not is_stack(d) and d.get("target") != "builtin:start":
                out.append(d)
        return out[: self.MAX]

    def _apps_ready(self):
        if self.isVisible():
            self._query(self.field.text())

    def _query(self, text: str):
        q = text.strip()
        if q:
            self.results = self.ctl.apps.search(q, self.MAX)
            if not self.ctl.apps.apps:
                self.results = []
        else:
            self.results = self._suggestions()
        self.sel = 0
        self.hover = -1
        th = self.ctl.dock_themes.name
        self._pending = [d for d in self.results if not dock_theme.has_logo(d, th, self._px())]
        if self._pending:
            self._warm.start()
        self._resize()
        self.update()

    def _warm_step(self):
        if not self._pending or not self.isVisible():
            self._warm.stop()
            return
        d = self._pending.pop(0)
        try:
            dock_theme.logo(d, self.ctl.dock_themes.name, self._px())
        except Exception:
            pass
        self.update()

    def _rows_count(self) -> int:
        return len(self.results) + 1  # + "Başlat menüsünü aç"

    def _resize(self):
        n = self._rows_count()
        h = self.PAD + self.FIELD_H + 8 + 22 + n * self.ROW_H + self.PAD
        self.setFixedSize(self.W, h)
        self.field.setGeometry(self.PAD + 40, self.PAD + 6, self.W - 2 * self.PAD - 52, self.FIELD_H - 12)

    # ---------------------------------------------------------------- aç / kapa
    def popup_at(self, anchor: QRectF, side: str):
        self._style()
        self.field.clear()
        self._query("")
        if not self.ctl.apps.apps:
            self.ctl.apps.refresh()
        place_near(self, anchor, side)
        self.show()
        _round(self)
        self.activateWindow()
        self.raise_()
        self.field.setFocus(Qt.FocusReason.PopupFocusReason)

    def hideEvent(self, e):
        self._warm.stop()
        self.closed.emit()
        super().hideEvent(e)

    # ---------------------------------------------------------------- seçim
    def move_sel(self, d: int):
        n = self._rows_count()
        self.sel = (self.sel + d) % n
        self.update()

    def launch_sel(self):
        self._launch(self.sel)

    def _launch(self, i: int):
        if i < 0:
            return
        if i >= len(self.results):
            self.hide()
            shell.open_start_menu()
            return
        data = self.results[i]
        self.hide()
        from .deck import activate
        activate(self.ctl, data, [])

    # ---------------------------------------------------------------- çizim
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
                         | QPainter.RenderHint.TextAntialiasing)
        T = self._T()
        themes = self.ctl.dock_themes
        p.fillRect(self.rect(), _opaque(T["dock"]))
        p.setPen(QPen(T["dock_border"], 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))
        # arama alanı
        fr = QRectF(self.PAD, self.PAD, self.W - 2 * self.PAD, self.FIELD_H)
        g = QLinearGradient(fr.topLeft(), fr.bottomLeft())
        g.setColorAt(0, T["plate_top"])
        g.setColorAt(1, T["plate_bot"])
        p.fillPath(soft.rounded(fr, fr.height() / 2), g)
        p.setPen(QPen(T["accent"], 1.2))
        p.drawRoundedRect(fr.adjusted(0.5, 0.5, -0.5, -0.5), fr.height() / 2, fr.height() / 2)
        gc = QPointF(fr.left() + 24, fr.center().y() - 1.5)
        p.setPen(QPen(T["text"], 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawEllipse(gc, 6.5, 6.5)
        p.drawLine(gc + QPointF(4.8, 4.8), gc + QPointF(9.2, 9.2))
        # başlık
        y = fr.bottom() + 8
        sub = QColor(T["text"])
        sub.setAlphaF(0.6)
        p.setPen(sub)
        p.setFont(self.ctl.theme.font(10, QFont.Weight.DemiBold))
        title = "SONUÇLAR" if self.field.text().strip() else "SABİTLİ UYGULAMALAR"
        if self.field.text().strip() and not self.results:
            title = "SONUÇ YOK" if self.ctl.apps.apps else "UYGULAMALAR YÜKLENİYOR…"
        p.drawText(QRectF(self.PAD + 8, y, 300, 22), Qt.AlignmentFlag.AlignVCenter, title)
        y += 22
        self.rows = []
        dpr = self.devicePixelRatioF()
        nf = self.ctl.theme.font(13)
        fm = QFontMetricsF(nf)
        for i in range(self._rows_count()):
            r = QRectF(self.PAD, y + i * self.ROW_H, self.W - 2 * self.PAD, self.ROW_H - 2)
            self.rows.append(r)
            on = i == self.sel or i == self.hover
            if on:
                hl = QColor(T["plate_top"])
                p.fillPath(soft.rounded(r, 12), hl)
                if i == self.sel:
                    p.setPen(QPen(T["accent"], 1.0))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
            ir = QRectF(r.left() + 10, r.center().y() - self.ICON / 2, self.ICON, self.ICON)
            if i < len(self.results):
                d = self.results[i]
                if dock_theme.has_logo(d, themes.name, self._px()):
                    dock_theme.paint_icon(p, ir, d, themes, dpr, self.ICON)
                else:
                    dock_theme.paint_plate(p, ir, T, None)
                name = d.get("name", "")
            else:
                dock_theme.paint_plate(p, ir, T, None)
                p.setPen(QPen(T["text"], 1.6))
                cc = ir.center()
                for dx in (-4.5, 4.5):
                    for dy in (-4.5, 4.5):
                        p.drawRoundedRect(QRectF(cc.x() + dx - 3.2, cc.y() + dy - 3.2, 6.4, 6.4), 1.5, 1.5)
                name = "Windows Başlat menüsünü aç"
            p.setFont(nf)
            p.setPen(T["text"])
            tr = QRectF(ir.right() + 12, r.top(), r.right() - ir.right() - 70, r.height())
            p.drawText(tr, Qt.AlignmentFlag.AlignVCenter, fm.elidedText(name, Qt.TextElideMode.ElideRight, tr.width()))
            if i == self.sel:
                p.setPen(sub)
                p.setFont(self.ctl.theme.font(11))
                p.drawText(QRectF(r.right() - 64, r.top(), 54, r.height()),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, "Aç ↵")

    # ---------------------------------------------------------------- fare
    def _row_at(self, pos) -> int:
        for i, r in enumerate(self.rows):
            if r.contains(pos):
                return i
        return -1

    def mouseMoveEvent(self, e):
        i = self._row_at(e.position())
        if i != self.hover:
            self.hover = i
            if i >= 0:
                self.sel = i
            self.setCursor(Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, e):
        if not self.rect().contains(e.position().toPoint()):
            self.hide()
            return
        i = self._row_at(e.position())
        if i >= 0 and e.button() == Qt.MouseButton.LeftButton:
            self._launch(i)


# ====================================================================== pencere önizlemeleri
class WindowPreview(QWidget):
    """Bir uygulamanın açık pencereleri: canlı küçük resim + başlık + kapat düğmesi."""
    closed = Signal()
    TW, TH = 232, 146     # küçük resim kutusu
    PAD = 12
    GAP = 10
    HEAD = 30

    def __init__(self, ctl):
        # odak almayan araç penceresi: fare şeritten önizlemeye geçerken hiçbir şey kapanmaz,
        # kapanmayı şerit (imleç takibiyle) yönetir
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.ctl = ctl
        self.setMouseTracking(True)
        self.data: dict = {}
        self.windows: list = []
        self.cards: list[QRectF] = []
        self.closes: list[QRectF] = []
        self.thumbs: list = []
        self.hover = -1
        self.hover_close = -1
        self.cols = 1

    def _T(self) -> dict:
        return self.ctl.dock_themes.spec()

    def popup_for(self, data: dict, windows: list, anchor: QRectF, side: str):
        self.data, self.windows = data, list(windows)
        self.anchor, self.side = anchor, side
        self._layout()
        place_near(self, anchor, side)
        self.show()
        _round(self)
        self.update()
        QTimer.singleShot(0, self._attach)

    def _layout(self):
        scr = QGuiApplication.primaryScreen().availableGeometry()
        n = max(1, len(self.windows))
        self.cols = max(1, min(n, (scr.width() - 60) // (self.TW + self.GAP)))
        rows = (n + self.cols - 1) // self.cols
        w = self.PAD * 2 + self.cols * self.TW + (self.cols - 1) * self.GAP
        h = self.PAD * 2 + rows * (self.HEAD + self.TH) + (rows - 1) * self.GAP
        self.setFixedSize(w, h)
        self.cards, self.closes = [], []
        for i in range(len(self.windows)):
            cx = self.PAD + (i % self.cols) * (self.TW + self.GAP)
            cy = self.PAD + (i // self.cols) * (self.HEAD + self.TH + self.GAP)
            card = QRectF(cx, cy, self.TW, self.HEAD + self.TH)
            self.cards.append(card)
            self.closes.append(QRectF(card.right() - 26, card.top() + 4, 22, 22))

    def _thumb_box(self, i: int) -> QRectF:
        c = self.cards[i]
        return QRectF(c.left() + 6, c.top() + self.HEAD, c.width() - 12, self.TH - 6)

    def _attach(self):
        self._detach()
        if not self.isVisible():
            return
        dest = int(self.winId())
        dpr = self.devicePixelRatioF()
        for i, w in enumerate(self.windows):
            t = shell.Thumbnail(dest, w.hwnd)  # simge durumundakiler için DWM son görüntüyü verir
            if not t.ok:
                self.thumbs.append(None)
                continue
            sw, sh = t.source_size()
            box = self._thumb_box(i)
            if sw < 80 or sh < 50:
                t.close()
                self.thumbs.append(None)
                continue
            k = min(box.width() / sw, box.height() / sh)
            tw, th = sw * k, sh * k
            x = box.left() + (box.width() - tw) / 2
            y = box.top() + (box.height() - th) / 2
            t.place(round(x * dpr), round(y * dpr), round((x + tw) * dpr), round((y + th) * dpr))
            self.thumbs.append(t)
        self.update()

    def _detach(self):
        for t in self.thumbs:
            if t is not None:
                t.close()
        self.thumbs = []

    def hideEvent(self, e):
        self._detach()
        self.closed.emit()
        super().hideEvent(e)

    # ---------------------------------------------------------------- çizim
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
                         | QPainter.RenderHint.TextAntialiasing)
        T = self._T()
        p.fillRect(self.rect(), _opaque(T["dock"]))
        p.setPen(QPen(T["dock_border"], 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))
        f = self.ctl.theme.font(11)
        fm = QFontMetricsF(f)
        themes = self.ctl.dock_themes
        for i, (card, w) in enumerate(zip(self.cards, self.windows)):
            if i == self.hover:
                p.fillPath(soft.rounded(card, 12), T["plate_top"])
                p.setPen(QPen(T["accent"], 1.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
            ir = QRectF(card.left() + 8, card.top() + 6, 18, 18)
            dock_theme.paint_icon(p, ir, self.data, themes, self.devicePixelRatioF(), 18)
            p.setFont(f)
            p.setPen(T["text"])
            tr = QRectF(ir.right() + 8, card.top(), card.width() - 70, self.HEAD)
            p.drawText(tr, Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(w.title, Qt.TextElideMode.ElideRight, tr.width()))
            # kapat
            cr = self.closes[i]
            if i == self.hover or i == self.hover_close:
                if i == self.hover_close:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(232, 72, 72))
                    p.drawEllipse(cr)
                col = QColor(255, 255, 255) if i == self.hover_close else QColor(T["text"])
                p.setPen(QPen(col, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                c = cr.center()
                p.drawLine(c + QPointF(-4, -4), c + QPointF(4, 4))
                p.drawLine(c + QPointF(-4, 4), c + QPointF(4, -4))
            # küçük resim yoksa: büyük simge
            box = self._thumb_box(i)
            if i >= len(self.thumbs) or self.thumbs[i] is None:
                p.fillPath(soft.rounded(box, 10), T["plate_bot"])
                s = 56
                dock_theme.paint_icon(p, QRectF(box.center().x() - s / 2, box.center().y() - s / 2 - 8, s, s),
                                      self.data, themes, self.devicePixelRatioF(), s)
                sub = QColor(T["text"])
                sub.setAlphaF(0.6)
                p.setPen(sub)
                p.drawText(QRectF(box.left(), box.bottom() - 30, box.width(), 22), Qt.AlignmentFlag.AlignCenter,
                           "Simge durumunda" if winapi.user32.IsIconic(w.hwnd) else "Önizleme yok")

    # ---------------------------------------------------------------- fare
    def mouseMoveEvent(self, e):
        pos = e.position()
        hc = next((i for i, r in enumerate(self.closes) if r.contains(pos)), -1)
        hv = next((i for i, r in enumerate(self.cards) if r.contains(pos)), -1)
        if (hc, hv) != (self.hover_close, self.hover):
            self.hover_close, self.hover = hc, hv
            self.setCursor(Qt.CursorShape.PointingHandCursor if hv >= 0 else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, _e):
        if self.hover != -1 or self.hover_close != -1:
            self.hover = self.hover_close = -1
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        pos = e.position()
        for i, r in enumerate(self.closes):
            if r.contains(pos):
                winapi.close_window(self.windows[i].hwnd)
                del self.windows[i]
                if not self.windows:
                    self.hide()
                    return
                self._layout()
                place_near(self, self.anchor, self.side)
                self.update()
                QTimer.singleShot(0, self._attach)
                return
        for i, r in enumerate(self.cards):
            if r.contains(pos):
                hwnd = self.windows[i].hwnd
                self.hide()
                winapi.activate_window(hwnd)
                return
