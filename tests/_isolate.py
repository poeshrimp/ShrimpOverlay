"""Imported first by every test: point the app's data folder (%LOCALAPPDATA%) at a fresh temp dir.

shrimp.config derives its data folder from LOCALAPPDATA at import time. On Windows that variable always exists, so a
`setdefault` does nothing and tests would write history / config / logs into the user's real Shrimp Overlay folder."""
import os
import tempfile

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="shrimp-test-")
