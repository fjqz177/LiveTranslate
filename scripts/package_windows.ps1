# LiveTranslate Windows one-command packaging (SelfServe P0-A1).
#
# Runs the full release chain on a clean machine:
#   1. sync dev tools           6. Inno setup.exe
#   2. main app spec            7. portable zip
#   3. sidecar spec             8. frozen --smoke
#   4. bundle tools\uv.exe      9. artifact list + sha256
#   5. preload engine variants
#
# Usage:  pwsh -File scripts/package_windows.ps1 [-Version 0.1.0] [-SkipSmoke] [-SkipPreload] [-SetupOnly]
# The same script runs in CI (release.yml) — no divergence between local and CI.
#
# -SkipPreload skips the multi-GB preload venvs (cpu/cu126) and compiles the
# installer without the offline engine components (fast dev iteration; the
# installer then relies on the app's runtime engine install instead).
# -SetupOnly builds ONLY the installer: sync → main spec → uv.exe → iscc
# (implies -SkipPreload, skips sidecar/portable zip/smoke).

param(
    [string]$Version = "",
    [switch]$SkipSmoke,
    [switch]$SkipPreload,
    [switch]$SetupOnly
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not $Version) {
    $Version = (uv run python -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])").Trim()
}
Write-Host "== LiveTranslate packaging v$Version ==" -ForegroundColor Cyan

# --- 1. dev tools -----------------------------------------------------------
Write-Host "[1/9] uv sync (dev group)" -ForegroundColor Cyan
uv sync --locked --group dev
if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }

# --- 2-3. PyInstaller specs -------------------------------------------------
Write-Host "[2/9] build main app onedir" -ForegroundColor Cyan
uv run pyinstaller packaging/livetranslate.spec --noconfirm
if ($LASTEXITCODE -ne 0) { throw "main spec failed" }

if (-not $SetupOnly) {
    Write-Host "[3/9] build update sidecar" -ForegroundColor Cyan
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
} else {
    Write-Host "[3/9] sidecar skipped (-SetupOnly)" -ForegroundColor Yellow
}

# --- 4. bundled uv (engine runtime installer, SelfServe P1-B2) --------------
# Frozen builds install engine variants with the embedded uv; it must ship as
# <install root>\tools\uv.exe (portable zip, Inno install and the raw onedir
# all resolve it there via core/uv_runner.uv_binary()).
Write-Host "[4/9] bundle tools\uv.exe" -ForegroundColor Cyan
$toolsDir = Join-Path $Root "dist\tools"
$null = New-Item -ItemType Directory -Force $toolsDir
$uvExe = Join-Path $toolsDir "uv.exe"
if (-not (Test-Path $uvExe)) {
    # Prefer the dev machine's own uv (version-identical with the toolchain,
    # offline); fall back to a pinned download (CI path). Keep the pinned
    # version in sync with .github/workflows/release.yml.
    $localUv = Get-Command uv -ErrorAction SilentlyContinue
    if ($localUv -and (Test-Path $localUv.Source)) {
        Write-Host "  copying local uv $((& $localUv.Source --version) -join ' ')..." -ForegroundColor Yellow
        Copy-Item $localUv.Source $uvExe
    } else {
        $uvVersion = "0.12.5"
        Write-Host "  downloading uv $uvVersion (pinned)..." -ForegroundColor Yellow
        $uvZip = Join-Path $toolsDir "uv.zip"
        $uvTmp = Join-Path $toolsDir "uv-tmp"
        Invoke-WebRequest -Uri "https://github.com/astral-sh/uv/releases/download/$uvVersion/uv-x86_64-pc-windows-msvc.zip" -OutFile $uvZip
        if (Test-Path $uvTmp) { Remove-Item $uvTmp -Recurse -Force }
        Expand-Archive -Path $uvZip -DestinationPath $uvTmp
        Move-Item (Join-Path $uvTmp "uv.exe") $uvExe -Force
        Remove-Item $uvZip -Force
        Remove-Item $uvTmp -Recurse -Force
    }
}
& $uvExe --version

# --- 4b. bundled CPython (uv's declared interpreter, SelfServe P1-B2) -------
# The frozen app ships tools\python\python.exe and uv venv always uses this
# concrete path — the runtime never discovers/downloads a Python on the user
# machine (eliminates managed-install discovery, version-alias junction trust
# / os error 448 and no-local-python failures). Source: the uv-managed
# CPython 3.12 that `uv sync` (step 1) just ensured exists; copy the REAL
# versioned dir, never the alias junction.
Write-Host "[4b/9] bundle tools\python (uv-managed CPython 3.12)" -ForegroundColor Cyan
$pyRoot = Join-Path $env:APPDATA "uv\python"
$pyDir = Get-ChildItem $pyRoot -Directory -Filter "cpython-3.12.*-windows-x86_64-none" -ErrorAction SilentlyContinue |
    Sort-Object Name -Descending | Select-Object -First 1
