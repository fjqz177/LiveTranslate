# LiveTranslate - One-click installer (uv-based)
# Usage: Double-click install.bat (or run: powershell -ExecutionPolicy Bypass -File install.ps1)

$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

function Write-Step { param($msg) Write-Host "`n[$((Get-Date).ToString('HH:mm:ss'))] $msg" -ForegroundColor Cyan }
function Write-Ok   { param($msg) Write-Host "  OK: $msg" -ForegroundColor Green }
function Write-Warn { param($msg) Write-Host "  WARN: $msg" -ForegroundColor Yellow }
function Write-Err  { param($msg) Write-Host "  ERROR: $msg" -ForegroundColor Red }

function Enable-SystemProxy {
    # uv (Python download) honors *_PROXY env vars but not the Windows
    # registry system proxy; bridge it here. An already-set env proxy wins.
    if ($env:HTTPS_PROXY -or $env:HTTP_PROXY) {
        Write-Host "  Using proxy from environment" -ForegroundColor Gray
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
        Write-Host "  Detected Windows system proxy: $https (applied to uv)" -ForegroundColor Green
    } catch {}
}

function Find-AnyPython {
    # Any Python 3.x works here: it only acts as a pip host to install uv.
    # The project's own interpreter is managed by uv itself.
    foreach ($cmd in @("py", "python", "python3")) {
        try {
            $exe = & $cmd -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $exe -and (Test-Path $exe.Trim())) {
                $v = & $exe --version 2>&1
                if ($v -match "Python 3") { return $exe.Trim() }
            }
        } catch {}
    }
    return $null
}

function Ensure-Uv {
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        Write-Ok "uv found: $(& uv --version)"
        return
    }
    Write-Warn "uv not found, installing..."

    # uv.exe goes into .\tools (same layout as the portable zip) whenever the
    # pip route below is used, so start.bat/update.bat can find it without
    # touching PATH. The dir is git-ignored.
    $ToolsUv = Join-Path $ProjectDir "tools\bin\uv.exe"

    # 1) winget (binaries are hosted on GitHub; fails when GitHub is blocked)
    try {
        & winget install --id astral-sh.uv --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) { throw }
        Write-Ok "winget install succeeded"
    } catch {
        Write-Warn "winget install failed (GitHub unreachable?), trying the official installer..."
    }
    $env:Path = "$env:LOCALAPPDATA\Microsoft\WinGet\Links;$env:Path"
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        Write-Ok "uv installed: $(& uv --version)"
        return
    }

    # 2) Official installer script (also GitHub-hosted)
    try {
        powershell -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
        if ($LASTEXITCODE -ne 0) { throw }
    } catch {
        Write-Warn "Official installer failed, trying PyPI mirrors..."
    }
    $env:Path = "$env:LOCALAPPDATA\Microsoft\WinGet\Links;$env:USERPROFILE\.local\bin;$env:Path"
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        Write-Ok "uv installed: $(& uv --version)"
        return
    }

    # 3) pip route: uv ships an official wheel on PyPI, so any PyPI mirror
    #    works — this is the reliable path when GitHub is blocked. Try the
    #    user's pip configuration first, then China mirrors.
    $Py = Find-AnyPython
    if ($Py) {
        Write-Warn "Installing uv via pip ($Py)..."
        foreach ($idx in @($null, "https://pypi.tuna.tsinghua.edu.cn/simple", "https://mirrors.aliyun.com/pypi/simple")) {
            try {
                if ($idx) {
                    & $Py -m pip install uv --target (Join-Path $ProjectDir "tools") -i $idx --quiet --disable-pip-version-check
                } else {
                    & $Py -m pip install uv --target (Join-Path $ProjectDir "tools") --quiet --disable-pip-version-check
                }
                if ($LASTEXITCODE -eq 0) { break }
            } catch {}
        }
    }
    if (Test-Path $ToolsUv) {
        $env:Path = (Split-Path $ToolsUv) + ";$env:Path"
        Write-Ok "uv installed via PyPI: $(& $ToolsUv --version)"
        return
    }

    # 4) No Python at all: install a pip host from a python.org mirror
    #    (Huawei Cloud / npmmirror), then retry the pip route.
    if (-not $Py) {
        Write-Warn "No Python found; installing one from the Huawei Cloud mirror..."
        $PyVer = "3.12.10"  # a version mirrored with Windows installers; any 3.x works as a pip host
        $InstallerUrls = @(
            "https://mirrors.huaweicloud.com/python/$PyVer/python-$PyVer-amd64.exe",
            "https://registry.npmmirror.com/-/binary/python/$PyVer/python-$PyVer-amd64.exe"
        )
        $Installer = Join-Path $env:TEMP "python-$PyVer-amd64.exe"
        $downloaded = $false
        foreach ($u in $InstallerUrls) {
            try {
                Invoke-WebRequest -Uri $u -OutFile $Installer -TimeoutSec 900
                if ((Get-Item $Installer -ErrorAction SilentlyContinue).Length -gt 1MB) { $downloaded = $true; break }
            } catch {
                Write-Warn "Python download failed: $u"
            }
        }
        if ($downloaded) {
            Write-Step "Installing Python (pip host only)..."
            $null = Start-Process -FilePath $Installer -ArgumentList "/quiet", "InstallAllUsers=0", "PrependPath=0", "Include_pip=1", "Include_launcher=0", "Include_test=0", "Shortcuts=0" -Wait -PassThru
            Remove-Item $Installer -Force -ErrorAction SilentlyContinue
            $Py = "$env:LOCALAPPDATA\Programs\Python\Python$($PyVer -replace '\.','')\python.exe"
            if (-not (Test-Path $Py)) { $Py = $null }
        }
        if ($Py) {
            foreach ($idx in @("https://pypi.tuna.tsinghua.edu.cn/simple", "https://mirrors.aliyun.com/pypi/simple")) {
                try {
                    & $Py -m pip install uv --target (Join-Path $ProjectDir "tools") -i $idx --quiet --disable-pip-version-check
                    if ($LASTEXITCODE -eq 0) { break }
                } catch {}
            }
        }
        if (Test-Path $ToolsUv) {
            $env:Path = (Split-Path $ToolsUv) + ";$env:Path"
            Write-Ok "uv installed via PyPI: $(& $ToolsUv --version)"
            return
        }
    }

    # 5) Last resort: manual guidance (mirrors that work without GitHub)
    Write-Err "Could not install uv automatically."
    Write-Host "  Options:" -ForegroundColor Yellow
    Write-Host "  1. Install Python from a mirror, then run:" -ForegroundColor Yellow
    Write-Host "     https://mirrors.huaweicloud.com/python/" -ForegroundColor Yellow
    Write-Host "     python -m pip install uv -i https://pypi.tuna.tsinghua.edu.cn/simple" -ForegroundColor Yellow
    Write-Host "  2. Download uv through a GitHub proxy (third-party; verify the source) and" -ForegroundColor Yellow
    Write-Host "     place uv.exe anywhere on PATH, then run install.bat again:" -ForegroundColor Yellow
    Write-Host "     https://gh-proxy.com/https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip" -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Magenta
