@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0app" || exit /b 1
start "hushcrew by rahasec" "%~dp0runtime-__RUNTIME__\env\Scripts\pythonw.exe" -E -s -B "%~dp0app\desktop.py"
