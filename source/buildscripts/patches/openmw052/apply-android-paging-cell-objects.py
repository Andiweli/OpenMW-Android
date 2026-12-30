#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: active-grid chunks leave out what becomes a cell object anyway.

Object paging merges the objects of the loaded cells into chunks. Activators,
doors and containers (ESM3) were merged too, but Scene::addObject asks for their
animation, which takes each of them out of its chunk again. The chunk was
dropped and built a second time without them, on the main thread, in the frame
after the cell was loaded.

They are now left out from the start. They are drawn as single objects, as
before, and so the number of draws does not change. Chunks outside the loaded
cells still contain activators and doors.

OPENMW_ANDROID_PAGING_LEAVE_OUT=0 switches this off.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-paging-cell-objects.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_PAGING_CELL_OBJECTS"
NAME = "apps/openmw/mwrender/objectpaging.cpp"
EDITS = [
    ("""#include <limits>
#include <unordered_map>
""", """#include <cstdlib>
#include <limits>
#include <string_view>
#include <unordered_map>
"""),
    ("""        template <typename Record>
        VFS::Path::Normalized getEsm4Model(const Record& record)
""", f"""        // {MARKER}
        // Class::useAnim is true for these: Scene::addObject asks for their animation, which ends their paging.
        bool becomesCellObject(int type)
        {{
            static const char* const value = std::getenv("OPENMW_ANDROID_PAGING_LEAVE_OUT");
            static const bool enabled = value == nullptr || std::string_view(value) != "0";
            return enabled && (type == ESM::REC_ACTI || type == ESM::REC_DOOR || type == ESM::REC_CONT);
        }}

        template <typename Record>
        VFS::Path::Normalized getEsm4Model(const Record& record)
"""),
    ("""            const int type = store.findStatic(ref.mRefId);
""", """            const int type = store.findStatic(ref.mRefId);
            if (activeGrid && becomesCellObject(type))
                continue;
"""),
    ("""    bool ObjectPaging::blacklistObject(int type, ESM::RefNum refnum, const osg::Vec3f& pos, const osg::Vec2i& cell)
    {
""", """    bool ObjectPaging::blacklistObject(int type, ESM::RefNum refnum, const osg::Vec3f& pos, const osg::Vec2i& cell)
    {
        // Without this an opening door would drop a chunk that does not contain it.
        if (becomesCellObject(type))
            return false;

"""),
]

path = Path(sys.argv[1]) / NAME
if not path.is_file():
    raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
raw = path.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if MARKER in text:
    print("The paging filter for cell objects is already applied.")
    raise SystemExit(0)
for old, new in EDITS:
    if text.count(old) != 1:
        raise SystemExit(f"{NAME}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
    text = text.replace(old, new, 1)
path.write_bytes((text.replace("\n", "\r\n") if "\r\n" in raw else text).encode("utf-8"))
print("Applied the paging filter for cell objects.")
