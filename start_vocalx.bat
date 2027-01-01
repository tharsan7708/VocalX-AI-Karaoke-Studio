@echo off
setlocal
cd /d "%~dp0"
title VocalX - Local AI Karaoke Studio

echo Starting VocalX with your installed Python...

where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found in PATH. Install Python or add it to PATH.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating a virtual environment with your installed Python...
  python -m venv .venv
  if errorlevel 1 (
    echo Could not create the Python environment.
    pause
    exit /b 1
  )
)

echo Checking backend packages...
".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
if errorlevel 1 (
  echo Backend dependency installation failed.
  pause
  exit /b 1
)

if not exist "frontend\node_modules" (
  echo Installing frontend packages...
  pushd frontend
  call npm install
  if errorlevel 1 (
    popd
    echo Frontend dependency installation failed.
    pause
    exit /b 1
  )
  popd
)

start "VocalX Backend" cmd /k ""%CD%\.venv\Scripts\python.exe" "%CD%\backend\app.py""
timeout /t 2 /nobreak >nul

start "VocalX Frontend" cmd /k "cd /d "%CD%\frontend" && npm run dev"
timeout /t 4 /nobreak >nul
start "" "http://127.0.0.1:5173"
endlocal
