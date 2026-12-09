"""Windows API yardımcıları.

Yalnızca ctypes + winreg kullanır; ek paket gerektirmez. Burada değiştirilen
tüm ayarlar HKEY_CURRENT_USER altındadır (yönetici izni gerekmez) ve
tweaks.py içindeki yedekleme sayesinde geri alınabilir.
"""
from __future__ import annotations

import ctypes
import os
import struct
import subprocess
import winreg
from ctypes import wintypes
from dataclasses import dataclass

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
version_dll = ctypes.WinDLL("version")
ole32 = ctypes.WinDLL("ole32")
powrprof = ctypes.WinDLL("powrprof")

CREATE_NO_WINDOW = 0x08000000
HKCU = winreg.HKEY_CURRENT_USER
HKLM = winreg.HKEY_LOCAL_MACHINE
HWND = wintypes.HWND

# --------------------------------------------------------------- prototipler
user32.GetForegroundWindow.restype = HWND
user32.GetWindowThreadProcessId.argtypes = [HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetWindowTextLengthW.argtypes = [HWND]
user32.GetWindowTextW.argtypes = [HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [HWND]
user32.IsIconic.argtypes = [HWND]
user32.IsZoomed.argtypes = [HWND]
user32.GetWindow.argtypes = [HWND, wintypes.UINT]
user32.GetWindow.restype = HWND
user32.GetWindowLongPtrW.argtypes = [HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.ShowWindow.argtypes = [HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [HWND]
user32.PostMessageW.argtypes = [HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetWindowRect.argtypes = [HWND, ctypes.POINTER(wintypes.RECT)]
user32.MonitorFromWindow.argtypes = [HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HMONITOR
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = HWND
user32.FindWindowExW.argtypes = [HWND, HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = HWND
user32.SendMessageW.argtypes = [HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.SetWindowPos.argtypes = [HWND, HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SendMessageTimeoutW.argtypes = [HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR,
                                       wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
user32.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, wintypes.DWORD, ctypes.c_size_t]
user32.SetWindowCompositionAttribute.argtypes = [HWND, ctypes.c_void_p]
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
dwmapi.DwmSetWindowAttribute.argtypes = [HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
dwmapi.DwmGetWindowAttribute.argtypes = [HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
version_dll.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
version_dll.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
version_dll.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p),
                                       ctypes.POINTER(wintypes.UINT)]


# ------------------------------------------------------------------ kayıt defteri
def reg_get(path: str, name: str, root=HKCU):
    """(değer, tür) döndürür; yoksa None."""
    try:
        with winreg.OpenKey(root, path) as key:
            return winreg.QueryValueEx(key, name)
    except OSError:
        return None


def reg_set(path: str, name: str, value, kind=winreg.REG_DWORD, root=HKCU):
    with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, name, 0, kind, value)


def reg_delete(path: str, name: str, root=HKCU):
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, name)
    except OSError:
        pass


def broadcast_setting_change(area: str = "ImmersiveColorSet"):
    """Açık pencerelere 'ayar değişti' haberi gönderir (WM_SETTINGCHANGE)."""
    result = ctypes.c_size_t()
    user32.SendMessageTimeoutW(HWND(0xFFFF), 0x001A, 0, area, 0x0002, 1000, ctypes.byref(result))


# ------------------------------------------------------------------ duvar kâğıdı
def get_wallpaper() -> str:
    buf = ctypes.create_unicode_buffer(1024)
    user32.SystemParametersInfoW(0x0073, 1024, buf, 0)  # SPI_GETDESKWALLPAPER
    return buf.value


def set_wallpaper(path: str):
    buf = ctypes.create_unicode_buffer(path or "")
    user32.SystemParametersInfoW(0x0014, 0, buf, 0x01 | 0x02)  # SPI_SETDESKWALLPAPER


# ------------------------------------------------------------------ AppBar (görev çubuğu)
class APPBARDATA(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", HWND), ("uCallbackMessage", wintypes.UINT),
                ("uEdge", wintypes.UINT), ("rc", wintypes.RECT), ("lParam", wintypes.LPARAM)]


shell32.SHAppBarMessage.argtypes = [wintypes.DWORD, ctypes.POINTER(APPBARDATA)]
shell32.SHAppBarMessage.restype = ctypes.c_size_t

ABM_NEW, ABM_REMOVE, ABM_QUERYPOS, ABM_SETPOS, ABM_GETSTATE = 0, 1, 2, 3, 4
ABM_SETSTATE = 10
ABE_TOP, ABE_BOTTOM = 1, 3
ABS_AUTOHIDE = 1


def _abd(hwnd=None) -> APPBARDATA:
    abd = APPBARDATA()
    abd.cbSize = ctypes.sizeof(APPBARDATA)
    abd.hWnd = hwnd
    return abd


def taskbar_autohide_get() -> bool:
    abd = _abd()
    return bool(shell32.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(abd)) & ABS_AUTOHIDE)


def taskbar_autohide_set(on: bool):
    abd = _abd(user32.FindWindowW("Shell_TrayWnd", None))
    abd.lParam = ABS_AUTOHIDE if on else 0
    shell32.SHAppBarMessage(ABM_SETSTATE, ctypes.byref(abd))


def appbar_reserve(hwnd: int, edge: int, left: int, top: int, right: int, bottom: int, thickness: int):
    """Pencereyi ekran kenarında kalıcı bir çubuk olarak kaydeder (fiziksel piksel).
    Ekranı kaplayan pencereler bu alana girmez. Geri dönüş: gerçek dikdörtgen."""
    abd = _abd(HWND(hwnd))
    abd.uCallbackMessage = 0x0400 + 77
    shell32.SHAppBarMessage(ABM_NEW, ctypes.byref(abd))
    abd.uEdge = edge
    if edge == ABE_TOP:
        abd.rc = wintypes.RECT(left, top, right, top + thickness)
    else:
        abd.rc = wintypes.RECT(left, bottom - thickness, right, bottom)
    shell32.SHAppBarMessage(ABM_QUERYPOS, ctypes.byref(abd))
    if edge == ABE_TOP:
        abd.rc.bottom = abd.rc.top + thickness
    else:
        abd.rc.top = abd.rc.bottom - thickness
    shell32.SHAppBarMessage(ABM_SETPOS, ctypes.byref(abd))
    return abd.rc.left, abd.rc.top, abd.rc.right, abd.rc.bottom


def appbar_reserve_top(hwnd: int, left: int, top: int, right: int, height: int):
    return appbar_reserve(hwnd, ABE_TOP, left, top, right, top + height, height)


def appbar_remove(hwnd: int):
    abd = _abd(HWND(hwnd))
    shell32.SHAppBarMessage(ABM_REMOVE, ctypes.byref(abd))


# ------------------------------------------------------------------ pencere efektleri
class _ACCENTPOLICY(ctypes.Structure):
    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]


class _WINCOMPATTRDATA(ctypes.Structure):
    _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p), ("SizeOfData", ctypes.c_size_t)]


def set_acrylic(hwnd: int, tint_abgr: int | None):
    """Pencere arkasına Windows'un 'acrylic' bulanıklığını uygular (None = kapat)."""
    accent = _ACCENTPOLICY(4 if tint_abgr is not None else 0, 0, tint_abgr or 0, 0)
    data = _WINCOMPATTRDATA(19, ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p), ctypes.sizeof(accent))
    try:
        return bool(user32.SetWindowCompositionAttribute(HWND(hwnd), ctypes.byref(data)))
    except Exception:
        return False


def set_round_corners(hwnd: int, small: bool = False):
    """Windows 11'de pencere köşelerini yuvarlatır."""
    pref = ctypes.c_int(3 if small else 2)
    try:
        dwmapi.DwmSetWindowAttribute(HWND(hwnd), 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:
        pass


# ------------------------------------------------------------------ pencereler / süreçler
SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


@dataclass
class WinInfo:
    hwnd: int
    pid: int
    exe: str
    title: str
    cls: str
    aumid: str = ""  # paketlenmiş (Store) uygulamanın kimliği

    @property
    def base(self) -> str:
        return os.path.basename(self.exe).lower()


def window_text(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def class_name(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def window_pid(hwnd) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def process_path(pid: int) -> str | None:
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return None
    finally:
        kernel32.CloseHandle(h)


def is_cloaked(hwnd) -> bool:
    val = ctypes.c_int(0)
    try:
        dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        return False
    return val.value != 0


_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]


def list_app_windows(own_pid: int) -> list[WinInfo]:
    """Alt+Tab'da görünen türden uygulama pencerelerini listeler."""
    out: list[WinInfo] = []

    def cb(hwnd, _lp):
        try:
            if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # GW_OWNER
                return True
            ex = user32.GetWindowLongPtrW(hwnd, -20)
            if ex & 0x80 and not ex & 0x40000:  # WS_EX_TOOLWINDOW, WS_EX_APPWINDOW değil
                return True
            if is_cloaked(hwnd):
                return True
            title = window_text(hwnd)
            if not title:
                return True
            cls = class_name(hwnd)
            if cls in SHELL_CLASSES:
                return True
            pid = window_pid(hwnd)
            if pid == own_pid:
                return True
            exe = process_path(pid)
            if exe:
                out.append(WinInfo(int(hwnd), pid, exe, title, cls))
        except Exception:
            pass
        return True

    user32.EnumWindows(_WNDENUMPROC(cb), 0)
    return out


def foreground_info() -> WinInfo | None:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = window_pid(hwnd)
    return WinInfo(int(hwnd), pid, process_path(pid) or "", window_text(hwnd), class_name(hwnd))


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def window_geometry(hwnd: int):
    """(pencere, monitör, çalışma alanı) dikdörtgenleri: (l, t, r, b) demetleri."""
    r = wintypes.RECT()
    if not hwnd or not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    mon = user32.MonitorFromWindow(hwnd, 2)
    mi = _MONITORINFO()
    mi.cbSize = ctypes.sizeof(mi)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return None
    m, w = mi.rcMonitor, mi.rcWork
    return ((r.left, r.top, r.right, r.bottom), (m.left, m.top, m.right, m.bottom),
            (w.left, w.top, w.right, w.bottom))


def primary_work_area():
    """Birincil monitörün çalışma alanı (fiziksel piksel, l, t, r, b) — Windows'tan anlık okunur."""
    mon = user32.MonitorFromPoint(wintypes.POINT(0, 0), 1)  # MONITOR_DEFAULTTOPRIMARY
    mi = _MONITORINFO()
    mi.cbSize = ctypes.sizeof(mi)
    if not mon or not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return None
    w = mi.rcWork
    return (w.left, w.top, w.right, w.bottom)


def is_maximized(hwnd: int) -> bool:
    return bool(hwnd) and bool(user32.IsZoomed(hwnd))


try:
    _shell32_qns = ctypes.windll.shell32.SHQueryUserNotificationState
    _shell32_qns.argtypes = [ctypes.POINTER(ctypes.c_int)]
except Exception:  # pragma: no cover
    _shell32_qns = None


def notification_state() -> int:
    """1 normal, 2 tam ekran uygulama, 3 D3D tam ekran (oyun), 4 sunum modu..."""
    if not _shell32_qns:
        return 0
    v = ctypes.c_int(0)
    try:
        if _shell32_qns(ctypes.byref(v)) != 0:
            return 0
    except Exception:
        return 0
    return v.value


def is_fullscreen(hwnd: int) -> bool:
    """Ön plandaki pencere tüm ekranı kaplıyor mu (video, oyun, sunum)?

    Büyütülmüş pencereler ekranın ~8 px dışına taşar ve başlık çubuğu taşır;
    gerçek tam ekran ise monitörle birebir örtüşür ya da çerçevesizdir.
    """
    if not hwnd or class_name(hwnd) in SHELL_CLASSES:
        return False
    if notification_state() in (3, 4):  # D3D oyun, sunum
        return True
    g = window_geometry(hwnd)
    if not g:
        return False
    (l, t, r, b), (ml, mt, mr, mb), _ = g
    exact = abs(l - ml) <= 2 and abs(t - mt) <= 2 and abs(r - mr) <= 2 and abs(b - mb) <= 2
    if exact:
        return True
    covers = l <= ml and t <= mt and r >= mr and b >= mb
    if not covers:
        return False
    style = user32.GetWindowLongPtrW(hwnd, -16)
    if not style & 0x00C00000:  # WS_CAPTION yok → çerçevesiz tam ekran
        return True
    return notification_state() == 2 and not user32.IsZoomed(hwnd)


def activate_window(hwnd: int):
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)


def minimize_window(hwnd: int):
    user32.ShowWindow(hwnd, 6)


def toggle_maximize(hwnd: int):
    user32.ShowWindow(hwnd, 9 if user32.IsZoomed(hwnd) else 3)


def close_window(hwnd: int):
    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE


_desc_cache: dict[str, str | None] = {}


def file_description(path: str) -> str | None:
    """Bir .exe'nin 'Dosya açıklaması' alanını okur (ör. 'Google Chrome')."""
    if path in _desc_cache:
        return _desc_cache[path]
    result = None
    try:
        size = version_dll.GetFileVersionInfoSizeW(path, None)
        if size:
            buf = ctypes.create_string_buffer(size)
            if version_dll.GetFileVersionInfoW(path, 0, size, buf):
                ptr, ln = ctypes.c_void_p(), wintypes.UINT()
                if version_dll.VerQueryValueW(buf, "\\VarFileInfo\\Translation", ctypes.byref(ptr),
                                              ctypes.byref(ln)) and ln.value >= 4:
                    lang, cp = struct.unpack("HH", ctypes.string_at(ptr.value, 4))
                    sub = f"\\StringFileInfo\\{lang:04x}{cp:04x}\\FileDescription"
                    if version_dll.VerQueryValueW(buf, sub, ctypes.byref(ptr), ctypes.byref(ln)) and ln.value:
                        result = ctypes.wstring_at(ptr.value, ln.value).rstrip("\0").strip() or None
    except Exception:
        result = None
    _desc_cache[path] = result
    return result


FRIENDLY_NAMES = {
    "explorer.exe": "Dosya Gezgini",
    "systemsettings.exe": "Ayarlar",
    "msedge.exe": "Microsoft Edge",
    "chrome.exe": "Google Chrome",
    "firefox.exe": "Firefox",
    "windowsterminal.exe": "Terminal",
    "notepad.exe": "Not Defteri",
    "taskmgr.exe": "Görev Yöneticisi",
    "code.exe": "Visual Studio Code",
}


def app_display_name(info: WinInfo) -> str:
    if not info.exe or info.cls in ("Progman", "WorkerW"):
        return "Masaüstü"
    base = info.base
    if base in FRIENDLY_NAMES:
        return FRIENDLY_NAMES[base]
    if base == "applicationframehost.exe":
        return info.title or "Uygulama"
    desc = file_description(info.exe)
    if desc:
        for junk in (".Root", ".exe"):  # ör. "WhatsApp.Root"
            if desc.endswith(junk):
                desc = desc[: -len(junk)]
    if desc and len(desc) <= 32:
        return desc
    return os.path.splitext(os.path.basename(info.exe))[0].capitalize()


# ------------------------------------------------------------------ başlatma
def launch(target: str, args: list[str] | None = None):
    low = target.lower()
    if low.startswith("shell:"):
        subprocess.Popen(["explorer.exe", target])
    elif args:
        subprocess.Popen([target, *args], cwd=os.path.dirname(target) or None)
    else:
        os.startfile(target)


def reveal_in_explorer(path: str):
    subprocess.Popen(["explorer.exe", f"/select,{path}"])


VK_LWIN, VK_N, VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP = 0x5B, 0x4E, 0xAD, 0xAE, 0xAF
VK_SHIFT, VK_K, VK_P, VK_R, VK_V, VK_PERIOD = 0x10, 0x4B, 0x50, 0x52, 0x56, 0xBE


def battery_saver_on() -> bool:
    s = _SYSTEM_POWER_STATUS()
    return bool(kernel32.GetSystemPowerStatus(ctypes.byref(s)) and s.SystemStatusFlag & 1)


def airplane_mode() -> bool | None:
    v = reg_get(r"SYSTEM\CurrentControlSet\Control\RadioManagement\SystemRadioState", "", HKLM)
    return None if v is None else bool(v[0])


def night_light_on() -> bool | None:
    key = (r"Software\Microsoft\Windows\CurrentVersion\CloudStore\Store\DefaultAccount\Current"
           r"\default$windows.data.bluelightreduction.bluelightreductionstate"
           r"\windows.data.bluelightreduction.bluelightreductionstate")
    v = reg_get(key, "Data")
    if not v or not isinstance(v[0], (bytes, bytearray)) or len(v[0]) < 19:
        return None
    return v[0][18] == 0x15


def send_keys(*vks: int):
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, 2, 0)  # KEYEVENTF_KEYUP


def open_start_menu():
    send_keys(VK_LWIN)


def open_notification_center():
    send_keys(VK_LWIN, VK_N)


# ------------------------------------------------------------------ güç
def lock_screen():
    user32.LockWorkStation()


def sleep():
    powrprof.SetSuspendState(0, 0, 0)


def shutdown(kind: str):
    flag = {"restart": "/r", "shutdown": "/s", "logoff": "/l"}[kind]
    cmd = ["shutdown", flag] + ([] if kind == "logoff" else ["/t", "0"])
    subprocess.Popen(cmd, creationflags=CREATE_NO_WINDOW)


def restart_explorer():
    subprocess.run(["taskkill", "/f", "/im", "explorer.exe"], creationflags=CREATE_NO_WINDOW,
                   capture_output=True)
    subprocess.Popen([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "explorer.exe")])


# ------------------------------------------------------------------ pil / ağ / parlaklık
class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


def battery() -> tuple[int, bool] | None:
    """(yüzde, şarjda mı) — pil yoksa None."""
    s = _SYSTEM_POWER_STATUS()
    if not kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return None
    if s.BatteryFlag & 128 or s.BatteryFlag == 255 or s.BatteryLifePercent == 255:
        return None
    return int(s.BatteryLifePercent), s.ACLineStatus == 1


def _run(cmd: list[str], timeout: int = 8) -> str:
    try:
        cp = f"cp{kernel32.GetOEMCP()}"
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
        return r.stdout.decode(cp, errors="replace")
    except Exception:
        return ""


def wifi_ssid() -> str | None:
    for line in _run(["netsh", "wlan", "show", "interfaces"]).splitlines():
        s = line.strip()
        if s.lower().startswith("ssid") and ":" in s:
            val = s.split(":", 1)[1].strip()
            return val or None
    return None


def _ps(command: str) -> str:
    return _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command])


