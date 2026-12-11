@echo off
rem made by stk developer
setlocal
cd /d "%~dp0"
echo Chess Assist Studio - made by stk developer
python tools\build_windows.py %*
if errorlevel 1 (
    echo Windows release build failed. See BUILDING.md.
    exit /b 1
)
echo Windows release archives are in dist\releases.
