param(
    [ValidateRange(1, 32)]
    [int]$Jobs = 6
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path

function Read-Lf([string]$Path) {
    return ([IO.File]::ReadAllText($Path) -replace "`r`n", "`n")
}

function Write-Utf8Lf([string]$Path, [string]$Text) {
    $Text = $Text -replace "`r`n", "`n"
    [IO.File]::WriteAllText($Path, $Text, [Text.UTF8Encoding]::new($false))
}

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

$PatchDir = Join-Path $ProjectRoot 'buildscripts\patches\openmw051-final'
$Patcher = Join-Path $PatchDir 'apply-android-best-attack.py'
$PrepareScript = Join-Path $ProjectRoot 'tools\prepare-openmw-051-runtime.ps1'
$BuildRuntimeScript = Join-Path $ProjectRoot 'tools\build-openmw-051-runtime.ps1'
$CMakeFile = Join-Path $ProjectRoot 'buildscripts\CMakeLists.txt'

$SourceRoot = Join-Path $ProjectRoot 'buildscripts\build\arm64\openmw-prefix\src\openmw'
$BuildRoot = Join-Path $ProjectRoot 'buildscripts\build\arm64\openmw-prefix\src\openmw-build'
$JniLib = Join-Path $ProjectRoot 'app\src\main\jniLibs\arm64-v8a\libopenmw.so'
$SymbolLib = Join-Path $ProjectRoot 'buildscripts\symbols\arm64-v8a\libopenmw.so'
$Patch39Sha = Join-Path $ProjectRoot 'buildscripts\openmw-051-patch39-libopenmw.sha256'
$RuntimeSha = Join-Path $ProjectRoot 'buildscripts\openmw-051-runtime-libopenmw.sha256'

foreach ($Required in @($Patcher, $PrepareScript, $BuildRuntimeScript, $CMakeFile)) {
    if (-not (Test-Path -LiteralPath $Required)) {
        throw "Patch 46 requires the completed Patch-45 project and the Patch-46 files. Missing: $Required"
    }
}

# Patch 46 is already listed in CMakeLists.txt and prepare-openmw-051-runtime.ps1,
# so future clean native rebuilds include it.
foreach ($Token in @('apply-android-best-attack.py <SOURCE_DIR>')) {
    if (-not (Read-Lf $CMakeFile).Contains($Token)) {
        throw "Patch 46: CMakeLists.txt does not run $Token"
    }
    if (-not (Read-Lf $PrepareScript).Contains($Token)) {
        throw "Patch 46: prepare-openmw-051-runtime.ps1 does not run $Token"
    }
}

$HasBuildTree = (Test-Path -LiteralPath $SourceRoot) -and
                (Test-Path -LiteralPath (Join-Path $BuildRoot 'CMakeCache.txt'))

if (-not $HasBuildTree) {
    Write-Host 'Patch 46: native OpenMW build tree is absent; recreating through the normal 0.51 pipeline...' -ForegroundColor Yellow
    & $BuildRuntimeScript -Jobs $Jobs
    if ($LASTEXITCODE -ne 0) {
        throw "Patch 46: OpenMW runtime recreation failed with exit code $LASTEXITCODE"
    }
}

if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw 'Patch 46 requires WSL for the Android native build.'
}

$WslProject = Convert-WindowsPathToWsl $ProjectRoot
$WindowsHelper = Join-Path $ProjectRoot 'tools\.openmw-051-patch46.sh'
$WslHelper = "$WslProject/tools/.openmw-051-patch46.sh"

$ShellScript = @'
#!/usr/bin/env bash
set -euo pipefail

PROJECT="${OPENMW_PATCH46_PROJECT:?OPENMW_PATCH46_PROJECT is required}"
JOBS="${OPENMW_PATCH46_JOBS:?OPENMW_PATCH46_JOBS is required}"