def get_brightness() -> int | None:
    out = _ps("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness "
              "-ErrorAction Stop | Select-Object -First 1).CurrentBrightness").strip()
    return int(out) if out.isdigit() else None


def set_brightness(value: int):
    _ps("Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop | "
        f"Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=0; Brightness={int(value)}}} | Out-Null")


# ------------------------------------------------------------------ ses (Core Audio, saf ctypes COM)
class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def parse(cls, s: str) -> "_GUID":
        g = cls()
        ole32.CLSIDFromString(ctypes.c_wchar_p(s), ctypes.byref(g))
        return g


_CLSID_MMDeviceEnumerator = _GUID.parse("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
_IID_IMMDeviceEnumerator = _GUID.parse("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
_IID_IAudioEndpointVolume = _GUID.parse("{5CDF2C82-841E-4546-9722-0CF74078229A}")


def _com(obj: ctypes.c_void_p, index: int, argtypes, *args):
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)(vtbl[index])
    return fn(obj, *args)


def _release(obj: ctypes.c_void_p):
    if obj:
        vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])(obj)


class Volume:
    """Varsayılan hoparlörün ana ses seviyesi (0.0–1.0)."""

    def __init__(self):
        ole32.CoInitializeEx(None, 2)
        enum = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(ctypes.byref(_CLSID_MMDeviceEnumerator), None, 23,
                                    ctypes.byref(_IID_IMMDeviceEnumerator), ctypes.byref(enum))
        if hr != 0 or not enum:
            raise OSError(f"MMDeviceEnumerator oluşturulamadı ({hr:#x})")
        dev = ctypes.c_void_p()
        try:
            _com(enum, 4, (ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)), 0, 1, ctypes.byref(dev))
            vol = ctypes.c_void_p()
            _com(dev, 3, (ctypes.POINTER(_GUID), wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)),
                 ctypes.byref(_IID_IAudioEndpointVolume), 23, None, ctypes.byref(vol))
            self._v = vol
        finally:
            _release(dev)
            _release(enum)

    def get(self) -> float:
        f = ctypes.c_float()
        _com(self._v, 9, (ctypes.POINTER(ctypes.c_float),), ctypes.byref(f))
        return f.value

    def set(self, level: float):
        _com(self._v, 7, (ctypes.c_float, ctypes.c_void_p), max(0.0, min(1.0, float(level))), None)

    def muted(self) -> bool:
        b = wintypes.BOOL()
        _com(self._v, 15, (ctypes.POINTER(wintypes.BOOL),), ctypes.byref(b))
        return bool(b.value)

    def set_muted(self, on: bool):
        _com(self._v, 14, (wintypes.BOOL, ctypes.c_void_p), int(on), None)

    def close(self):
        _release(self._v)
        self._v = None


