@echo off
setlocal
cd /d "%~dp0backend" || exit /b 1
if not exist "..\.venv\Scripts\python.exe" (
  echo Python environment is missing. See README.md.
  pause
  exit /b 1
)
"..\.venv\Scripts\python.exe" -m app
if errorlevel 1 (
  echo Check the database migration and port 8000. See README.md.
  pause
  exit /b 1
)
