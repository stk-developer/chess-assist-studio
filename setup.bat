@echo off
setlocal
chcp 65001 >nul
set PYTHONUTF8=1
title Chess Assist Studio Setup - made by stk developer
echo made by stk developer
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python bulunamadi. Python 3.11+ kurup PATH'e ekle.
  pause
  exit /b 1
)
python -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo Bagimliliklar kurulamadi.
  pause
  exit /b 1
)
echo.
echo Kurulum tamam. run.bat ile baslat.
pause
