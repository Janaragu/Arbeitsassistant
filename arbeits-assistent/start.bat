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

REM Pakete nur pruefen, wenn sich requirements.txt geaendert hat (spart bei jedem Start ein paar Sekunden).
if not exist "daten" mkdir "daten"
fc /b "requirements.txt" "daten\pakete-stand.txt" >nul 2>nul
if errorlevel 1 (
  "%PY%" -c "import fastapi, uvicorn, multipart, PIL, reportlab, pypdfium2, fontTools, pptx, winrt.windows.media.ocr; from importlib.metadata import version as v; assert tuple(int(x) for x in v('pdfplumber').split('.')[:3]) >= (0, 11, 3)" 2>nul
  if errorlevel 1 (
    echo Einmalig: fehlende Pakete werden installiert, das dauert ein paar Minuten ...
    "%PY%" -m pip install -r requirements.txt
  )
  if not errorlevel 1 copy /y "requirements.txt" "daten\pakete-stand.txt" >nul
)

echo Arbeits-Assistent laeuft auf http://localhost:8502
echo Dieses Fenster offen lassen - schliessen beendet das Tool.
REM Der Server oeffnet den Browser selbst, sobald er bereit ist.
set "ARBEITS_ASSISTENT_BROWSER=http://localhost:8502"
"%PY%" -m uvicorn web.server:app --host 127.0.0.1 --port 8502
if errorlevel 1 (
  del "daten\pakete-stand.txt" >nul 2>nul
  echo.
  echo Start fehlgeschlagen. Wurde "pip install -r requirements.txt" ausgefuehrt?
  echo Das alte Tool startet weiterhin mit start-alt.bat.
  pause
)
