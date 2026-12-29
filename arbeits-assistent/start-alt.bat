@echo off
REM Altes Tool (Streamlit) starten - nur noch als Reserve, das neue ist start.bat (Website)
title Arbeits-Assistent
cd /d "%~dp0"

REM Laeuft das Tool schon? Dann nur den Browser oeffnen statt ein zweites Mal starten.
netstat -ano | findstr /R /C:"127.0.0.1:8501 .*LISTENING" /C:"\[::1\]:8501 .*LISTENING" >nul
if not errorlevel 1 (
  start "" "http://localhost:8501"
  exit /b 0
)

set "PY=python"
if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
REM Ist das Paket zum PDF-Lesen zu alt? Dann einmal aktualisieren.
"%PY%" -c "from importlib.metadata import version as v; assert tuple(int(x) for x in v('pdfplumber').split('.')[:3]) >= (0, 11, 3)" 2>nul
if errorlevel 1 (
  echo Einmalig: Pakete werden aktualisiert ...
  "%PY%" -m pip install -r requirements.txt
)

echo Arbeits-Assistent laeuft. Dieses Fenster offen lassen - schliessen beendet das Tool.
"%PY%" -m streamlit run app.py
if errorlevel 1 (
  echo.
  echo Start fehlgeschlagen. Wurde "pip install -r requirements.txt" ausgefuehrt?
  pause
)
