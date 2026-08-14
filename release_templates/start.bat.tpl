@echo off
cd /d "%~dp0"
if not exist ".venv\.livetranslate-ready" goto setup
if not exist ".venv\.torch-index" goto setup
goto launch

:setup
    echo First run: setting up environment. This downloads Python and dependencies and may take several minutes...
    powershell -ExecutionPolicy Bypass -File "%~dp0bootstrap.ps1"
    if errorlevel 1 (
        echo.
        echo [ERROR] Setup failed. See messages above.
        pause
        exit /b 1
    )

:launch
for /f "usebackq delims=" %%I in (".venv\.torch-index") do set TORCHIDX=%%I
echo Starting LiveTranslate...
:: Pass the recorded PyTorch variant back to uv; otherwise `uv run` would
:: re-resolve the lockfile to the project default (cu126). --all-groups keeps
:: the sync stable across launches.
tools\uv.exe run --all-groups --index "pytorch=https://download.pytorch.org/whl/%TORCHIDX%" main.py
if errorlevel 1 (
    echo.
    echo [ERROR] LiveTranslate exited with an error.
    pause
)
