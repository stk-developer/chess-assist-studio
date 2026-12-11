@echo off
setlocal
chcp 65001 >nul
set PYTHONUTF8=1
title Chess Assist Studio - made by stk developer
echo made by stk developer
cd /d "%~dp0"
python main.py
if errorlevel 1 pause
