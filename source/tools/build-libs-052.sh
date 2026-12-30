#!/usr/bin/env bash
# OpenMW-Android: rebuilds the patched third-party libraries OSG and MyGUI (run inside WSL).
#
#  - unpacks the original source and applies the patches of buildscripts/patches/osg and
#    buildscripts/patches/mygui (order: buildscripts/CMakeLists.txt)
#  - rebuilds only these libraries in the build tree of the CMake superbuild; only files
#    that changed are compiled again
#  - installs headers and static libraries into buildscripts/prefix/arm64 and into the
#    prefix of tools/build-openmw-052.sh (~/openmw052/prefix)
#
# Both libraries are part of libopenmw.so and the engine compiles their headers, so run
# tools\build-openmw-052.ps1 afterwards. It stops if this script was not run.
#
# Usage: wsl bash tools/build-libs-052.sh [jobs]
set -euo pipefail

JOBS="${1:-$(nproc)}"
# The CMake caches were created under this exact (lower-case) path.
BS="/mnt/e/Development/Android/OpenMW/openmw-android/buildscripts"
SUPER="$BS/build/arm64"
P="$BS/prefix/arm64"
W="${OPENMW052_DIR:-$HOME/openmw052}/prefix"
PATCHES="$BS/patches/library-patches.sh"
LOG="$BS/libs-052-build.log"
for TOOL in cmake make patch python3 rsync curl; do
    command -v "$TOOL" > /dev/null || { echo "ERROR: $TOOL is missing in WSL" >&2; exit 70; }
done

version() { sed -n "s/^set($1_VERSION \(.*\))/\1/p" "$BS/CMakeLists.txt"; }
OSG_NAME="$(version OSG)"
MYGUI_NAME="MyGUI$(version MYGUI)"
for LIB in osg mygui; do
    [[ -f "$SUPER/command_wrapper.sh" && -f "$SUPER/$LIB-prefix/src/$LIB/CMakeLists.txt" &&
        -f "$SUPER/$LIB-prefix/src/$LIB-build/Makefile" ]] || {
        echo "ERROR: $LIB build tree missing under $SUPER" >&2; exit 71; }
done

FRESH="$(mktemp -d)"; trap 'rm -rf "$FRESH"' EXIT
: > "$LOG"

rebuild() {
    local LIB="$1" NAME="$2" URL="$3"
    local SOURCE="$SUPER/$LIB-prefix/src/$LIB" TARBALL="$BS/downloads/$NAME.tar.gz"
    [[ -s "$TARBALL" ]] || curl -fL --retry 3 -o "$TARBALL" "$URL/$NAME.tar.gz"

    echo "==> $LIB: applying the patches"
    mkdir "$FRESH/$LIB"
    tar -xzf "$TARBALL" -C "$FRESH/$LIB" --strip-components=1
    bash "$PATCHES" apply "$LIB" "$FRESH/$LIB"

    echo "==> $LIB: building (log: $LOG)"
    # An aborted build must not leave the old stamp behind.
    rm -f "$P/share/openmw-android/$LIB-patches.sha256" "$W/share/openmw-android/$LIB-patches.sha256"
    # -c compares the contents, so unchanged files keep their time and are not rebuilt.
    rsync -rc "$FRESH/$LIB/" "$SOURCE/"
    cd "$SOURCE-build"
    "$SUPER/command_wrapper.sh" make -j"$JOBS" >> "$LOG" 2>&1 &&
        "$SUPER/command_wrapper.sh" make install >> "$LOG" 2>&1 || {
        echo "ERROR: $LIB build failed, see $LOG" >&2; grep -n 'error:' "$LOG" | tail -20 >&2; exit 74; }
    bash "$PATCHES" stamp "$LIB" "$P"
}

rebuild osg "$OSG_NAME" https://github.com/openmw/osg/archive
rebuild mygui "$MYGUI_NAME" https://github.com/MyGUI/mygui/archive

# Without this prefix the first run of build-openmw-052.sh copies everything.
if [[ -f "$W/lib/libosg.a" ]]; then
    echo "==> Updating $W"
    rsync -a "$P"/include/osg* "$P/include/OpenThreads" "$P/include/MYGUI" "$W/include/"
    rsync -a "$P"/lib/libosg*.a "$P/lib/libOpenThreads.a" "$P"/lib/osgPlugins-* "$P/lib/libMyGUIEngineStatic.a" "$W/lib/"
    mkdir -p "$W/share/openmw-android"
    rsync -a "$P/share/openmw-android/" "$W/share/openmw-android/"
fi
bash "$PATCHES" check "$P"
echo "OSG and MyGUI rebuild: PASS - now run tools\\build-openmw-052.ps1"
