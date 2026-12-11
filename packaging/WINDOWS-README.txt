Chess Assist Studio v1.0.0
made by stk developer

WINDOWS 10/11 -- 64-BIT

1. Extract the complete ZIP to a normal folder.
2. Open ChessAssistStudio.exe. Python installation is not required.
3. Keep the _internal folder alongside the EXE; it contains Qt and Python DLLs.
4. The first engine check downloads Stockfish from its official GitHub release.
   Internet is required for that first download. Stockfish is not in this ZIP.
5. Create your own board calibration from Board profile. No personal settings
   or calibration data from the developer's computer are included.

Settings starts in English. English, Turkish, German, Spanish, French and
Portuguese are available in Settings, with immediate and persistent changes.
F8 starts/stops and F10 stops. No game starts automatically on application launch.

SETTINGS AND UPDATES

The EXE stores settings, board profiles, engines and logs in:
    %LOCALAPPDATA%\ChessAssistStudio
Replacing this extracted application folder does not erase those settings.
For a separate portable data folder, set CHESS_ASSIST_DATA_DIR before launch.

LICENSE AND SOURCE

Application: GNU GPL version 3 only. See LICENSE and NOTICE.
Retain "made by stk developer" when redistributing, including modified copies.
The application comes without warranty. Dependencies retain their own licenses.
Read THIRD_PARTY_NOTICES.md and licenses/ for dependency credits and source links.
Qt libraries are separate DLLs and may be replaced with compatible builds.

Source and build instructions:
    https://github.com/stk-developer/chess-assist-studio
Windows downloads and corresponding source:
    https://github.com/stk-developer/chess-assist-studio/releases
