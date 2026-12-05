# Releasing Shrimp Overlay

A release is one git tag. GitHub Actions tests the code, builds the program (PyInstaller) and the installer (Inno Setup), and
publishes `ShrimpOverlay-Setup-<version>.exe` plus its `.sha256` on the repository's Releases page. Every installed copy finds it the
next time it starts and installs it by itself.

## Shipping an update
1. Raise `VERSION` in `shrimp/config.py` (e.g. `"1.0.1"`). Versions are plain `x.y.z` and must only go up.
2. Commit, push, tag:
   ```
   git commit -am "1.0.1: what changed"
   git push
   git tag v1.0.1
   git push origin v1.0.1
   ```
3. Watch the *Actions* tab (about 5 minutes). The workflow refuses to publish when the tag and `VERSION` differ (a mismatch would offer
   the same update forever).
4. Optional: edit the release text on GitHub - it is shown in the app as the release notes.

## How updating works (shrimp/updater.py)
* At every start (4 s after launch) the app asks `api.github.com/repos/poeshrimp/ShrimpOverlay/releases/latest`; later every few hours.
* A newer release must carry `ShrimpOverlay-Setup-<version>.exe` and a SHA-256 (GitHub's asset digest or the `.sha256` file). The
  download is only accepted from github.com over HTTPS and only if the checksum matches.
* Found at start-up (and Settings > *Install updates when the tool starts* is on): it installs right away - the app quits, the
  installer runs with `/SILENT`, replaces the files and starts the app again. Found later: the footer shows "Update x.y.z".
* Running from source never replaces itself; it only downloads the installer.
* Drafts and pre-releases are ignored, so a pre-release can be tested by downloading it by hand.

## One-time repository setup (already done for poeshrimp/ShrimpOverlay)
* The repository must be **public** (the update check is anonymous).
* *Settings > Actions > General > Workflow permissions* -> **Read and write permissions** (the workflow creates the release).
* If the repository is ever renamed or moved, change `GITHUB_REPO` in `shrimp/config.py` and `Repo` in `installer/ShrimpOverlay.iss`,
  and ship one update from the old location first so installed copies learn the new one.

## Good to know
* **SmartScreen / antivirus**: unsigned programs get flagged more often. The folder build (not one big exe) helps; real code signing fixes
  it - https://signpath.org signs open-source projects for free.
* **Security**: anyone who can push tags can ship code to every user - keep two-factor login on the GitHub account.
* The installer's `AppId` must never change: it is how an installer recognises an existing installation and upgrades it in place.
