# Windows v1.0.0 release verification

**made by stk developer**

Target: 64-bit Windows 10/11. Built on Windows 11 with CPython 3.13.0,
PyInstaller 6.22.3 and PyQt6 6.12.1. The EXE is a windowed AMD64 executable.

## Executable verification

The actual `dist/ChessAssistStudio/ChessAssistStudio.exe` passed the developer
smoke test with only Windows System32 on PATH and without PYTHONHOME,
PYTHONPATH or external Qt plugin paths. The test used a fresh, isolated data
directory and disabled global hotkeys, live screen capture and mouse input.

Verified in the frozen application:

- English on first launch and all six languages (`en`, `tr`, `de`, `es`, `fr`, `pt`).
- All six Studio pages fit at 610 × 520, without horizontal page clipping.
- The mini panel's controls fit at 300 × 200 in every supported language.
- Language settings persist to disk and are restored by a second window.
- Synthetic starting-board calibration, template PNG writing/reading and piece
  recognition pass using the bundled IPP-free OpenCV extension.
- OpenCV loads from the extracted ZIP's `_internal/cv2/python-3.13/` folder.
- Move explanations agree between Studio and the mini panel.
- The `made by stk developer` credit remains visible.
- A separately installed Stockfish 19 starts through the packaged UCI code.
- All twelve playing modes produce legal moves from a synthetic starting board.

The packaged UCI check exercised Default, Aggressive, Defensive, Trader,
Human, Crazy, Trapper, Brilliant, Max, Positional, Endgame and Bullet.
The engine executable was used for testing only and is excluded from release
archives and the repository.

## Source regression checks

The complete source regression run with the custom IPP-free OpenCV passed all
204 executed tests, including
all 35 native Windows UI tests. The mini-panel class is intentionally skipped
in that native run and tested separately: all 11 offscreen mini-panel tests
passed. The four new release-path
regressions verify source-directory compatibility, frozen LocalAppData
storage, explicit data overrides and the missing-LocalAppData fallback.

The extended source smoke check also verified all six languages and all six
pages, including long translated headings on the calibration page.

## Distribution

Application license: GPL-3.0-only. The full license is in `LICENSE` and the
reasonable author-attribution term is in `NOTICE`. Relevant Python sources
carry SPDX identifiers and pointers to `NOTICE`. Settings exposes the license,
copyright, source link and translated no-warranty/redistribution notice.

The release builder validates exact dependency pins against the frozen Python
module inventory. It includes installed dependency license texts, Qt module
license texts, native-library paths and corresponding source locations.
Source downloads are verified against pinned SHA-256 values. The unused
OpenCV FFmpeg video runtime is excluded. Qt DLLs remain separately replaceable.

OpenCV 5.1.0 is compiled from the pinned opencv-python 5.1.0.95 source using
LLVM/MinGW 23.1.7, with SSE2 baseline, static library/runtime linkage and the
core, image-processing, still-image and Python modules plus geometry/flann.
Intel IPP and video backends are disabled. Its extension imports only CPython
and Windows system/UCRT libraries; no compiler runtime DLL is required.
PNG encoding, Gaussian blur and text rendering passed with System32-only PATH.
The generated Python loader uses relative paths and also passed after copying
the package to an independent temporary folder.

The source manifest supplies 74 additional native/build inputs totaling
222,647,396 bytes, including exact OpenBLAS source/build revisions, Pillow's
native libraries, CPython native dependencies, and cryptography's separate
OpenSSL and 32 locked Cargo crates. All cached sizes and hashes passed.
`NATIVE-SOURCES.json` distinguishes published checksums from locally measured
content pins and records provenance/rebuild limits. Native dependencies other
than the custom OpenCV were not rebuilt or reproduced bit for bit.

Additional notice collection preserves Qt attribution references, complete
Pillow/cryptography notices, rebuilt OpenCV sources/font notices, and static
LLVM/MinGW runtime terms. Each file has a recorded origin and SHA-256. The
original PyPI OpenCV wheel's IPP-inclusive notice is replaced with the actual
custom build's notices. Optional Qt Mesa software rendering is excluded.

The final independently extracted ZIP passed with 81 native files and all
260 supplementary notice/provenance file hashes verified. Its size is
61,253,833 bytes and SHA-256 is
`13069844d9e3b0bd5f5e38f1742feceb149010a697fb9536aae6283cae997d3b`.
The distributed one-line OpenCV compatibility patch also applied cleanly to
the exact unmodified source archive. These checks ran on Windows 11; a
separate Windows 10 machine was not available for this release verification.

The public GitHub repository and its GPL/attribution documents were verified
without authentication. The application source ZIP was checked against the
committed files. Personal configuration, profiles, engines and logs remain
excluded; their original local contents and metadata were unchanged by the
release preparation.

Release archives are accompanied by `SHA256SUMS.txt`. The Windows ZIP must be
fully extracted before running the EXE; the adjacent `_internal` folder is
required. No Python installation is needed. Stockfish is downloaded separately
from its official release on first engine setup.
