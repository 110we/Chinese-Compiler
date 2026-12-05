# PyInstaller spec: self-contained CLI executable with the compiler data directory.
import os

project_root = os.path.abspath(os.path.join(SPECPATH, ".."))
a = Analysis(
    [os.path.join(project_root, "scripts", "zhong_entry.py")],
    pathex=[project_root],
    binaries=[],
    datas=[(os.path.join(project_root, "data"), "data")],
    hiddenimports=[],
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
    a.binaries,
    a.datas,
    [],
    name="zhong",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
)
