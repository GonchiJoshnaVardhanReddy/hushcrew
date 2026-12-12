@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python start.py
) else (
  py -3 start.py
)
if errorlevel 1 (
  echo hushcrew could not start. Check that Python 3.12 is installed and see the message above.
  pause
)
