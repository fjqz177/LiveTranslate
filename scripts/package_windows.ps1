# LiveTranslate Windows one-command packaging (SelfServe P0-A1).
#
# Runs the full release chain on a clean machine:
#   1. sync dev tools           6. portable zip
#   2. main app spec            7. frozen --smoke
#   3. sidecar spec             8. artifact list + sha256
#   4. locate/install Inno Setup
#   5. Inno setup.exe
#
# Usage:  pwsh -File scripts/package_windows.ps1 [-Version 0.1.0] [-SkipSmoke]
# The same script runs in CI (release.yml) — no divergence between local and CI.

param(
    [string]$Version = "",
    [switch]$SkipSmoke
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not $Version) {
    $Version = (uv run python -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])").Trim()
}
Write-Host "== LiveTranslate packaging v$Version ==" -ForegroundColor Cyan

# --- 1. dev tools -----------------------------------------------------------
Write-Host "[1/8] uv sync (dev group)" -ForegroundColor Cyan
uv sync --locked --group dev
if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }

# --- 2-3. PyInstaller specs -------------------------------------------------
Write-Host "[2/8] build main app onedir" -ForegroundColor Cyan
uv run pyinstaller packaging/livetranslate.spec --noconfirm
if ($LASTEXITCODE -ne 0) { throw "main spec failed" }

Write-Host "[3/8] build update sidecar" -ForegroundColor Cyan
uv run pyinstaller packaging/sidecar.spec --noconfirm
if ($LASTEXITCODE -ne 0) { throw "sidecar spec failed" }

# build_portable.py expects the onefile sidecar at dist/update_sidecar.exe;
# older PyInstaller layouts may nest it — normalize before proceeding.
if (-not (Test-Path "dist/update_sidecar.exe")) {
    $nested = Get-ChildItem "dist" -Recurse -Filter "update_sidecar.exe" -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($nested) { Copy-Item $nested.FullName "dist/update_sidecar.exe" }
    else { throw "update_sidecar.exe not found under dist/" }
}

# --- 4. Inno Setup compiler -------------------------------------------------
Write-Host "[4/8] locate Inno Setup (ISCC)" -ForegroundColor Cyan
$iscc = Get-Command iscc -ErrorAction SilentlyContinue
if (-not $iscc) {
    $candidates = @(
        "$env:ProgramFiles(x86)\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$Root\.tools\innosetup\ISCC.exe"
    )
    $isccPath = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($isccPath) { $iscc = Get-Item $isccPath }
}
if (-not $iscc) {
    Write-Host "  ISCC not found — downloading Inno Setup 6 (silent install into .tools\)..." -ForegroundColor Yellow
    $null = New-Item -ItemType Directory -Force "$Root\.tools"
    $setup = "$Root\.tools\innosetup-installer.exe"
    Invoke-WebRequest -Uri "https://jrsoftware.org/download.php/is.exe" -OutFile $setup
    Start-Process -FilePath $setup -ArgumentList "/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/DIR=$Root\.tools\innosetup" -Wait
    if (-not (Test-Path "$Root\.tools\innosetup\ISCC.exe")) {
        throw "Inno Setup install failed. Install it manually: winget install JRSoftware.InnoSetup, or choco install innosetup"
    }
    $iscc = Get-Item "$Root\.tools\innosetup\ISCC.exe"
}
Write-Host "  using $($iscc.Source)"

# --- 5. Inno installer ------------------------------------------------------
Write-Host "[5/8] compile setup.exe" -ForegroundColor Cyan
& $iscc.Source "/DMyAppVersion=$Version" "packaging/installer.iss"
if ($LASTEXITCODE -ne 0) { throw "iscc failed" }

# --- 6. portable zip ---------------------------------------------------------
Write-Host "[6/8] assemble portable zip" -ForegroundColor Cyan
uv run python scripts/build_portable.py --version $Version
if ($LASTEXITCODE -ne 0) { throw "build_portable failed" }

# --- 7. frozen smoke ---------------------------------------------------------
if (-not $SkipSmoke) {
    Write-Host "[7/8] frozen smoke (offscreen, auto-quit)" -ForegroundColor Cyan
    & "dist\LiveTranslate\LiveTranslate.exe" --smoke
    if ($LASTEXITCODE -ne 0) { throw "--smoke failed (exit $LASTEXITCODE)" }
} else {
    Write-Host "[7/8] smoke skipped" -ForegroundColor Yellow
}

# --- 8. artifact list + sha256 -------------------------------------------------
Write-Host "[8/8] artifacts" -ForegroundColor Cyan
Get-ChildItem "dist" -File |
    Where-Object { $_.Name -notmatch "\.sha256$" } |
    ForEach-Object {
        $hash = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower()
        "$($_.Name)  $([math]::Round($_.Length/1MB,1)) MB  sha256:$hash"
        Set-Content -Path "$($_.FullName).sha256" -Value "$hash" -NoNewline -Encoding ascii
    }
Write-Host "== done ==" -ForegroundColor Green
