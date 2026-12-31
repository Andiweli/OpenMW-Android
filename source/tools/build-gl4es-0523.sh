#!/usr/bin/env bash
# OpenMW-Android 0.51.0-23 gl4es rebuild (run inside WSL).
#
#  - applies buildscripts/patches/gl4es/apply-linear-preproc.py (linear shader
#    preprocessor; the old per-token strcat made every shader conversion
#    quadratic and caused the shader freezes in game)
#  - applies apply-dxt-pass.py (DXT textures stay compressed where the GPU reads
#    them), apply-shader-cache.py (converted shaders kept between sessions),
#    apply-late-init.py (no hang on a black screen at the start) and
#    apply-vertex-pool.py (static meshes in shared buffers)
#  - rebuilds only gl4es (libGL.so) with the same ndk-build command as the
#    CMake superbuild, so OpenMW/OSG are not touched
#  - installs libGL.so into app/src/main/jniLibs and buildscripts/prefix and
#    writes buildscripts/gl4es-0523-libGL.sha256 for the Gradle payload gate
#
# Usage: wsl bash tools/build-gl4es-0523.sh [jobs]
set -euo pipefail

JOBS="${1:-$(nproc)}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT="$(cd "$SCRIPT_DIR/.." && pwd)"
# The CMake caches were created under this exact (lower-case) path.
BS="/mnt/e/Development/Android/OpenMW/openmw-android/buildscripts"
SUPER="$BS/build/arm64"
SOURCE="$SUPER/gl4es-prefix/src/gl4es"
BUILD="$SUPER/gl4es-prefix/src/gl4es-build"
JNI="$PROJECT/app/src/main/jniLibs/arm64-v8a/libGL.so"

[[ -f "$SUPER/command_wrapper.sh" && -f "$SOURCE/Android.mk" && -d "$BUILD" ]] || {
    echo "ERROR: gl4es build tree missing under $SUPER" >&2; exit 71; }

python3 "$BS/patches/gl4es/apply-powervr-packed-depth-stencil.py" "$SOURCE"
python3 "$BS/patches/gl4es/apply-linear-preproc.py" "$SOURCE"
python3 "$BS/patches/gl4es/apply-dxt-pass.py" "$SOURCE"
python3 "$BS/patches/gl4es/apply-shader-cache.py" "$SOURCE"
python3 "$BS/patches/gl4es/apply-late-init.py" "$SOURCE"
python3 "$BS/patches/gl4es/apply-vertex-pool.py" "$SOURCE"
grep -Fq 'OPENMW_ANDROID_GL4ES_LINEAR_PREPROC' "$SOURCE/src/gl/preproc.c" || exit 72
grep -Fq 'strcat(ncode, tok.str);' "$SOURCE/src/gl/preproc.c" && exit 73

echo "==> gl4es (ndk-build)"
cd "$BUILD"
"$SUPER/command_wrapper.sh" ndk-build NDK_PROJECT_PATH=. APP_BUILD_SCRIPT="$SOURCE/Android.mk" \
    APP_PLATFORM=android-21 APP_ABI=arm64-v8a APP_LD=deprecated \
    "LOCAL_LDFLAGS=-fPIC -Wl,--undefined-version" -j"$JOBS" > "$BS/gl4es-0523-build.log" 2>&1 || {
    tail -30 "$BS/gl4es-0523-build.log" >&2; exit 74; }

BUILT="$BUILD/libs/arm64-v8a/libGL.so"
[[ -f "$BUILT" ]] || exit 75
grep -aFq 'OpenMW-Android: linear shader preprocessor' "$BUILT" || exit 76
grep -aFq 'Initialising gl4es' "$BUILT" || exit 77
grep -aFq 'DXT textures are' "$BUILT" || exit 78
grep -aFq 'gl4es.shadercache' "$BUILT" || exit 79
grep -aFq 'Vertex pool' "$BUILT" || exit 80

mkdir -p "$BS/prefix/arm64/lib" "$(dirname "$JNI")"
cp -f "$BUILT" "$BS/prefix/arm64/lib/libGL.so"
cp -f "$BUILT" "$JNI"

sha256sum "$JNI" | awk -v f="$JNI" '{print $1 "  " f}' > "$PROJECT/buildscripts/gl4es-0523-libGL.sha256"
echo "gl4es 0.51.0-23 rebuild: PASS"
ls -l "$JNI"
cat "$PROJECT/buildscripts/gl4es-0523-libGL.sha256"
