; The GUI and ZIP use the same per-user installer and uninstaller.
Unicode true
RequestExecutionLevel user
Name "hushcrew by rahasec"
OutFile "${DEST}"
Icon "${PAYLOAD}/hushcrew.ico"
SetCompressor /SOLID lzma
ShowInstDetails show
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "hushcrew"
VIAddVersionKey "CompanyName" "rahasec"
VIAddVersionKey "FileDescription" "hushcrew desktop setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "rahasec"
!include "MUI2.nsh"
!define MUI_ICON "${PAYLOAD}/hushcrew.ico"
!define MUI_WELCOMEPAGE_TITLE "Install hushcrew"
!define MUI_WELCOMEPAGE_TEXT "Close any running copy of hushcrew first.$\r$\n$\r$\nSetup installs the app for your Windows account and adds a Start menu shortcut. Your existing workspace stays on this device.$\r$\n$\r$\nKeep your internet connection active while setup downloads Python and the required packages."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "hushcrew is installed"
!define MUI_FINISHPAGE_TEXT "Open hushcrew from the Start menu. You can now delete this installer.$\r$\n$\r$\nTo uninstall later, go to Settings > Apps > Installed apps. Choose D for full removal and type DELETE to confirm."
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_LANGUAGE "English"

Section
    InitPluginsDir
    SetOutPath "$PLUGINSDIR\setup"
    File /r "${PAYLOAD}/*"
    DetailPrint "Setting up the private runtime. Leave the setup window open."
    ClearErrors
    ExecWait '"$SYSDIR\cmd.exe" /D /S /C ""Install hushcrew.cmd" /installer"' $0
    IfErrors failed
    StrCmp $0 0 done
failed:
    SetErrorLevel 1
    IfSilent +2
    MessageBox MB_ICONSTOP|MB_OK "Installation could not finish. Close hushcrew, check your connection and run setup again."
    Abort
done:
    SetOutPath "$TEMP"
    DetailPrint "hushcrew is ready in the Start menu."
SectionEnd
