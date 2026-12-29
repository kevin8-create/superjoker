# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir build for superjoker. Icon superjoker.ico is added by packaging."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs

ROOT = Path(SPECPATH)
ICON = ROOT / "superjoker.ico"

datas = [
    (str(ROOT / "hud"), "hud"),
    (str(ROOT / "LICENSE"), "."),
    (str(ICON), "."),
    (str(ROOT / "NOTICE.md"), "."),
    (str(ROOT / "licenses"), "licenses"),
]
binaries = []
hiddenimports = [
    "webview",
    "webview.platforms.edgechromium",
    "clr",
    "pythoncom",
    "pywintypes",
    "win32com",
    "win32com.client",
    "win32crypt",
    "sherpa_onnx",
    "sounddevice",
    "psutil",
    "requests",
]

for package in ("webview", "sherpa_onnx", "sounddevice"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

binaries += collect_dynamic_libs("webview")

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="superjoker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ICON) if ICON.is_file() else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="superjoker",
)
