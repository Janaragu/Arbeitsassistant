@echo off
REM Legt auf dem Desktop ein Symbol "Arbeits-Assistent" an (einmal doppelklicken).
REM Das Symbol startet start.bat mit dem eigenen Icon; das schwarze Fenster startet minimiert.
REM Nach einem Verschieben des Ordners einfach nochmals ausfuehren.
cd /d "%~dp0"
set "ZIEL=%~dp0start.bat"
set "ICON=%~dp0assets\arbeits-assistent.ico"
set "ORDNER=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$desktop = [Environment]::GetFolderPath('Desktop');" ^
  "$link = Join-Path $desktop 'Arbeits-Assistent.lnk';" ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link);" ^
  "$s.TargetPath = $env:ComSpec;" ^
  "$s.Arguments = '/c ' + [char]34 + $env:ZIEL + [char]34;" ^
  "$s.WorkingDirectory = $env:ORDNER;" ^
  "$s.IconLocation = $env:ICON + ',0';" ^
  "$s.WindowStyle = 7;" ^
  "$s.Description = 'Arbeits-Assistent starten';" ^
  "$s.Save();" ^
  "Write-Host ('Symbol angelegt: ' + $link)"
if errorlevel 1 (
  echo Symbol konnte nicht angelegt werden.
) else (
  echo Fertig. Tipp: Rechtsklick auf das Symbol - "An Taskleiste anheften" geht auch.
)
pause
