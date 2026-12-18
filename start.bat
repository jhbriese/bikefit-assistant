@echo off
rem BikeFit Assistant unter Windows starten. Beim ersten Start wird alles installiert.
cd /d "%~dp0"
if not exist .venv (
  echo Erstelle Python-Umgebung ...
  py -3.12 -m venv .venv || python -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r backend\requirements.txt
)
.venv\Scripts\python run.py %*
pause
