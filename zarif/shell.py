"""Windows kabuğu yardımcıları (ctypes + COM, ek paket gerektirmez).

- Başlat menüsündeki tüm uygulamalar (Store uygulamaları dahil): `start_apps()`
- Bir kabuk öğesinin (shell:AppsFolder\\…, dosya, kısayol) simgesi: `shell_icon()`
- Bir pencerenin / sürecin uygulama kimliği (AUMID): `window_aumid()`, `process_aumid()`
- Store uygulamalarının çerçeve penceresindeki asıl süreç: `frame_child_pid()`
- Pencere önizlemeleri (DWM küçük resimleri): `Thumbnail`
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import threading
from ctypes import wintypes

from PySide6.QtGui import QImage

HWND = wintypes.HWND
ole32 = ctypes.windll.ole32
shell32 = ctypes.windll.shell32
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
gdi32 = ctypes.windll.gdi32
dwmapi = ctypes.windll.dwmapi


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]

    def __init__(self, s: str):
        super().__init__()
        ole32.CLSIDFromString(ctypes.c_wchar_p("{" + s.strip("{}") + "}"), ctypes.byref(self))


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("ptr", ctypes.c_void_p), ("pad", ctypes.c_void_p)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


IID_IShellItemImageFactory = GUID("bcc18b79-ba16-442f-80c4-8a59c30c463b")
IID_IPropertyStore = GUID("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99")
PKEY_AppUserModel_ID = PROPERTYKEY(GUID("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), 5)

shell32.SHCreateItemFromParsingName.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(GUID),
                                                ctypes.POINTER(ctypes.c_void_p)]
shell32.SHCreateItemFromParsingName.restype = ctypes.c_long
shell32.SHGetPropertyStoreForWindow.argtypes = [HWND, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
shell32.SHGetPropertyStoreForWindow.restype = ctypes.c_long
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]


def _method(ptr, index: int, restype, *argtypes):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[index])


def _release(ptr):
    if ptr:
        _method(ptr, 2, ctypes.c_ulong)(ptr)


_com_ready = threading.local()


def _ensure_com():
    if not getattr(_com_ready, "ok", False):
        ole32.CoInitializeEx(None, 0x2)  # APARTMENTTHREADED; zaten açıksa zararsız
        _com_ready.ok = True


# ---------------------------------------------------------------- simgeler
def shell_icon(parsing_name: str, size: int = 256) -> QImage | None:
    """Kabuk öğesinin simgesi (Explorer'ın gösterdiğinin aynısı)."""
    _ensure_com()
    fac = ctypes.c_void_p()
    if shell32.SHCreateItemFromParsingName(parsing_name, None, ctypes.byref(IID_IShellItemImageFactory),
                                           ctypes.byref(fac)) != 0 or not fac:
        return None
    try:
        hbm = ctypes.c_void_p()
        get_image = _method(fac, 3, ctypes.c_long, SIZE, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))
        if get_image(fac, SIZE(size, size), 0x4 | 0x1, ctypes.byref(hbm)) != 0 or not hbm:  # ICONONLY|BIGGERSIZEOK
            return None
        try:
            img = QImage.fromHBITMAP(hbm.value)
        finally:
            gdi32.DeleteObject(hbm)
        if img is None or img.isNull():
            return None
        return img.convertToFormat(QImage.Format.Format_ARGB32)
    except Exception:
        return None
    finally:
        _release(fac)


def apps_folder(aumid: str) -> str:
    return "shell:AppsFolder\\" + aumid


# ---------------------------------------------------------------- uygulama kimlikleri
def window_aumid(hwnd: int) -> str:
    _ensure_com()
    ps = ctypes.c_void_p()
    if shell32.SHGetPropertyStoreForWindow(HWND(hwnd), ctypes.byref(IID_IPropertyStore), ctypes.byref(ps)) != 0 \
            or not ps:
        return ""
    try:
        pv = PROPVARIANT()
        get_value = _method(ps, 5, ctypes.c_long, ctypes.POINTER(PROPERTYKEY), ctypes.POINTER(PROPVARIANT))
        if get_value(ps, ctypes.byref(PKEY_AppUserModel_ID), ctypes.byref(pv)) != 0:
            return ""
        try:
            if pv.vt == 31 and pv.ptr:  # VT_LPWSTR
                return ctypes.wstring_at(pv.ptr)
            return ""
        finally:
            ole32.PropVariantClear(ctypes.byref(pv))
    except Exception:
        return ""
    finally:
        _release(ps)


kernel32.GetApplicationUserModelId.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_uint32), ctypes.c_wchar_p]
kernel32.GetApplicationUserModelId.restype = ctypes.c_long
_pid_aumid: dict[int, str] = {}


