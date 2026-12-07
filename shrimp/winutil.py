"""Windows-only helpers, written so importing on other platforms is harmless.

  * DPI awareness - Tk, the cursor position and monitor rectangles must agree on a scaled display.
  * WS_EX_NOACTIVATE - the overlay must never take keyboard focus from the game, or the game's
    Ctrl+C (which the price check injects) would go to the overlay instead.
  * SendInput / key state - inject Ctrl+C into the game, read whether Ctrl / Alt are held.
  * GetAsyncKeyState hotkey poller - the hotkey path. It is not in the input path, so the game never waits for us
    (a low-level keyboard hook makes every key wait for Python; it is only installed to block the check key).
"""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time

from .config import log

IS_WIN = sys.platform == "win32"
_user32 = ctypes.windll.user32 if IS_WIN else None


def enable_dpi_awareness() -> str:
    if not IS_WIN:
        return "n/a"
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)      # per-monitor
        return "per-monitor"
    except Exception:
        try:
            _user32.SetProcessDPIAware()
            return "system"
        except Exception:
            return "unaware"


def display_scale() -> float:
    """Windows' display scale (Settings > Display: 150% on most 4K screens) -> 1.5. The app is DPI-aware, so
    Windows does not enlarge it: without this, text stayed at the 100% size on a 4K screen. 1.0 off Windows."""
    if not IS_WIN:
        return 1.0
    dpi = 0
    try:
        dpi = int(_user32.GetDpiForSystem())                    # Windows 10 1607+
    except Exception:
        try:
            hdc = _user32.GetDC(0)
            dpi = int(ctypes.windll.gdi32.GetDeviceCaps(hdc, 88))   # LOGPIXELSX
            _user32.ReleaseDC(0, hdc)
        except Exception:
            dpi = 0
    return min(max(dpi / 96.0, 1.0), 4.0) if dpi > 0 else 1.0


_mutex_handle = None


def single_instance(name="ShrimpOverlayPOE1", wait: float = 0.0) -> bool:
    """True if this is the only running copy. The named mutex is also what the installer looks for (AppMutex) to
    know that the app has to be closed before an update replaces its files. `wait`: seconds to keep trying while
    another copy is still quitting (a restart)."""
    global _mutex_handle
    if not IS_WIN:
        return True
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        end = time.time() + wait
        while True:
            _mutex_handle = k.CreateMutexW(None, False, name)
            if ctypes.get_last_error() != 183:                                  # 183 = ERROR_ALREADY_EXISTS
                return True
            k.CloseHandle(_mutex_handle)                                        # our handle would keep it alive
            _mutex_handle = None
            if time.time() >= end:
                return False
            time.sleep(0.25)
    except Exception:
        return True


