"""Self-update: release lookup, checksum enforcement, trusted hosts, and the UI-facing state machine."""
import hashlib, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import requests
from shrimp import updater as U

GOOD_URL = "https://github.com/poeshrimp/ShrimpOverlay-POE1/releases/download/v9.9.9/ShrimpOverlay-Setup-9.9.9.exe"
PAYLOAD = b"MZ-fake-installer-bytes" * 1000
SHA = hashlib.sha256(PAYLOAD).hexdigest()


class Resp:
    def __init__(self, status=200, js=None, text="", body=b"", headers=None):
        self.status_code, self._js, self.text, self._body = status, js, text, body
        self.headers = headers or {"Content-Length": str(len(body))}

    def json(self):
        return self._js

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self._body), 8192):
            yield self._body[i:i + 8192]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Session:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, url, **kw):
        self.calls.append(url)
        r = self.routes[url] if url in self.routes else self.routes.get("*")
        if isinstance(r, Exception):
            raise r
        return r


def release(tag="v9.9.9", assets=None, **extra):
    assets = assets if assets is not None else [
        {"name": "ShrimpOverlay-Setup-9.9.9.exe", "browser_download_url": GOOD_URL, "size": len(PAYLOAD),
         "digest": "sha256:" + SHA}]
    return {"tag_name": tag, "draft": False, "prerelease": False, "assets": assets, "body": "notes here",
            "html_url": "https://github.com/poeshrimp/ShrimpOverlay-POE1/releases/tag/" + tag, **extra}


def api(rel):
    return Session({U.API.format(repo="poeshrimp/ShrimpOverlay-POE1"): Resp(200, rel)})


class Versions(unittest.TestCase):
    def test_parse_and_compare(self):
        self.assertEqual(U.parse_version("v2.3.0"), (2, 3, 0))
        self.assertIsNone(U.parse_version("2.3"))
        self.assertIsNone(U.parse_version("v2.3.0-beta"))
        self.assertTrue(U.is_newer("v2.10.0", "2.9.9"))               # numeric, not alphabetical
        self.assertFalse(U.is_newer("2.3.0", "2.3.0"))
        self.assertFalse(U.is_newer("2.2.9", "2.3.0"))
        self.assertFalse(U.is_newer("junk", "2.3.0"))

    def test_trusted_hosts_only(self):
        self.assertTrue(U.trusted_url(GOOD_URL))
        self.assertTrue(U.trusted_url("https://release-assets.githubusercontent.com/x"))
        for bad in ("http://github.com/x", "https://evilgithub.com/x", "https://github.com.evil.io/x", "ftp://github.com/x", "", None):
            self.assertFalse(U.trusted_url(bad), bad)


class FindUpdate(unittest.TestCase):
    def test_newer_release_with_digest(self):
        info = U.find_update("2.3.0", "poeshrimp/ShrimpOverlay-POE1", api(release()))
        self.assertEqual((info.version, info.sha256, info.url), ("9.9.9", SHA, GOOD_URL))
        self.assertEqual(info.notes, "notes here")

    def test_same_or_older_release_means_no_update(self):
        self.assertIsNone(U.find_update("9.9.9", "poeshrimp/ShrimpOverlay-POE1", api(release())))
        self.assertIsNone(U.find_update("10.0.0", "poeshrimp/ShrimpOverlay-POE1", api(release())))

    def test_drafts_prereleases_and_missing_releases_are_ignored(self):
        self.assertIsNone(U.find_update("2.3.0", "poeshrimp/ShrimpOverlay-POE1", api(release(prerelease=True))))
        self.assertIsNone(U.find_update("2.3.0", "poeshrimp/ShrimpOverlay-POE1", api(release(draft=True))))
        s = Session({"*": Resp(404)})
        self.assertIsNone(U.find_update("2.3.0", "poeshrimp/ShrimpOverlay-POE1", s))

    def test_checksum_can_come_from_a_sha256_asset(self):
        sha_url = GOOD_URL + ".sha256"
        rel = release(assets=[{"name": "ShrimpOverlay-Setup-9.9.9.exe", "browser_download_url": GOOD_URL, "size": 5},
                              {"name": "ShrimpOverlay-Setup-9.9.9.exe.sha256", "browser_download_url": sha_url}])
        s = api(rel)
        s.routes[sha_url] = Resp(200, text=f"{SHA}  ShrimpOverlay-Setup-9.9.9.exe\n")
        self.assertEqual(U.find_update("2.3.0", "poeshrimp/ShrimpOverlay-POE1", s).sha256, SHA)

    def test_no_checksum_means_refuse(self):
        rel = release(assets=[{"name": "ShrimpOverlay-Setup-9.9.9.exe", "browser_download_url": GOOD_URL}])
        with self.assertRaises(U.UpdateError):
            U.find_update("2.3.0", "poeshrimp/ShrimpOverlay-POE1", api(rel))

    def test_installer_on_a_foreign_host_is_refused(self):
        rel = release(assets=[{"name": "ShrimpOverlay-Setup-9.9.9.exe", "digest": "sha256:" + SHA,
                               "browser_download_url": "https://evil.example.com/ShrimpOverlay-Setup-9.9.9.exe"}])
        with self.assertRaises(U.UpdateError):
            U.find_update("2.3.0", "poeshrimp/ShrimpOverlay-POE1", api(rel))

    def test_missing_installer_asset_and_network_errors(self):
        with self.assertRaises(U.UpdateError):
            U.find_update("2.3.0", "poeshrimp/ShrimpOverlay-POE1", api(release(assets=[])))
        with self.assertRaises(U.UpdateError):
            U.find_update("2.3.0", "poeshrimp/ShrimpOverlay-POE1", Session({"*": requests.ConnectionError("down")}))
        with self.assertRaises(U.UpdateError):
            U.find_update("2.3.0", "poeshrimp/ShrimpOverlay-POE1", Session({"*": Resp(500)}))