# ------------------------------------------------------------------ Windows ile başlat
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def startup_enabled(name: str) -> bool:
    return reg_get(RUN_KEY, name) is not None


def set_startup(name: str, command: str | None):
    if command:
        reg_set(RUN_KEY, name, command, winreg.REG_SZ)
    else:
        reg_delete(RUN_KEY, name)


# ------------------------------------------------------------------ klasik Windows öğeleri
def taskbar_hwnds() -> list:
    out = []
    h = user32.FindWindowW("Shell_TrayWnd", None)
    if h:
        out.append(h)
    h2 = None
    while True:
        h2 = user32.FindWindowExW(None, h2, "Shell_SecondaryTrayWnd", None)
        if not h2:
            break
        out.append(h2)
    return out


def taskbar_shown() -> bool:
    return any(user32.IsWindowVisible(h) for h in taskbar_hwnds())


def show_taskbar(show: bool):
    """Görev çubuğunu gizler/gösterir. Bu kalıcı değildir: Dosya Gezgini yeniden
    başlayınca görev çubuğu kendiliğinden geri gelir."""
    for h in taskbar_hwnds():
        user32.ShowWindow(h, 5 if show else 0)


def _desktop_defview():
    progman = user32.FindWindowW("Progman", None)
    dv = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None) if progman else None
    if not dv:
        w = None
        while True:
            w = user32.FindWindowExW(None, w, "WorkerW", None)
            if not w:
                break
            dv = user32.FindWindowExW(w, None, "SHELLDLL_DefView", None)
            if dv:
                break
    return dv


