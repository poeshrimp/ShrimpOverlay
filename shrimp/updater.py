"""Self-update from GitHub Releases.

How it works
  * A release on https://github.com/<GITHUB_REPO>/releases carries `ShrimpOverlay-Setup-<version>.exe` and a
    `.sha256` file next to it (the release workflow in .github/workflows builds and uploads both).
  * `find_update` asks the GitHub API for the latest release (at every start and every few hours), compares versions and
    picks those two files.
  * `download` fetches the installer over HTTPS from github.com only, and refuses it unless its SHA-256 matches.
  * `run_installer` starts the installer silently a couple of seconds after the app has quit; the installer replaces the files
    and starts the app again.
  * An update found by the check at start-up installs itself (`cfg["auto_install_updates"]`, on by default) - the tool was just
    opened, so a restart costs nothing. Updates found later, mid-session, only show "Update x.y.z" and wait for a click.
Your settings, history and caches live in %LOCALAPPDATA%\\ShrimpOverlay-POE1 and are never touched by an update.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import requests

from .config import GITHUB_REPO, TMP, VERSION, log, save_config

API = "https://api.github.com/repos/{repo}/releases/latest"
ALLOWED_HOSTS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
INSTALLER_RE = re.compile(r"^ShrimpOverlay-Setup-(\d+\.\d+\.\d+)\.exe$")
MAX_BYTES = 400 * 1024 * 1024
CHECK_EVERY = 20 * 3600                  # seconds between automatic checks
UPDATE_DIR = os.path.join(TMP, "updates")


class UpdateError(Exception):
    pass


@dataclass
class UpdateInfo:
    version: str
    tag: str
    url: str                  # installer download
    sha256: str
    size: int
    notes: str
    page: str                 # the release page


def parse_version(text):
    """'v1.2.0' -> (1, 2, 0); None if it is not a plain x.y.z version."""
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", (text or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def is_newer(candidate, current) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    return bool(a and b and a > b)


def trusted_url(url) -> bool:
    u = urlparse(url or "")
    host = (u.hostname or "").lower()
    return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


def _headers():
    return {"User-Agent": f"ShrimpOverlay/{VERSION}", "Accept": "application/vnd.github+json"}


def _sha_from_text(text):
    m = re.search(r"\b([0-9a-fA-F]{64})\b", text or "")
    return m.group(1).lower() if m else None


def find_update(current=VERSION, repo=GITHUB_REPO, session=None, timeout=12):
    """The newest release if it is newer than `current` and has a verifiable installer, else None.
    Raises UpdateError when GitHub cannot be reached or the release is malformed."""
    http = session or requests
    try:
        r = http.get(API.format(repo=repo), headers=_headers(), timeout=timeout)
    except requests.RequestException as exc:
        raise UpdateError(f"could not reach GitHub ({exc.__class__.__name__})") from exc
    if r.status_code == 404:                              # no release published yet
        return None
    if r.status_code != 200:
        raise UpdateError(f"GitHub answered {r.status_code}")
    rel = r.json()
    tag = rel.get("tag_name") or ""
    if rel.get("draft") or rel.get("prerelease") or not is_newer(tag, current):
        return None
    ver = ".".join(str(x) for x in parse_version(tag))
    assets = {a.get("name", ""): a for a in rel.get("assets", [])}
    name = f"ShrimpOverlay-Setup-{ver}.exe"
    asset = assets.get(name)
    if not asset:
        raise UpdateError(f"release {tag} has no {name}")
    url = asset.get("browser_download_url", "")
    if not trusted_url(url):
        raise UpdateError("the installer is not hosted on github.com - refusing it")
    sha = None
    digest = asset.get("digest") or ""
    if digest.lower().startswith("sha256:"):
        sha = _sha_from_text(digest)
    if not sha and (name + ".sha256") in assets:
        surl = assets[name + ".sha256"].get("browser_download_url", "")
        if trusted_url(surl):
            try:
                sha = _sha_from_text(http.get(surl, headers=_headers(), timeout=timeout).text)
            except requests.RequestException as exc:
                raise UpdateError("could not fetch the checksum") from exc
    if not sha:
        raise UpdateError(f"release {tag} has no checksum - refusing to install it")
    return UpdateInfo(version=ver, tag=tag, url=url, sha256=sha, size=int(asset.get("size") or 0),
                      notes=(rel.get("body") or "").strip(), page=rel.get("html_url") or "")


def download(info: UpdateInfo, dest_dir=UPDATE_DIR, progress=None, session=None, timeout=30) -> str:
    """Download the installer, verify its SHA-256 and return the path. Raises UpdateError on any doubt."""
    if not trusted_url(info.url):
        raise UpdateError("untrusted download address")
    if not INSTALLER_RE.match(os.path.basename(urlparse(info.url).path)):
        raise UpdateError("unexpected installer file name")
    os.makedirs(dest_dir, exist_ok=True)
    path = os.path.join(dest_dir, os.path.basename(urlparse(info.url).path))
    part = path + ".part"
    http = session or requests
    sha = hashlib.sha256()
    got = 0
    try:
        with http.get(info.url, headers=_headers(), stream=True, timeout=timeout) as r:
            if r.status_code != 200:
                raise UpdateError(f"download failed ({r.status_code})")
            total = int(r.headers.get("Content-Length") or info.size or 0)
            if total > MAX_BYTES:
                raise UpdateError("the installer is unexpectedly large")
            with open(part, "wb") as f:
                for chunk in r.iter_content(chunk_size=256 * 1024):
                    if not chunk:
                        continue
                    got += len(chunk)
                    if got > MAX_BYTES:
                        raise UpdateError("the installer is unexpectedly large")
                    sha.update(chunk)
                    f.write(chunk)
                    if progress and total:
                        progress(min(got / total, 1.0))
    except requests.RequestException as exc:
        _remove(part)
        raise UpdateError(f"download failed ({exc.__class__.__name__})") from exc
    except UpdateError:
        _remove(part)
        raise
    if sha.hexdigest().lower() != info.sha256.lower():
        _remove(part)
        raise UpdateError("the downloaded installer does not match its checksum - it was NOT installed")
    os.replace(part, path)
    return path


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def clean_old_downloads(keep_version=VERSION):
    """Delete installers left over from earlier updates."""
    try:
        for n in os.listdir(UPDATE_DIR):
            if not n.endswith(f"-{keep_version}.exe"):
                _remove(os.path.join(UPDATE_DIR, n))
    except OSError:
        pass


def can_self_update() -> bool:
    """Only the installed (PyInstaller) Windows build replaces itself; running from source never does."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def run_installer(path):
    """Start the installer silently after a short delay (the app is quitting meanwhile). It relaunches the app."""
    if sys.platform != "win32":
        raise UpdateError("installing updates is only supported on Windows")
    flags = 0x08000000 | 0x00000008 | 0x00000200            # no window | detached | own process group
    subprocess.Popen(installer_command(path), creationflags=flags, close_fds=True)


