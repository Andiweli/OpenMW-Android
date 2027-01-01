#!/usr/bin/env bash
# Applies every OpenMW-Android patch to a pristine OpenMW 0.52.0 source tree.
# This list is the only place that defines the patch chain; buildscripts/CMakeLists.txt
# and tools/build-openmw-052.sh both call this script.
#
# The chain expects an unpatched tree; a finished one is left alone.
#
# Usage: bash apply-all.sh <openmw-source-dir>
set -euo pipefail

SRC="${1:?usage: apply-all.sh <openmw-source-dir>}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[[ -f "$SRC/CMakeLists.txt" ]] || { echo "ERROR: no OpenMW source in $SRC" >&2; exit 1; }
grep -Eq 'set\(OPENMW_VERSION_MINOR[[:space:]]+52\)' "$SRC/CMakeLists.txt" || {
    echo "ERROR: $SRC is not OpenMW 0.52" >&2; exit 1; }

# Marker of the last patch in the list below.
if grep -q OPENMW_ANDROID_052_CHEAPER_WATER "$SRC/files/shaders/compatibility/water.frag"; then
    echo "OpenMW 0.52 Android patch chain: already applied"; exit 0
fi
export PYTHONDONTWRITEBYTECODE=1
LOG="$(mktemp)"; trap 'rm -f "$LOG"' EXIT
FIRST="$DIR/0001-ndk-r26-stringstream-compat.patch"
if patch -d "$SRC" -p1 -R -f -s --dry-run < "$FIRST" > /dev/null 2>&1; then
    echo "ok 0001-ndk-r26-stringstream-compat (already applied)"
else
    patch -d "$SRC" -p1 -N -s < "$FIRST"
    echo "ok 0001-ndk-r26-stringstream-compat"
fi

PATCHERS=(
    apply-ndk-r26-format                # std::format replacements for NDK r26
    apply-android-runtime-baseline      # lifecycle, input, shadows, post-processing, sun occlusion
    apply-android-gl4es-core-inline     # light/view shader helpers inlined for gl4es (GLES2)
    apply-android-graphics-followup     # logical render resolution
    apply-android-graphics-followup2
    apply-android-graphics-followup3
    apply-android-graphics-followup4    # Ghostfence
    apply-android-best-attack           # Patch 46
    apply-android-levelup-cancel        # Patch 47
    apply-android-performance-0522      # Patch 50: frame pacing, performance log
    apply-android-utf8-content          # Patch 52, Korean (issue #22)
    apply-android-korean-topics         # Patch 53
    apply-android-video-subtitles       # Patch 54
    apply-android-voice-subtitles       # Patch 55
    apply-android-build-052             # Patch 56: builds with SDL 2.0.22 / NDK r26
    apply-android-shadow-receiver       # Patch 57: released shadow filter
    apply-android-opaque-depth          # Patch 58: water depth on GLES2
    apply-android-gles2-state           # Patch 59: reflection depth format, terrain blending
    apply-android-terrain-single-pass   # terrain texture layers in one draw
    apply-android-shadow-filter-steps   # shadow filter without repeated work
    apply-android-shader-skip-lookups   # no texture reads for unused results
    apply-android-controller-menus      # held D-pad repeats, cursor choice stays (issue #31)
    apply-android-gendered-ranks        # {male|female} in faction rank names (issue #30)
    apply-android-single-opaque-copy    # one copy of the opaque scene for the water
    apply-android-direct-scene          # scene straight into the window
    apply-android-actor-preload         # equipment and levelled creatures in the cell preloader
    apply-android-paging-cell-objects   # no doors, containers, activators in active-grid chunks
    apply-android-chunk-worker          # chunks for a moved camera from the work queue
    apply-android-uniform-stacks        # these four belong to patches/osg: uniforms by number
    apply-android-shadow-positions      # opaque shadow casters send positions only
    apply-android-shadow-leaves         # state graph table
    apply-android-water-prefetch        # prefetch in the transparent bin
    apply-android-gyro                  # gyro axes, sensor off in the background (issue #38)
    apply-android-dialogue-keywords     # topics in translations (issues #39, #40, #42, #43)
    apply-android-shared-arrays         # common vertex arrays for the objects of a chunk
    apply-android-skinning              # CPU skinning with vector instructions
    apply-android-rig-culling           # actor parts outside the view
    apply-android-key-segments          # animations keep their pair of keyframes
    apply-android-light-slabs           # objects test only near lights
    apply-android-idle-objects          # doors and containers without an animation
    apply-android-first-node-path       # world position without collecting all paths
    apply-android-focus-ray             # no object lookup for an empty ignore list
    apply-android-reflection-in-view    # no water reflection while no water is drawn
    apply-android-ripples-idle          # ripple simulation stops on calm water
    apply-android-opaque-casters        # opaque shadow casters with an empty fragment shader
    apply-android-shadow-filter-math    # shadow filter with fewer operations, same result
    apply-android-triangle-order        # triangles sorted for vertex reuse when loaded
    apply-android-navmesh-movers        # navigation mesh: objects that never stop moving
    apply-android-navmesh-static        # navigation mesh: unchanged tiles from the caches
    apply-android-split-grid            # one cell per frame at a cell border
    apply-android-self-sweep            # an actor's movement does not hit the actor itself
    apply-android-triangle-sweep        # movement tests skip triangles out of reach
    apply-android-idle-scripts          # Lua handlers without work rest
    apply-android-shared-scripts        # all actors share the code of a Lua script
    apply-android-frame-chores          # recharging, sneak icon, skill display
    apply-android-surface-lifecycle     # Home button while the game loads
    apply-android-exp-fog-guard         # exponential fog not below zero on Mali (issue #45)
    apply-android-cheaper-water         # shorter water shader, rain ripples
)
for NAME in "${PATCHERS[@]}"; do
    python3 "$DIR/$NAME.py" "$SRC" > "$LOG" 2>&1 || {
        echo "ERROR: $NAME failed:" >&2; tail -5 "$LOG" >&2; exit 1; }
    echo "ok $NAME"
done
echo "OpenMW 0.52 Android patch chain: READY"
