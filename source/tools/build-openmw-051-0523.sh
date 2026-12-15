#!/usr/bin/env bash
# OpenMW-Android 0.51.0-23 native rebuild (run inside WSL).
#
#  - applies buildscripts/patches/openmw051-final/apply-android-sun-ray-view-0523.py
#    (sun-occlusion ray uses the camera as eye point, no terrain chunk rebuilds
#    on cell grid changes)
#  - rebuilds only OpenMW; Bullet and OSG keep the -O3 -DNDEBUG / ThinLTO build of
#    tools/build-openmw-051-0522.sh (that script must have run once before)
#  - installs the stripped libopenmw.so into app/src/main/jniLibs and writes
#    buildscripts/openmw-051-0523-libopenmw.sha256 for the Gradle payload gate
#
# Usage: wsl bash tools/build-openmw-051-0523.sh [jobs]
set -euo pipefail

JOBS="${1:-$(nproc)}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT="$(cd "$SCRIPT_DIR/.." && pwd)"
# The CMake caches were created under this exact (lower-case) path.
BS="/mnt/e/Development/Android/OpenMW/openmw-android/buildscripts"
SUPER="$BS/build/arm64"
SOURCE="$SUPER/openmw-prefix/src/openmw"
BUILD="$SUPER/openmw-prefix/src/openmw-build"
TOOLBIN="$BS/toolchain/ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
JNI="$PROJECT/app/src/main/jniLibs/arm64-v8a/libopenmw.so"
SYMBOLS="$PROJECT/buildscripts/symbols/arm64-v8a/libopenmw.so"
LOG="$BS/openmw-051-0523-openmw.log"

[[ -f "$SUPER/command_wrapper.sh" && -f "$SOURCE/CMakeLists.txt" && -f "$BUILD/CMakeCache.txt" ]] || {
    echo "ERROR: native build tree missing under $SUPER" >&2; exit 71; }
# The release flags of 0.51.0-22 must already be in the OpenMW cache.
grep -Eq '^CMAKE_CXX_FLAGS:.*-O3 -DNDEBUG -flto=thin' "$BUILD/CMakeCache.txt" || {
    echo "ERROR: run tools/build-openmw-051-0522.sh first (release flags missing)" >&2; exit 72; }

cd "$SUPER"
# CC/CXX/PATH of the pinned NDK toolchain.
source ./command_wrapper.sh true

python3 "$BS/patches/openmw051-final/apply-android-performance-0522.py" "$SOURCE"
python3 "$BS/patches/openmw051-final/apply-android-sun-ray-view-0523.py" "$SOURCE"
RM="$SOURCE/apps/openmw/mwrender/renderingmanager.cpp"
grep -Fq 'OPENMW_ANDROID_0522_PERFORMANCE' "$RM" || exit 73
grep -Fq 'OPENMW_ANDROID_0523_SUN_RAY_VIEW' "$RM" || exit 74

echo "==> OpenMW (sun-ray eye point fix)"
cmake --build "$BUILD" --target openmw --parallel "$JOBS" > "$LOG" 2>&1 || {
    echo "ERROR: OpenMW build failed, see $LOG" >&2; tail -30 "$LOG" >&2; exit 75; }

mapfile -t BUILT < <(find "$BUILD" -type f -name 'libopenmw.so')
[[ ${#BUILT[@]} -eq 1 ]] || { echo "ERROR: expected one libopenmw.so, found ${#BUILT[@]}" >&2; exit 77; }

mkdir -p "$(dirname "$SYMBOLS")" "$(dirname "$JNI")"
cp -f "${BUILT[0]}" "$SYMBOLS"
cp -f "${BUILT[0]}" "$JNI"
"$TOOLBIN/llvm-strip" --strip-unneeded "$JNI"
[[ $(stat -c %s "$JNI") -lt $(stat -c %s "$SYMBOLS") ]] || exit 78
if "$TOOLBIN/llvm-readelf" -S "$JNI" | grep -Eq '\.debug_(info|line|str|abbrev)'; then exit 79; fi
grep -aFq 'OpenMW 0.51.0' "$JNI" || exit 80
grep -aFq 'OPENMW_ANDROID_SWAP_INTERVAL' "$JNI" || exit 81
grep -aFq 'OPENMW_ANDROID_SUN_RAY' "$JNI" || exit 82
grep -aFq 'OPENMW_BEST_ATTACK' "$JNI" || exit 83
grep -aFq 'OpenMW-Perf' "$JNI" || exit 84
grep -aFq 'OPENMW_ANDROID_REFRESH_HZ' "$JNI" || exit 85

sha256sum "$JNI" | awk -v f="$JNI" '{print $1 "  " f}' > "$PROJECT/buildscripts/openmw-051-0523-libopenmw.sha256"
echo "OpenMW 0.51.0-23 native rebuild: PASS"
ls -l "$JNI" "$SYMBOLS"
cat "$PROJECT/buildscripts/openmw-051-0523-libopenmw.sha256"
