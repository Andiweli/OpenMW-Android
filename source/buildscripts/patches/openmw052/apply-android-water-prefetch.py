#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: prefetch for the transparent objects on both sides of the water.

Belongs to patches/osg/android-prefetch.patch, which loads the data of the next draws
into the CPU cache ahead of time. With water in view OpenMW draws the transparent bin
with its own loop, so the call is needed there as well. The few objects that cross the
water plane are drawn twice and left out.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-water-prefetch.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_WATER_PREFETCH"
EDITS = (
    ("""#include <osg/StateSet>
""", f"""#include <osg/StateSet>
// {MARKER}
#if !__has_include(<osgUtil/PrefetchLeaves>)
#error "The OSG headers are older than patches/osg. Run tools/build-libs-052.sh first."
#endif
#include <osgUtil/PrefetchLeaves>
"""),
    ("""        std::size_t leafIndex = 0;
""", """        const bool prefetch = osg::prefetchEnabled();
        const unsigned int contextID = renderInfo.getContextID();
        const auto getLeaf = [&](std::size_t i) { return leaves[i]; };

        std::size_t leafIndex = 0;
"""),
    ("""            osgUtil::RenderLeaf* leaf;
            if (drawStraddling)
""", """            if (prefetch && !drawStraddling)
                osgUtil::prefetchLeaves(getLeaf, leafIndex, leaves.size(), contextID);

            osgUtil::RenderLeaf* leaf;
            if (drawStraddling)
"""),
)

path = Path(sys.argv[1]) / "apps/openmw/mwrender/waterawaretransparentbin.cpp"
if not path.is_file():
    raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
raw = path.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if MARKER in text:
    print("Water prefetch patch is already applied.")
    raise SystemExit(0)
for old, new in EDITS:
    if text.count(old) != 1:
        raise SystemExit(f"{path.name}: expected exactly one anchor, found {text.count(old)}: {old.strip()[:70]}")
    text = text.replace(old, new, 1)
path.write_bytes((text.replace("\n", "\r\n") if "\r\n" in raw else text).encode("utf-8"))
print("Applied the water prefetch patch.")
