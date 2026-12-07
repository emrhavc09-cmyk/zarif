"""Meteoroloji Genel Müdürlüğü (MGM) verisiyle hava durumu.

Veriler doğrudan servis.mgm.gov.tr'den çekilir:
  merkezler/iller                 → 81 il merkezi
  merkezler/ililcesi?il=<il>      → ilin ilçeleri
  sondurumlar?merkezid=<id>       → son gözlem (sıcaklık, hadise, nem, rüzgâr)
  tahminler/gunluk?istno=<no>     → 5 günlük tahmin
Şehirleri kullanıcı Ayarlar > Hava Durumu bölümünden ekler.
"""
from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from PySide6.QtCore import QObject, QTimer, Signal

from .system import run_async

BASE = "https://servis.mgm.gov.tr/web/"
HEADERS = {"Origin": "https://www.mgm.gov.tr", "Referer": "https://www.mgm.gov.tr/",
           "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Zarif"}
REFRESH_MS = 15 * 60 * 1000
MISSING = -9999

# MGM hadise kodu → (Türkçe ad, simge türü)
HADISE: dict[str, tuple[str, str]] = {
    "A": ("Açık", "clear"),
    "AB": ("Az Bulutlu", "partly"),
    "PB": ("Parçalı Bulutlu", "partly"),
    "CB": ("Çok Bulutlu", "cloud"),
    "HY": ("Hafif Yağmurlu", "rain"),
    "Y": ("Yağmurlu", "rain"),
    "KY": ("Kuvvetli Yağmurlu", "rain"),
    "KKY": ("Karla Karışık Yağmurlu", "sleet"),
    "HKY": ("Hafif Kar Yağışlı", "snow"),
    "K": ("Kar Yağışlı", "snow"),
    "YKY": ("Yoğun Kar Yağışlı", "snow"),
    "HSY": ("Hafif Sağanak Yağışlı", "showers"),
    "SY": ("Sağanak Yağışlı", "showers"),
    "KSY": ("Kuvvetli Sağanak", "showers"),
    "MSY": ("Mevzi Sağanak", "showers"),
    "DY": ("Dolu", "hail"),
    "GSY": ("Gökgürültülü Sağanak", "storm"),
    "KGSY": ("Kuvvetli Gökgürültülü Sağanak", "storm"),
    "SIS": ("Sisli", "fog"),
    "PUS": ("Puslu", "fog"),
    "DMN": ("Dumanlı", "fog"),
    "KF": ("Toz veya Kum Fırtınası", "wind"),
    "R": ("Rüzgârlı", "wind"),
    "GKR": ("Güneyli Kuvvetli Rüzgâr", "wind"),
    "KKR": ("Kuzeyli Kuvvetli Rüzgâr", "wind"),
    "SCK": ("Sıcak", "hot"),
    "SGK": ("Soğuk", "cold"),
}

WIND_DIRS = ["K", "KKD", "KD", "DKD", "D", "DGD", "GD", "GGD", "G", "GGB", "GB", "BGB", "B", "BKB", "KB", "KKB"]
TR_DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def describe(code: str | None) -> tuple[str, str]:
    return HADISE.get((code or "").upper(), (code or "—", "cloud"))


def wind_dir(deg) -> str:
    if deg is None or deg == MISSING or deg < 0:
        return ""
    return WIND_DIRS[int((deg % 360) / 22.5 + 0.5) % 16]


def ok(v) -> bool:
    return v is not None and v != MISSING and not (isinstance(v, float) and math.isnan(v))


