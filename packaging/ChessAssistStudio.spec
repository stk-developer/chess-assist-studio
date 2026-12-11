# made by stk developer
# Python / PyInstaller 6.22.3 / Windows x64 release specification.
from pathlib import Path
import os
from PyInstaller.utils.hooks import collect_data_files

root = Path(SPECPATH).parent
custom_opencv = os.environ.get("CHESS_ASSIST_OPENCV_DIR")
resources = collect_data_files("chessbot", includes=["locales/*.json"])
resources += [(str(root / name), ".") for name in ("LICENSE", "NOTICE", "AUTHORS.md")]

analysis = Analysis(
    [str(root / "main.py")],
    pathex=([custom_opencv] if custom_opencv else []) + [str(root)],
    binaries=[],
    datas=resources,
    hiddenimports=["pynput.keyboard._win32", "pynput.mouse._win32"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PyQt5", "PySide2", "PySide6", "IPython", "matplotlib", "scipy", "pandas",
              "tkinter", "pytest"],
    noarchive=False,
    optimize=0,
)
# The app reads still images only; omitting this unused video backend also
# avoids redistributing OpenCV's separately licensed FFmpeg runtime.
analysis.binaries = [entry for entry in analysis.binaries
                     if not Path(entry[0]).name.lower().startswith("opencv_videoio_ffmpeg")
                     and Path(entry[0]).name.lower() != "opengl32sw.dll"]
archive = PYZ(analysis.pure)
executable = EXE(
    archive,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="ChessAssistStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    version=str(root / "packaging" / "version_info.txt"),
    icon="NONE",
)
collection = COLLECT(
    executable, analysis.binaries, analysis.datas,
    strip=False, upx=False, name="ChessAssistStudio",
)
