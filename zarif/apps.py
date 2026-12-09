"""Başlat menüsü uygulamaları ve açık uygulamaların Dock kayıtları.

`StartApps`: Başlat menüsündeki tüm uygulamaları (Store uygulamaları dahil) arka planda yükler,
arama yapar. `running_entry()`: açık bir uygulamanın Dock/Deck'te nasıl görüneceğini (ad, simge,
başlatma hedefi) belirler — Store uygulamaları için gerçek ad ve simge kullanılır.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Signal

from . import shell, winapi
from .system import run_async

_TR = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u"})


def fold(s: str) -> str:
    """Türkçe duyarlı, aksansız küçük harf: 'İndirilenler' → 'indirilenler', 'Çöp' → 'cop'."""
    return s.replace("İ", "i").replace("I", "ı").lower().translate(_TR)


def app_data(a: dict) -> dict:
    """Başlat menüsü kaydını Dock öğesi biçimine çevirir."""
    target = shell.apps_folder(a["appid"])
    return {"name": a["name"], "target": target, "icon": target, "appid": a["appid"]}


class StartApps(QObject):
    ready = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.apps: list[dict] = []
        self._by_id: dict[str, str] = {}
        self._loading = False
        self.loaded_at = 0.0
        QTimer.singleShot(1500, self.refresh)
        self._timer = QTimer(self)
        self._timer.setInterval(10 * 60 * 1000)  # yeni kurulan uygulamalar için
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

    def refresh(self):
        if self._loading:
            return
        self._loading = True
        run_async(shell.start_apps, self._got)

    def _got(self, apps):
        self._loading = False
        if not apps:
            if not self.apps:  # PowerShell yoksa ya da hata: kısayol taramasına dön
                from .launchpad import scan_apps
                self.apps = [{"name": d["name"], "appid": d["target"], "lnk": True} for d in scan_apps()
                             if not d["target"].startswith("builtin:")]
            return
        self.apps = apps
        self._by_id = {a["appid"].lower(): a["name"] for a in apps}
        self.loaded_at = time.time()
        self.ready.emit()

    def name_for(self, appid: str) -> str | None:
        return self._by_id.get(appid.lower())

    def data(self, a: dict) -> dict:
        if a.get("lnk"):
            return {"name": a["name"], "target": a["appid"]}
        return app_data(a)

    def search(self, query: str, limit: int = 8) -> list[dict]:
        q = fold(query.strip())
        if not q:
            return []
        scored = []
        for a in self.apps:
            n = fold(a["name"])
            if n.startswith(q):
                s = 0
            elif any(w.startswith(q) for w in n.replace("-", " ").split()):
                s = 1
            elif q in n:
                s = 2
            else:
                # baş harfler: "vsc" → "Visual Studio Code"
                initials = "".join(w[:1] for w in n.split())
                if len(q) >= 2 and initials.startswith(q):
                    s = 3
                else:
                    continue
            scored.append((s, len(n), n, a))
        scored.sort(key=lambda x: (x[0], x[1], x[2]))
        return [self.data(a) for *_r, a in scored[:limit]]


def running_entry(start_apps: StartApps | None, key: str, wins: list) -> dict:
    """Açık bir uygulamanın Dock kaydı."""
    w0 = wins[0]
    aumid = getattr(w0, "aumid", "")
    if key.startswith("aumid:") and aumid:
        target = shell.apps_folder(aumid)
        name = (start_apps.name_for(aumid) if start_apps else None) or winapi.app_display_name(w0)
        return {"name": name, "target": target, "icon": target, "match": key}
    data = {"name": winapi.app_display_name(w0), "target": w0.exe, "match": key}
    if aumid:  # paketlenmiş masaüstü uygulaması (ör. WhatsApp): simge ve ad Başlat menüsünden
        data["icon"] = shell.apps_folder(aumid)
        nm = start_apps.name_for(aumid) if start_apps else None
        if nm:
            data["name"] = nm
    return data
