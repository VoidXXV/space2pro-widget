@echo off
rem Richtet das Space-2-Pro-Widget auf diesem PC ein: Autostart-Verknuepfung + Start.
setlocal
set "DIR=%~dp0"
set "DIR=%DIR:~0,-1%"

where pythonw >nul 2>nul
if errorlevel 1 (
  echo Python ist nicht installiert.
  echo Bitte zuerst installieren:  winget install Python.Python.3.13
  echo oder von https://www.python.org/downloads/  ^(Haken bei "Add python.exe to PATH" setzen^)
  pause
  exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$pyw = (Get-Command pythonw).Source;" ^
  "$lnk = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup') + '\Space 2 Pro Widget.lnk');" ^
  "$lnk.TargetPath = $pyw; $lnk.Arguments = '\"%DIR%\space2pro_widget.pyw\"'; $lnk.WorkingDirectory = '%DIR%'; $lnk.Save();" ^
  "Start-Process $pyw -ArgumentList '\"%DIR%\space2pro_widget.pyw\"' -WorkingDirectory '%DIR%'"

echo Fertig: Widget gestartet und in den Autostart eingetragen.
pause
