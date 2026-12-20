@echo off
rem Start BikeFit Assistant on Windows. Everything is installed on the first start.
cd /d "%~dp0"
if not exist .venv (
  echo Creating Python environment ...
  py -3.12 -m venv .venv || python -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r backend\requirements.txt
)
.venv\Scripts\python run.py %*
pause
