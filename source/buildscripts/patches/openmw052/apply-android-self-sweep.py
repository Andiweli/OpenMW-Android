#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: an actor's movement is not tested against the actor itself.

The box of a moving actor also hits the actor's own collision object. Bullet
computed the penetration of two equal boxes in the same place, its most expensive
case, and ActorConvexCallback then threw the result away. The object is now left
out before the test.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-self-sweep.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SELF_SWEEP"
EDITS = {
    "apps/openmw/mwphysics/actorconvexcallback.hpp": [
        ("""        btScalar addSingleResult(btCollisionWorld::LocalConvexResult& convexResult, bool normalInWorldSpace) override;
""", """        // OPENMW_ANDROID_052_SELF_SWEEP: addSingleResult ignores hits on mMe, but only after they were computed.
        bool needsCollision(btBroadphaseProxy* proxy) const override
        {
            return proxy->m_clientObject != mMe && ClosestConvexResultCallback::needsCollision(proxy);
        }

        btScalar addSingleResult(btCollisionWorld::LocalConvexResult& convexResult, bool normalInWorldSpace) override;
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
    raise SystemExit("Self sweep: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Self sweep: " + ("applied" if results else "already applied"))
