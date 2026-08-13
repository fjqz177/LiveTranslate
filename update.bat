@echo off
cd /d "%~dp0"
set PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%USERPROFILE%\.local\bin;%PATH%

echo ========================================
echo   LiveTranslate Updater
echo ========================================
echo.

:: Check git
git --version >nul 2>&1
if errorlevel 1 (
    echo Git not found, attempting to install via winget...
    winget --version >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Git not found and winget is not available.
        echo Please install Git from https://git-scm.com/downloads
        pause
        exit /b 1
    )
    winget install Git.Git --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo [ERROR] Git installation failed.
        pause
        exit /b 1
    )
    :: Refresh PATH
    set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%ProgramFiles%\Git\cmd;%PATH%"
    git --version >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Git installed but not found in PATH. Please restart and try again.
        pause
        exit /b 1
    )
    echo Git installed successfully.
    echo.
)

:: Check uv (PATH or the .\tools copy from install.bat's mirror route)
set UVCMD=uv
where uv >nul 2>&1
if not errorlevel 1 goto uv_found
if exist "tools\bin\uv.exe" (
    set "UVCMD=tools\bin\uv.exe"
    goto uv_found
)
echo.
echo uv not found, running install.bat...
call install.bat
exit /b %errorlevel%
:uv_found

:: A locally re-resolved uv.lock (CUDA variant switch) would make `git pull`
:: conflict. Discard it before pulling; the variant is re-applied from
:: .venv\.torch-index in the sync step below.
git checkout -- uv.lock

:: Pull latest code
echo Pulling latest changes...
git pull
if errorlevel 1 (
    echo.
    echo [ERROR] git pull failed. Check for local conflicts.
    pause
    exit /b 1
)

:: Update dependencies, keeping the installed PyTorch variant (idempotent;
:: re-syncs .venv from pyproject.toml + uv.lock; --all-groups keeps non-default
:: groups like remote-server instead of pruning them).
echo.
echo Updating dependencies...
if not exist ".venv\.torch-index" goto sync_default
for /f "usebackq delims=" %%I in (".venv\.torch-index") do set TORCHIDX=%%I
%UVCMD% sync --all-groups --index "pytorch=https://download.pytorch.org/whl/%TORCHIDX%"
goto sync_done

:sync_default
%UVCMD% sync --all-groups

:sync_done
if errorlevel 1 (
    echo [ERROR] Failed to update dependencies.
    pause
    exit /b 1
)

echo.
echo ========================================
echo   Update complete!
echo ========================================
echo.
echo Double-click start.bat to launch.
echo.
pause
