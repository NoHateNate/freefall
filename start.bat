@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Freefall is not installed yet. Running install.bat first...
  call install.bat
)
if not exist ".venv\Scripts\python.exe" (
  echo Could not find the virtual environment.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m freefall
if %ERRORLEVEL% neq 0 pause
