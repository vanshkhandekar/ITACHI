; ITACHI Companion — Windows NSIS installer (per-user, no admin).
; Build: makensis itachi-companion.nsi   (expects ..\dist\itachi-companion-windows-amd64.exe)
; Status: script ready, NOT TESTED on Windows; unsigned build will show
; SmartScreen warnings until a code-signing decision is made (disclosed).
Unicode True
Name "ITACHI Companion"
OutFile "..\dist\itachi-companion-setup.exe"
InstallDir "$LOCALAPPDATA\ITACHI\Companion"
RequestExecutionLevel user
SetCompressor /SOLID lzma

Page directory
Page instfiles
UninstPage instfiles

Section "Install"
  SetOutPath "$INSTDIR"
  File "..\dist\itachi-companion-windows-amd64.exe"
  Rename "$INSTDIR\itachi-companion-windows-amd64.exe" "$INSTDIR\itachi-companion.exe"
  CreateShortcut "$SMPROGRAMS\ITACHI Companion.lnk" "$INSTDIR\itachi-companion.exe"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ITACHICompanion" \
    "DisplayName" "ITACHI Companion"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ITACHICompanion" \
    "UninstallString" "$INSTDIR\uninstall.exe"
  ; Autostart is opt-in inside the app (--autostart enable), never silent here.
SectionEnd

Section "Uninstall"
  Delete "$SMPROGRAMS\ITACHI Companion.lnk"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "ITACHICompanion"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ITACHICompanion"
  RMDir /r "$INSTDIR"
  ; Pairing token in Credential Manager: remove via app --unpair before
  ; uninstall, or manually in Credential Manager (service itachi-companion).
SectionEnd
