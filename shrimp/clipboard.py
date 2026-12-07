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
    """Press C while the user holds Ctrl (Ctrl+D / Ctrl+Alt+D). Ctrl is pressed too if it is not down.
    Alt / Shift of the hotkey are let go first: with Alt still down the game got Ctrl+Alt+C, which on many keyboard
    layouts is AltGr+C (a typed character, no copy): Ctrl+Alt+D found no item."""
    events = [("up", vk) for vk in (winutil.VK_MENU, winutil.VK_SHIFT) if winutil.key_down(vk)]
    press_ctrl = not winutil.key_down(winutil.VK_CONTROL)
    if press_ctrl:
        events.append(("down", winutil.VK_CONTROL))
    events += [("down", VK_C), ("up", VK_C)]
    if press_ctrl:
        events.append(("up", winutil.VK_CONTROL))
    return winutil.send_keys(*events)


VK_RETURN, VK_A, VK_V = 0x0D, 0x41, 0x56


def chat_command(command, *, in_front=None, get=None, put=None, keys=None, held=None, sleep=time.sleep) -> bool:
    """Type a chat command into the game (F5 = /hideout): open chat, replace whatever is typed there
    with the command (pasted, so keyboard layouts do not matter), send it, then put the user's clipboard back.
    Does nothing unless the game window is in front - the keys must never land in another program."""
    in_front = in_front or winutil.game_in_front
    get, put = get or get_text, put or set_text
    keys, held = keys or winutil.send_keys, held or winutil.key_down
    if not in_front():
        return False
    old = get()
    if not put(command):
        return False
    ctrl = winutil.VK_CONTROL
    lift = [("up", vk) for vk in (winutil.VK_MENU, winutil.VK_SHIFT, ctrl) if held(vk)]   # keys of the hotkey itself
    ok = keys(*lift, ("down", VK_RETURN), ("up", VK_RETURN),
              ("down", ctrl), ("down", VK_A), ("up", VK_A), ("down", VK_V), ("up", VK_V), ("up", ctrl),
              ("down", VK_RETURN), ("up", VK_RETURN))
    sleep(0.12)                                     # let the game read the clipboard before restoring it
    if old is not None:
        put(old)
    return bool(ok)


class Backend:
    """Real Windows clipboard; tests substitute a fake with the same four methods."""
    sequence = staticmethod(sequence)
    get_text = staticmethod(get_text)
    send_copy = staticmethod(send_copy)
    sleep = staticmethod(time.sleep)


def looks_like_item(text) -> bool:
    return bool(text) and ("Rarity:" in text or "Item Class:" in text)


def grab_item_text(timeout: float = 1.2, backend=None):
    """Copy the hovered item and return its text, or None if the game did not answer.
    Exactly ONE Ctrl+C and one clipboard read per hotkey press: GGG's third-party policy allows one game action and one
    clipboard read per manual key press, so a swallowed copy is reported (press again), never retried by itself."""
    b = backend or Backend
    before = b.sequence()
    b.send_copy()
    deadline = time.time() + timeout
    while time.time() < deadline:
        b.sleep(0.015)
        if b.sequence() != before:              # the sequence number says the clipboard changed; read it once
            text = b.get_text()
            if text and not looks_like_item(text):
                log.info("clipboard changed but is not item text")
            return text or None
    log.info("no clipboard change after Ctrl+C")
    return None
