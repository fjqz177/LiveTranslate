@echo off
cd /d "%~dp0"
set PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%USERPROFILE%\.local\bin;%PATH%

:: Find uv on PATH, or fall back to the one install.bat pip-installed into
:: .\tools (mirror route used when GitHub is unreachable).
set UVCMD=uv
where uv >nul 2>&1
if not errorlevel 1 goto uv_found
if exist "tools\bin\uv.exe" (
    set "UVCMD=tools\bin\uv.exe"
    goto uv_found
)
echo [ERROR] uv not found.
echo Please run install.bat first to set up the environment.
echo.
pause
exit /b 1
:uv_found

:: Keep the PyTorch variant (cpu/cu126/cu128) chosen at install time. Without
:: passing the index back to uv, `uv run` would re-resolve the lockfile to the
:: project default (cu126) and silently reinstall torch. --all-groups prevents
:: uv run from pruning non-default groups (e.g. remote-server) each launch.
if not exist ".venv\.torch-index" goto launch_default
for /f "usebackq delims=" %%I in (".venv\.torch-index") do set TORCHIDX=%%I
echo Starting LiveTranslate (PyTorch variant: %TORCHIDX%)...
%UVCMD% run --all-groups --index "pytorch=https://download.pytorch.org/whl/%TORCHIDX%" main.py
goto launch_done

:launch_default
echo Starting LiveTranslate...
%UVCMD% run --all-groups main.py

:launch_done
if errorlevel 1 (
    echo.
    echo [ERROR] LiveTranslate exited with an error.
    pause
)
