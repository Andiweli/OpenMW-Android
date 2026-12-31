#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: a moving actor is tested only against triangles it can reach.

For every terrain and mesh triangle near a moving actor Bullet ran its general
distance search (GJK), often several rounds. Most of these triangles stay clear
of the actor's box during the whole movement, like the ground under it. The
shapes now sort them out with a few comparisons: along the axes of the box and
along the normal of the triangle. Only boxes that do not turn are treated this
way, all other tests of the shapes run as before. Bullet itself is not changed.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-triangle-sweep.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_TRIANGLE_SWEEP"
NEW_FILE = "components/bullethelpers/trianglesweep.hpp"
EDITS = {
    "apps/openmw/mwphysics/heightfield.cpp": [
        ("""#include <components/bullethelpers/heightfield.hpp>
""", """#include <components/bullethelpers/heightfield.hpp>
#include <components/bullethelpers/trianglesweep.hpp>
"""),
        ("""        mShape = std::make_unique<btHeightfieldTerrainShape>(verts, verts, heights, minH, maxH, 2, false);
""", """        // OPENMW_ANDROID_052_TRIANGLE_SWEEP
        mShape = std::make_unique<BulletHelpers::SweepFilterShape<btHeightfieldTerrainShape>>(
            verts, verts, heights, minH, maxH, 2, false);
"""),
    ],
    "components/resource/bulletshape.cpp": [
        ("""#include <BulletCollision/CollisionShapes/btScaledBvhTriangleMeshShape.h>

namespace Resource
{
    namespace
    {
""", """#include <BulletCollision/CollisionShapes/btScaledBvhTriangleMeshShape.h>

#include <components/bullethelpers/trianglesweep.hpp>

namespace Resource
{
    namespace
    {
        // OPENMW_ANDROID_052_TRIANGLE_SWEEP
        using MeshShapeInstance = BulletHelpers::SweepFilterShape<btScaledBvhTriangleMeshShape>;

"""),
        ("""                return CollisionShapePtr(new btScaledBvhTriangleMeshShape(
                    const_cast<btBvhTriangleMeshShape*>(trishape->getChildShape()), trishape->getLocalScaling()));
""", """                return CollisionShapePtr(new MeshShapeInstance(
                    const_cast<btBvhTriangleMeshShape*>(trishape->getChildShape()), trishape->getLocalScaling()));
"""),
        ("""                return CollisionShapePtr(new btScaledBvhTriangleMeshShape(
                    const_cast<btBvhTriangleMeshShape*>(trishape), btVector3(1.f, 1.f, 1.f)));
""", """                return CollisionShapePtr(new MeshShapeInstance(
                    const_cast<btBvhTriangleMeshShape*>(trishape), btVector3(1.f, 1.f, 1.f)));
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
    raise SystemExit("Triangle sweep: only partly applied, restore the OpenMW 0.52 source first")
if results:
    source = Path(__file__).with_name(Path(NEW_FILE).name)
    results[root / NEW_FILE] = source.read_text(encoding="utf-8")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Triangle sweep: " + ("applied" if results else "already applied"))
