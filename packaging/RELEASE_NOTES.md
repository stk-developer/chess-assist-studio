Chess Assist Studio's first Windows desktop release — **made by stk developer**.

## Download and run

Download **Chess-Assist-Studio-v1.0.0-windows-x64.zip**, extract the **entire**
archive, and open **ChessAssistStudio.exe**. Keep the `_internal` folder next
to the EXE. Python installation is not required. Supports 64-bit Windows 10/11.

The first engine check downloads Stockfish from its official GitHub release;
internet is needed for that first download. Stockfish is not bundled. Create
your own board calibration from **Board profile**.

## Included

- English by default; Turkish, German, Spanish, French and Portuguese in Settings.
- Twelve playing styles, automatic board orientation and tracking recovery.
- Full Studio, compact mini panel, move overlay and optional automatic play.
- Persistent settings and calibration under `%LOCALAPPDATA%\ChessAssistStudio`.
- F8 start/stop, F10 emergency stop, and **made by stk developer** credit.

## License and source

Application code: **GNU GPL version 3 only**. Use, modification, commercial use
and redistribution are permitted under GPL. Preserve the developer credit
**made by stk developer** as specified in `NOTICE`; distributed modifications
must include their corresponding source under GPL. No warranty is provided.

The application source ZIP corresponds to this release's tagged commit.
The third-party-sources ZIP supplies the matching dependency source archives;
dependency licenses and exact source URLs/hashes are also inside the Windows
package. `SHA256SUMS.txt` lists the release archives' SHA-256 checksums.

## Verification

The Windows package is checked with Python and external Qt paths removed.
Checks cover six languages, persistent settings, both window layouts, synthetic
board calibration and all twelve modes using a separately installed Stockfish.
OpenCV is rebuilt without Intel IPP or video backends; its build recipe and
dependency notices are included with the corresponding source.
