#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: the water ripple simulation stops while the water is calm.

The simulation draws two full passes into 1024x1024 half-float textures up to 60
times a second, also when nothing has touched the water for minutes.

Without a new ripple the waves lose 2 % per pass. After 600 passes (10 s at 60 fps)
only the rounding noise of the texture is left, which does not fade any further.
From there on the passes are skipped. The next ripple that reaches the texture
starts them again in the same frame. Actors in water farther away than the texture
reaches (1280 units) do not count, because the shader draws nothing for them.

While the simulation runs, each target is cleared before it is overwritten. Tile
based GPUs then do not have to load the old 8 MB from memory first.

OPENMW_ANDROID_RIPPLES_IDLE=0 never stops, for comparison.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-ripples-idle.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_RIPPLES_IDLE"
CLEAR = """            // Every texel is overwritten: saves a tile based GPU loading the old ones.
            glClear(GL_COLOR_BUFFER_BIT);
"""
EDITS = {
    "apps/openmw/mwrender/ripples.hpp": [
        ("""        size_t mPositionCount = 0;
""", f"""        size_t mPositionCount = 0;
        // {MARKER}: simulation passes since the last ripple in the texture.
        unsigned int mCalmPasses = 0;
"""),
    ],
    "apps/openmw/mwrender/ripples.cpp": [
        ("""#include "ripples.hpp"

""", """#include "ripples.hpp"

#include <cstdlib>
#include <string_view>

"""),
        ("""        osg::Uniform* const positions = state.mStateset->getUniform("positions");

""", """        osg::Uniform* const positions = state.mStateset->getUniform("positions");
        bool calm = true;

"""),
        ("""            positions->setElement(static_cast<unsigned>(i), pos);
        }
        positions->dirty();
""", f"""            positions->setElement(static_cast<unsigned>(i), pos);

            // {MARKER}
            // ripples_blobber.frag changes nothing beyond two wave sizes, which are up to 1.12 * z.
            const osg::Vec2f center = osg::Vec2f(pos.x(), pos.y()) + offset;
            const float reach = 2.5f * pos.z();
            if (center.x() > -reach && center.x() < sRTTSize + reach && center.y() > -reach
                && center.y() < sRTTSize + reach)
                calm = false;
        }}
        positions->dirty();

        // Each pass keeps sqrt(0.96) of a wave. After 600 only the rounding noise of the texture is left.
        constexpr unsigned int maxCalmPasses = 600;
        static const char* const env = std::getenv("OPENMW_ANDROID_RIPPLES_IDLE");
        static const bool neverStop = env != nullptr && std::string_view(env) == "0";
        if (!calm || neverStop)
            mCalmPasses = 0;
        else if (mCalmPasses < maxCalmPasses)
            ++mCalmPasses;
        else
            state.mPaused = true;
"""),
        ("""            mFBOs[1]->apply(state, osg::FrameBufferObject::DRAW_FRAMEBUFFER);
""", """            mFBOs[1]->apply(state, osg::FrameBufferObject::DRAW_FRAMEBUFFER);
""" + CLEAR),
        ("""            mFBOs[0]->apply(state, osg::FrameBufferObject::DRAW_FRAMEBUFFER);
""", """            mFBOs[0]->apply(state, osg::FrameBufferObject::DRAW_FRAMEBUFFER);
            glClear(GL_COLOR_BUFFER_BIT);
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
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old.strip()[:70]}")
        text = text.replace(old, new, 1)
    if MARKER not in text:
        raise SystemExit(f"{name}: marker missing after the edit")
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text

if applied and results:
    raise SystemExit("the patch is only partly applied; restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Applied the ripple patch." if results else "Ripple patch is already applied.")