Write-Host "   LiveTranslate Installer" -ForegroundColor Magenta
Write-Host "========================================" -ForegroundColor Magenta

Enable-SystemProxy
Ensure-Uv

# ── Step 1: Detect GPU ──
Write-Step "Detecting GPU..."

$HasNvidia = $false
$CudaVer = "cu126"
try {
    $gpu = & nvidia-smi --query-gpu=name,driver_version --format=csv,noheader 2>$null
    if ($LASTEXITCODE -eq 0 -and $gpu) {
        $HasNvidia = $true
        Write-Ok "NVIDIA GPU detected: $($gpu.Trim())"

        # Detect compute capability to choose CUDA version
        # Blackwell (sm_120, compute_cap >= 12.0) requires cu128
        $cc = & nvidia-smi --query-gpu=compute_cap --format=csv,noheader 2>$null
        if ($LASTEXITCODE -eq 0 -and $cc) {
            $ccVal = [double]($cc.Trim())
            if ($ccVal -ge 12.0) {
                $CudaVer = "cu128"
                Write-Ok "Blackwell+ architecture (sm_$($cc.Trim() -replace '\.','')) detected, using CUDA 12.8"
            } else {
                Write-Ok "Compute capability $($cc.Trim()), using CUDA 12.6"
            }
        }
    }
} catch {}

if (-not $HasNvidia) {
    Write-Warn "No NVIDIA GPU detected, will install CPU-only PyTorch"
}

# Let user choose
Write-Host ""
if ($HasNvidia) {
    $cudaLabel = if ($CudaVer -eq "cu128") { "CUDA 12.8" } else { "CUDA 12.6" }
    Write-Host "  [1] $cudaLabel (recommended for your NVIDIA GPU)" -ForegroundColor White
    Write-Host "  [2] CPU only" -ForegroundColor White
    $choice = Read-Host "  Select PyTorch version [1]"
    if ($choice -eq "2") { $HasNvidia = $false }
} else {
    Write-Host "  [1] CPU only" -ForegroundColor White
    Write-Host "  [2] CUDA (if you have NVIDIA GPU)" -ForegroundColor White
    $choice = Read-Host "  Select PyTorch version [1]"
    if ($choice -eq "2") { $HasNvidia = $true }
}

$TorchIndex = if ($HasNvidia) { $CudaVer } else { "cpu" }

# ── Step 2: Create environment ──
Write-Step "Creating environment (Python 3.12 + dependencies, first run may take several minutes)..."

# uv sync downloads a managed CPython 3.12 on first run and installs
# everything declared in pyproject.toml (--all-groups keeps the sync stable:
# a plain sync would prune non-default groups such as remote-server on every
# run). It is idempotent: re-running it repairs an interrupted setup, so no
# ready-marker file is needed.
& uv sync --all-groups --index "pytorch=https://download.pytorch.org/whl/$TorchIndex"
if ($LASTEXITCODE -ne 0) {
    Write-Err "uv sync failed"
    Read-Host "Press Enter to exit"
    exit 1
}
Write-Ok "Environment ready"

# ── Step 3: Verify PyTorch ──
Write-Step "Verifying PyTorch..."
& uv run python -c "import torch, torchaudio; print('torch', torch.__version__, 'cuda=', torch.cuda.is_available())"
if ($LASTEXITCODE -ne 0) {
    Write-Err "PyTorch verification failed"
    Read-Host "Press Enter to exit"
    exit 1
}

# Record the chosen PyTorch variant (cpu/cu126/cu128). start.bat and update.bat
# read this marker and pass the index back to uv on every run; without it,
# `uv run` would re-resolve the lockfile to the project default (cu126) and
# reinstall torch.
Set-Content -LiteralPath (Join-Path $ProjectDir ".venv\.torch-index") -Value $TorchIndex -Encoding ascii
Write-Ok "PyTorch variant recorded: $TorchIndex"

# ── Done ──
Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "   Installation complete!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "  To start LiveTranslate:" -ForegroundColor White
Write-Host "    Double-click start.bat" -ForegroundColor Yellow
Write-Host "    or run: uv run main.py" -ForegroundColor Yellow
Write-Host ""
Write-Host "  First launch will download ASR models (~1GB)." -ForegroundColor White
Write-Host ""
Read-Host "Press Enter to exit"
