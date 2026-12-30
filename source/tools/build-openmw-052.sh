#!/usr/bin/env bash
# OpenMW-Android 0.52 native build (run inside WSL, started by build-openmw-052.ps1).
#
#  - works in ~/openmw052 on the WSL disk; the 0.51 build tree under
#    buildscripts/build stays untouched
#  - first run: copies the finished third-party libraries (buildscripts/prefix/arm64)
#    and the NDK (buildscripts/toolchain/ndk) and unpacks the OpenMW 0.52.0 source
#  - stops if OSG or MyGUI were built without the current patches (tools/build-libs-052.sh)
#  - applies buildscripts/patches/openmw052/apply-all.sh to a fresh source copy and
#    rebuilds only what changed
#  - installs the stripped libopenmw.so (app/src/main/jniLibs), the engine resources
#    (app/src/main/assets/libopenmw) and buildscripts/openmw-052-0001-libopenmw.sha256
#
# Usage: wsl bash tools/build-openmw-052.sh [jobs]
set -euo pipefail

JOBS="${1:-$(nproc)}"
COMMIT=6624b6b9355a58d3f6f79a629c9694d904dc1b3c
SHA_NAME=openmw-052-0001-libopenmw.sha256
PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BS="$PROJECT/buildscripts"
W="${OPENMW052_DIR:-$HOME/openmw052}"
P="$W/prefix"; NDK="$W/toolchain/ndk"; STOCK="$W/stock052"
# The third-party libraries were configured under this exact (lower-case) path.
OLD_PREFIX="/mnt/e/Development/Android/OpenMW/openmw-android/buildscripts/prefix/arm64"
TOOLBIN="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
JNI="$PROJECT/app/src/main/jniLibs/arm64-v8a/libopenmw.so"
SYMBOLS="$BS/symbols/arm64-v8a/libopenmw.so"
ASSETS="$PROJECT/app/src/main/assets/libopenmw"
LOG="$BS/openmw-052-0001-openmw.log"
for TOOL in cmake ninja python3 patch rsync curl; do
    command -v "$TOOL" > /dev/null || { echo "ERROR: $TOOL is missing in WSL" >&2; exit 70; }
done
mkdir -p "$W"

if [[ ! -x "$TOOLBIN/clang++" ]]; then
    echo "==> Copying the NDK"
    mkdir -p "$W/toolchain"; rsync -a "$BS/toolchain/ndk/" "$NDK/"
fi
if [[ ! -f "$P/lib/libosg.a" ]]; then
    echo "==> Copying the third-party libraries"
    rsync -a "$BS/prefix/arm64/" "$P/"
    grep -rlI "$OLD_PREFIX" "$P/lib" "$P/lib64" --include=*.pc --include=*.cmake --include=*.la 2>/dev/null |
        xargs -r sed -i "s#$OLD_PREFIX#$P#g"
fi
bash "$BS/patches/library-patches.sh" check "$P" || exit 71
for DEP in recastnavigation sqlite3 yaml-cpp; do
    [[ -d "$W/fetched/$DEP" ]] || { mkdir -p "$W/fetched"
        cp -r "$BS/build/arm64/openmw-prefix/src/openmw-build/extern/fetched/$DEP" "$W/fetched/"; }
done
if [[ ! -f "$STOCK/CMakeLists.txt" ]]; then
    TARBALL="$BS/downloads/openmw-0.52.0-$COMMIT.tar.gz"
    [[ -s "$TARBALL" ]] || curl -fL --retry 3 -o "$TARBALL" \
        "https://github.com/OpenMW/openmw/archive/$COMMIT.tar.gz"
    mkdir -p "$STOCK"; tar -xzf "$TARBALL" -C "$STOCK" --strip-components=1
fi

LUAJIT="$(sed -n 's/^set(LUAJIT_VERSION \(.*\))/\1/p' "$BS/CMakeLists.txt")"
[[ "$(cat "$P/lib/luajit-commit.txt" 2>/dev/null)" == "$LUAJIT" ]] || {
    echo "ERROR: LuaJIT in $P is not version $LUAJIT." >&2
    echo "       Run first: wsl bash tools/build-luajit-052.sh" >&2; exit 72; }

echo "==> Applying the Android patches"
rm -rf "$W/patched"; cp -r "$STOCK" "$W/patched"; rm -rf "$W/patched/.git"
bash "$BS/patches/openmw052/apply-all.sh" "$W/patched"
mkdir -p "$W/src"
# -c compares the contents, so unchanged files keep their time and are not rebuilt.
rsync -rc --delete "$W/patched/" "$W/src/"

