# LiveTranslate - Portable release builder
# Produces a self-contained zip that runs without a system Python install.
# First launch uses a bundled uv to fetch Python 3.12 + GPU-aware dependencies.

param([string]$Version = "")

$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

function Write-Step { param($msg) Write-Host "`n[BUILD] $msg" -ForegroundColor Cyan }
function Write-Ok   { param($msg) Write-Host "  OK: $msg" -ForegroundColor Green }

$UvUrl  = "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"
$OutDir = Join-Path $ProjectDir "release"
$Stage  = Join-Path $OutDir "LiveTranslate"

$Sha   = (& git rev-parse --short HEAD).Trim()
$Stamp = Get-Date -Format "yyyyMMdd"
$Tag   = if ($Version) { $Version } else { "$Stamp-$Sha" }
$ZipPath = Join-Path $OutDir "LiveTranslate-portable-$Tag.zip"

# Files only needed for the git-clone workflow; the portable zip ships its own launcher.
$DropList = @("install.bat", "install.ps1", "update.bat", "start.bat",
              "build_release.ps1", "CLAUDE.md", "test_audio.py", ".gitignore", "screenshot", "tests")

# ── 1. Clean staging ──
Write-Step "Preparing staging directory..."
if (Test-Path $OutDir) { Remove-Item -Recurse -Force $OutDir }
New-Item -ItemType Directory -Force -Path $Stage | Out-Null

# ── 2. Export tracked source via git archive ──
Write-Step "Exporting source (git archive HEAD)..."
$Tar = Join-Path $OutDir "src.tar"
& git archive --format=tar -o $Tar HEAD
if ($LASTEXITCODE -ne 0) { throw "git archive failed" }
& tar -x -f $Tar -C $Stage
Remove-Item $Tar
foreach ($d in $DropList) {
    $p = Join-Path $Stage $d
    if (Test-Path $p) { Remove-Item -Recurse -Force $p }
}
Write-Ok "Source exported"

# ── 3. Download and bundle uv ──
Write-Step "Downloading uv..."
$UvZip = Join-Path $OutDir "uv.zip"
Invoke-WebRequest -Uri $UvUrl -OutFile $UvZip
$ToolsDir = Join-Path $Stage "tools"
New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null
Expand-Archive -Path $UvZip -DestinationPath $ToolsDir -Force
Remove-Item $UvZip
$UvExe = Join-Path $ToolsDir "uv.exe"
if (-not (Test-Path $UvExe)) { throw "uv.exe not found after extract" }
Write-Ok ("Bundled " + (& $UvExe --version))

# ── 4. Write portable launcher + bootstrap ──
Write-Step "Writing launcher..."
$StartBat = @'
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
'@
Set-Content -Path (Join-Path $Stage "start.bat") -Value $StartBat -Encoding ASCII

$Bootstrap = @'
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$Uv = Join-Path $Root "tools\uv.exe"
$Ready = Join-Path $Root ".venv\.livetranslate-ready"
$env:UV_LINK_MODE = "copy"

# A failed setup must never leave the environment looking complete.
Remove-Item -LiteralPath $Ready -Force -ErrorAction SilentlyContinue

function Enable-SystemProxy {
    # uv (Python download) honors *_PROXY env vars but not the Windows
    # registry system proxy; bridge it here. An already-set env proxy wins.
    if ($env:HTTPS_PROXY -or $env:HTTP_PROXY) {
        Write-Host "Using proxy from environment" -ForegroundColor Gray
        return
    }
    try {
        $reg = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        $s = Get-ItemProperty -Path $reg -ErrorAction Stop
        if ($s.ProxyEnable -ne 1 -or -not $s.ProxyServer) { return }
        $server = [string]$s.ProxyServer
        $http = $null; $https = $null
        if ($server -like "*=*") {
            foreach ($part in ($server -split ';')) {
                $kv = $part -split '=', 2
                if ($kv.Count -eq 2 -and $kv[0] -eq 'http')  { $http  = $kv[1] }
                if ($kv.Count -eq 2 -and $kv[0] -eq 'https') { $https = $kv[1] }
            }
        } else {
            $http = $server; $https = $server
        }
        if (-not $http)  { $http  = $https }
        if (-not $https) { $https = $http }
        if (-not $http) { return }
        if ($http  -notmatch '^\w+://') { $http  = "http://$http" }
        if ($https -notmatch '^\w+://') { $https = "http://$https" }
        $env:HTTP_PROXY  = $http
        $env:HTTPS_PROXY = $https
        $env:ALL_PROXY   = $https
        Write-Host "Detected Windows system proxy: $https (applied to uv)" -ForegroundColor Green
    } catch {}
}
Enable-SystemProxy

# Blackwell (sm_120+) needs cu128; older NVIDIA uses cu126; no GPU falls back to CPU
$Index = "https://download.pytorch.org/whl/cpu"
try {
    $cc = & nvidia-smi --query-gpu=compute_cap --format=csv,noheader 2>$null
    if ($LASTEXITCODE -eq 0 -and $cc) {
        $cap = [double]($cc.Trim() -split "`n")[0]
        if ($cap -ge 12.0) { $Index = "https://download.pytorch.org/whl/cu128" }
        else { $Index = "https://download.pytorch.org/whl/cu126" }
        Write-Host "NVIDIA GPU detected (compute $cap), using $Index" -ForegroundColor Green
    }
} catch {}
if ($Index -like "*cpu*") { Write-Host "No NVIDIA GPU detected, installing CPU-only PyTorch" -ForegroundColor Yellow }

# uv sync downloads a managed CPython 3.12 on first run and installs
# everything declared in pyproject.toml. It is idempotent: re-running it
# repairs an interrupted setup, which is why bootstrap.ps1 is safe to
# re-invoke from start.bat whenever the ready marker is missing.
Write-Host "Creating environment (Python 3.12 + dependencies, this may take a while)..." -ForegroundColor Cyan
& $Uv sync --all-groups --index "pytorch=$Index"
if ($LASTEXITCODE -ne 0) { Write-Host "uv sync failed" -ForegroundColor Red; exit 1 }

& $Uv run python -c "import torch, torchaudio; print('torch', torch.__version__, 'cuda=', torch.cuda.is_available())"
if ($LASTEXITCODE -ne 0) { Write-Host "PyTorch verification failed" -ForegroundColor Red; exit 1 }

# Record the chosen variant so start.bat can pass the matching index back to
# uv run; without it, launches would re-resolve to the project default (cu126).
$Variant = if ($Index -like "*cu128*") { "cu128" } elseif ($Index -like "*cu126*") { "cu126" } else { "cpu" }
Set-Content -LiteralPath (Join-Path $Root ".venv\.torch-index") -Value $Variant -Encoding ascii

Set-Content -LiteralPath $Ready -Value (Get-Date -Format o) -Encoding ascii

Write-Host "Setup complete." -ForegroundColor Green
'@
Set-Content -Path (Join-Path $Stage "bootstrap.ps1") -Value $Bootstrap -Encoding ASCII
Write-Ok "Launcher written"

# ── 5. Zip ──
Write-Step "Creating archive..."
Compress-Archive -Path $Stage -DestinationPath $ZipPath -Force
$sizeMb = [math]::Round((Get-Item $ZipPath).Length / 1MB, 1)
Write-Ok "Created $ZipPath ($sizeMb MB)"
Write-Host "`nDone. Distribute: $ZipPath" -ForegroundColor Green
