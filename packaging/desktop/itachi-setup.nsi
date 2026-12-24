Unicode True
Name "ITACHI"
OutFile "/home/hatch/workspace/venom/release/ITACHI-0.4.3-Setup.exe"
InstallDir "$LOCALAPPDATA\ITACHI"
RequestExecutionLevel user
Icon "/home/hatch/workspace/venom/packaging/desktop/itachi.ico"
UninstallIcon "/home/hatch/workspace/venom/packaging/desktop/itachi.ico"
Section "ITACHI"
  SetOutPath "$INSTDIR"
  File /r "/tmp/itachi-stage/ITACHI-0.4.3-Linux-App\*.*"
  CreateShortcut "$DESKTOP\ITACHI.lnk" "$INSTDIR\ITACHI.bat" "" "$INSTDIR\packaging\desktop\itachi.ico"
  CreateDirectory "$SMPROGRAMS\ITACHI"
  CreateShortcut "$SMPROGRAMS\ITACHI\ITACHI.lnk" "$INSTDIR\ITACHI.bat" "" "$INSTDIR\packaging\desktop\itachi.ico"
  CreateShortcut "$SMPROGRAMS\ITACHI\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ITACHI" "DisplayName" "ITACHI 0.4.3"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ITACHI" "UninstallString" "$INSTDIR\Uninstall.exe"
SectionEnd
Section "Uninstall"
  Delete "$DESKTOP\ITACHI.lnk"
  RMDir /r "$SMPROGRAMS\ITACHI"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ITACHI"
SectionEnd
