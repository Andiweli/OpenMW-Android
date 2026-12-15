param(
    [ValidateRange(1, 32)]
    [int]$Jobs = 16
)

# OpenMW-Android 0.51.0-24 (Patches 52-55, issue #22): Korean.
# Applies, in buildscripts/patches/openmw051-final:
#   52 apply-android-utf8-content.py     plugins chosen in the launcher are read as UTF-8
#   53 apply-android-korean-topics.py    Korean dialogue topics, captions, journal index
#   54 apply-android-video-subtitles.py  .srt subtitles for videos
#   55 apply-android-voice-subtitles.py  subtitles that stay while the voice plays (opt-in)
# and rebuilds only OpenMW in WSL (Bullet/OSG keep the 0.51.0-22 release build).
# Writes the stripped libopenmw.so to app/src/main/jniLibs and
# buildscripts/openmw-051-0524-libopenmw.sha256.
#
# Start with: powershell -ExecutionPolicy Bypass -File tools\apply-openmw-051-patch52-korean.ps1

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

$BuildScript = Join-Path $ProjectRoot 'tools\build-openmw-051-0524.sh'
$PatchDir = Join-Path $ProjectRoot 'buildscripts\patches\openmw051-final'
$Required = @($BuildScript) + (@(
    'apply-android-sun-ray-view-0523.py',
    'apply-android-utf8-content.py',
    'androidcontentencoding.hpp',
    'apply-android-korean-topics.py',
    'apply-android-video-subtitles.py',
    'apply-android-voice-subtitles.py'
) | ForEach-Object { Join-Path $PatchDir $_ })
foreach ($File in $Required) {
    if (-not (Test-Path -LiteralPath $File)) {
        throw "Patch 52: missing $File"
    }
}
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw 'Patch 52 requires WSL for the Android native build.'
}

$WslScript = (Convert-WindowsPathToWsl $ProjectRoot) + '/tools/build-openmw-051-0524.sh'
Write-Host "Patch 52: native rebuild in WSL with $Jobs jobs (about 10-20 minutes)..." -ForegroundColor Cyan
& wsl.exe -e bash $WslScript $Jobs
if ($LASTEXITCODE -ne 0) {
    throw "Patch 52: native rebuild failed with exit code $LASTEXITCODE (log: buildscripts\openmw-051-0524-openmw.log)"
}
Write-Host 'Patch 52: PASS - libopenmw.so and openmw-051-0524-libopenmw.sha256 updated.' -ForegroundColor Green
