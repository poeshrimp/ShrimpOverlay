# PyInstaller spec for Shrimp Overlay.  Builds a FOLDER (dist/ShrimpOverlay) - the installer packs that folder.
# A folder build starts faster and triggers far fewer antivirus false positives than a single-file exe.
a = Analysis(["shrimp_overlay.py"], pathex=["."], binaries=[], datas=[("assets/fonts", "assets/fonts"), ("assets/data", "assets/data"), ("assets/shrimp_24.png", "assets"), ("assets/shrimp_48.png", "assets"), ("assets/shrimp.ico", "assets")],
             hiddenimports=["pystray._win32", "keyboard", "PIL.ImageTk"], hookspath=[], runtime_hooks=[],
             excludes=["scipy", "matplotlib", "pandas", "numpy", "tkinter.test"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ShrimpOverlay", debug=False,
          bootloader_ignore_signals=False, strip=False, upx=False, console=False,
          disable_windowed_traceback=False, icon="assets/shrimp.ico")
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="ShrimpOverlay")
