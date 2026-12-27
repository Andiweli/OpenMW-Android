#!/usr/bin/env bash
# The patches of the third-party libraries OSG and MyGUI. Their order is defined by the
# PATCH_COMMAND lists in buildscripts/CMakeLists.txt; this script only reads it.
#
#   library-patches.sh apply <osg|mygui> <source-dir>   patches an unpatched source tree
#   library-patches.sh stamp <osg|mygui> <prefix>       notes in the prefix which patches
#                                                       its headers and library contain
#   library-patches.sh check <prefix>                   fails if the prefix does not
#                                                       contain exactly the current patches
set -euo pipefail

BS="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

patches() {
    grep -v '^[[:space:]]*#' "$BS/CMakeLists.txt" | grep -oE "patches/$1/[^ ]+\.(patch|py)" || {
        echo "ERROR: no $1 patches found in $BS/CMakeLists.txt" >&2; exit 1; }
}

fingerprint() {
    local LIST; LIST="$(patches "$1")"
    { sed -n "s/^set(${1^^}_VERSION \(.*\))/\1/p" "$BS/CMakeLists.txt"
      cd "$BS"; echo "$LIST" | xargs sha256sum; } | sha256sum | cut -d' ' -f1
}

case "${1:-}" in
apply)
    LIST="$(patches "$2")"
    for NAME in $LIST; do
        case "$NAME" in
        *.py) python3 "$BS/$NAME" "$3" > /dev/null ;;
        *) patch -d "$3" -p1 -N -s --no-backup-if-mismatch < "$BS/$NAME" ;;
        esac || {
            echo "ERROR: $NAME does not apply" >&2; exit 1; }
        echo "ok ${NAME##*/}"
    done ;;
stamp)
    SUM="$(fingerprint "$2")"
    mkdir -p "$3/share/openmw-android"
    echo "$SUM" > "$3/share/openmw-android/$2-patches.sha256" ;;
check)
    for LIB in osg mygui; do
        SUM="$(fingerprint "$LIB")"
        [[ "$(cat "$2/share/openmw-android/$LIB-patches.sha256" 2>/dev/null)" == "$SUM" ]] || {
            echo "ERROR: the $LIB library in $2 was not built with the current buildscripts/patches/$LIB." >&2
            echo "       Run first: wsl bash tools/build-libs-052.sh" >&2; exit 1; }
    done ;;
*)
    sed -n '2,/^set /p' "$0" | sed '$d' >&2; exit 2 ;;
esac