def restart_command(argv0=None, frozen=None, executable=None) -> list:
    """How to start this program again: the exe when installed, else python + the script."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    executable = executable or sys.executable
    if frozen:
        return [executable, "--restarted"]
    return [executable, os.path.abspath(argv0 or sys.argv[0]), "--restarted"]


def lower_priority():
    """Run below normal priority so the overlay can never compete with the game."""
    if not IS_WIN:
        return
    try:
        k = ctypes.windll.kernel32
        k.SetPriorityClass(k.GetCurrentProcess(), 0x00004000)       # BELOW_NORMAL_PRIORITY_CLASS
    except Exception:
        pass


def is_admin() -> bool:
    if not IS_WIN:
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def cursor_pos():
    if not IS_WIN:
        return 0, 0
    pt = _POINT()
    _user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def left_button_down() -> bool:
    return bool(IS_WIN and (_user32.GetAsyncKeyState(0x01) & 0x8000))


# -- window styles -----------------------------------------------------------
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080


def _top_hwnd(widget):
    hwnd = widget.winfo_id()
    parent = _user32.GetParent(hwnd)
    return parent or hwnd


def set_noactivate(widget, on: bool = True, toolwindow: bool = True) -> bool:
    """Toggle 'never steal focus' on a Tk toplevel (overrideredirect windows too)."""
    if not IS_WIN:
        return False
    try:
        hwnd = _top_hwnd(widget)
        style = _user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if on:
            style |= WS_EX_NOACTIVATE | (WS_EX_TOOLWINDOW if toolwindow else 0)
        else:
            style &= ~WS_EX_NOACTIVATE
        _user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
        return True
    except Exception as exc:
        log.debug("set_noactivate failed: %s", exc)
        return False


_ICONS = []                                   # HICONs kept alive for the process' lifetime


def refresh_shell_icon(path) -> bool:
    """Tell Explorer the file's icon changed (an update keeps the exe's path, so the shell's icon cache - taskbar,
    tray grouping, Explorer - can keep showing an old picture)."""
    if not IS_WIN or not path:
        return False
    try:
        sh = ctypes.windll.shell32
        sh.SHChangeNotify.argtypes = [ctypes.c_long, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        buf = ctypes.create_unicode_buffer(os.path.abspath(path))
        sh.SHChangeNotify(0x00002000, 0x0005, ctypes.cast(buf, ctypes.c_void_p), None)   # UPDATEITEM, PATHW
        sh.SHChangeNotify(0x08000000, 0x0000, None, None)                                # ASSOCCHANGED
        return True
    except Exception as exc:
        log.debug("icon refresh failed: %s", exc)
        return False


def set_window_icon(widget, ico_path) -> bool:
    """Put the .ico on a Tk toplevel's real window and its window class (big + small): the taskbar button and Task
    Manager take the icon from there; Tk's own iconphoto does not reach an overrideredirect window's frame."""
    if not IS_WIN or not ico_path:
        return False
    try:
        u = _user32
        u.LoadImageW.restype = ctypes.c_void_p
        u.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_uint]
        u.SendMessageW.restype = ctypes.c_void_p
        u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        setcls = getattr(u, "SetClassLongPtrW", None) or u.SetClassLongW
        setcls.restype = ctypes.c_void_p
        setcls.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        IMAGE_ICON, LR_LOADFROMFILE, WM_SETICON = 1, 0x10, 0x0080
        big = u.LoadImageW(None, ico_path, IMAGE_ICON, u.GetSystemMetrics(11), u.GetSystemMetrics(12),
                           LR_LOADFROMFILE)
        small = u.LoadImageW(None, ico_path, IMAGE_ICON, u.GetSystemMetrics(49), u.GetSystemMetrics(50),
                             LR_LOADFROMFILE)
        if not big and not small:
            return False
        _ICONS.extend(h for h in (big, small) if h)
        hwnd = ctypes.c_void_p(_top_hwnd(widget))
        for kind, h in ((1, big or small), (0, small or big)):            # ICON_BIG, ICON_SMALL
            u.SendMessageW(hwnd, WM_SETICON, ctypes.c_void_p(kind), ctypes.c_void_p(h))
        setcls(hwnd, -14, ctypes.c_void_p(big or small))                  # GCLP_HICON
        setcls(hwnd, -34, ctypes.c_void_p(small or big))                  # GCLP_HICONSM
        return True
    except Exception as exc:
        log.debug("set_window_icon failed: %s", exc)
        return False


def focus_window(widget):
    """Give a Tk window real keyboard focus (used while typing in a search box)."""
    if not IS_WIN:
        return
    try:
        _user32.SetForegroundWindow(_top_hwnd(widget))
    except Exception:
        pass


def foreground_rect():
    """(left, top, right, bottom) of the foreground window, or None."""
    if not IS_WIN:
        return None
    try:
        class RECT(ctypes.Structure):
            _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                        ("r", ctypes.c_long), ("b", ctypes.c_long)]
        hwnd = _user32.GetForegroundWindow()
        rc = RECT()
        if hwnd and _user32.GetWindowRect(hwnd, ctypes.byref(rc)):
            return rc.l, rc.t, rc.r, rc.b
    except Exception:
        pass
    return None


# -- hotkeys -----------------------------------------------------------------
_VK = {"esc": 0x1B, "escape": 0x1B, "space": 0x20, "enter": 0x0D, "return": 0x0D,
       "tab": 0x09, "backspace": 0x08, "delete": 0x2E, "insert": 0x2D,
       "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
       "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
       "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, ";": 0xBA,
       "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF, "\\": 0xDC,
       "page up": 0x21, "page down": 0x22, "caps lock": 0x14, "capslock": 0x14, "scroll lock": 0x91,
       "print screen": 0x2C, "pause": 0x13, "menu": 0x5D, "num lock": 0x90, "decimal": 0x6E,
       "num *": 0x6A, "num +": 0x6B, "num -": 0x6D, "num .": 0x6E, "num /": 0x6F}
_VK.update({f"num {i}": 0x60 + i for i in range(10)})
_VK.update({f"numpad{i}": 0x60 + i for i in range(10)})
_VK.update({f"numpad {i}": 0x60 + i for i in range(10)})
_MODS = {"ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12}


def parse_hotkey(spec: str):
    """'ctrl+shift+q' -> (frozenset({'ctrl','shift'}), vk) or None if unparseable."""
    parts = [p.strip().lower() for p in (spec or "").split("+") if p.strip()]
    if not parts:
        return None
    mods = set()
    key = None
    for p in parts:
        if p in _MODS:
            mods.add("ctrl" if p == "control" else p)
        else:
            key = p
    if key is None:
        return None
    if key in _VK:
        vk = _VK[key]
    elif len(key) >= 2 and key[0] == "f" and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        vk = 0x70 + int(key[1:]) - 1
    elif len(key) == 1 and key.isalnum():
        vk = ord(key.upper())
    else:
        return None
    return frozenset(mods), vk


class HotkeyPoller(threading.Thread):
    """Edge-triggered GetAsyncKeyState poller (~80 Hz, negligible CPU)."""

    def __init__(self):
        super().__init__(daemon=True, name="hotkey-poller")
        self._bindings = {}      # name -> (mods, vk, callback)
        self._prev = {}
        self._latched = set()    # main keys of a hotkey that fired, until that key is let go
        self._lock = threading.Lock()
        self.last_seen = None    # (label, timestamp) of the last non-modifier key
        self._halt = False

    def set_bindings(self, mapping):
        """mapping: {name: (spec, callback)}"""
        new = {}
        for name, (spec, cb) in mapping.items():
            parsed = parse_hotkey(spec)
            if parsed:
                new[name] = (parsed[0], parsed[1], cb)
        with self._lock:
            self._bindings = new
            self._prev = {}

    def step(self, down_mods, key_down):
        """One poll: -> [(name, callback)] of the hotkeys pressed just now. A fired hotkey's key stays taken until
        it is let go: Ctrl+Alt+D lets Alt go itself to copy the item (clipboard.send_copy), and the still-held
        Ctrl+D must not then count as a second, ordinary check."""
        with self._lock:
            items = list(self._bindings.items())
        self._latched = {vk for vk in self._latched if key_down(vk)}
        fired = []
        for name, (mods, vk, cb) in items:
            pressed = key_down(vk) and down_mods == set(mods)
            was = self._prev.get(name, False)
            self._prev[name] = pressed
            if pressed and not was and vk not in self._latched:
                self._latched.add(vk)
                fired.append((name, cb))
        return fired

    def stop(self):
        self._halt = True

    def run(self):
        if not IS_WIN:
            return
        gas = _user32.GetAsyncKeyState
        scan = [(0x70 + i, f"F{i + 1}") for i in range(12)] + [(0x1B, "Esc")]
        while not self._halt:
            try:
                down_mods = {m for m, vk in (("ctrl", 0x11), ("shift", 0x10), ("alt", 0x12))
                             if gas(vk) & 0x8000}
                for vk, label in scan:
                    if gas(vk) & 0x8000:
                        self.last_seen = (label, time.time())
                for name, cb in self.step(down_mods, lambda vk: bool(gas(vk) & 0x8000)):
                    try:
                        cb()
                    except Exception as exc:
                        log.warning("hotkey %s failed: %s", name, exc)
            except Exception as exc:
                log.debug("poller error: %s", exc)
            time.sleep(0.0125)


class Debounce:
    """Drop duplicate triggers (with the check key blocked, the keyboard hook and the poller both fire)."""

    def __init__(self, gap: float = 0.45):
        self.gap = gap
        self._t = {}
        self._lock = threading.Lock()

    def ok(self, name: str) -> bool:
        now = time.time()
        with self._lock:
            if now - self._t.get(name, 0.0) < self.gap:
                return False
            self._t[name] = now
            return True


# -- keyboard / monitors (clipboard price check) ---------------------------------------------------------------------
VK_CONTROL, VK_MENU, VK_SHIFT = 0x11, 0x12, 0x10
VK_LBUTTON, VK_RBUTTON = 0x01, 0x02


def key_down(vk: int) -> bool:
    return bool(IS_WIN and (_user32.GetAsyncKeyState(vk) & 0x8000))


KB_HOOK = False      # True while the `keyboard` library's low-level hook is installed (only to block the check key)
BLOCKABLE = ("check", "check_locked")


def hooked_hotkeys(cfg, names):
    """Which hotkeys get the `keyboard` library's hook: only the check keys, and only when they are to be blocked
    from the game. Every other hotkey is read by the poller (no hook: the game's keys never wait for us)."""
    return [n for n in names if n in BLOCKABLE] if cfg.get("suppress_check_key") else []


def ctrl_held() -> bool:
    """Is Ctrl really held? Windows' async key state can stay "down" after a keyboard hook swallowed the key-up
    (the `keyboard` library does this with suppressed hotkeys) - then a transient window would never close. When the
    `keyboard` hook runs, its own record of key events must agree. Without the hook it is not asked: its is_pressed()
    would install the hook, and a hook makes every key in the game wait for Python."""
    if not key_down(VK_CONTROL):
        return False
    if not KB_HOOK:
        return True
    try:
        import keyboard
        return bool(keyboard.is_pressed("ctrl"))
    except Exception:
        return True


if IS_WIN:
    from ctypes import wintypes as _wt

    class _KBD(ctypes.Structure):
        _fields_ = [("wVk", _wt.WORD), ("wScan", _wt.WORD), ("dwFlags", _wt.DWORD), ("time", _wt.DWORD),
                    ("dwExtraInfo", ctypes.c_size_t)]

    class _MOU(ctypes.Structure):
        _fields_ = [("dx", _wt.LONG), ("dy", _wt.LONG), ("mouseData", _wt.DWORD), ("dwFlags", _wt.DWORD),
                    ("time", _wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class _HW(ctypes.Structure):
        _fields_ = [("uMsg", _wt.DWORD), ("wParamL", _wt.WORD), ("wParamH", _wt.WORD)]

    class _IU(ctypes.Union):
        _fields_ = [("ki", _KBD), ("mi", _MOU), ("hi", _HW)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", _wt.DWORD), ("u", _IU)]


def send_keys(*events):
    """events: ('down'|'up', vk). Injects real keyboard events (the game sees Ctrl+C)."""
    if not IS_WIN:
        return False
    arr = (_INPUT * len(events))()
    for i, (kind, vk) in enumerate(events):
        scan = _user32.MapVirtualKeyW(vk, 0)
        arr[i].type = 1
        arr[i].u.ki = _KBD(vk, scan, 0x0002 if kind == "up" else 0, 0, 0)
    return _user32.SendInput(len(events), ctypes.byref(arr), ctypes.sizeof(_INPUT)) == len(events)


class _MONINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", ctypes.c_long * 4), ("rcWork", ctypes.c_long * 4),
                ("dwFlags", ctypes.c_ulong)]


def monitor_rect(x: int, y: int):
    """Work area {left, top, width, height} of the monitor containing (x, y), or None."""
    if not IS_WIN:
        return None
    try:
        class PT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        _user32.MonitorFromPoint.restype = ctypes.c_void_p
        h = _user32.MonitorFromPoint(PT(int(x), int(y)), 2)            # MONITOR_DEFAULTTONEAREST
        info = _MONINFO()
        info.cbSize = ctypes.sizeof(_MONINFO)
        _user32.GetMonitorInfoW(ctypes.c_void_p(h), ctypes.byref(info))
        l, t, r, b = info.rcWork
        return {"left": l, "top": t, "width": r - l, "height": b - t}
    except Exception:
        return None


def foreground_window():
    """Handle of the focused window (0 if unknown)."""
    if not IS_WIN:
        return 0
    try:
        _user32.GetForegroundWindow.restype = ctypes.c_void_p
        return int(_user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


def window_title(hwnd) -> str:
    if not (IS_WIN and hwnd):
        return ""
    try:
        buf = ctypes.create_unicode_buffer(256)
        _user32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 256)
        return buf.value
    except Exception:
        return ""


def game_in_front() -> bool:
    """Is the Path of Exile window focused? (Its title is exactly "Path of Exile".)"""
    return window_title(foreground_window()).strip() == "Path of Exile"


def game_exe():
    """Full path of the running Path of Exile executable (found by its window), or None."""
    if not IS_WIN:
        return None
    try:
        _user32.FindWindowW.restype = ctypes.c_void_p
        hwnd = _user32.FindWindowW(None, "Path of Exile")
        if not hwnd:
            return None
        pid = ctypes.c_ulong()
        _user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = ctypes.c_void_p
        h = k32.OpenProcess(0x1000, False, pid.value)           # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return None
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = ctypes.c_ulong(1024)
            if k32.QueryFullProcessImageNameW(ctypes.c_void_p(h), 0, buf, ctypes.byref(size)):
                return buf.value or None
        finally:
            k32.CloseHandle(ctypes.c_void_p(h))
    except Exception as exc:
        log.debug("game_exe failed: %s", exc)
    return None


# -- frosted glass (Windows 10 1803+ and Windows 11) ---------------------------------------------------------------
# SetWindowCompositionAttribute with an accent policy makes DWM blur whatever is behind the window and lay a tint over
# it; pure-black pixels the window draws then show that frosted backdrop, lighter colours sit on top like brighter glass.
# The window keeps normal hit-testing (unlike a colour key). Windows 11 gets plain blur-behind: its acrylic accent
# lags while a window is dragged. Off when the user switched off Windows' "Transparency effects".
ACCENT_BLURBEHIND, ACCENT_ACRYLIC = 3, 4


def windows_build() -> int:
    if not IS_WIN:
        return 0
    try:
        return int(sys.getwindowsversion().build)
    except Exception:
        return 0


def transparency_enabled() -> bool:
    if not IS_WIN:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return bool(winreg.QueryValueEx(k, "EnableTransparency")[0])
    except OSError:
        return True                                   # no value: Windows' default is on


def glass_supported(build=None, transparency=None) -> bool:
    build = windows_build() if build is None else build
    transparency = transparency_enabled() if transparency is None else transparency
    return build >= 17134 and transparency


def accent_for(build) -> int:
    return ACCENT_BLURBEHIND if build >= 22000 else ACCENT_ACRYLIC


def enable_glass(widget, tint=0xC80B0908, accent=None) -> bool:
    """Frost a Tk toplevel. tint is 0xAABBGGRR (alpha = how dark the glass is). False when not possible.
    accent: force ACCENT_BLURBEHIND / ACCENT_ACRYLIC (default: the one for this Windows, accent_for)."""
    if not IS_WIN:
        return False
    try:
        class ACCENT(ctypes.Structure):
            _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                        ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]

        class WCAD(ctypes.Structure):
            _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p), ("SizeOfData", ctypes.c_size_t)]
        accent = ACCENT(accent if accent is not None else accent_for(windows_build()), 2, tint & 0xFFFFFFFF, 0)
        data = WCAD(19, ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p), ctypes.sizeof(accent))   # WCA_ACCENT_POLICY
        ok = bool(_user32.SetWindowCompositionAttribute(ctypes.c_void_p(_top_hwnd(widget)), ctypes.byref(data)))
        round_corners(widget)
        return ok
    except Exception as exc:
        log.debug("enable_glass failed: %s", exc)
        return False


