"""Imported first by every test: point the app's data folder (%LOCALAPPDATA%) at a fresh temp dir.

shrimp.config derives its data folder from LOCALAPPDATA at import time. On Windows that variable always exists, so a
`setdefault` does nothing and tests would write history / config / logs into the user's real Shrimp Overlay folder."""
import os
import tempfile

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="shrimp-test-")

import sys  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # some tests add it after this
from shrimp import winutil  # noqa: E402  (after LOCALAPPDATA: config reads it at import)

_real_display_scale = winutil.display_scale         # kept for a test of the real call
winutil.display_scale = lambda: 1.0                  # layouts measured in pixels: the same on a 4K dev machine
