#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: objects that never stop moving rarely update the navigation mesh.

Each move of an object rebuilds the navigation mesh tiles it touches, for every
size of actor. An object that a script moves all the time, like the gondolas in
Vivec (ex_gondola_01), caused that several times per second, and each mesh was
out of date one frame later.

An object still updates the mesh at once for its first 3 seconds of movement.
After that it does so when it stops, or after 5 and then every 10 seconds. The
wait after a stop starts at 0.25 seconds and doubles with each stop up to 1
second. Being still gives the allowance back at half speed, so after at
most 6 seconds the object is a normal one again. Doors are never limited.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-navmesh-movers.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_NAVMESH_MOVERS"
NEW_FILE = "apps/openmw/mwworld/navigatorcooldown.hpp"
EDITS = {
    "apps/openmw/mwworld/worldimp.hpp": [
        ("""#include <osg/ref_ptr>
""", """#include <osg/ref_ptr>

#include <LinearMath/btTransform.h>
"""),
        ("""#include "localscripts.hpp"
""", """#include "localscripts.hpp"
#include "navigatorcooldown.hpp"
"""),
        ("""        ///< only holds doors that are currently moving. 1 = opening, 2 = closing
""", """        ///< only holds doors that are currently moving. 1 = opening, 2 = closing

        // OPENMW_ANDROID_052_NAVMESH_MOVERS
        struct MovingNavigatorObject
        {
            MWWorld::Ptr mPtr;
            btTransform mTransform;
            NavigatorCooldown mCooldown;
        };

        // By physics object, which may be gone. Entries are dropped when the object has been still for a while.
        std::map<const MWPhysics::Object*, MovingNavigatorObject> mMovingNavigatorObjects;
"""),
        ("""        void updateNavigator();
""", """        void updateNavigator(float duration);
"""),
        ("""        void updateNavigatorObject(
            const MWPhysics::Object& object, const DetourNavigator::UpdateGuard* navigatorUpdateGuard = nullptr);
""", """        void updateNavigatorObject(
            const MWPhysics::Object& object, const DetourNavigator::UpdateGuard* navigatorUpdateGuard = nullptr);

        /// Like updateNavigatorObject, but objects that never stop moving do not get through each time.
        void updateMovingNavigatorObject(const MWPhysics::Object& object, bool shapeChanged,
            const DetourNavigator::UpdateGuard* navigatorUpdateGuard = nullptr);
"""),
    ],
    "apps/openmw/mwworld/worldimp.cpp": [
        ("""        mDoorStates.clear();
        mFocusRay = """, """        mDoorStates.clear();
        mMovingNavigatorObjects.clear();
        mFocusRay = """),
        ("""                if (const MWPhysics::Object* object = mPhysics->getObject(newPtr))
                    updateNavigatorObject(*object);
""", """                if (const MWPhysics::Object* object = mPhysics->getObject(newPtr))
                    updateMovingNavigatorObject(*object, false);
"""),
        ("""            mWorldScene->updateObjectRotation(ptr, order);

            if (const auto object = mPhysics->getObject(ptr))
                updateNavigatorObject(*object);
""", """            mWorldScene->updateObjectRotation(ptr, order);

            if (const auto object = mPhysics->getObject(ptr))
                updateMovingNavigatorObject(*object, false);
"""),
        ("""            mPhysics->updateRotation(ptr, rotate);

            if (const auto object = mPhysics->getObject(ptr))
                updateNavigatorObject(*object);
""", """            mPhysics->updateRotation(ptr, rotate);

            if (const auto object = mPhysics->getObject(ptr))
                updateMovingNavigatorObject(*object, false);
"""),
        ("""    void World::updateNavigator()
""", """    void World::updateNavigator(float duration)
"""),
        ("""            if (changed)
                updateNavigatorObject(*object, navigatorUpdateGuard.get());
        });
""", """            if (changed)
                updateMovingNavigatorObject(*object, true, navigatorUpdateGuard.get());
        });

        for (auto it = mMovingNavigatorObjects.begin(); it != mMovingNavigatorObjects.end();)
        {
            MovingNavigatorObject& moving = it->second;
            const bool update = moving.mCooldown.advance(duration);
            const MWPhysics::Object* const object = mPhysics->getObject(moving.mPtr);
            if (object == it->first && update)
                updateNavigatorObject(*object, navigatorUpdateGuard.get());
            if (object != it->first || moving.mCooldown.isDefault())
                it = mMovingNavigatorObjects.erase(it);
            else
                ++it;
        }
"""),
        ("""    void World::updateNavigatorObject(
        const MWPhysics::Object& object, const DetourNavigator::UpdateGuard* navigatorUpdateGuard)
    {
""", """    // OPENMW_ANDROID_052_NAVMESH_MOVERS
    void World::updateMovingNavigatorObject(const MWPhysics::Object& object, bool shapeChanged,
        const DetourNavigator::UpdateGuard* navigatorUpdateGuard)
    {
        const MWWorld::Ptr ptr = object.getPtr();
        if (!ptr.getClass().isDoor())
        {
            const btTransform transform = object.getTransform();
            MovingNavigatorObject& moving = mMovingNavigatorObjects[&object];
            // The entry is new, or a removed object had the same address.
            const bool isNew = moving.mPtr.mRef != ptr.mRef;
            if (isNew)
                moving.mCooldown = NavigatorCooldown();
            moving.mPtr = ptr;
            if (!isNew && !shapeChanged && moving.mTransform == transform)
                return;
            moving.mTransform = transform;
            if (!moving.mCooldown.change())
                return;
        }
        updateNavigatorObject(object, navigatorUpdateGuard);
    }

    void World::updateNavigatorObject(
        const MWPhysics::Object& object, const DetourNavigator::UpdateGuard* navigatorUpdateGuard)
    {
"""),
        ("""        updateNavigator();
""", """        updateNavigator(paused ? 0.f : duration);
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
    raise SystemExit("Navigation mesh movers: only partly applied, restore the OpenMW 0.52 source first")
if results:
    source = Path(__file__).with_name(Path(NEW_FILE).name)
    results[root / NEW_FILE] = source.read_text(encoding="utf-8")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Navigation mesh movers: " + ("applied" if results else "already applied"))
