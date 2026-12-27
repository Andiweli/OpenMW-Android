#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: the shadow bin reports the state graphs it fills itself.

Belongs to patches/osg/android-state-graph-table.patch. With it OSG empties only the
state graphs that were given a leaf in the last frame. OSG notices that in addLeaf(),
but the shadow bin moves leaves between state graphs directly.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-shadow-leaves.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SHADOW_LEAVES"
EDITS = (
    ("""using namespace osgUtil;
""", f"""using namespace osgUtil;

// {MARKER}
#ifndef OSGUTIL_STATEGRAPH_REGISTER_LEAVES
#error "The OSG headers are older than patches/osg. Run tools/build-libs-052.sh first."
#endif
"""),
    ("""            for (RenderLeaf* leaf : sg->_leaves)
            {
                leaf->_parent = root;
""", """            if (root->_leaves.empty())
                root->registerLeaves();
            for (RenderLeaf* leaf : sg->_leaves)
            {
                leaf->_parent = root;
"""),
    ("""            sgNew = sg->find_or_insert(mShaderAlphaTestStateSet);
""", """            sgNew = sg->find_or_insert(mShaderAlphaTestStateSet);
            sgNew->registerLeaves();
"""),
    ("""            sgNew = sg->find_or_insert(mAlphaFuncShaders[state.mAlphaFunc->getFunction() - GL_NEVER]);
""", """            sgNew = sg->find_or_insert(mAlphaFuncShaders[state.mAlphaFunc->getFunction() - GL_NEVER]);
            sgNew->registerLeaves();
"""),
)

path = Path(sys.argv[1]) / "components/sceneutil/shadowsbin.cpp"
if not path.is_file():
    raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
raw = path.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if MARKER in text:
    print("Shadow leaves patch is already applied.")
    raise SystemExit(0)
for old, new in EDITS:
    if text.count(old) != 1:
        raise SystemExit(f"{path.name}: expected exactly one anchor, found {text.count(old)}: {old.strip()[:70]}")
    text = text.replace(old, new, 1)
path.write_bytes((text.replace("\n", "\r\n") if "\r\n" in raw else text).encode("utf-8"))
print("Applied the shadow leaves patch.")