class Download(unittest.TestCase):
    def info(self, sha=SHA, url=GOOD_URL):
        return U.UpdateInfo("9.9.9", "v9.9.9", url, sha, len(PAYLOAD), "", "")

    def test_verified_download_is_kept(self):
        d = tempfile.mkdtemp()
        seen = []
        path = U.download(self.info(), d, seen.append, Session({GOOD_URL: Resp(200, body=PAYLOAD)}))
        with open(path, "rb") as f:
            self.assertEqual(f.read(), PAYLOAD)
        self.assertTrue(path.endswith("ShrimpOverlay-Setup-9.9.9.exe"))
        self.assertEqual(seen[-1], 1.0)
        self.assertFalse(os.path.exists(path + ".part"))

    def test_checksum_mismatch_deletes_the_file_and_refuses(self):
        d = tempfile.mkdtemp()
        with self.assertRaises(U.UpdateError) as cm:
            U.download(self.info(sha="0" * 64), d, None, Session({GOOD_URL: Resp(200, body=PAYLOAD)}))
        self.assertIn("checksum", str(cm.exception))
        self.assertEqual(os.listdir(d), [])                      # nothing is left behind to run by accident

    def test_untrusted_url_or_odd_file_name_never_downloads(self):
        s = Session({"*": Resp(200, body=PAYLOAD)})
        with self.assertRaises(U.UpdateError):
            U.download(self.info(url="https://evil.example.com/ShrimpOverlay-Setup-9.9.9.exe"), tempfile.mkdtemp(), None, s)
        with self.assertRaises(U.UpdateError):
            U.download(self.info(url="https://github.com/x/y/releases/download/v1/payload.exe"), tempfile.mkdtemp(), None, s)
        self.assertEqual(s.calls, [])

    def test_http_error_and_dropped_connection(self):
        with self.assertRaises(U.UpdateError):
            U.download(self.info(), tempfile.mkdtemp(), None, Session({GOOD_URL: Resp(404)}))
        with self.assertRaises(U.UpdateError):
            U.download(self.info(), tempfile.mkdtemp(), None, Session({GOOD_URL: requests.ConnectionError("x")}))

    def test_old_installers_are_cleaned(self):
        d = tempfile.mkdtemp()
        for n in ("ShrimpOverlay-Setup-1.0.0.exe", "ShrimpOverlay-Setup-2.3.0.exe"):
            with open(os.path.join(d, n), "wb") as f:
                f.write(b"x")
        old = U.UPDATE_DIR
        U.UPDATE_DIR = d
        try:
            U.clean_old_downloads("2.3.0")
        finally:
            U.UPDATE_DIR = old
        self.assertEqual(os.listdir(d), ["ShrimpOverlay-Setup-2.3.0.exe"])


