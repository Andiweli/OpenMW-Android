#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: the objects of a chunk share their vertex arrays.

Object paging merges nearby objects by material, and every result had vertex
arrays of its own. For each draw OSG and gl4es had to bind and describe four or
five arrays again. The geometries of a chunk with the same kinds of arrays now
lie one after the other in common arrays of up to 65535 vertices with one index
buffer. Where the next draw uses the same arrays, that work is skipped.

The models themselves are not changed, several threads may build chunks from
them. A chunk gets copies. For objects that were not merged this costs memory,
so they only take part in the loaded cells, up to 4000 vertices, and on devices
sold with 8 GB of memory or more. Merged objects need hardly more memory than before.

OPENMW_ANDROID_SHARED_ARRAYS=0 switches this off.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-shared-arrays.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SHARED_ARRAYS"
NEW_FILE = "apps/openmw/mwrender/sharedarrays.hpp"
EDITS = {
    "apps/openmw/mwrender/objectpaging.cpp": [
        ("""#include "vismask.hpp"

namespace MWRender
{
""", """#include "sharedarrays.hpp"
#include "vismask.hpp"

#include <unistd.h>

namespace MWRender
{
"""),
        ("""        template <typename Record>
        VFS::Path::Normalized getEsm4Model(const Record& record)
""", """        // OPENMW_ANDROID_052_SHARED_ARRAYS
        bool isSharingArrays()
        {
            static const char* const value = std::getenv("OPENMW_ANDROID_SHARED_ARRAYS");
            static const bool enabled = value == nullptr || std::string_view(value) != "0";
            return enabled;
        }

        // Objects that are not merged are copied into each chunk. Devices sold with 6 GB report less than the limit.
        bool hasMemoryForCopies()
        {
            static const double memory
                = static_cast<double>(sysconf(_SC_PHYS_PAGES)) * static_cast<double>(sysconf(_SC_PAGESIZE));
            return memory > 6.5e9;
        }

        template <typename Record>
        VFS::Path::Normalized getEsm4Model(const Record& record)
"""),
        ("""        CopyOp copyop(activeGrid, copyMask);
""", """        CopyOp copyop(activeGrid, copyMask);
        const bool shareArrays = isSharingArrays();
        const bool shareUnmerged = shareArrays && activeGrid && hasMemoryForCopies();
"""),
        ("""                    if (!merge)
                        mode |= osgUtil::GLObjectsVisitor::COMPILE_DISPLAY_LISTS;
""", """                    if (!merge && !shareUnmerged)
                        mode |= osgUtil::GLObjectsVisitor::COMPILE_DISPLAY_LISTS;
"""),
        ("""            if (compile)
            {
                stateToCompile._mode = osgUtil::GLObjectsVisitor::COMPILE_DISPLAY_LISTS;
                mergeGroup->accept(stateToCompile);
            }
        }
""", """            if (compile && !shareArrays)
            {
                stateToCompile._mode = osgUtil::GLObjectsVisitor::COMPILE_DISPLAY_LISTS;
                mergeGroup->accept(stateToCompile);
            }
        }

        if (shareArrays)
        {
            constexpr unsigned int maxVerticesOfCopies = 4000;
            SharedArrays sharedArrays;
            sharedArrays.collect(*mergeGroup, std::numeric_limits<unsigned int>::max());
            for (unsigned int i = 0; shareUnmerged && i < group->getNumChildren(); ++i)
                if (group->getChild(i) != mergeGroup)
                    sharedArrays.collect(*group->getChild(i)->asGroup(), maxVerticesOfCopies);
            sharedArrays.build();
            if (compile)
            {
                // Models that were not copied have been visited above, but only for their state.
                stateToCompile._drawablesHandled.clear();
                stateToCompile._mode = osgUtil::GLObjectsVisitor::COMPILE_DISPLAY_LISTS;
                (shareUnmerged ? group : mergeGroup)->accept(stateToCompile);
            }
        }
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
    raise SystemExit("Shared vertex arrays: only partly applied, restore the OpenMW 0.52 source first")
if results:
    source = Path(__file__).with_name(Path(NEW_FILE).name)
    results[root / NEW_FILE] = source.read_text(encoding="utf-8")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Shared vertex arrays: " + ("applied" if results else "already applied"))
