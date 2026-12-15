param(
    [ValidateRange(1, 32)]
    [int]$Jobs = 16
)

# OpenMW-Android 0.51.0-23: gl4es rebuild with the linear shader preprocessor.
# Applies buildscripts/patches/gl4es/apply-linear-preproc.py and rebuilds only
# libGL.so in WSL (a minute or two; OpenMW itself is not rebuilt). Writes
# libGL.so to app/src/main/jniLibs and buildscripts/gl4es-0523-libGL.sha256.
#
# Start with: powershell -ExecutionPolicy Bypass -File tools\apply-gl4es-0523-linear-preproc.ps1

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

$BuildScript = Join-Path $ProjectRoot 'tools\build-gl4es-0523.sh'
$Patcher = Join-Path $ProjectRoot 'buildscripts\patches\gl4es\apply-linear-preproc.py'
foreach ($Required in @($BuildScript, $Patcher)) {
    if (-not (Test-Path -LiteralPath $Required)) {
        throw "gl4es 0.51.0-23: missing $Required"
    }
}
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw 'gl4es 0.51.0-23 requires WSL for the Android native build.'
}

$WslScript = (Convert-WindowsPathToWsl $ProjectRoot) + '/tools/build-gl4es-0523.sh'
Write-Host "gl4es 0.51.0-23: rebuilding libGL.so in WSL with $Jobs jobs..." -ForegroundColor Cyan
& wsl.exe -e bash $WslScript $Jobs
if ($LASTEXITCODE -ne 0) {
    throw "gl4es 0.51.0-23: rebuild failed with exit code $LASTEXITCODE (log: buildscripts\gl4es-0523-build.log)"
}
Write-Host 'gl4es 0.51.0-23: PASS - libGL.so and gl4es-0523-libGL.sha256 updated.' -ForegroundColor Green
