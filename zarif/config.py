"""Ayarların %APPDATA%\\Zarif\\config.json içinde saklanması."""
from __future__ import annotations

import copy
import json
import os
import shutil
from pathlib import Path

from PySide6.QtCore import QObject, Signal

APP_NAME = "Zarif"
DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
CONFIG_FILE = DATA_DIR / "config.json"
BACKUP_FILE = DATA_DIR / "yedek.json"
WALLPAPER_DIR = DATA_DIR / "duvar-kagitlari"
LOG_FILE = DATA_DIR / "hata.log"

DEFAULTS = {
    "first_run": True,
    "accent": "#007AFF",
    "blur": True,
    "dock_enabled": True,
    "dock_style": "deck",
    "dock_theme": "fume",       # fume / mono / pastel
    "deck_pos": None,
    "dock_size": 50,
    "dock_magnification": True,
    "dock_magnify": 1.7,
    "dock_tiles": True,
    "dock_show_running": True,
    "dock_autohide": False,
    "dock_smart_hide": True,
    "dock_reserve": False,
    "hide_taskbar": False,
    "dock_apps": None,
    "menubar_enabled": True,
    "menubar_show_date": True,
    "menubar_show_battery": True,
    "menubar_show_weather": True,
    "weather_cities": [],
    "weather_primary": 0,
    "config_version": 3,
}

CONFIG_VERSION = 3


def _first(*candidates: str) -> str | None:
    for c in candidates:
        p = os.path.expandvars(c)
        if os.path.exists(p) or os.path.lexists(p):
            return p
    return None


def default_apps() -> list[dict]:
    win = os.environ.get("SystemRoot", r"C:\Windows")
    apps: list[dict] = [
        {"name": "Dosya Gezgini", "target": os.path.join(win, "explorer.exe")},
        {"name": "Uygulamalar", "target": "builtin:start"},
    ]
    browsers = [
        ("Microsoft Edge", r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
         r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        ("Google Chrome", r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
         r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ("Firefox", r"%ProgramFiles%\Mozilla Firefox\firefox.exe"),
    ]
    for name, *paths in browsers:
        p = _first(*paths)
        if p:
            apps.append({"name": name, "target": p})
    wt = _first(r"%LOCALAPPDATA%\Microsoft\WindowsApps\wt.exe")
    if wt:
        apps.append({"name": "Terminal", "target": wt, "match": "windowsterminal.exe", "icon": "builtin:terminal"})
    code = _first(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe", r"%ProgramFiles%\Microsoft VS Code\Code.exe")
    if code:
        apps.append({"name": "Visual Studio Code", "target": code})
    apps += [
        {"name": "Not Defteri", "target": os.path.join(win, "System32", "notepad.exe")},
        {"name": "Hesap Makinesi", "target": os.path.join(win, "System32", "calc.exe"), "match": "calculatorapp.exe"},
        {"name": "Ayarlar", "target": "builtin:settings", "match": "systemsettings.exe"},
        {"name": "İndirilenler", "target": str(Path.home() / "Downloads"), "icon": "builtin:downloads", "stack": True},
        {"name": "Çöp Kutusu", "target": "builtin:trash", "stack": True},
    ]
    return apps


class Config(QObject):
    changed = Signal(str)

    def __init__(self):
        super().__init__()
        self.data = copy.deepcopy(DEFAULTS)
        saved = None
        try:
            saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            self.data.update(saved)
        except FileNotFoundError:
            pass
        except Exception:
            # bozuk dosyayı kenara al, varsayılanlarla devam et
            try:
                shutil.copy(CONFIG_FILE, CONFIG_FILE.with_suffix(".bozuk.json"))
            except Exception:
                pass
        if saved is not None:
            self._migrate(saved.get("config_version") or 1)
        if not self.data.get("dock_apps"):
            self.data["dock_apps"] = default_apps()
        self.save()

    def _migrate(self, v: int):
        if v < 2:
            # Sürüm 2: üst çubuk çentiğe dönüştü ve yer ayırmıyor; dock akıllı gizleniyor.
            self.data.pop("menubar_reserve", None)
            self.data["dock_reserve"] = False
            self.data["dock_smart_hide"] = True
        if v < 3:
            # Sürüm 3: görev çubuğu yerine sürüklenebilir tek simge (Deck).
            self.data["dock_style"] = "deck"
        self.data["config_version"] = CONFIG_VERSION

    def get(self, key: str):
        return self.data.get(key, DEFAULTS.get(key))

    def set(self, key: str, value):
        if self.data.get(key) == value:
            return
        self.data[key] = value
        self.save()
        self.changed.emit(key)

    def save(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(CONFIG_FILE)
