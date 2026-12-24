; Soubor musí zůstat v UTF-8 s BOM, jinak NSIS na Windows rozbije háčky a čárky.
; Instaluje jen pro přihlášeného uživatele, bez práv správce.
Unicode true
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!define REG "Software\Microsoft\Windows\CurrentVersion\Uninstall\CasovaOsa"
!define EXE "$INSTDIR\CasovaOsa.exe"

Name "Časová osa ${VER}"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\CasovaOsa"
RequestExecutionLevel user
ManifestDPIAware true
VIProductVersion "${VER}.0"
VIAddVersionKey /LANG=0 "ProductName" "Časová osa"
VIAddVersionKey /LANG=0 "FileDescription" "Instalátor aplikace Časová osa"
VIAddVersionKey /LANG=0 "FileVersion" "${VER}"
VIAddVersionKey /LANG=0 "LegalCopyright" "GPL-3.0-or-later"

!define MUI_ICON "casova-osa.ico"
!define MUI_UNICON "casova-osa.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "${EXE}"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Czech"

!macro CLOSEAPP
  nsExec::Exec '"$SYSDIR\taskkill.exe" /F /IM CasovaOsa.exe'
  Pop $0
  Sleep 400
!macroend

Section "Časová osa"
  SectionIn RO
  !insertmacro CLOSEAPP
  RMDir /r "$INSTDIR\_internal"
  SetOutPath "$INSTDIR"
  File /r "${SRC}\*.*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\Časová osa.lnk" "${EXE}"
  WriteRegStr HKCU "${REG}" "DisplayName" "Časová osa"
  WriteRegStr HKCU "${REG}" "DisplayVersion" "${VER}"
  WriteRegStr HKCU "${REG}" "Publisher" "Marek Chromý"
  WriteRegStr HKCU "${REG}" "DisplayIcon" "${EXE}"
  WriteRegStr HKCU "${REG}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REG}" "URLInfoAbout" "https://github.com/krovak1/casovaosa"
  WriteRegStr HKCU "${REG}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${REG}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${REG}" "NoModify" 1
  WriteRegDWORD HKCU "${REG}" "NoRepair" 1
SectionEnd

Section "Ikona na ploše"
  CreateShortcut "$DESKTOP\Časová osa.lnk" "${EXE}"
SectionEnd

Section "Uninstall"
  !insertmacro CLOSEAPP
  ; data uživatele v %LOCALAPPDATA%\CasovaOsa zůstávají
  RMDir /r "$INSTDIR\_internal"
  Delete "${EXE}"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\Časová osa.lnk"
  Delete "$DESKTOP\Časová osa.lnk"
  DeleteRegKey HKCU "${REG}"
SectionEnd