def desktop_icons_visible() -> bool:
    dv = _desktop_defview()
    if not dv:
        return True
    lv = user32.FindWindowExW(dv, None, "SysListView32", None)
    return bool(lv) and bool(user32.IsWindowVisible(lv))


def set_desktop_icons(visible: bool):
    """Masaüstü > Görünüm > 'Masaüstü simgelerini göster' ile aynı işi yapar."""
    if desktop_icons_visible() != visible:
        dv = _desktop_defview()
        if dv:
            user32.SendMessageW(dv, 0x0111, 0x7402, 0)  # WM_COMMAND, simgeleri aç/kapa


def place_below(hwnd: int, above_hwnd: int):
    """hwnd penceresini above_hwnd'nin hemen altına (z-sırası) yerleştirir."""
    user32.SetWindowPos(HWND(hwnd), HWND(above_hwnd), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)


_WINEVENTPROC = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, HWND, wintypes.LONG, wintypes.LONG,
                                   wintypes.DWORD, wintypes.DWORD)
user32.SetWinEventHook.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE, _WINEVENTPROC,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
user32.SetWinEventHook.restype = wintypes.HANDLE
user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]


class TaskbarGuard:
    """Görev çubuğu yeniden göründüğü anda (EVENT_OBJECT_SHOW) onu tekrar gizler."""

    def __init__(self):
        self._hook = None
        self._proc = None

    def start(self):
        if self._hook:
            return
        tray = user32.FindWindowW("Shell_TrayWnd", None)
        if not tray:
            return
        pid = window_pid(tray)

        def on_show(_hook, _event, hwnd, id_object, _child, _thread, _time):
            if id_object == 0 and hwnd and class_name(hwnd) in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                user32.ShowWindow(hwnd, 0)

        self._proc = _WINEVENTPROC(on_show)
        self._hook = user32.SetWinEventHook(0x8002, 0x8002, None, self._proc, pid, 0, 0)  # EVENT_OBJECT_SHOW

    def stop(self):
        if self._hook:
            user32.UnhookWinEvent(self._hook)
        self._hook = None
        self._proc = None
