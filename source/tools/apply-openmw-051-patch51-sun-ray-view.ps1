param(
    [ValidateRange(1, 32)]
    [int]$Jobs = 16
)

# OpenMW-Android 0.51.0-23 (Patch 51): sun-occlusion ray without terrain rebuilds.
# Applies buildscripts/patches/openmw051-final/apply-android-sun-ray-view-0523.py
# (the 20 Hz sun ray uses the camera as eye point, so cell grid changes no longer
# rebuild an origin-centred terrain/object-paging chunk set on the main thread)
# and rebuilds only OpenMW in WSL (Bullet/OSG keep the 0.51.0-22 release build).
# Writes the stripped libopenmw.so to app/src/main/jniLibs and
# buildscripts/openmw-051-0523-libopenmw.sha256.
#
# Start with: powershell -ExecutionPolicy Bypass -File tools\apply-openmw-051-patch51-sun-ray-view.ps1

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

$BuildScript = Join-Path $ProjectRoot 'tools\build-openmw-051-0523.sh'
$Patcher = Join-Path $ProjectRoot 'buildscripts\patches\openmw051-final\apply-android-sun-ray-view-0523.py'
foreach ($Required in @($BuildScript, $Patcher)) {
    if (-not (Test-Path -LiteralPath $Required)) {
        throw "Patch 51: missing $Required"
    }
}
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw 'Patch 51 requires WSL for the Android native build.'
}

$WslScript = (Convert-WindowsPathToWsl $ProjectRoot) + '/tools/build-openmw-051-0523.sh'
Write-Host "Patch 51: native rebuild in WSL with $Jobs jobs (about 10-20 minutes)..." -ForegroundColor Cyan
& wsl.exe -e bash $WslScript $Jobs
if ($LASTEXITCODE -ne 0) {
    throw "Patch 51: native rebuild failed with exit code $LASTEXITCODE (log: buildscripts\openmw-051-0523-openmw.log)"
}
Write-Host 'Patch 51: PASS - libopenmw.so and openmw-051-0523-libopenmw.sha256 updated.' -ForegroundColor Green
