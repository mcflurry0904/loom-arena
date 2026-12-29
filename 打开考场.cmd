@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\loom-arena.exe" (
    echo Please install Loom Arena first. See README.md.
    pause
    exit /b 1
)
echo Starting Loom Arena... Please keep this window open.
".venv\Scripts\loom-arena.exe" serve --open
if errorlevel 1 pause
