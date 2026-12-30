#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: the focus ray does not search an empty list.

The ray that finds the object under the crosshair looked up the game object of
every node it met, only to search it in the list of ignored objects. For this
ray the list is empty, so the lookup is skipped then.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-focus-ray.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_FOCUS_RAY"
EDITS = {
    "apps/openmw/mwrender/renderingmanager.cpp": [
        ("""            if (mContainsPagedRefs)
                return false;
""", """            if (mContainsPagedRefs || mIgnoreList.empty()) // OPENMW_ANDROID_052_FOCUS_RAY
                return false;
"""),
    ],
}

root = Path(sys.argv[1])
results = {}
applied = 0
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
    raw = path.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    if MARKER in text:
        applied += 1
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
        text = text.replace(old, new, 1)
    if MARKER not in text:
        raise SystemExit(f"{name}: marker missing after the edit")
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text

if applied and results:
    raise SystemExit("Focus ray: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Focus ray: " + ("applied" if results else "already applied"))
