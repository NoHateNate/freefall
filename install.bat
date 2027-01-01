@echo off
setlocal
cd /d "%~dp0"
echo Freefall setup
echo.

where py >nul 2>nul
if %ERRORLEVEL%==0 (
  set PY=py -3
) else (
  where python >nul 2>nul
  if %ERRORLEVEL%==0 (
    set PY=python
  ) else (
    echo Python 3.10+ is required. Install it from https://www.python.org/downloads/
    echo Check "Add python.exe to PATH" during setup, then run install.bat again.
    pause
    exit /b 1
  )
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PY% -m venv .venv
)

echo Installing Freefall packages...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if %ERRORLEVEL% neq 0 (
  echo Package install failed.
  pause
  exit /b 1
)

where ollama >nul 2>nul
if %ERRORLEVEL% neq 0 (
  echo.
  echo Ollama was not found. Install it from https://ollama.com/download
  echo Then run:  ollama pull qwen3-vl:8b
) else (
  echo.
  echo Pulling default vision model qwen3-vl:8b ...
  ollama pull qwen3-vl:8b
)

echo.
echo Setup finished. Double-click start.bat to launch Freefall.
pause
