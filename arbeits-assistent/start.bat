@echo off
REM Arbeits-Assistent starten (Doppelklick)
cd /d "%~dp0"
set "PY=python"
if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" -m streamlit run app.py
if errorlevel 1 (
  echo.
  echo Start fehlgeschlagen. Wurde "pip install -r requirements.txt" ausgefuehrt?
  pause
)
