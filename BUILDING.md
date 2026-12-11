# Building the Windows release

**made by stk developer**

The Windows application is GNU GPL version 3 only; the reasonable author
attribution term is in [NOTICE](NOTICE). The unchanged license is in
[LICENSE](LICENSE). Third-party components retain their own licenses.

## Environment

The v1.0.0 release uses **64-bit CPython 3.13.0 on Windows 10/11**. Create a
clean environment and install the exact runtime and build dependency versions:

```bat
python -m venv .build-venv
.build-venv\Scripts\activate
python -m pip install -r requirements-build.txt
build_windows.bat
```

The builder uses PyInstaller 6.22.3. It creates a windowed application folder,
collects the language JSON resources, includes legal notices, and verifies
upstream source downloads against pinned SHA-256 values. Internet access
is required for those downloads. Completed downloads are cached in `build/`.
No board capture, mouse play or live game starts during a build.

Before freezing, `tools/build_opencv.py` rebuilds OpenCV from the pinned source
with the portable LLVM/MinGW compiler and pinned CMake/Ninja tools. The compiler
archive is verified against its official GitHub SHA-256. This build enables only
the core, image-processing, still-image codecs and Python modules, plus their
geometry/flann and bundled text-rendering dependencies; Intel IPP,
FFmpeg and camera/video backends are disabled. It does not modify your installed
Python packages. The generated package is selected only for the release build.
The installed OpenCV Python loader is made relative to its own folder; the
frozen smoke test verifies that its extension loads from the extracted bundle.
The first build needs additional time and disk space for the compiler; later
builds reuse the verified extension. Its source hash, compiler hash and flags
are recorded in `OPENCV-BUILD.json` inside the Windows and dependency-source ZIPs.

The outputs are:

- `dist/ChessAssistStudio/ChessAssistStudio.exe` and its `_internal` DLL folder;
- `dist/releases/Chess-Assist-Studio-v1.0.0-windows-x64.zip`;
- `dist/releases/Chess-Assist-Studio-v1.0.0-third-party-sources.zip`.

Repackaging after a documentation change can use `build_windows.bat --skip-build`.
The build version lives in `chessbot/branding.py`; update the Windows version
resource and Windows README alongside it when preparing a new version.

## Persistent data and library replacement

In a frozen EXE, settings, profiles, engine downloads and logs are stored under
`%LOCALAPPDATA%\ChessAssistStudio`. Running Python source retains the existing
project-local directories. Set `CHESS_ASSIST_DATA_DIR` to use a separate data
directory in either mode. The release contains no personal configuration,
calibration profile, runtime log or Stockfish binary.

Qt libraries are separate DLLs under `_internal/PyQt6/Qt6/`. They may be
replaced with compatible modified builds. To use modified Python libraries,
install those libraries in the build environment and rebuild with the same
specification. The dependency lock is a release baseline; adjust its version
checks if your modified dependency intentionally changes its version number.
There are no checks that prohibit replacing dependency code.

Source archives for the shipped Qt modules and Python dependencies are supplied
with the release. Their upstream URLs and SHA-256 values are also listed in
the Windows package's `THIRD_PARTY_NOTICES.md` and `BUILD-INFO.json`. Qt source
must match every Qt module shipped in the final native-file inventory. OpenCV
has one compatibility patch adding the standard `<iterator>` header required
by LLVM libc++; it is in `packaging/opencv-llvm-iterator.patch` and is applied
by the builder. Other upstream dependencies are unmodified. OpenCV's
unused FFmpeg video DLL and Qt's optional Mesa `opengl32sw.dll` are deliberately
excluded; this application uses still images and Qt Widgets. Stockfish is
obtained separately from its official release.

`NATIVE-SOURCES.json` records the native libraries inside Python wheels,
including NumPy's exact OpenBLAS revision, Pillow's image/font libraries,
CPython's native dependencies, and cryptography's separate OpenSSL and locked
Rust crates. It preserves upstream Windows build recipes and their patches.
Hashes are content pins; the manifest records which also match published
checksums or wheel metadata. Compiler/SDK binaries are not mirrored as source.
`licenses/EXTRA_LICENSES.json` records the origins and hashes of additional
notices, including Qt attribution references and statically linked runtimes.

## Release checks

Run the source regressions before packaging:

```bat
python -m unittest discover -s chessbot -t . -p "test_*.py"
python -m chessbot.test_mini
```

The packaged EXE also exposes a developer smoke test. Use a **new empty data
folder** and provide an output report path:

```bat
set CHESS_ASSIST_DATA_DIR=%TEMP%\chess-assist-release-test-new
dist\ChessAssistStudio\ChessAssistStudio.exe --smoke-test "%TEMP%\chess-assist-release-test.json"
```

The report checks the native UI, all six languages, Settings persistence,
Studio at 610 × 520, the mini panel at 300 × 200, developer credit, and synthetic
board calibration with the release's IPP-free OpenCV extension. It
registers no global hotkeys and performs no screen capture or mouse input.
For actual packaged UCI analysis in all twelve modes, additionally set
`CHESS_ASSIST_SMOKE_ENGINE` to a separately installed Stockfish executable.
The tested engine is never copied into the release.

Before publishing, create the application source archive from the same commit
as the EXE, retain the corresponding third-party sources alongside the binary,
and publish `SHA256SUMS.txt` for all release archives.
