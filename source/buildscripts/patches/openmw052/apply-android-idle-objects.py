#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: doors and containers that do nothing cost nothing.

Every door, container and activator of the loaded cells has a character
controller that went through its whole update in each frame. For an object
without a queued or running animation and without a magic effect nothing in there
has an effect, so it now returns at once. As soon as an animation starts, the
update runs as before.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-idle-objects.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_IDLE_OBJECTS"
EDITS = {
    "apps/openmw/mwmechanics/character.hpp": [
        ("""        bool mSkipAnim{ false };
""", """        bool mSkipAnim{ false };
        bool mIsActor{ true }; // OPENMW_ANDROID_052_IDLE_OBJECTS
"""),
    ],
    "apps/openmw/mwmechanics/character.cpp": [
        ("""            /* Don't accumulate with non-actors. */
""", """            mIsActor = false;

            /* Don't accumulate with non-actors. */
"""),
        ("""    void CharacterController::update(float duration)
    {
        if (!mAnimation)
            return;
""", """    void CharacterController::update(float duration)
    {
        if (!mAnimation)
            return;

        // OPENMW_ANDROID_052_IDLE_OBJECTS
        if (!mIsActor && mAnimQueue.empty() && !mAnimation->needsUpdate())
        {
            mSkipAnim = false;
            return;
        }

"""),
    ],
    "apps/openmw/mwrender/animation.hpp": [
        ("""        virtual osg::Vec3f runAnimation(float duration);
""", """        virtual osg::Vec3f runAnimation(float duration);

        /// OPENMW_ANDROID_052_IDLE_OBJECTS
        /// False if runAnimation of this base class would do nothing
        bool needsUpdate() const
        {
            return !mStates.empty() || mHasMagicEffects || mRootController || mSpineController || mHeadController;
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
    raise SystemExit("Idle objects: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Idle objects: " + ("applied" if results else "already applied"))
