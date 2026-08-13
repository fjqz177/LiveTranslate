@echo off
cd /d "%~dp0"
set PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%USERPROFILE%\.local\bin;%PATH%

where uv >nul 2>&1
if errorlevel 1 (
    echo [ERROR] uv not found.
    echo Please run install.bat first to set up the environment.
    echo.
    pause
    exit /b 1
)

echo Starting LiveTranslate...
:: uv run auto-syncs the environment: a missing or outdated .venv is
:: repaired automatically from pyproject.toml + uv.lock, so no separate
:: ready-marker check is needed.
uv run main.py
if errorlevel 1 (
    echo.
    echo [ERROR] LiveTranslate exited with an error.
    pause
)
