@echo off
rem MARKANDEYA TAILORS shop app - double-click to start.
rem First run: creates the Python environment and installs the app (needs internet once).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First start: setting up the app. This needs internet one time and takes a few minutes.
  py -3 -m venv .venv || python -m venv .venv
  if not exist ".venv\Scripts\python.exe" (
    echo Python 3.11 or newer is not installed. See docs\windows-setup.md
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo Install failed. Check the internet and try again. & pause & exit /b 1)
)
".venv\Scripts\python.exe" run.py %*
pause