if (-not $pyDir) { throw "uv-managed CPython 3.12 not found under $pyRoot (step 1 sync should have installed it)" }
$pyTarget = Join-Path $toolsDir "python"
if (Test-Path $pyTarget) { Remove-Item $pyTarget -Recurse -Force }
Copy-Item $pyDir.FullName $pyTarget -Recurse
if (-not (Test-Path (Join-Path $pyTarget "python.exe"))) { throw "bundled python.exe missing after copy" }
& (Join-Path $pyTarget "python.exe") --version

# --- 5. preload engine variants (offline installer components, P2-C1) -------
# Regenerate the pinned variant requirements (fast; reuses uv.lock), then
# build the cpu/cu126 venvs under dist/preload for installer.iss Components.
if (-not $SkipPreload -and -not $SetupOnly) {
    Write-Host "[5/9] preload engine variants (cpu, cu126)" -ForegroundColor Cyan
    uv run python scripts/build_runtime_variants.py
    if ($LASTEXITCODE -ne 0) { throw "build_runtime_variants failed" }
    uv run python scripts/build_preload.py --variants cpu,cu126
    if ($LASTEXITCODE -ne 0) { throw "build_preload failed" }
    $isccDefines = "/DMyAppVersion=$Version"
} else {
    Write-Host "[5/9] preload skipped (-SkipPreload: installer without offline engine components)" -ForegroundColor Yellow
    $isccDefines = "/DMyAppVersion=$Version /DSkipPreload"
}

# --- 6. Inno Setup compiler -------------------------------------------------
Write-Host "[6/9] locate Inno Setup (ISCC)" -ForegroundColor Cyan
# Keep one canonical string path: Get-Command yields ApplicationInfo(.Source)
# while the candidate scan yields plain strings/FileInfo — mixing them broke
# .Source access (empty on FileInfo).
$isccExe = $null
$cmd = Get-Command iscc -ErrorAction SilentlyContinue
if ($cmd) { $isccExe = $cmd.Source }
if (-not $isccExe) {
    $candidates = @(
        "$env:ProgramFiles(x86)\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "$Root\.tools\innosetup\ISCC.exe"
    )
    $isccExe = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $isccExe) {
    Write-Host "  ISCC not found — installing Inno Setup 6..." -ForegroundColor Yellow
    # Prefer winget (Windows 10/11, resilient download); fall back to the
    # official silent installer into .tools\ (size-checked: jrsoftware.org
    # can return a truncated file on flaky networks).
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        winget install --id JRSoftware.InnoSetup -e --silent --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) { throw "winget install JRSoftware.InnoSetup failed" }
    } else {
        $null = New-Item -ItemType Directory -Force "$Root\.tools"
        $setup = "$Root\.tools\innosetup-installer.exe"
        Invoke-WebRequest -Uri "https://jrsoftware.org/download.php/is.exe" -OutFile $setup
        if ((Get-Item $setup).Length -lt 1MB) {
            throw "Inno Setup download corrupt ($((Get-Item $setup).Length) bytes) — install manually: winget install JRSoftware.InnoSetup"
        }
        Start-Process -FilePath $setup -ArgumentList "/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/DIR=$Root\.tools\innosetup" -Wait
    }
    # Re-scan after install (winget lands in Program Files, the direct
    # installer in .tools\).
    $candidates = @(
        "$env:ProgramFiles(x86)\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "$Root\.tools\innosetup\ISCC.exe"
    )
    $isccExe = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $isccExe) { throw "Inno Setup install failed. Install it manually: winget install JRSoftware.InnoSetup" }
}
Write-Host "  using $isccExe"

# --- 6b. Inno installer ------------------------------------------------------
Write-Host "[6b/9] compile setup.exe" -ForegroundColor Cyan
& $isccExe $isccDefines.Split(" ") "packaging/installer.iss"
if ($LASTEXITCODE -ne 0) { throw "iscc failed" }

# --- 7. portable zip ---------------------------------------------------------
if (-not $SetupOnly) {
    Write-Host "[7/9] assemble portable zip" -ForegroundColor Cyan
    uv run python scripts/build_portable.py --version $Version
    if ($LASTEXITCODE -ne 0) { throw "build_portable failed" }
} else {
    Write-Host "[7/9] portable zip skipped (-SetupOnly)" -ForegroundColor Yellow
}

# --- 8. frozen smoke ---------------------------------------------------------
if (-not $SkipSmoke -and -not $SetupOnly) {
    Write-Host "[8/9] frozen smoke (offscreen, auto-quit)" -ForegroundColor Cyan
    & "dist\LiveTranslate\LiveTranslate.exe" --smoke
    if ($LASTEXITCODE -ne 0) { throw "--smoke failed (exit $LASTEXITCODE)" }
} else {
    Write-Host "[8/9] smoke skipped" -ForegroundColor Yellow
}

# --- 9. artifact list + sha256 -------------------------------------------------
Write-Host "[9/9] artifacts" -ForegroundColor Cyan
Get-ChildItem "dist" -File |
    Where-Object { $_.Name -notmatch "\.sha256$" } |
    ForEach-Object {
        $hash = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower()
        "$($_.Name)  $([math]::Round($_.Length/1MB,1)) MB  sha256:$hash"
        Set-Content -Path "$($_.FullName).sha256" -Value "$hash" -NoNewline -Encoding ascii
    }
Write-Host "== done ==" -ForegroundColor Green