def process_aumid(pid: int) -> str:
    """Paketlenmiş (Store) bir sürecin uygulama kimliği; değilse boş."""
    if pid in _pid_aumid:
        return _pid_aumid[pid]
    res = ""
    h = kernel32.OpenProcess(0x1000, False, pid)
    if h:
        try:
            n = ctypes.c_uint32(512)
            buf = ctypes.create_unicode_buffer(512)
            if kernel32.GetApplicationUserModelId(h, ctypes.byref(n), buf) == 0:
                res = buf.value
        finally:
            kernel32.CloseHandle(h)
    if len(_pid_aumid) > 512:
        _pid_aumid.clear()
    _pid_aumid[pid] = res
    return res


_ENUMCHILD = ctypes.WINFUNCTYPE(wintypes.BOOL, HWND, wintypes.LPARAM)


def frame_child_pid(hwnd: int, frame_pid: int) -> int:
    """ApplicationFrameHost penceresinin içindeki asıl uygulamanın süreci (yoksa 0)."""
    found = [0]

    def cb(child, _lp):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(child, ctypes.byref(pid))
        if pid.value and pid.value != frame_pid:
            found[0] = pid.value
            return False
        return True

    user32.EnumChildWindows(HWND(hwnd), _ENUMCHILD(cb), 0)
    return found[0]


# ---------------------------------------------------------------- Başlat menüsü uygulamaları
def start_apps() -> list[dict]:
    """Başlat menüsündeki tüm uygulamalar: [{"name", "appid"}] (Get-StartApps ile)."""
    cmd = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
           "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
                             capture_output=True, timeout=30, creationflags=0x08000000)  # CREATE_NO_WINDOW
        data = json.loads(out.stdout.decode("utf-8", "replace") or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    if isinstance(data, dict):
        data = [data]
    apps, seen = [], set()
    for d in data:
        name, appid = (d.get("Name") or "").strip(), (d.get("AppID") or "").strip()
        if not name or not appid or appid.lower() in seen:
            continue
        low = name.casefold()
        if any(w in low for w in ("uninstall", "kaldır", "readme", "release notes", "help", "yardım",
                                   "documentation", "license", "lisans", "what's new", "web site", "website")):
            continue
        if appid.lower().startswith(("http:", "https:")) or appid.lower().endswith((".url", ".chm", ".txt",
                                                                                    ".html", ".htm", ".pdf")):
            continue
        seen.add(appid.lower())
        apps.append({"name": name, "appid": appid})
    return sorted(apps, key=lambda a: a["name"].casefold())


def open_start_menu():
    """Windows Başlat menüsünü açar (Win tuşu)."""
    user32.keybd_event(0x5B, 0, 0, 0)
    user32.keybd_event(0x5B, 0, 2, 0)


# ---------------------------------------------------------------- pencere önizlemeleri (DWM)
class _THUMBPROPS(ctypes.Structure):
    _fields_ = [("dwFlags", wintypes.DWORD), ("rcDestination", wintypes.RECT), ("rcSource", wintypes.RECT),
                ("opacity", ctypes.c_ubyte), ("fVisible", wintypes.BOOL), ("fSourceClientAreaOnly", wintypes.BOOL)]


dwmapi.DwmRegisterThumbnail.argtypes = [HWND, HWND, ctypes.POINTER(ctypes.c_void_p)]
dwmapi.DwmRegisterThumbnail.restype = ctypes.c_long
dwmapi.DwmUnregisterThumbnail.argtypes = [ctypes.c_void_p]
dwmapi.DwmUpdateThumbnailProperties.argtypes = [ctypes.c_void_p, ctypes.POINTER(_THUMBPROPS)]
dwmapi.DwmQueryThumbnailSourceSize.argtypes = [ctypes.c_void_p, ctypes.POINTER(SIZE)]


class Thumbnail:
    """Kaynak pencerenin canlı küçük resmini hedef pencerenin bir dikdörtgenine çizer."""

    def __init__(self, dest_hwnd: int, src_hwnd: int):
        self.h = ctypes.c_void_p()
        self.ok = dwmapi.DwmRegisterThumbnail(HWND(dest_hwnd), HWND(src_hwnd), ctypes.byref(self.h)) == 0

    def source_size(self) -> tuple[int, int]:
        if not self.ok:
            return (0, 0)
        s = SIZE()
        if dwmapi.DwmQueryThumbnailSourceSize(self.h, ctypes.byref(s)) != 0:
            return (0, 0)
        return (s.cx, s.cy)

    def place(self, left: int, top: int, right: int, bottom: int, visible: bool = True):
        """Hedef pencerenin istemci alanında fiziksel piksel dikdörtgeni."""
        if not self.ok:
            return
        p = _THUMBPROPS()
        p.dwFlags = 0x1 | 0x8 | 0x10 | 0x4  # RECTDESTINATION | VISIBLE | SOURCECLIENTAREAONLY | OPACITY
        p.rcDestination = wintypes.RECT(left, top, right, bottom)
        p.fVisible = bool(visible)
        p.fSourceClientAreaOnly = False
        p.opacity = 255
        dwmapi.DwmUpdateThumbnailProperties(self.h, ctypes.byref(p))

    def close(self):
        if self.ok and self.h:
            dwmapi.DwmUnregisterThumbnail(self.h)
        self.ok = False
