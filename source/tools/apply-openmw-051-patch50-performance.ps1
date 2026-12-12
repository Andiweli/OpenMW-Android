param(
    [ValidateRange(1, 32)]
    [int]$Jobs = 16
)

# OpenMW-Android 0.51.0-22 (Patch 50): performance build.
# Applies buildscripts/patches/openmw051-final/apply-android-performance-0522.py
# (VSync swap interval, N-vblank present pacing, unified-optics sun occlusion,
# optional perf log / Bullet sun ray) and rebuilds Bullet, OSG and OpenMW with
# -O3 -DNDEBUG and ThinLTO in WSL. Writes the stripped libopenmw.so to
# app/src/main/jniLibs and buildscripts/openmw-051-0522-libopenmw.sha256.
#
# Start with: powershell -ExecutionPolicy Bypass -File tools\apply-openmw-051-patch50-performance.ps1

$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path

function Convert-WindowsPathToWsl([string]$WindowsPath) {
    if ($WindowsPath -notmatch '^([A-Za-z]):(?:\\(.*))?$') {
        throw "Unsupported project path for WSL: $WindowsPath"
    }
    $DriveLetter = $Matches[1].ToLowerInvariant()
    $RelativePart = $Matches[2]
    if ([string]::IsNullOrWhiteSpace($RelativePart)) {
        return "/mnt/$DriveLetter"
    }
    return "/mnt/$DriveLetter/" + (($RelativePart -replace '\\', '/').TrimStart('/'))
}

$BuildScript = Join-Path $ProjectRoot 'tools\build-openmw-051-0522.sh'
$Patcher = Join-Path $ProjectRoot 'buildscripts\patches\openmw051-final\apply-android-performance-0522.py'
foreach ($Required in @($BuildScript, $Patcher)) {
    if (-not (Test-Path -LiteralPath $Required)) {
        throw "Patch 50: missing $Required"
    }
}
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw 'Patch 50 requires WSL for the Android native build.'
}

$WslScript = (Convert-WindowsPathToWsl $ProjectRoot) + '/tools/build-openmw-051-0522.sh'
Write-Host "Patch 50: native rebuild in WSL with $Jobs jobs (about 20-30 minutes)..." -ForegroundColor Cyan
& wsl.exe -e bash $WslScript $Jobs
if ($LASTEXITCODE -ne 0) {
    throw "Patch 50: native rebuild failed with exit code $LASTEXITCODE (logs: buildscripts\openmw-051-0522-*.log)"
}
Write-Host 'Patch 50: PASS - libopenmw.so and openmw-051-0522-libopenmw.sha256 updated.' -ForegroundColor Green
