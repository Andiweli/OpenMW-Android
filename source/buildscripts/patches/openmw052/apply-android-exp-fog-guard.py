#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: exponential fog never goes below zero (issue #45).

    fog = 1 - exp(-2 * max(0, dist - start / 2) / (end - start / 2))

On a Mali GPU the picture looks as if the max() were not there: near the camera
the fog gets negative, up to -0.44 in clear weather, its colour is subtracted and
everything within half the fog start turns black. The zone without fog now does
not depend on max() and exp(), and the result is limited to 0..1 like that of the
linear fog. On other GPUs the values stay the same.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-exp-fog-guard.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_EXP_FOG_GUARD"
EDITS = {
    "files/shaders/compatibility/fog.glsl": (
        """    float fogValue = 1.0 - exp(-2.0 * max(0.0, dist - start / 2.0) / (end - start / 2.0));
""", f"""    // {MARKER}: max(0.0, x) inside exp() has no effect on a Mali-G610 (issue #45).
    float fogDist = dist - start / 2.0;
    float fogValue = fogDist > 0.0 ? clamp(1.0 - exp(-2.0 * fogDist / (end - start / 2.0)), 0.0, 1.0) : 0.0;
"""),
    # the same formula for post-processing shaders
    "components/fx/pass.cpp": (
        """        float fogValue = 1.0 - exp(-2.0 * max(0.0, dist - omw.fogNear/2.0) / (omw.fogFar - omw.fogNear/2.0));
""", f"""        // {MARKER}
        float fogDist = dist - omw.fogNear/2.0;
        float fogValue = fogDist > 0.0 ? clamp(1.0 - exp(-2.0 * fogDist / (omw.fogFar - omw.fogNear/2.0)), 0.0, 1.0) : 0.0;
"""),
}

root = Path(sys.argv[1])
results = {}
applied = 0
for name, (old, new) in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
    raw = path.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    if MARKER in text:
        applied += 1
        continue
    if text.count(old) != 1:
        raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old.strip()[:70]}")
    text = text.replace(old, new, 1)
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text

if applied and results:
    raise SystemExit("Exponential fog: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Exponential fog: " + ("applied" if results else "already applied"))