class Controller(unittest.TestCase):
    def setUp(self):
        self.cfg = {"auto_update_check": True, "update_last_check": 0}
        self.saved = U.save_config
        U.save_config = lambda c: None
        self.changes = 0
        self.orig_find = U.find_update

    def tearDown(self):
        U.save_config = self.saved
        U.find_update = self.orig_find

    def up(self):
        return U.Updater(self.cfg, on_change=lambda: setattr(self, "changes", self.changes + 1), version="1.0.0")

    def test_due_respects_the_setting_and_the_interval(self):
        u = self.up()
        self.assertTrue(u.due())
        self.cfg["update_last_check"] = __import__("time").time()
        self.assertFalse(u.due())
        self.cfg["update_last_check"] = 0
        self.cfg["auto_update_check"] = False
        self.assertFalse(u.due())

    def test_check_finds_an_update(self):
        info = U.UpdateInfo("9.9.9", "v9.9.9", GOOD_URL, SHA, 1, "n", "p")
        U.find_update = lambda *a, **k: info
        u = self.up()
        u._check(manual=True)
        self.assertEqual((u.status, u.info.version), ("available", "9.9.9"))
        self.assertGreater(self.cfg["update_last_check"], 0)
        self.assertGreater(self.changes, 0)

    def test_up_to_date_and_failures(self):
        U.find_update = lambda *a, **k: None
        u = self.up()
        u._check(manual=True)
        self.assertEqual(u.status, "uptodate")

        def boom(*a, **k):
            raise U.UpdateError("offline")
        U.find_update = boom
        u._check(manual=False)                                    # background failure: silent
        self.assertEqual((u.status, u.message), ("idle", ""))
        u._check(manual=True)                                     # user pressed the button: say why
        self.assertEqual(u.status, "error")
        self.assertIn("offline", u.message)

    def test_install_with_a_bad_checksum_does_not_quit_and_allows_retry(self):
        info = U.UpdateInfo("9.9.9", "v9.9.9", GOOD_URL, "0" * 64, 1, "", "")
        u = self.up()
        u.info, u.status = info, "available"

        def bad(*a, **k):
            raise U.UpdateError("the downloaded installer does not match its checksum")
        orig = U.download
        U.download = bad
        quits = []
        try:
            u._install(lambda: quits.append(1))
        finally:
            U.download = orig
        self.assertEqual(quits, [])
        self.assertEqual(u.status, "available")                   # can be tried again
        self.assertIn("checksum", u.message)

    def test_running_from_source_downloads_but_never_launches_or_quits(self):
        info = U.UpdateInfo("9.9.9", "v9.9.9", GOOD_URL, SHA, 1, "", "")
        u = self.up()
        u.info, u.status = info, "available"
        orig_dl, orig_launch = U.download, U.run_installer
        U.download = lambda *a, **k: "/tmp/ShrimpOverlay-Setup-9.9.9.exe"
        launched = []
        U.run_installer = lambda p: launched.append(p)
        quits = []
        try:
            u._install(lambda: quits.append(1))
        finally:
            U.download, U.run_installer = orig_dl, orig_launch
        self.assertEqual((launched, quits, u.status), ([], [], "ready"))

    def _launch(self, frozen=True, auto=True, found=True, enabled=True):
        """Run the start-up part of the background loop and report (updater, installed?, quit?)."""
        import time
        info = U.UpdateInfo("9.9.9", "v9.9.9", GOOD_URL, SHA, 1, "", "")
        U.find_update = lambda *a, **k: info if found else None
        self.cfg.update({"auto_install_updates": auto, "auto_update_check": enabled,
                         "update_last_check": time.time()})          # a check was done minutes ago: not "due"
        installs, quits = [], []
        orig = (U.can_self_update, U.download, U.run_installer)
        U.can_self_update = lambda: frozen
        U.download = lambda info, **k: "C:/x/ShrimpOverlay-Setup-9.9.9.exe"
        U.run_installer = lambda p: installs.append(p)
        u = self.up()
        try:
            u.start_background(quit_app=lambda: quits.append(1), first_delay=0, every=3600)
            time.sleep(0.3)                                           # the start-up check runs on its own thread
        finally:
            u.stop()
            U.can_self_update, U.download, U.run_installer = orig
        return u, bool(installs), bool(quits)

    def test_every_launch_checks_even_if_a_check_was_just_done(self):
        u, installed, quit_ = self._launch(found=False)
        self.assertEqual(u.status, "uptodate")

    def test_update_found_at_launch_installs_itself_and_quits(self):
        u, installed, quit_ = self._launch()
        self.assertEqual((installed, quit_), (True, True))

    def test_auto_install_can_be_turned_off(self):
        u, installed, quit_ = self._launch(auto=False)
        self.assertEqual((u.status, installed, quit_), ("available", False, False))

    def test_running_from_source_never_auto_installs(self):
        u, installed, quit_ = self._launch(frozen=False)
        self.assertEqual((u.status, installed, quit_), ("available", False, False))

    def test_checks_off_means_no_check_at_launch(self):
        u, installed, quit_ = self._launch(enabled=False)
        self.assertEqual((u.status, installed), ("idle", False))


class InstallerCommand(unittest.TestCase):
    def test_one_string_with_the_path_quoted_inside(self):
        path = "C:/Users/Jo Smith/AppData/Local/ShrimpOverlay-POE1/updates/ShrimpOverlay-Setup-1.0.1.exe"
        cmd = U.installer_command(path)
        self.assertIsInstance(cmd, str)        # a list would be re-quoted with backslash-quotes that cmd.exe misreads
        self.assertTrue(cmd.startswith('cmd.exe /s /c "') and cmd.endswith('"'))
        self.assertIn(f'"{path}" /SILENT', cmd)


if __name__ == "__main__":
    unittest.main()