echo "==> Building OpenMW 0.52.0 (log: $LOG)"
INC="-I$P/include/ -fPIC"
REL="-O3 -DNDEBUG -flto=thin"
LINK="-fPIC -Wl,--undefined-version -flto=thin -Wl,-plugin-opt=-emulated-tls -fuse-ld=lld"
export PKG_CONFIG_LIBDIR="$P/lib/pkgconfig"
# CMAKE_CXX_SCAN_FOR_MODULES=OFF: the NDK r26 has no clang-scan-deps for C++20 modules.
cmake -G Ninja -S "$W/src" -B "$W/build" -DCMAKE_CXX_SCAN_FOR_MODULES=OFF \
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" -DANDROID_ABI=arm64-v8a \
    -DANDROID_PLATFORM=android-21 -DANDROID_STL=c++_shared "-DANDROID_CPP_FEATURES=rtti exceptions" \
    -DANDROID_LD=deprecated -DCMAKE_BUILD_TYPE=release \
    -DCMAKE_FIND_ROOT_PATH="$P" -DCMAKE_INSTALL_PREFIX="$P" \
    "-DCMAKE_C_FLAGS=$INC $REL" "-DCMAKE_CXX_FLAGS=$INC -frtti -fexceptions $REL" \
    -DCMAKE_C_FLAGS_RELEASE= -DCMAKE_CXX_FLAGS_RELEASE= \
    "-DCMAKE_SHARED_LINKER_FLAGS=$LINK" -DCMAKE_MODULE_LINKER_FLAGS= -DCMAKE_EXE_LINKER_FLAGS= \
    -DFETCHCONTENT_SOURCE_DIR_RECASTNAVIGATION="$W/fetched/recastnavigation" \
    -DFETCHCONTENT_SOURCE_DIR_SQLITE3="$W/fetched/sqlite3" \
    -DFETCHCONTENT_SOURCE_DIR_YAML-CPP="$W/fetched/yaml-cpp" \
    -DBUILD_BSATOOL=0 -DBUILD_NIFTEST=0 -DBUILD_ESMTOOL=0 -DBUILD_LAUNCHER=0 -DBUILD_MWINIIMPORTER=0 \
    -DBUILD_ESSIMPORTER=0 -DBUILD_OPENCS=0 -DBUILD_NAVMESHTOOL=0 -DBUILD_WIZARD=0 -DBUILD_MYGUI_PLUGIN=0 \
    -DBUILD_BULLETOBJECTTOOL=0 -DBUILD_COMPONENTS_TESTS=OFF -DBUILD_OPENMW_TESTS=OFF \
    -DOPENMW_USE_SYSTEM_SQLITE3=OFF -DOPENMW_USE_SYSTEM_YAML_CPP=OFF -DOPENMW_USE_SYSTEM_ICU=ON \
    -DOPENMW_USE_SYSTEM_OSG=ON -DOPENMW_USE_SYSTEM_MYGUI=ON -DOPENMW_USE_SYSTEM_BULLET=ON \
    -DOPENMW_USE_SYSTEM_RECASTNAVIGATION=OFF -DOPENMW_GL4ES_MANUAL_INIT=OFF \
    -DCMAKE_CXX_STANDARD=20 -DCMAKE_CXX_STANDARD_REQUIRED=ON -DCMAKE_CXX_EXTENSIONS=OFF \
    -DOPENAL_INCLUDE_DIR="$P/include/AL/" -DBullet_INCLUDE_DIR="$P/include/bullet/" -DBULLET_STATIC=TRUE \
    -DOSG_STATIC=TRUE -DMYGUI_STATIC=TRUE -DMyGUI_LIBRARY="$P/lib/libMyGUIEngineStatic.a" \
    -DBoost_USE_STATIC_LIBS=ON -DBoost_USE_STATIC_RUNTIME=ON -DBoost_DIR="$P/lib/cmake/Boost-1.83.0" \
    -DSDL2_DIR="$P/lib/cmake/SDL2" > "$LOG" 2>&1 || {
        echo "ERROR: CMake failed, see $LOG" >&2; tail -20 "$LOG" >&2; exit 74; }
ninja -C "$W/build" -j "$JOBS" openmw >> "$LOG" 2>&1 || {
    echo "ERROR: OpenMW build failed, see $LOG" >&2; grep -n 'error:' "$LOG" | tail -20 >&2; exit 75; }

BUILT="$W/build/libopenmw.so"
[[ -s "$BUILT" ]] || { echo "ERROR: $BUILT is missing" >&2; exit 77; }
STRIPPED="$W/libopenmw-stripped.so"
"$TOOLBIN/llvm-strip" --strip-unneeded -o "$STRIPPED" "$BUILT"
if "$TOOLBIN/llvm-readelf" -S "$STRIPPED" | grep -Eq '\.debug_(info|line|str|abbrev)'; then exit 79; fi
for TEXT in 'OpenMW 0.52.0' OPENMW_ANDROID_SWAP_INTERVAL OPENMW_ANDROID_SUN_RAY OPENMW_BEST_ATTACK \
    OpenMW-Perf OPENMW_ANDROID_REFRESH_HZ OPENMW_UTF8_CONTENT_FILES OPENMW_SYNC_VOICE_SUBTITLES; do
    grep -aFq "$TEXT" "$STRIPPED" || { echo "ERROR: '$TEXT' is missing in libopenmw.so" >&2; exit 80; }
done

echo "==> Installing library and resources into the app"
mkdir -p "$(dirname "$SYMBOLS")" "$(dirname "$JNI")" "$ASSETS/openmw"
cp -f "$BUILT" "$SYMBOLS"
cp -f "$STRIPPED" "$JNI"
rsync -rc --delete "$W/build/resources/" "$ASSETS/resources/"
cp -f "$W/build/defaults.bin" "$W/build/gamecontrollerdb.txt" "$ASSETS/openmw/"
# Keep the internal vfs-mw data path; MainActivity points it to the Android folder.
# app/openmw.base.cfg brings its own user-data line, and OpenMW allows only one.
{ grep -v -e '^data-local=' -e '^user-data=' "$W/build/openmw.cfg"; cat "$PROJECT/app/openmw.base.cfg"; } > "$ASSETS/openmw/openmw.base.cfg"
printf 'OpenMW 0.52.0 Final\ncommit=%s\n' "$COMMIT" > "$ASSETS/openmw/openmw-engine-version.txt"
cp -f "$PROJECT/3rdparty-licenses.txt" "$ASSETS/"

sha256sum "$JNI" | awk -v f="$JNI" '{print $1 "  " f}' > "$BS/$SHA_NAME"
echo "OpenMW 0.52.0 native build: PASS"
ls -l "$JNI" "$SYMBOLS"
cat "$BS/$SHA_NAME"
