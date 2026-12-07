"""Windows görünüm ayarları — hepsi yedeklenir ve geri alınabilir.

İlk değişiklikten önce dokunulacak tüm değerler %APPDATA%\\Zarif\\yedek.json
dosyasına kaydedilir. restore() hepsini eski haline getirir.
"""
from __future__ import annotations

import json
import time
import winreg

from . import winapi as w
from .config import BACKUP_FILE, DATA_DIR

PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
ADVANCED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
DWM = r"Software\Microsoft\Windows\DWM"
ACCENT = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"
DESKTOP = r"Control Panel\Desktop"

TRACKED = [
    (PERSONALIZE, "AppsUseLightTheme"),
    (PERSONALIZE, "SystemUsesLightTheme"),
    (PERSONALIZE, "EnableTransparency"),
    (PERSONALIZE, "ColorPrevalence"),
    (ADVANCED, "TaskbarAl"),
    (DWM, "AccentColor"),
    (DWM, "ColorizationColor"),
    (DWM, "ColorizationAfterglow"),
    (ACCENT, "AccentColorMenu"),
    (ACCENT, "StartColorMenu"),
    (ACCENT, "AccentPalette"),
    (DESKTOP, "AutoColorization"),
    (DESKTOP, "WallpaperStyle"),
    (DESKTOP, "TileWallpaper"),
]


# ------------------------------------------------------------------ yedek
def has_backup() -> bool:
    return BACKUP_FILE.exists()


def backup_time() -> str | None:
    try:
        return json.loads(BACKUP_FILE.read_text(encoding="utf-8")).get("time")
    except Exception:
        return None


def ensure_backup():
    if BACKUP_FILE.exists():
        return
    entries = []
    for path, name in TRACKED:
        cur = w.reg_get(path, name)
        if cur is None:
            entries.append({"path": path, "name": name, "exists": False})
            continue
        value, kind = cur
        e = {"path": path, "name": name, "exists": True, "type": kind}
        if isinstance(value, bytes):
            e["hex"] = value.hex()
        else:
            e["value"] = value
        entries.append(e)
    data = {
        "time": time.strftime("%d.%m.%Y %H:%M"),
        "registry": entries,
        "wallpaper": w.get_wallpaper(),
        "taskbar_autohide": w.taskbar_autohide_get(),
        "desktop_icons": w.desktop_icons_visible(),
    }
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def restore() -> bool:
    if not BACKUP_FILE.exists():
        return False
    data = json.loads(BACKUP_FILE.read_text(encoding="utf-8"))
    for e in data.get("registry", []):
        if not e.get("exists"):
            w.reg_delete(e["path"], e["name"])
        else:
            value = bytes.fromhex(e["hex"]) if "hex" in e else e["value"]
            w.reg_set(e["path"], e["name"], value, e["type"])
    w.set_wallpaper(data.get("wallpaper") or "")
    w.taskbar_autohide_set(bool(data.get("taskbar_autohide")))
    if "desktop_icons" in data:
        w.set_desktop_icons(bool(data["desktop_icons"]))
    _notify()
    BACKUP_FILE.unlink()
    return True


def _notify():
    for area in ("ImmersiveColorSet", "WindowsThemeElement", "TraySettings"):
        w.broadcast_setting_change(area)


def _dword(path, name, default=None):
    v = w.reg_get(path, name)
    return v[0] if v else default


# ------------------------------------------------------------------ koyu / açık
def is_dark() -> bool:
    return _dword(PERSONALIZE, "AppsUseLightTheme", 1) == 0


def set_dark(dark: bool):
    ensure_backup()
    val = 0 if dark else 1
    w.reg_set(PERSONALIZE, "AppsUseLightTheme", val)
    w.reg_set(PERSONALIZE, "SystemUsesLightTheme", val)
    _notify()


# ------------------------------------------------------------------ şeffaflık
def transparency() -> bool:
    return _dword(PERSONALIZE, "EnableTransparency", 1) == 1


def set_transparency(on: bool):
    ensure_backup()
    w.reg_set(PERSONALIZE, "EnableTransparency", 1 if on else 0)
    _notify()


# ------------------------------------------------------------------ görev çubuğu
def taskbar_centered() -> bool:
    return _dword(ADVANCED, "TaskbarAl", 1) == 1


def set_taskbar_centered(on: bool):
    ensure_backup()
    w.reg_set(ADVANCED, "TaskbarAl", 1 if on else 0)
    w.broadcast_setting_change("TraySettings")


def taskbar_autohide() -> bool:
    return w.taskbar_autohide_get()


def set_taskbar_autohide(on: bool):
    ensure_backup()
    w.taskbar_autohide_set(on)


# ------------------------------------------------------------------ vurgu rengi
def _mix(c, target, t):
    return tuple(round(a + (b - a) * t) for a, b in zip(c, target))


def set_accent(hex_color: str):
    ensure_backup()
    h = hex_color.lstrip("#")
    base = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    white, black = (255, 255, 255), (0, 0, 0)
    shades = [_mix(base, white, 0.5), _mix(base, white, 0.33), _mix(base, white, 0.15), base,
              _mix(base, black, 0.15), _mix(base, black, 0.3), _mix(base, black, 0.45), (0x88, 0x88, 0x88)]
    palette = bytes(b for (r, g, bl) in shades for b in (r, g, bl, 0))

    def abgr(c):
        return 0xFF000000 | (c[2] << 16) | (c[1] << 8) | c[0]

    argb = 0xC4000000 | (base[0] << 16) | (base[1] << 8) | base[2]
    w.reg_set(ACCENT, "AccentPalette", palette, winreg.REG_BINARY)
    w.reg_set(ACCENT, "AccentColorMenu", abgr(base))
    w.reg_set(ACCENT, "StartColorMenu", abgr(shades[5]))
    w.reg_set(DWM, "AccentColor", abgr(base))
    w.reg_set(DWM, "ColorizationColor", argb)
    w.reg_set(DWM, "ColorizationAfterglow", argb)
    cur = w.reg_get(DESKTOP, "AutoColorization")
    if cur and cur[1] == winreg.REG_SZ:
        w.reg_set(DESKTOP, "AutoColorization", "0", winreg.REG_SZ)
    else:
        w.reg_set(DESKTOP, "AutoColorization", 0)
    _notify()


# ------------------------------------------------------------------ duvar kâğıdı
def set_wallpaper(path: str):
    ensure_backup()
    w.reg_set(DESKTOP, "WallpaperStyle", "10", winreg.REG_SZ)  # doldur
    w.reg_set(DESKTOP, "TileWallpaper", "0", winreg.REG_SZ)
    w.set_wallpaper(path)


# ------------------------------------------------------------------ masaüstü simgeleri
def desktop_icons() -> bool:
    return w.desktop_icons_visible()


def set_desktop_icons(visible: bool):
    ensure_backup()
    try:  # eski bir yedekte bu bilgi yoksa ekle
        data = json.loads(BACKUP_FILE.read_text(encoding="utf-8"))
        if "desktop_icons" not in data:
            data["desktop_icons"] = w.desktop_icons_visible()
            BACKUP_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    w.set_desktop_icons(visible)