def _get(path: str):
    req = urllib.request.Request(BASE + path, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.loads(r.read().decode("utf-8"))


CACHE_DAYS = 30


def _cached(name: str, path: str):
    """İl/ilçe listeleri nadiren değişir: diskte saklanır, MGM'ye gereksiz istek gitmez.
    Sunucuya ulaşılamazsa eski kopya kullanılır."""
    from .config import DATA_DIR
    f = DATA_DIR / "mgm" / name
    try:
        fresh = time.time() - f.stat().st_mtime < CACHE_DAYS * 86400
    except OSError:
        fresh = False
    if fresh:
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            pass
    try:
        data = _get(path)
    except Exception:
        if f.exists():
            return json.loads(f.read_text(encoding="utf-8"))
        raise
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return data


_ALPHABET = "abcçdefgğhıijklmnoöprsştuüvyz"


def tr_key(s: str) -> tuple:
    """Türk alfabesine göre sıralama anahtarı."""
    low = (s or "").replace("I", "ı").replace("İ", "i").lower()
    return tuple(_ALPHABET.index(ch) if ch in _ALPHABET else 100 + ord(ch) for ch in low)


def _slug(s: str) -> str:
    return "".join(ch if ch.isascii() and ch.isalnum() else "_" for ch in
                   (s or "").translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")).lower())


def provinces() -> list[dict]:
    data = _cached("iller.json", "merkezler/iller")
    return sorted(data, key=lambda d: tr_key(d.get("il", "")))


def districts(il: str) -> list[dict]:
    data = _cached(f"ilce-{_slug(il)}.json", "merkezler/ililcesi?il=" + urllib.parse.quote(il))
    return sorted(data, key=lambda d: tr_key(d.get("ilce", "")))


def city_entry(rec: dict) -> dict:
    """MGM merkez kaydından ayarlarda saklanacak sade şehir bilgisi."""
    return {k: rec.get(k) for k in ("il", "ilce", "merkezId", "gunlukTahminIstNo", "sondurumIstNo",
                                    "saatlikTahminIstNo", "enlem", "boylam")}


def city_label(c: dict) -> str:
    il, ilce = c.get("il") or "", c.get("ilce") or ""
    return il if not ilce or ilce == il or ilce.lower() == "merkez" else f"{ilce}, {il}"


def city_short(c: dict) -> str:
    il, ilce = c.get("il") or "", c.get("ilce") or ""
    return ilce if ilce and ilce.lower() != "merkez" else il


def _parse_time(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def is_night(lat: float | None, lon: float | None, when: datetime | None = None) -> bool:
    """NOAA'nın sadeleştirilmiş güneş formülüyle gün batımı / doğumu tahmini."""
    when = when or datetime.now(timezone.utc)
    if lat is None or lon is None:
        h = when.astimezone().hour
        return h < 7 or h >= 18
    n = when.timetuple().tm_yday
    gamma = 2 * math.pi / 365 * (n - 1 + (when.hour - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
                    - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma))
    decl = (0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma) - 0.006758 * math.cos(2 * gamma)
            + 0.000907 * math.sin(2 * gamma) - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma))
    la = math.radians(lat)
    cos_ha = (math.cos(math.radians(90.833)) / (math.cos(la) * math.cos(decl)) - math.tan(la) * math.tan(decl))
    if cos_ha >= 1:
        return True
    if cos_ha <= -1:
        return False
    ha = math.degrees(math.acos(cos_ha))
    sunrise = 720 - 4 * (lon + ha) - eqt  # UTC dakika
    sunset = 720 - 4 * (lon - ha) - eqt
    m = when.hour * 60 + when.minute
    return not (sunrise <= m <= sunset)


def fetch_city(c: dict) -> dict:
    """Bir şehrin son durumu + 5 günlük tahmini. Hata olursa 'error' döner."""
    out: dict = {"time": time.time()}
    try:
        now = _get(f"sondurumlar?merkezid={c['merkezId']}")
        if not now and c.get("sondurumIstNo"):
            now = _get(f"sondurumlar?istno={c['sondurumIstNo']}")
        out["now"] = now[0] if now else {}
    except Exception as ex:  # ağ yoksa
        out["error"] = str(ex)
        out["now"] = {}
    days = []
    try:
        if c.get("gunlukTahminIstNo"):
            g = _get(f"tahminler/gunluk?istno={c['gunlukTahminIstNo']}")
            g = g[0] if g else {}
            for i in range(1, 6):
                t = _parse_time(g.get(f"tarihGun{i}"))
                if t is None:
                    continue
                days.append({"date": t, "code": g.get(f"hadiseGun{i}"), "min": g.get(f"enDusukGun{i}"),
                             "max": g.get(f"enYuksekGun{i}"), "wind": g.get(f"ruzgarHizGun{i}")})
    except Exception as ex:
        out.setdefault("error", str(ex))
    out["days"] = days
    return out


class WeatherService(QObject):
    """Ayarlardaki şehirlerin verisini arka planda çeker ve önbellekte tutar."""

    updated = Signal()

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.data: dict[int, dict] = {}
        self._busy: set[int] = set()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(REFRESH_MS)
        cfg.changed.connect(self._on_cfg)
        QTimer.singleShot(1500, self.refresh)

    @property
    def cities(self) -> list[dict]:
        return list(self.cfg.get("weather_cities") or [])

    def primary(self) -> dict | None:
        cs = self.cities
        if not cs:
            return None
        i = int(self.cfg.get("weather_primary") or 0)
        return cs[i] if 0 <= i < len(cs) else cs[0]

    def get(self, c: dict | None) -> dict | None:
        return self.data.get(c["merkezId"]) if c else None

    def _on_cfg(self, key: str):
        if key == "weather_cities":
            ids = {c["merkezId"] for c in self.cities}
            self.data = {k: v for k, v in self.data.items() if k in ids}
            self.refresh(only_missing=True)
            self.updated.emit()
        elif key == "weather_primary":
            self.updated.emit()

    def refresh(self, only_missing: bool = False):
        for c in self.cities:
            mid = c["merkezId"]
            if mid in self._busy or (only_missing and mid in self.data):
                continue
            self._busy.add(mid)
            run_async(lambda c=c: fetch_city(c), lambda res, mid=mid: self._done(mid, res))

    def _done(self, mid: int, res):
        self._busy.discard(mid)
        if isinstance(res, dict):
            old = self.data.get(mid)
            # ağ hatasında eski veriyi koru
            if res.get("error") and old and old.get("now"):
                old["error"] = res["error"]
            else:
                self.data[mid] = res
        self.updated.emit()


def day_name(d: datetime, index: int) -> str:
    if index == 0:
        return "Bugün"
    return TR_DAYS[d.weekday()]


def fmt_temp(v) -> str:
    return f"{round(v)}°" if ok(v) else "—"
