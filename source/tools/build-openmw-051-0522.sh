#!/usr/bin/env bash
# OpenMW-Android 0.51.0-22 native rebuild (run inside WSL).
#
#  - applies buildscripts/patches/openmw051-final/apply-android-performance-0522.py
#  - rebuilds Bullet, OSG and OpenMW with release flags -O3 -DNDEBUG and ThinLTO
#    (asserts were active before: CMAKE_<LANG>_FLAGS_RELEASE was empty)
#  - installs the stripped libopenmw.so into app/src/main/jniLibs and writes
#    buildscripts/openmw-051-0522-libopenmw.sha256 for the Gradle payload gate
#
# Usage: wsl bash tools/build-openmw-051-0522.sh [jobs]
set -euo pipefail

JOBS="${1:-$(nproc)}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT="$(cd "$SCRIPT_DIR/.." && pwd)"
# The CMake caches were created under this exact (lower-case) path.
BS="/mnt/e/Development/Android/OpenMW/openmw-android/buildscripts"
SUPER="$BS/build/arm64"
SOURCE="$SUPER/openmw-prefix/src/openmw"
TOOLBIN="$BS/toolchain/ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
JNI="$PROJECT/app/src/main/jniLibs/arm64-v8a/libopenmw.so"
SYMBOLS="$PROJECT/buildscripts/symbols/arm64-v8a/libopenmw.so"

[[ -f "$SUPER/command_wrapper.sh" && -f "$SOURCE/CMakeLists.txt" ]] || {
    echo "ERROR: native build tree missing under $SUPER" >&2; exit 71; }

cd "$SUPER"
# CC/CXX/PATH of the pinned NDK toolchain.
source ./command_wrapper.sh true

python3 "$BS/patches/openmw051-final/apply-android-performance-0522.py" "$SOURCE"
grep -Fq 'OPENMW_ANDROID_0522_PERFORMANCE' "$SOURCE/apps/openmw/mwrender/renderingmanager.cpp" || exit 72
grep -Fq 'OPENMW_ANDROID_0522_PERFORMANCE' "$SOURCE/components/sdlutil/sdlgraphicswindow.cpp" || exit 73
grep -Fq 'OPENMW_ANDROID_0522_PRESENT_PACING' "$SOURCE/components/sdlutil/sdlgraphicswindow.cpp" || exit 74

INC="-I$BS/prefix/arm64/include/"
CFLAGS_NEW="$INC -fPIC -O3 -DNDEBUG -flto=thin"
CXXFLAGS_NEW="$INC -fPIC -frtti -fexceptions -O3 -DNDEBUG -flto=thin"
LDFLAGS_NEW="-fPIC -Wl,--undefined-version -flto=thin -Wl,-plugin-opt=-emulated-tls -fuse-ld=lld"

reconfigure() {
    local dir="$1" cxxprefix="$2"
    cmake -S "$(grep '^CMAKE_HOME_DIRECTORY:' "$dir/CMakeCache.txt" | cut -d= -f2-)" -B "$dir" \
        -DCMAKE_C_FLAGS="$CFLAGS_NEW" \
        -DCMAKE_CXX_FLAGS="$cxxprefix$CXXFLAGS_NEW" \
        -DCMAKE_SHARED_LINKER_FLAGS="$LDFLAGS_NEW" \
        -DCMAKE_MODULE_LINKER_FLAGS="$LDFLAGS_NEW" \
        -DCMAKE_EXE_LINKER_FLAGS="$LDFLAGS_NEW" > /dev/null
}

echo "==> Bullet (-DNDEBUG, ThinLTO)"
reconfigure "$SUPER/bullet-prefix/src/bullet-build" ""
cmake --build "$SUPER/bullet-prefix/src/bullet-build" --target install --parallel "$JOBS" > "$BS/openmw-051-0522-bullet.log" 2>&1

echo "==> OSG (-DNDEBUG, ThinLTO)"
reconfigure "$SUPER/osg-prefix/src/osg-build" "-Dauto_ptr=unique_ptr "
cmake --build "$SUPER/osg-prefix/src/osg-build" --target install --parallel "$JOBS" > "$BS/openmw-051-0522-osg.log" 2>&1

echo "==> OpenMW (-DNDEBUG, ThinLTO, performance patch)"
reconfigure "$SUPER/openmw-prefix/src/openmw-build" ""
cmake --build "$SUPER/openmw-prefix/src/openmw-build" --target openmw --parallel "$JOBS" > "$BS/openmw-051-0522-openmw.log" 2>&1

mapfile -t BUILT < <(find "$SUPER/openmw-prefix/src/openmw-build" -type f -name 'libopenmw.so')
[[ ${#BUILT[@]} -eq 1 ]] || { echo "ERROR: expected one libopenmw.so, found ${#BUILT[@]}" >&2; exit 77; }

mkdir -p "$(dirname "$SYMBOLS")" "$(dirname "$JNI")"
cp -f "${BUILT[0]}" "$SYMBOLS"
cp -f "${BUILT[0]}" "$JNI"
"$TOOLBIN/llvm-strip" --strip-unneeded "$JNI"
[[ $(stat -c %s "$JNI") -lt $(stat -c %s "$SYMBOLS") ]] || exit 78
if "$TOOLBIN/llvm-readelf" -S "$JNI" | grep -Eq '\.debug_(info|line|str|abbrev)'; then exit 79; fi
grep -aFq 'OpenMW 0.51.0' "$JNI" || exit 80
grep -aFq 'OPENMW_ANDROID_SWAP_INTERVAL' "$JNI" || exit 81
# Chain-name compares are folded into integer immediates at -O3, so check
# the patch's runtime switches instead of the technique name.
grep -aFq 'OPENMW_ANDROID_SUN_RAY' "$JNI" || exit 82
grep -aFq 'OpenMW-Perf' "$JNI" || exit 84
grep -aFq 'OPENMW_ANDROID_REFRESH_HZ' "$JNI" || exit 85
grep -aFq 'OPENMW_BEST_ATTACK' "$JNI" || exit 83

sha256sum "$JNI" | awk -v f="$JNI" '{print $1 "  " f}' > "$PROJECT/buildscripts/openmw-051-0522-libopenmw.sha256"
echo "OpenMW 0.51.0-22 native rebuild: PASS"
ls -l "$JNI" "$SYMBOLS"
cat "$PROJECT/buildscripts/openmw-051-0522-libopenmw.sha256"
