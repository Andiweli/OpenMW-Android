#!/usr/bin/env bash
# OpenMW-Android: rebuilds only LuaJIT (run inside WSL).
#
#  - unpacks the version named in buildscripts/CMakeLists.txt (LUAJIT_VERSION) and applies
#    the patches of buildscripts/patches/luajit
#  - builds it in the source folder of the CMake superbuild with the same flags
#  - installs library and headers into buildscripts/prefix/arm64 and into the prefix of
#    tools/build-openmw-052.sh (~/openmw052/prefix)
#
# LuaJIT is part of libopenmw.so, so run tools\build-openmw-052.ps1 afterwards. It stops
# if this script was not run.
#
# Usage: wsl bash tools/build-luajit-052.sh [jobs]
set -euo pipefail

JOBS="${1:-$(nproc)}"
# The CMake caches were created under this exact (lower-case) path.
BS="/mnt/e/Development/Android/OpenMW/openmw-android/buildscripts"
SUPER="$BS/build/arm64"
SOURCE="$SUPER/luajit-prefix/src/luajit"
P="$BS/prefix/arm64"
W="${OPENMW052_DIR:-$HOME/openmw052}/prefix"
LOG="$BS/luajit-052-build.log"
STAMP=lib/luajit-commit.txt
for TOOL in make gcc patch rsync curl; do
    command -v "$TOOL" > /dev/null || { echo "ERROR: $TOOL is missing in WSL" >&2; exit 70; }
done
[[ -f "$SUPER/command_wrapper.sh" && -d "$P/lib" ]] || {
    echo "ERROR: library build tree missing under $SUPER" >&2; exit 71; }

VERSION="$(sed -n 's/^set(LUAJIT_VERSION \(.*\))/\1/p' "$BS/CMakeLists.txt")"
PATCHES="$(grep -o 'patches/luajit/[^ ]*\.patch' "$BS/CMakeLists.txt")"
[[ -n "$VERSION" ]] || { echo "ERROR: LUAJIT_VERSION not found" >&2; exit 72; }
TARBALL="$BS/downloads/$VERSION.tar.gz"
[[ -s "$TARBALL" ]] || curl -fL --retry 3 -o "$TARBALL" "https://github.com/LuaJIT/LuaJIT/archive/$VERSION.tar.gz"
export ARCH=arm64
source "$BS/include/version.sh"

echo "==> LuaJIT ${VERSION:0:9}: applying the patches"
rm -rf "$SOURCE"; mkdir -p "$SOURCE"
tar -xzf "$TARBALL" -C "$SOURCE" --strip-components=1
for NAME in $PATCHES; do
    patch -d "$SOURCE" -p1 -N -s --no-backup-if-mismatch < "$BS/$NAME" || {
        echo "ERROR: $NAME does not apply" >&2; exit 73; }
    echo "ok ${NAME##*/}"
done

echo "==> Building LuaJIT (log: $LOG)"
rm -f "$P/$STAMP" "$W/$STAMP"
luajit_make() {
    # The wrapper sets CFLAGS, LDFLAGS and the path of the NDK.
    "$SUPER/command_wrapper.sh" bash -c 'exec make "$@" TARGET_CFLAGS="$CFLAGS"' make -C "$SOURCE" "$@" \
        "HOST_CC=$LUAJIT_HOST_CC" CFLAGS= CROSS=llvm- "STATIC_CC=$NDK_TRIPLET-clang" \
        "DYNAMIC_CC=$NDK_TRIPLET-clang -fPIC" "TARGET_LD=$NDK_TRIPLET-clang" "PREFIX=$P" >> "$LOG" 2>&1
}
: > "$LOG"
luajit_make amalg -j"$JOBS" && luajit_make install || {
    echo "ERROR: LuaJIT build failed, see $LOG" >&2; grep -nE 'error|Error' "$LOG" | tail -20 >&2; exit 74; }
# Only the static library is linked.
rm -f "$P"/lib/libluajit*.so*
echo "$VERSION" > "$P/$STAMP"

# Without this prefix the first run of build-openmw-052.sh copies everything.
if [[ -f "$W/lib/libosg.a" ]]; then
    echo "==> Updating $W"
    # -c leaves unchanged headers alone, so the engine compiles less again.
    rsync -rc "$P/include/luajit-2.1" "$W/include/"
    cp -f "$P/lib/libluajit-5.1.a" "$W/lib/"
    sed "s#$P#$W#g" "$P/lib/pkgconfig/luajit.pc" > "$W/lib/pkgconfig/luajit.pc"
    cp -f "$P/$STAMP" "$W/$STAMP"
fi
echo "LuaJIT rebuild: PASS - now run tools\\build-openmw-052.ps1"
