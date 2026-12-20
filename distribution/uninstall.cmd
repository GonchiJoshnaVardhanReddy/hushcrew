@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Uninstall hushcrew
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
if not defined LOCALAPPDATA goto :error
if not defined APPDATA goto :error
set "ROOT=%LOCALAPPDATA%\Programs\hushcrew"
set "MENU=%APPDATA%\Microsoft\Windows\Start Menu\Programs\hushcrew Desktop"
set "KEY=HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\hushcrewDesktop"
set "PWS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%ROOT%" (
    echo hushcrew is already removed.
    exit /b 0
)
"%PWS%" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; if(((Get-Item -LiteralPath $env:ROOT -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or ((Get-Content -Raw -LiteralPath (Join-Path $env:ROOT 'hushcrew.install')).Trim() -ne 'hushcrew Desktop Windows v1')){exit 1}" || goto :error
"%PWS%" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; if(Get-ChildItem -LiteralPath $env:ROOT -Filter workspace.sqlite -Force -Recurse | Select-Object -First 1){throw 'Move your workspace out of the program folder first.'}" || goto :error
if exist "%ROOT%\app\start.py" (
    for /d %%D in ("%ROOT%\runtime-*") do (
        if exist "%%~fD\env\Scripts\python.exe" (
            "%%~fD\env\Scripts\python.exe" -E -s -B "%ROOT%\app\start.py" --check-idle || goto :error
        )
    )
)
set "CLEANPY="
for /d %%D in ("%ROOT%\runtime-*") do if exist "%%~fD\env\Scripts\python.exe" set "CLEANPY=%%~fD\env\Scripts\python.exe"
"%SystemRoot%\System32\choice.exe" /c DKC /m "Uninstall hushcrew: D delete local data, K keep data, C cancel"
if "%ERRORLEVEL%"=="2" goto :remove
if not "%ERRORLEVEL%"=="1" exit /b 0
if not defined CLEANPY goto :error
"%CLEANPY%" -E -s -B "%~dp0app\cleanup.py" || goto :error
:remove
if exist "%ROOT%\app\hushcrew\operations\signin.py" (
    for /d %%D in ("%ROOT%\runtime-*") do (
        if exist "%%~fD\env\Scripts\python.exe" if exist "%%~fD\env\Lib\site-packages\win32" (
            "%%~fD\env\Scripts\python.exe" -E -s -B "%ROOT%\app\cleanup.py" --remove-signin || goto :error
        )
    )
)
if exist "%MENU%\hushcrew.install" (
    "%PWS%" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; if(((Get-Item -LiteralPath $env:MENU -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or ((Get-Content -Raw -LiteralPath (Join-Path $env:MENU 'hushcrew.install')).Trim() -ne 'hushcrew Desktop Windows v1')){exit 1}" || goto :error
    del /q "%MENU%\hushcrew.lnk" "%MENU%\Uninstall hushcrew.lnk" "%MENU%\hushcrew.install"
    rmdir "%MENU%" 2>nul
)
cd /d "%LOCALAPPDATA%" || goto :error
(
    rmdir /s /q "%ROOT%"
    if exist "%ROOT%" (
        echo Some items are in use. Close hushcrew and try uninstalling again.
        pause
        exit /b 1
    )
    "%SystemRoot%\System32\reg.exe" delete "%KEY%" /f >nul 2>&1
    echo Uninstalled hushcrew.
    pause
    exit /b 0
)
:error
echo Removal stopped. Close hushcrew and check that this is a hushcrew installation.
pause
exit /b 1
