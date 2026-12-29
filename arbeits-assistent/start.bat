@echo off
REM Arbeits-Assistent starten (Doppelklick oder Desktop-Symbol) - Website auf http://localhost:8502
title Arbeits-Assistent
cd /d "%~dp0"

REM Laeuft das Tool schon? Dann nur den Browser oeffnen statt ein zweites Mal starten.
netstat -ano | findstr /R /C:"127.0.0.1:8502 .*LISTENING" >nul
if not errorlevel 1 (
  start "" "http://localhost:8502"
  exit /b 0
)

set "PY=python"
if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

REM Fehlen Pakete oder ist das zum PDF-Lesen zu alt? Dann einmal nachinstallieren.
"%PY%" -c "import fastapi, uvicorn, multipart, PIL, winrt.windows.media.ocr; from importlib.metadata import version as v; assert tuple(int(x) for x in v('pdfplumber').split('.')[:3]) >= (0, 11, 3)" 2>nul
if errorlevel 1 (
  echo Einmalig: fehlende Pakete werden installiert ...
  "%PY%" -m pip install -r requirements.txt
)

echo Arbeits-Assistent laeuft auf http://localhost:8502
echo Dieses Fenster offen lassen - schliessen beendet das Tool.
REM Browser nach 3 Sekunden oeffnen (der Server braucht kurz zum Starten)
start "" /min cmd /c "timeout /t 3 >nul & start http://localhost:8502"
"%PY%" -m uvicorn web.server:app --host 127.0.0.1 --port 8502
if errorlevel 1 (
  echo.
  echo Start fehlgeschlagen. Wurde "pip install -r requirements.txt" ausgefuehrt?
  echo Das alte Tool startet weiterhin mit start-alt.bat.
  pause
)
