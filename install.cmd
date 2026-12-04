@echo off
rem Sets up the Space 2 Pro widget on this PC: autostart shortcut + start.
rem Richtet das Space-2-Pro-Widget auf diesem PC ein: Autostart-Verknuepfung + Start.
setlocal
set "DIR=%~dp0"
set "DIR=%DIR:~0,-1%"

where pythonw >nul 2>nul
if errorlevel 1 (
  echo Python is not installed. / Python ist nicht installiert.
  echo.
  echo Please install it first / Bitte zuerst installieren:
  echo   winget install Python.Python.3.13
  echo   or/oder https://www.python.org/downloads/  ^(tick/Haken: "Add python.exe to PATH"^)
  pause
  exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$pyw = (Get-Command pythonw).Source;" ^
  "$lnk = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup') + '\Space 2 Pro Widget.lnk');" ^
  "$lnk.TargetPath = $pyw; $lnk.Arguments = '\"%DIR%\space2pro_widget.pyw\"'; $lnk.WorkingDirectory = '%DIR%'; $lnk.Save();" ^
  "Start-Process $pyw -ArgumentList '\"%DIR%\space2pro_widget.pyw\"' -WorkingDirectory '%DIR%'"

echo Done: widget started and added to autostart.
echo Fertig: Widget gestartet und in den Autostart eingetragen.
pause
