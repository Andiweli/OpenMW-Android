#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: no water reflection while no water is drawn.

The reflection is a second pass over sky, terrain and statics. It was rendered
in every frame with water in the cell, also when the water culling had removed
the water or the camera looked away from it.

A cull callback on the water surface now records that the surface is about to be
drawn. The reflection node is a later sibling of the scene root, so it asks in the
same frame, for the same view, and its texture is still rendered before the scene.
Only the water shader reads that texture: a frame that draws water always has a new
reflection, whatever brought the water into view.

The first frame after a cell change renders the reflection in any case, so its
shaders are built right after loading as before. Stereo keeps the old way.

OPENMW_ANDROID_REFLECTION_IN_VIEW=0 always renders it, for comparison.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-reflection-in-view.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_REFLECTION_IN_VIEW"
EDITS = {
    "components/sceneutil/rtt.hpp": [
        ("""        void cull(osgUtil::CullVisitor* cv);
""", f"""        /// {MARKER}
        /// Return false to skip the camera in this frame. The texture then keeps its old content.
        virtual bool shouldRender(osgUtil::CullVisitor* cv) {{ return true; }}

        void cull(osgUtil::CullVisitor* cv);
"""),
    ],
    "components/sceneutil/rtt.cpp": [
        ("""    void RTTNode::cull(osgUtil::CullVisitor* cv)
    {
""", f"""    void RTTNode::cull(osgUtil::CullVisitor* cv)
    {{
        // {MARKER}
        if (!shouldRender(cv))
            return;

"""),
    ],
    "apps/openmw/mwrender/water.hpp": [
        ("""    class Ripples;

""", """    class Ripples;
    class WaterSurfaceCallback;

"""),
        ("""        osg::ref_ptr<Reflection> mReflection;
""", f"""        // {MARKER}
        osg::ref_ptr<WaterSurfaceCallback> mSurfaceCallback;
        osg::ref_ptr<Reflection> mReflection;
"""),
    ],
    "apps/openmw/mwrender/water.cpp": [
        ("""#include <sstream>

""", """#include <cstdlib>
#include <sstream>
#include <string_view>

"""),
        ("""    class Reflection : public SceneUtil::RTTNode
    {
    public:
        Reflection(uint32_t rttSize, bool isInterior)
            : RTTNode(rttSize, rttSize, 0, false, 0, StereoAwareness::Aware, shouldAddMSAAIntermediateTarget())
        {
""", f"""    // {MARKER}
    /// Records the last view and frame in which the water surface passed the culling.
    class WaterSurfaceCallback : public osg::DrawableCullCallback
    {{
    public:
        using osg::DrawableCullCallback::cull;

        bool cull(osg::NodeVisitor* nv, osg::Drawable* drawable, osg::RenderInfo* /*renderInfo*/) const override
        {{
            osgUtil::CullVisitor* const cv = nv->asCullVisitor();
            // CullVisitor repeats this test after the callback.
            if (!drawable->isCullingActive() || !cv->isCulled(drawable->getBoundingBox()))
            {{
                mVisitor = cv;
                mFrame = cv->getFrameStamp()->getFrameNumber();
            }}
            return false;
        }}

        bool isDrawn(const osgUtil::CullVisitor* cv) const
        {{
            return mVisitor == cv && mFrame == cv->getFrameStamp()->getFrameNumber();
        }}

    private:
        mutable const osgUtil::CullVisitor* mVisitor = nullptr;
        mutable unsigned int mFrame = 0;
    }};

    class Reflection : public SceneUtil::RTTNode
    {{
    public:
        Reflection(uint32_t rttSize, bool isInterior, const WaterSurfaceCallback* surface)
            : RTTNode(rttSize, rttSize, 0, false, 0, StereoAwareness::Aware, shouldAddMSAAIntermediateTarget())
            , mSurface(surface)
        {{
"""),
        ("""        void setInterior(bool isInterior)
        {
""", """        /// Must be culled after the water surface.
        bool shouldRender(osgUtil::CullVisitor* cv) override
        {
            static const char* const env = std::getenv("OPENMW_ANDROID_REFLECTION_IN_VIEW");
            static const bool always = env != nullptr && std::string_view(env) == "0";
            if (!always && !mRequested && !Stereo::getStereo() && !mSurface->isDrawn(cv))
                return false;
            mRequested = false;
            return true;
        }

        /// Renders the next frame even without water in view, which builds the shaders.
        void request() { mRequested = true; }

        void setInterior(bool isInterior)
        {
"""),
        ("""        osg::Matrix mViewMatrix{ osg::Matrix::identity() };
        bool mInterior;
""", """        osg::Matrix mViewMatrix{ osg::Matrix::identity() };
        bool mInterior;
        osg::ref_ptr<const WaterSurfaceCallback> mSurface;
        bool mRequested = true;
"""),
        ("""        mWaterNode->addChild(geom2);

""", """        mWaterNode->addChild(geom2);

        // Not before the clone: the local map would count as a view of the water.
        mSurfaceCallback = new WaterSurfaceCallback;
        mWaterGeom->setCullCallback(mSurfaceCallback);

"""),
        ("""new Reflection(rttSize, mInterior);
""", """new Reflection(rttSize, mInterior, mSurfaceCallback);
"""),
        ("""            mReflection->setInterior(mInterior);
""", """            mReflection->setInterior(mInterior);
        if (mReflection)
            mReflection->request();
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
print("Applied the reflection patch." if results else "Reflection patch is already applied.")
