# One-command installer for creator-tools (War Room + 4-Model Board + HyperFrames + Mixer)
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "`n=== creator-tools installer ===" -ForegroundColor Cyan

function Check-Cmd($name, $hint) {
    if (-not (Get-Command $name -ErrorAction SilentlyContinue)) {
        Write-Host "[MISSING] $name — $hint" -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] $name found" -ForegroundColor Green
}

Check-Cmd "python" "Install Python 3.12+ from python.org"
Check-Cmd "node"   "Install Node.js 22.19+ from nodejs.org"
Check-Cmd "ffmpeg" "Install FFmpeg (winget install Gyan.FFmpeg)"
Check-Cmd "ffprobe" "FFprobe ships with FFmpeg"

$nodeVer = (node -v).Trim().TrimStart("v").Split(".")
if ([int]$nodeVer[0] -lt 22 -or ([int]$nodeVer[0] -eq 22 -and [int]$nodeVer[1] -lt 19)) {
    Write-Host "[WARN] Node $($nodeVer -join '.') < 22.19 — HyperFrames requires Node 22.19+" -ForegroundColor Yellow
}

# 1. Create venv if missing
$Venv = Join-Path $Root ".venv"
$VenvPy = Join-Path $Venv "Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Host "`n[1/4] Creating Python virtual environment..." -ForegroundColor Cyan
    python -m venv $Venv
} else {
    Write-Host "`n[1/4] Using existing .venv" -ForegroundColor Green
}

# 2. Install Python dependencies
Write-Host "[2/4] Installing Python dependencies..." -ForegroundColor Cyan
& $VenvPy -m pip install --upgrade pip
if (Test-Path (Join-Path $Root "requirements-lock.txt")) {
    & $VenvPy -m pip install -r (Join-Path $Root "requirements.txt")
} else {
    & $VenvPy -m pip install -r (Join-Path $Root "requirements.txt")
}

# 3. Install pinned HyperFrames / GSAP / Three.js
Write-Host "[3/4] Installing pinned HyperFrames + GSAP + Three.js..." -ForegroundColor Cyan
npm ci --ignore-scripts --prefix (Join-Path $Root "studio\hf")

# 4. Verify runtime health
Write-Host "[4/4] Verifying HyperFrames health..." -ForegroundColor Cyan
& $VenvPy -c "import sys; sys.path.insert(0, r'$Root'); from studio import hf; probs = hf.problems(); print('HF version:', hf.pinned_version(), '| problems:', probs); sys.exit(1 if probs else 0)"

if (Get-Command "claude" -ErrorAction SilentlyContinue) {
    Write-Host "[OK] claude CLI detected (optional — powers Opus/Sonnet board members)" -ForegroundColor Green
} else {
    Write-Host "[INFO] claude CLI not found (optional — install only if running the 4-model board locally)" -ForegroundColor Yellow
}

Write-Host "`n=== INSTALL COMPLETE ===" -ForegroundColor Green
Write-Host "Launch Hound + War Room:  .\.venv\Scripts\python.exe -m studio board --channel mode_b --port 8799"
Write-Host "Open in browser:          http://127.0.0.1:8799"
Write-Host "English War Room view:    http://127.0.0.1:8799/room/<card_id>?lang=en"
Write-Host "Render a Short directly:  .\.venv\Scripts\python.exe -m studio.short path\to\story.json`n"