SOURCE="$PROJECT/buildscripts/build/arm64/openmw-prefix/src/openmw"
BUILD="$PROJECT/buildscripts/build/arm64/openmw-prefix/src/openmw-build"
PATCHER="$PROJECT/buildscripts/patches/openmw051-final/apply-android-best-attack.py"
CHARACTER="$SOURCE/apps/openmw/mwmechanics/character.cpp"
JNI="$PROJECT/app/src/main/jniLibs/arm64-v8a/libopenmw.so"
SYMBOLS="$PROJECT/buildscripts/symbols/arm64-v8a/libopenmw.so"
STRIP="$PROJECT/buildscripts/toolchain/ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip"
READELF="$PROJECT/buildscripts/toolchain/ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-readelf"

[[ -f "$SOURCE/CMakeLists.txt" && -f "$BUILD/CMakeCache.txt" ]] || exit 71
[[ -x "$STRIP" && -x "$READELF" ]] || exit 72

python3 "$PATCHER" "$SOURCE"

grep -Fq 'OPENMW_ANDROID_051_BEST_ATTACK_MODE' "$CHARACTER" || exit 73
grep -Fq 'std::getenv("OPENMW_BEST_ATTACK")' "$CHARACTER" || exit 74
grep -Fq '#include <cstdlib>' "$CHARACTER" || exit 75

touch "$CHARACTER"

echo "Patch 46 source verification: PASS"
echo "Rebuilding the character controller only..."
cmake --build "$BUILD" --target openmw --parallel "$JOBS"

find "$BUILD" -type f -path '*mwmechanics*character.cpp.o' -print -quit | grep -q . || exit 76

mapfile -t BUILT_LIBS < <(find "$BUILD" -type f -name 'libopenmw.so' -print)
[[ ${#BUILT_LIBS[@]} -eq 1 ]] || {
    echo "ERROR: expected one built libopenmw.so, found ${#BUILT_LIBS[@]}" >&2
    exit 77
}
BUILT_LIB="${BUILT_LIBS[0]}"

mkdir -p "$(dirname "$SYMBOLS")" "$(dirname "$JNI")"
cp -f "$BUILT_LIB" "$SYMBOLS"
cp -f "$BUILT_LIB" "$JNI"
"$STRIP" --strip-unneeded "$JNI"

[[ $(stat -c %s "$JNI") -lt $(stat -c %s "$SYMBOLS") ]] || exit 78
if "$READELF" -S "$JNI" 2>/dev/null | grep -Eq '\.debug_(info|line|str|abbrev)'; then
    exit 79
fi

# The environment variable name is a string literal, so it survives LTO and stripping.
grep -aFq 'OPENMW_BEST_ATTACK' "$JNI" || exit 80

echo "Patch 46 native rebuild: PASS"
'@

[IO.File]::WriteAllText(
    $WindowsHelper,
    ($ShellScript -replace "`r`n", "`n"),
    [Text.UTF8Encoding]::new($false)
)

try {
    & wsl.exe env "OPENMW_PATCH46_PROJECT=$WslProject" "OPENMW_PATCH46_JOBS=$Jobs" bash $WslHelper
    if ($LASTEXITCODE -ne 0) {
        throw "Patch 46 native rebuild failed with exit code $LASTEXITCODE"
    }
}
finally {
    Remove-Item -LiteralPath $WindowsHelper -Force -ErrorAction SilentlyContinue
}

foreach ($Required in @($JniLib, $SymbolLib)) {
    if (-not (Test-Path -LiteralPath $Required)) {
        throw "Patch 46 post-build verification failed: missing $Required"
    }
}

$ActualSha = (Get-FileHash -Algorithm SHA256 -LiteralPath $JniLib).Hash.ToLowerInvariant()
$ShaLine = "$ActualSha  $JniLib`n"
[IO.File]::WriteAllText($Patch39Sha, $ShaLine, [Text.UTF8Encoding]::new($false))
[IO.File]::WriteAllText($RuntimeSha, $ShaLine, [Text.UTF8Encoding]::new($false))

Write-Host ''
Write-Host 'OpenMW 0.51 Patch 46 best attack mode: PASS' -ForegroundColor Green
Write-Host 'Scope: the player''s "Always use best attack" choice (OPENMW_BEST_ATTACK = average, max or min)'
Write-Host 'NPC attacks: unchanged'
Write-Host "JNI SHA-256: $ActualSha"
Write-Host ''
Write-Host 'Build the APK normally, turn on the best attack in the game options and pick the mode in the launcher.'
