#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: a calm scene draws the shadow map in every second frame.

The shadow map was drawn again in every frame, also while the player stands still,
reads or has a menu open. Now a frame reuses the map of the frame before if since
then
- the camera has not moved or turned, and
- no object within 1500 units of the player has moved, turned or played an
  animation other than standing.
A map is used for two frames at most. As soon as something moves, every frame draws
its own: a moving body would otherwise be shaded by its own older shadow.

OPENMW_ANDROID_STILL_SHADOWS=0 switches this off.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-still-shadows.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_STILL_SHADOWS"
NEW_FILE = "components/sceneutil/shadowmotion.hpp"
NEW_TEXT = f"""#ifndef OPENMW_COMPONENTS_SCENEUTIL_SHADOWMOTION_H
#define OPENMW_COMPONENTS_SCENEUTIL_SHADOWMOTION_H

#include <osg/Vec3f>

#include <atomic>

namespace SceneUtil
{{
    // {MARKER}
    /// Changes whenever something near the player has moved.
    inline std::atomic<unsigned int>& getShadowMotions()
    {{
        static std::atomic<unsigned int> value{{ 0 }};
        return value;
    }}

    /// Farther away the shadow of a body on itself is too small to show a difference of one frame.
    inline void reportShadowMotion(const osg::Vec3f& position, const osg::Vec3f& playerPosition)
    {{
        constexpr float maxDistance = 1500;
        if ((position - playerPosition).length2() < maxDistance * maxDistance)
            getShadowMotions().fetch_add(1, std::memory_order_relaxed);
    }}
}}

#endif
"""
EDITS = {
    "components/sceneutil/mwshadowtechnique.hpp": [
        ("""        std::array<Uniforms, 2>                 _uniforms;
        osg::ref_ptr<osg::Program>              _program;
""", f"""        // {MARKER}: the shadow map drawn last
        osg::ref_ptr<ViewDependentData>         mLastDrawn;
        unsigned int                            mLastDrawnFrame = 0;
        unsigned int                            mLastDrawnMotions = 0;
        osg::Matrixd                            mLastDrawnView;

        std::array<Uniforms, 2>                 _uniforms;
        osg::ref_ptr<osg::Program>              _program;
"""),
    ],
    "components/sceneutil/mwshadowtechnique.cpp": [
        ("""#include "lightmanager.hpp"

// NOLINTBEGIN(readability-identifier-naming)

namespace {
""", f"""#include "lightmanager.hpp"
#include "shadowmotion.hpp"

#include <cstdlib>
#include <string_view>

// NOLINTBEGIN(readability-identifier-naming)

namespace {{

// {MARKER}
bool isStillShadowsEnabled()
{{
    static const char* const value = std::getenv("OPENMW_ANDROID_STILL_SHADOWS");
    static const bool enabled = value == nullptr || std::string_view(value) != "0";
    return enabled;
}}

bool isSameView(const osg::Matrixd& l, const osg::Matrixd& r)
{{
    constexpr double maxAngle = 0.002; // radians
    constexpr double maxDistance = 0.5;
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j)
            if (std::abs(l(i, j) - r(i, j)) > maxAngle)
                return false;
    return (osg::Matrixd::inverse(l).getTrans() - osg::Matrixd::inverse(r).getTrans()).length2()
        < maxDistance * maxDistance;
}}
"""),
        ("""                OSG_INFO << "User provided a shared frustum hint, but it was not valid." << std::endl;
            }
        }
    }

    frustum.init();
""", f"""                OSG_INFO << "User provided a shared frustum hint, but it was not valid." << std::endl;
            }}
        }}
    }}

    // {MARKER}
    const unsigned int frameNumber = cv.getFrameStamp()->getFrameNumber();
    const unsigned int motions = SceneUtil::getShadowMotions().load(std::memory_order_relaxed);
    const osg::Matrixd view = *cv.getModelViewMatrix();
    if (isStillShadowsEnabled() && !_customFrustumCallback && !_debugHud && mLastDrawn && mLastDrawn != vdd
        && frameNumber == mLastDrawnFrame + 1 && motions == mLastDrawnMotions && isSameView(view, mLastDrawnView))
    {{
        copyShadowMap(cv, vdd, mLastDrawn);
        cv.setComputeNearFarMode(cachedNearFarMode);
        return;
    }}
    mLastDrawn = vdd;
    mLastDrawnFrame = frameNumber;
    mLastDrawnMotions = motions;
    mLastDrawnView = view;

    frustum.init();
"""),
    ],
    "apps/openmw/mwworld/worldimp.cpp": [
        ("""#include <components/sceneutil/positionattitudetransform.hpp>
""", """#include <components/sceneutil/positionattitudetransform.hpp>
#include <components/sceneutil/shadowmotion.hpp>
"""),
        ("""        ESM::Position pos = ptr.getRefData().getPosition();
        std::memcpy(pos.pos, &position, sizeof(osg::Vec3f));
""", f"""        ESM::Position pos = ptr.getRefData().getPosition();
        // {MARKER}
        if (mPlayer && (pos.asVec3() - position).length2() > 0.01f)
            SceneUtil::reportShadowMotion(position, mPlayer->getPlayer().getRefData().getPosition().asVec3());
        std::memcpy(pos.pos, &position, sizeof(osg::Vec3f));
"""),
        ("""            objRot[2] = static_cast<float>(Misc::normalizeAngle(objRot[2]));
        }

        ptr.getRefData().setPosition(pos);
""", f"""            objRot[2] = static_cast<float>(Misc::normalizeAngle(objRot[2]));
        }}

        // {MARKER}: the x rotation of an actor only turns the camera.
        const float* const oldRot = ptr.getRefData().getPosition().rot;
        if (mPlayer
            && ((!ptr.getClass().isActor() && std::abs(objRot[0] - oldRot[0]) > 0.001f)
                || std::abs(objRot[1] - oldRot[1]) > 0.001f || std::abs(objRot[2] - oldRot[2]) > 0.001f))
            SceneUtil::reportShadowMotion(pos.asVec3(), mPlayer->getPlayer().getRefData().getPosition().asVec3());

        ptr.getRefData().setPosition(pos);
"""),
    ],
    "apps/openmw/mwmechanics/character.cpp": [
        ("""#include <components/sceneutil/positionattitudetransform.hpp>
""", """#include <components/sceneutil/positionattitudetransform.hpp>
#include <components/sceneutil/shadowmotion.hpp>
"""),
        ("""        mSkipAnim = false;

        mAnimation->enableHeadAnimation(""", f"""        // {MARKER}
        const bool isCalm = mMovementState == CharState_None && mJumpState == JumpState_None
            && mHitState == CharState_None
            && (mIdleState == CharState_None || mIdleState == CharState_Idle || mIdleState == CharState_IdleSneak)
            && (mUpperBodyState == UpperBodyState::None || mUpperBodyState == UpperBodyState::WeaponEquipped)
            && (mDeathState == CharState_None || cls.getCreatureStats(mPtr).isDeathAnimationFinished());
        if (!isCalm)
            SceneUtil::reportShadowMotion(mPtr.getRefData().getPosition().asVec3(),
                world->getPlayerPtr().getRefData().getPosition().asVec3());

        mSkipAnim = false;

        mAnimation->enableHeadAnimation("""),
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
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old.strip()[:70]!r}")
        text = text.replace(old, new, 1)
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text

if applied and results:
    raise SystemExit("Still shadows: only partly applied, restore the OpenMW 0.52 source first")
if results:
    results[root / NEW_FILE] = NEW_TEXT
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Still shadows: " + ("applied" if results else "already applied"))