def drag_glass(widget, tint, moving) -> bool:
    """Windows 10's acrylic glass trails behind the cursor while its window moves (a known DWM issue; Windows 11
    gets plain blur anyway): plain blur while dragging, acrylic back on release. False when nothing changes."""
    if not IS_WIN or accent_for(windows_build()) != ACCENT_ACRYLIC:
        return False
    return enable_glass(widget, tint, ACCENT_BLURBEHIND if moving else ACCENT_ACRYLIC)


def round_corners(widget) -> bool:
    """Windows 11 draws the window with rounded corners (DWMWA_WINDOW_CORNER_PREFERENCE); a no-op elsewhere."""
    if not IS_WIN or windows_build() < 22000:
        return False
    try:
        pref = ctypes.c_int(2)                                        # DWMWCP_ROUND
        return ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(_top_hwnd(widget)), 33,
                                                          ctypes.byref(pref), ctypes.sizeof(pref)) == 0
    except Exception:
        return False


def restore_foreground(hwnd) -> None:
    """Hand keyboard focus back to the game after the user typed into the overlay."""
    if not (IS_WIN and hwnd):
        return
    try:
        _user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
    except Exception:
        pass


def documents_dir():
    """The user's Documents folder (follows a OneDrive / moved Documents folder on Windows), or None."""
    if not IS_WIN:
        return None
    try:
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:       # CSIDL_PERSONAL
            return buf.value or None
    except Exception:
        pass
    return None