def installer_command(path):
    """The command line that waits ~2 s (the app is quitting) and then runs the installer silently.

    Passed to Windows as ONE string: a list would be re-quoted by Python with backslash-escaped quotes, which cmd.exe does
    not understand - the installer path then breaks as soon as the user name contains a space. `/s /c "..."` makes cmd strip
    exactly the outer pair of quotes and keep the quoted path inside intact."""
    inner = f'ping -n 3 127.0.0.1 >nul & "{path}" /SILENT /SUPPRESSMSGBOXES /CLOSEAPPLICATIONS /NORESTART /SP-'
    return f'cmd.exe /s /c "{inner}"'


class Updater:
    """Background controller used by the UI. status: idle | checking | uptodate | available | downloading | ready | error."""

    def __init__(self, cfg, on_change=None, repo=GITHUB_REPO, version=VERSION):
        self.cfg, self.on_change, self.repo, self.version = cfg, on_change, repo, version
        self.status, self.info, self.message, self.progress = "idle", None, "", 0.0
        self._lock = threading.Lock()
        self._stop = threading.Event()

    # -- state ---------------------------------------------------------------------------------------------------------
    def _set(self, status=None, message=None, info=None, progress=None):
        if status is not None:
            self.status = status
        if message is not None:
            self.message = message
        if info is not None:
            self.info = info
        if progress is not None:
            self.progress = progress
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                log.exception("update listener failed")

    def due(self) -> bool:
        return bool(self.cfg.get("auto_update_check", True)) and time.time() - float(self.cfg.get("update_last_check") or 0) > CHECK_EVERY

    # -- checking --------------------------------------------------------------------------------------------------------
    def check_async(self, manual=False):
        if self.status in ("checking", "downloading"):
            return
        threading.Thread(target=self._check, args=(manual,), daemon=True, name="update-check").start()

    def _check(self, manual):
        with self._lock:
            self._set("checking", "Checking for updates...")
            try:
                info = find_update(self.version, self.repo)
            except UpdateError as exc:
                log.info("update check: %s", exc)
                if manual:
                    self._set("error", f"Could not check: {exc}")
                else:
                    self._set("idle", "")                    # a failed background check stays quiet
                return
            finally:
                self.cfg["update_last_check"] = time.time()
                save_config(self.cfg)
            if info:
                log.info("update available: %s", info.tag)
                self._set("available", f"Version {info.version} is available", info)
            else:
                self._set("uptodate", f"You have the latest version ({self.version})", None)

    def start_background(self, quit_app=None, first_delay=4.0, every=6 * 3600):
        """Check right after start-up (every launch) and again every few hours.

        The start-up check installs what it finds when `auto_install_updates` is on and this is the installed build
        (`quit_app` closes the tool so the installer can replace it); later checks only announce the update."""
        def loop():
            if self._stop.wait(first_delay):
                return
            if self.cfg.get("auto_update_check", True):
                self._check(False)
                if self.should_auto_install() and quit_app is not None:
                    log.info("installing update %s automatically (found at start-up)", self.info.tag)
                    self._install(quit_app)
            while not self._stop.wait(every):
                if self.due() and self.status not in ("downloading", "ready"):
                    self._check(False)
        threading.Thread(target=loop, daemon=True, name="update-loop").start()

    def should_auto_install(self) -> bool:
        return (self.status == "available" and self.info is not None and can_self_update()
                and bool(self.cfg.get("auto_install_updates", True)))

    def stop(self):
        self._stop.set()

    # -- installing ------------------------------------------------------------------------------------------------------------
    def install_async(self, quit_app):
        """Download + verify the installer, hand over to it and quit the app (`quit_app()` is called last)."""
        if self.status != "available" or not self.info:
            return
        threading.Thread(target=self._install, args=(quit_app,), daemon=True, name="update-install").start()

    def _install(self, quit_app):
        info = self.info
        self._set("downloading", f"Downloading {info.version}...", progress=0.0)
        try:
            path = download(info, progress=lambda f: self._set(progress=f, message=f"Downloading {info.version} - {int(f * 100)}%"))
            if not can_self_update():
                self._set("ready", f"Downloaded to {path}. Run it to update (updating in place only works in the installed app).")
                return
            self._set("ready", "Installing - the app restarts in a moment...")
            run_installer(path)
        except UpdateError as exc:
            log.warning("update failed: %s", exc)
            self._set("error", str(exc))
            self.status = "available"                    # let the user try again
            return
        quit_app()
