#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: opaque shadow casters send only their positions.

Belongs to patches/osg/android-shadow-positions.patch. The shadow bin already
collects all casters that need no alpha test in one group. For this group the
casting shader writes depth from gl_Vertex alone, so the normals, colours and
texture coordinates do not have to be set up. Alpha tested casters (leaves,
fences) are in other groups and keep all their arrays.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-shadow-positions.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SHADOW_POSITIONS"
OLD = """        StateGraph* noTestRoot = root->find_or_insert(mNoTestStateSet.get());
"""
NEW = OLD + f"""        // {MARKER}: without the alpha test the depth depends on the position alone.
#ifndef OSGUTIL_STATEGRAPH_POSITION_ONLY
#error "The OSG headers are older than patches/osg. Run tools/build-libs-052.sh first."
#endif
        noTestRoot->_positionOnly = true;
"""

path = Path(sys.argv[1]) / "components/sceneutil/shadowsbin.cpp"
if not path.is_file():
    raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
raw = path.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if MARKER in text:
    print("Shadow positions patch is already applied.")
    raise SystemExit(0)
if text.count(OLD) != 1:
    raise SystemExit(f"{path.name}: expected exactly one anchor, found {text.count(OLD)}")
text = text.replace(OLD, NEW, 1)
path.write_bytes((text.replace("\n", "\r\n") if "\r\n" in raw else text).encode("utf-8"))
print("Applied the shadow positions patch.")
