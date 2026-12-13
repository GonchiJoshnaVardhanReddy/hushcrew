@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Install hushcrew
if not defined LOCALAPPDATA goto :error
if not defined APPDATA goto :error
set "ROOT=%LOCALAPPDATA%\Programs\hushcrew"
set "SOURCE=%~dp0"
set "RUNTIME=%ROOT%\runtime-__RUNTIME__"
set "PY=%RUNTIME%\env\Scripts\python.exe"
set "PWS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
set "WORK="
if not exist "%SOURCE%app\start.py" (
    echo Extract the entire ZIP before running Install hushcrew.
    goto :error
)
if exist "%ROOT%" (
    "%PWS%" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; if(((Get-Item -LiteralPath $env:ROOT -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or ((Get-Content -Raw -LiteralPath (Join-Path $env:ROOT 'hushcrew.install')).Trim() -ne 'hushcrew Desktop Windows v1')){exit 1}" || goto :unowned
) else (
    mkdir "%ROOT%" || goto :error
    >"%ROOT%\hushcrew.install" echo hushcrew Desktop Windows v1
)
"%PWS%" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; if(Get-ChildItem -LiteralPath $env:ROOT -Filter workspace.sqlite -Force -Recurse | Select-Object -First 1){throw 'Move your workspace out of the program folder first.'}" || goto :error
if exist "%ROOT%\app\start.py" (
    for /d %%D in ("%ROOT%\runtime-*") do (
        if exist "%%~fD\env\Scripts\python.exe" (
            "%%~fD\env\Scripts\python.exe" -E -s -B "%ROOT%\app\start.py" --check-idle || goto :error
        )
    )
)
if not exist "%RUNTIME%" mkdir "%RUNTIME%" || goto :error
if exist "%PY%" if exist "%RUNTIME%\ready" (
    "%PY%" -E -s -B "%SOURCE%app\check_install.py" && goto :copy
)
set "WORK=%ROOT%\setup-%RANDOM%-%RANDOM%"
mkdir "%WORK%" || goto :workerror
set "ARCH=%PROCESSOR_ARCHITECTURE%"
if defined PROCESSOR_ARCHITEW6432 set "ARCH=%PROCESSOR_ARCHITEW6432%"
set "URL="
if /i "%ARCH%"=="AMD64" (
    set "URL=__WIN64_URL__"
    set "EXPECTED=__WIN64_SHA__"
)
if /i "%ARCH%"=="ARM64" (
    set "URL=__WINARM_URL__"
    set "EXPECTED=__WINARM_SHA__"
)
if not defined URL (
    echo hushcrew requires 64-bit Windows.
    goto :error
)
echo Downloading the hushcrew runtime manager...
"%SystemRoot%\System32\curl.exe" -q --proto "=https" --proto-redir "=https" --fail --location --retry 2 --connect-timeout 30 --output "%WORK%\uv.zip" "%URL%" || goto :error
"%PWS%" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $z=Join-Path $env:WORK 'uv.zip'; $sha=[System.Security.Cryptography.SHA256]::Create(); try{$hash=[BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($z))).Replace('-','')}finally{$sha.Dispose()}; if($hash -ne $env:EXPECTED){throw 'Wrong download checksum'}; Add-Type -AssemblyName System.IO.Compression.FileSystem; [IO.Compression.ZipFile]::ExtractToDirectory($z,(Join-Path $env:WORK 'tools'))" || goto :error
set "UV="
for /r "%WORK%\tools" %%F in (uv.exe) do if exist "%%~fF" set "UV=%%~fF"
if not defined UV goto :error
set "UV_CACHE_DIR=%WORK%\cache"
set "UV_PYTHON_INSTALL_DIR=%RUNTIME%\python"
set "UV_PYTHON_BIN_DIR=%RUNTIME%\bin"
set "UV_LINK_MODE=copy"
set "UV_NO_PROGRESS=1"
for %%I in (UV_INDEX UV_INDEX_URL UV_EXTRA_INDEX_URL UV_DEFAULT_INDEX UV_FIND_LINKS UV_INSECURE_HOST UV_PYTHON_INSTALL_MIRROR) do set "%%I="
echo Installing hushcrew's private copy of Python...
"%UV%" python install --no-config --no-bin --no-registry 3.12.16 || goto :error
"%UV%" venv --no-config --no-project --managed-python --no-python-downloads --clear --python 3.12.16 "%RUNTIME%\env" || goto :error
"%UV%" pip install --no-config --no-python-downloads --only-binary :all: --python "%PY%" --default-index https://pypi.org/simple -r "%SOURCE%app\desktop-requirements.txt" || goto :error
"%PY%" -E -s -B "%SOURCE%app\check_install.py" || goto :error
copy /y "%SOURCE%app\desktop-requirements.txt" "%RUNTIME%\ready" >nul || goto :error
rmdir /s /q "%WORK%"
set "WORK="
:copy
"%PY%" -I -B "%SOURCE%register.py" || goto :error
echo hushcrew installed. Choose hushcrew in Start.
echo To uninstall, find hushcrew in Settings - Apps.
if /i not "%~1"=="/installer" pause
exit /b 0
:unowned
echo Unrecognized program directory. No files removed.
goto :error
:workerror
set "WORK="
:error
if defined WORK if exist "%WORK%" rmdir /s /q "%WORK%"
echo hushcrew setup could not finish. Read the message above and try again.
if /i not "%~1"=="/installer" pause
exit /b 1
