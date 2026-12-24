param(
    [ValidateRange(1, 32)]
    [int]$Jobs = 16
)

# OpenMW-Android 0.52: builds the game engine in WSL and installs it into the app
# (libopenmw.so, engine resources, buildscripts/openmw-052-0001-libopenmw.sha256).
# Only needed after a change in buildscripts/patches/openmw052.
# The first run takes about 30-40 minutes, later runs only rebuild what changed.
#
# Start with: powershell -ExecutionPolicy Bypass -File tools\build-openmw-052.ps1

$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ($ProjectRoot -notmatch '^([A-Za-z]):\\(.*)$') { throw "Unsupported project path for WSL: $ProjectRoot" }
$WslRoot = '/mnt/' + $Matches[1].ToLowerInvariant() + '/' + ($Matches[2] -replace '\\', '/')

foreach ($File in @('tools\build-openmw-052.sh', 'buildscripts\patches\openmw052\apply-all.sh',
        'buildscripts\prefix\arm64\lib\libosg.a')) {
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot $File))) { throw "Missing: $File" }
}
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) { throw 'The native build needs WSL.' }

Write-Host "OpenMW 0.52: native build in WSL with $Jobs jobs..." -ForegroundColor Cyan
& wsl.exe -e bash "$WslRoot/tools/build-openmw-052.sh" $Jobs
if ($LASTEXITCODE -ne 0) {
    throw "OpenMW 0.52: native build failed with exit code $LASTEXITCODE (log: buildscripts\openmw-052-0001-openmw.log)"
}
Write-Host 'OpenMW 0.52: PASS - library, resources and checksum updated.' -ForegroundColor Green
