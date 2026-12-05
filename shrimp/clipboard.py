"""Item text from the game via the clipboard (the game copies the hovered item on Ctrl+C).

Flow: remember the clipboard sequence number -> inject Ctrl+C into the game (the overlay never
takes focus, so the game still has it) -> wait for the clipboard to change -> read the text.
"""
from __future__ import annotations

import ctypes
import sys
import time

from . import winutil
from .config import log

IS_WIN = sys.platform == "win32"
CF_UNICODETEXT = 13
VK_C = 0x43

if IS_WIN:
    from ctypes import wintypes as _w
    _u = ctypes.windll.user32
    _k = ctypes.windll.kernel32
    _u.OpenClipboard.argtypes = [_w.HWND]
    _u.OpenClipboard.restype = _w.BOOL
    _u.GetClipboardData.argtypes = [_w.UINT]
    _u.GetClipboardData.restype = _w.HANDLE
    _u.SetClipboardData.argtypes = [_w.UINT, _w.HANDLE]
    _u.SetClipboardData.restype = _w.HANDLE
    _u.CloseClipboard.restype = _w.BOOL
    _u.EmptyClipboard.restype = _w.BOOL
    _u.GetClipboardSequenceNumber.restype = _w.DWORD
    _k.GlobalLock.argtypes = [_w.HANDLE]
    _k.GlobalLock.restype = ctypes.c_void_p
    _k.GlobalUnlock.argtypes = [_w.HANDLE]
    _k.GlobalAlloc.argtypes = [_w.UINT, ctypes.c_size_t]
    _k.GlobalAlloc.restype = _w.HANDLE


def sequence() -> int:
    return int(_u.GetClipboardSequenceNumber()) if IS_WIN else 0


def _open(retries: int = 12) -> bool:
    for _ in range(retries):
        if _u.OpenClipboard(None):
            return True
        time.sleep(0.01)                           # another app holds it for a moment
    return False


def get_text():
    if not IS_WIN or not _open():
        return None
    try:
        h = _u.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        p = _k.GlobalLock(h)
        if not p:
            return None
        try:
            return ctypes.wstring_at(p)
        finally:
            _k.GlobalUnlock(h)
    finally:
        _u.CloseClipboard()


def set_text(text: str) -> bool:
    if not IS_WIN or not _open():
        return False
    try:
        _u.EmptyClipboard()
        data = (text + "\0").encode("utf-16-le")
        h = _k.GlobalAlloc(0x0002, len(data))          # GMEM_MOVEABLE
        p = _k.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        _k.GlobalUnlock(h)
        _u.SetClipboardData(CF_UNICODETEXT, h)
        return True
    finally:
        _u.CloseClipboard()


def send_copy() -> bool:
    """Press C while the user holds Ctrl (Ctrl+D / Ctrl+Alt+D). Ctrl is pressed too if it is not down."""
    events = []
    if not winutil.key_down(winutil.VK_CONTROL):
        events.append(("down", winutil.VK_CONTROL))
    events += [("down", VK_C), ("up", VK_C)]
    if events[0] == ("down", winutil.VK_CONTROL):
        events.append(("up", winutil.VK_CONTROL))
    return winutil.send_keys(*events)


class Backend:
    """Real Windows clipboard; tests substitute a fake with the same four methods."""
    sequence = staticmethod(sequence)
    get_text = staticmethod(get_text)
    send_copy = staticmethod(send_copy)
    sleep = staticmethod(time.sleep)


def looks_like_item(text) -> bool:
    return bool(text) and ("Rarity:" in text or "Item Class:" in text)


def grab_item_text(timeout: float = 0.6, backend=None):
    """Copy the hovered item and return its text, or None if the game did not answer.
    Tries twice: the very first Ctrl+C after the overlay appears is occasionally swallowed."""
    b = backend or Backend
    for attempt in range(2):
        before = b.sequence()
        b.send_copy()
        deadline = time.time() + timeout * (1 if attempt == 0 else 1.2)
        while time.time() < deadline:
            b.sleep(0.015)
            if b.sequence() != before:
                text = b.get_text()
                if looks_like_item(text):
                    return text
                if text:                       # changed, but not an item (user copied something else)
                    log.info("clipboard changed but is not item text")
                    return text
        log.info("no clipboard change after Ctrl+C (attempt %d)", attempt + 1)
    return None
