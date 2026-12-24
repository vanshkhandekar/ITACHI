@echo off
REM ITACHI Windows installer — Desktop + Start Menu shortcut banata hai
cd /d %~dp0
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\ITACHI.lnk'); $s.TargetPath='%~dp0ITACHI.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0packaging\desktop\itachi.ico'; $s.Save()"
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Programs')+'\ITACHI.lnk'); $s.TargetPath='%~dp0ITACHI.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0packaging\desktop\itachi.ico'; $s.Save()"
echo ITACHI install ho gaya. Desktop par ITACHI icon click karo.
pause
