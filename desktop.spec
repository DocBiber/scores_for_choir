# Build with: pyinstaller --clean desktop.spec
from pathlib import Path

from PyInstaller.utils.hooks import collect_all


root = Path.cwd()
deno = root / "vendor" / "deno.exe"
if not deno.is_file():
    raise FileNotFoundError("Run build_windows.ps1 first to download the bundled Deno runtime.")

datas = []
binaries = []
hiddenimports = ["basic_pitch.inference", "yt_dlp_ejs"]
for package in ("basic_pitch", "imageio_ffmpeg", "music21", "yt_dlp", "yt_dlp_ejs"):
    package_datas, package_binaries, package_hiddenimports = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hiddenimports
binaries.append((str(deno), "."))

a = Analysis(
    ["desktop_app.py"],
    pathex=[str(root)],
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
    name="ScoresForChoir",
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="ScoresForChoir",
)
