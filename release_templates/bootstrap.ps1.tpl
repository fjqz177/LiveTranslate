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

# Ready marker records the code commit sha injected at build time so a
# mismatch between the shipped code and the built environment is detectable.
Set-Content -LiteralPath $Ready -Value "__EXPECTED_SHA__" -Encoding ascii

Write-Host "Setup complete." -ForegroundColor Green
