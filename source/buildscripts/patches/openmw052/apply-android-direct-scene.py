#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: draw the scene straight into the window.

OpenMW draws the scene into a texture and that texture into the window. Without
post-processing nothing changes in between, so the last step is a wasted
fullscreen draw. For the water the scene is even copied: one fullscreen draw for
the colour, one for the depth.

Frames without shader water in view now go into the back buffer directly. Frames
with it start in the scene texture. Right before the water one triangle writes
colour and depth of the texture into the back buffer and the frame goes on
there; the water reads the scene textures themselves. Three fullscreen draws and
the render target changes around them become one.

gl4es has no gl_FragDepth, so that triangle calls the OpenGL ES 3 driver
(androidbackbuffercopy.cpp) and restores the state it touches.

The scene goes through the texture as before with post-processing, launcher
gamma, antialiasing, soft particles or stereo, while the render size changes, in
loading screens, and on devices without an ES 3 driver or without a window of
8 bit colour, 24 bit depth and 8 bit stencil. The log says which it is:
"Scene in the back buffer: on" or "off". GPUs other than Adreno use the texture
as well, because the direct way has only been tested on Adreno.

The target of a frame is chosen once, in its cull traversal. The draw thread may
still be busy with that frame when a setting changes, so it must ask for the
stored target (isOnBackBuffer) and never for the current setting.

OPENMW_ANDROID_DIRECT_SCENE=0 switches it off, =1 allows it on every GPU.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit('usage: apply-android-direct-scene.py <openmw-source-dir>')

root = Path(sys.argv[1])
MARKER = 'OPENMW_ANDROID_052_DIRECT_SCENE'
RENDER = 'apps/openmw/mwrender/'
NEW_FILES = ('androidbackbuffercopy.hpp', 'androidbackbuffercopy.cpp')

EDITS = {
    'apps/openmw/CMakeLists.txt': [
        ('''    actorutil distortion animationpriority bonegroup blendmask animblendcontroller texturereport
''', '''    actorutil distortion animationpriority bonegroup blendmask animblendcontroller texturereport
    androidbackbuffercopy # OPENMW_ANDROID_052_DIRECT_SCENE
'''),
    ],
    'apps/openmw/engine.cpp': [
        ('''    osg::ref_ptr<SDLUtil::GraphicsWindowSDL2> graphicsWindow;
    while (!graphicsWindow || !graphicsWindow->valid())
''', '''#ifdef ANDROID
    // OPENMW_ANDROID_052_DIRECT_SCENE
    // The scene can only go into a window with the same depth and stencil bits as the scene texture.
    bool requestStencil = antialiasing == 0;
    if (requestStencil)
        checkSDLError(SDL_GL_SetAttribute(SDL_GL_STENCIL_SIZE, 8));
#endif

    osg::ref_ptr<SDLUtil::GraphicsWindowSDL2> graphicsWindow;
    while (!graphicsWindow || !graphicsWindow->valid())
'''),
        ('''            if (!mWindow)
            {
                // Try with a lower AA
''', '''            if (!mWindow)
            {
#ifdef ANDROID
                if (requestStencil)
                {
                    requestStencil = false;
                    checkSDLError(SDL_GL_SetAttribute(SDL_GL_STENCIL_SIZE, 0));
                    continue;
                }
#endif
                // Try with a lower AA
'''),
    ],
    RENDER + 'opaqueblit.hpp': [
        ('#include <array>\n', '#include <array>\n#include <atomic>\n'),
        ('''        // Colour target that receives the packed depth of the opaque scene.
''', '''        // OPENMW_ANDROID_052_DIRECT_SCENE
        enum class Target
        {
            Texture,
            BackBuffer,
            // The scene texture until the water is drawn, the back buffer from then on.
            BackBufferAtWater,
        };

        // Cull thread
        void setTarget(unsigned int frameId, Target target) { mTarget[frameId] = target; }
        Target getTarget(unsigned int frameId) const { return mTarget[frameId]; }
        bool isBackBufferReady() const { return mBackBufferReady; }

        // Draw thread: where the frame being drawn goes at this moment.
        bool isOnBackBuffer(const osg::State& state) const;
        bool switchToBackBuffer(osg::State& state);

        // Colour target that receives the packed depth of the opaque scene.
'''),
        ('''        Reader mReader = Reader::None;
''', '''        Reader mReader = Reader::None;

        void checkBackBuffer(osg::State& state, unsigned int frameId);

        std::array<Target, 2> mTarget{ Target::Texture, Target::Texture };
        std::atomic<bool> mBackBufferReady{ false };
        bool mBackBufferChecked = false;
        bool mSwitched = false;
        unsigned int mSwitchedFrame = 0;
'''),
    ],
    RENDER + 'opaqueblit.cpp': [
        ('''#include <algorithm>

#include <osg/AlphaFunc>
''', '''#include <algorithm>
#include <cstdlib>

#include <osg/AlphaFunc>
'''),
        ('''#include <components/settings/values.hpp>

#include "renderbin.hpp"
''', '''#include <components/debug/debuglog.hpp>
#include <components/settings/values.hpp>

#include "androidbackbuffercopy.hpp"
#include "renderbin.hpp"
'''),
        ('''    // OPENMW_ANDROID_052_SINGLE_OPAQUE_COPY
    OpaqueColorBinCallback::Reader OpaqueColorBinCallback::findReader(''', '''    // OPENMW_ANDROID_052_DIRECT_SCENE
    void OpaqueColorBinCallback::checkBackBuffer(osg::State& state, unsigned int frameId)
    {
        mBackBufferChecked = true;
        const char* const env = std::getenv("OPENMW_ANDROID_DIRECT_SCENE");
        if (env == nullptr || env[0] != '0')
        {
            mBackBufferReady = AndroidBackBufferCopy::init(
                [&] { state.get<osg::GLExtensions>()->glBindFramebuffer(GL_FRAMEBUFFER_EXT, 0); }, env != nullptr);
            mFbo[frameId]->apply(state);
        }
        Log(Debug::Info) << "Scene in the back buffer: " << (mBackBufferReady ? "on" : "off");
    }

    bool OpaqueColorBinCallback::isOnBackBuffer(const osg::State& state) const
    {
        const unsigned int frame = state.getFrameStamp()->getFrameNumber();
        const Target target = mTarget[frame % 2];
        return target == Target::BackBuffer
            || (target == Target::BackBufferAtWater && mSwitched && mSwitchedFrame == frame);
    }

    bool OpaqueColorBinCallback::switchToBackBuffer(osg::State& state)
    {
        const unsigned int frame = state.getFrameStamp()->getFrameNumber();
        if (mTarget[frame % 2] != Target::BackBufferAtWater)
            return false;
        if (isOnBackBuffer(state))
            return true;
        mSwitched = true;
        mSwitchedFrame = frame;
        if (!AndroidBackBufferCopy::draw(
                [&] { state.get<osg::GLExtensions>()->glBindFramebuffer(GL_FRAMEBUFFER_EXT, 0); }))
        {
            mBackBufferReady = false;
            Log(Debug::Warning) << "Scene in the back buffer: off after a driver error";
        }
        return true;
    }

    // OPENMW_ANDROID_052_SINGLE_OPAQUE_COPY
    OpaqueColorBinCallback::Reader OpaqueColorBinCallback::findReader('''),
        ('''        mReader = findReader(bin);
        if (mReader == Reader::Other)
''', '''        osg::State& state = *renderInfo.getState();
        const unsigned int frameId = state.getFrameStamp()->getFrameNumber() % 2;
        if (!mBackBufferChecked && mFbo[frameId] && bin->getStage()->getFrameBufferObject() == mFbo[frameId])
            checkBackBuffer(state, frameId);
        mSwitched = false;

        mReader = findReader(bin);
        if (mReader == Reader::Other && mTarget[frameId] == Target::Texture)
'''),
    ],
    RENDER + 'waterawaretransparentbin.cpp': [
        ('''        const bool resolve = mOpaqueColorResolve->isCopyNeededAtWater(farSideDrawn);
''', '''        // OPENMW_ANDROID_052_DIRECT_SCENE: after the switch the water reads the scene textures themselves.
        const bool resolve = !mOpaqueColorResolve->switchToBackBuffer(*renderInfo.getState())
            && mOpaqueColorResolve->isCopyNeededAtWater(farSideDrawn);
'''),
    ],
    RENDER + 'distortion.cpp': [
        ('''        if (!postProcessor || bin->getStage()->getFrameBufferObject() != postProcessor->getPrimaryFbo(frameId))
            return;
''', '''        if (!postProcessor || bin->getStage()->getFrameBufferObject() != postProcessor->getPrimaryFbo(frameId))
            return;

#ifdef ANDROID
        // OPENMW_ANDROID_052_DIRECT_SCENE: only post-processing reads the distortion.
        if (postProcessor->isOnBackBuffer(*state))
            return;
#endif
'''),
    ],
    RENDER + 'npcanimation.cpp': [
        ('''            unsigned int frameId = state->getFrameStamp()->getFrameNumber() % 2;

            postProcessor->getFbo(PostProcessor::FBO_FirstPerson, frameId)->apply(*state);
''', '''#ifdef ANDROID
            // OPENMW_ANDROID_052_DIRECT_SCENE: nothing reads the scene depth after the hands in such a frame.
            if (postProcessor->isOnBackBuffer(*state))
            {
                glClear(GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);
                bin->drawImplementation(renderInfo, previous);
                state->checkGLErrors("after DepthClearCallback::drawImplementation");
                return;
            }
#endif

            unsigned int frameId = state->getFrameStamp()->getFrameNumber() % 2;

            postProcessor->getFbo(PostProcessor::FBO_FirstPerson, frameId)->apply(*state);
'''),
    ],
    RENDER + 'pingpongcull.cpp': [
        ('''        else
            traverse(node, cv);
    }
}
''', '''        else
            traverse(node, cv);

#ifdef ANDROID
        // OPENMW_ANDROID_052_DIRECT_SCENE
        // Known only after the traversal: with water in view the frame starts in the scene texture.
        // An FBO without attachments binds the window. No FBO at all would bind nothing and leave the target of the
        // last offscreen pass.
        static const osg::ref_ptr<osg::FrameBufferObject> window = new osg::FrameBufferObject;
        if (mPostProcessor->isBackBufferFrame(frameId))
            renderStage->setFrameBufferObject(window);
#endif
    }
}
'''),
    ],
    RENDER + 'pingpongcanvas.hpp': [
        ('''namespace MWRender
{
    class PingPongCanvas : public osg::Geometry
''', '''namespace MWRender
{
    class OpaqueColorBinCallback;

    class PingPongCanvas : public osg::Geometry
'''),
        ('''        void setPostProcessing(bool enabled) { mPostprocessing = enabled; }
''', '''        void setPostProcessing(bool enabled) { mPostprocessing = enabled; }

#ifdef ANDROID
        // OPENMW_ANDROID_052_DIRECT_SCENE
        void setOpaqueResolve(const OpaqueColorBinCallback* resolve) { mOpaqueResolve = resolve; }
        bool hasGamma() const { return mAndroidGammaStateSet != nullptr; }
#endif
'''),
        ('''        osg::ref_ptr<osg::StateSet> mAndroidGammaStateSet;
''', '''        osg::ref_ptr<osg::StateSet> mAndroidGammaStateSet;
        const OpaqueColorBinCallback* mOpaqueResolve = nullptr;
'''),
    ],
    RENDER + 'pingpongcanvas.cpp': [
        ('#include "postprocessor.hpp"\n', '#include "opaqueblit.hpp"\n#include "postprocessor.hpp"\n'),
        ('''        osg::GLExtensions* ext = state.get<osg::GLExtensions>();

        size_t frameId = state.getFrameStamp()->getFrameNumber() % 2;
''', '''        osg::GLExtensions* ext = state.get<osg::GLExtensions>();

#ifdef ANDROID
        // OPENMW_ANDROID_052_DIRECT_SCENE: the scene is already in the window.
        if (mOpaqueResolve && mOpaqueResolve->isOnBackBuffer(state))
        {
            cacheEmptyUniformStacks(uniformMap, emptyUniformStacks);
            return;
        }
#endif

        size_t frameId = state.getFrameStamp()->getFrameNumber() % 2;
'''),
    ],
    RENDER + 'postprocessor.hpp': [
        ('''        bool isEnabled() const { return mUsePostProcessing; }
''', '''        bool isEnabled() const { return mUsePostProcessing; }

#ifdef ANDROID
        // OPENMW_ANDROID_052_DIRECT_SCENE
        // Draw thread: the frame being drawn goes into the back buffer from here on. Do not use isEnabled() there, it
        // may already belong to the next frame.
        bool isOnBackBuffer(const osg::State& state) const { return mOpaqueColorResolve->isOnBackBuffer(state); }

        // Cull thread: the whole scene of this frame goes into the back buffer.
        bool isBackBufferFrame(unsigned int frameId) const
        {
            return mOpaqueColorResolve->getTarget(frameId) == OpaqueColorBinCallback::Target::BackBuffer;
        }

        // Cull thread, called for shader water. Returns true if it has to read the scene textures instead of the copy.
        bool prepareWater(unsigned int frameId);
#endif
'''),
    ],
    RENDER + 'postprocessor.cpp': [
        ('''        mOpaqueColorResolve = new OpaqueColorBinCallback;
''', '''        mOpaqueColorResolve = new OpaqueColorBinCallback;
#ifdef ANDROID
        for (const auto& canvas : mCanvases)
            canvas->setOpaqueResolve(mOpaqueColorResolve);
#endif
'''),
        ('''    void PostProcessor::cull(unsigned frameId, osgUtil::CullVisitor* cv)
    {
''', '''#ifdef ANDROID
    bool PostProcessor::prepareWater(unsigned int frameId)
    {
        if (mOpaqueColorResolve->getTarget(frameId) == OpaqueColorBinCallback::Target::Texture)
            return false;
        mOpaqueColorResolve->setTarget(frameId, OpaqueColorBinCallback::Target::BackBufferAtWater);
        return true;
    }
#endif

    void PostProcessor::cull(unsigned frameId, osgUtil::CullVisitor* cv)
    {
#ifdef ANDROID
        // OPENMW_ANDROID_052_DIRECT_SCENE
        // The one place that decides, so that a setting changed now cannot reach the frame that is still being drawn.
        const bool direct = mOpaqueColorResolve->isBackBufferReady() && !mUsePostProcessing && !mDirty && mSamples == 0
            && !Stereo::getStereo() && !SceneUtil::AutoDepth::isReversed() && !Settings::shaders().mSoftParticles
            && !mCanvases[frameId]->hasGamma() && (cv->getTraversalMask() & Mask_Scene) != 0;
        mOpaqueColorResolve->setTarget(
            frameId, direct ? OpaqueColorBinCallback::Target::BackBuffer : OpaqueColorBinCallback::Target::Texture);
#endif

'''),
    ],
    RENDER + 'water.cpp': [
        ('#include "renderbin.hpp"\n', '#include "postprocessor.hpp"\n#include "renderbin.hpp"\n'),
        ('''            stateset->addUniform(new osg::Uniform("waterSurface", true));
''', '''            stateset->addUniform(new osg::Uniform("waterSurface", true));
#ifdef ANDROID
            stateset->addUniform(new osg::Uniform("opaqueDepthRaw", false));
#endif
'''),
        ('''            stateset->getUniform("nodePosition")->set(osg::Vec3f(mWater->getPosition()));
        }
''', '''            stateset->getUniform("nodePosition")->set(osg::Vec3f(mWater->getPosition()));

#ifdef ANDROID
            // OPENMW_ANDROID_052_DIRECT_SCENE
            const unsigned int frame = cv->getTraversalNumber();
            if (auto* const postProcessor = dynamic_cast<PostProcessor*>(cv->getCurrentCamera()->getUserData()))
            {
                mDirectScene = postProcessor->prepareWater(frame % 2) ? postProcessor : nullptr;
                mDirectFrame = frame;
            }
            // Other cameras visit this node with the same state set in the same frame and must not reset it.
            const bool direct = mDirectScene != nullptr && mDirectFrame == frame;
            stateset->getUniform("opaqueDepthRaw")->set(direct);
            if (direct)
            {
                stateset->setTextureAttribute(mOpaqueColorTextureUnit,
                    mDirectScene->getTexture(PostProcessor::Tex_Scene, frame % 2), osg::StateAttribute::ON);
                stateset->setTextureAttribute(mOpaqueDepthTextureUnit,
                    mDirectScene->getTexture(PostProcessor::Tex_Depth, frame % 2), osg::StateAttribute::ON);
            }
#endif
        }
'''),
        ('''        int mOpaqueDepthTextureUnit;
        int mOpaqueColorTextureUnit;
''', '''        int mOpaqueDepthTextureUnit;
        int mOpaqueColorTextureUnit;
#ifdef ANDROID
        PostProcessor* mDirectScene = nullptr;
        unsigned int mDirectFrame = 0;
#endif
'''),
    ],
    'files/shaders/compatibility/water.frag': [
        ('''bool hasOpaqueGeometry(vec2 coords)
''', '''// OPENMW_ANDROID_052_DIRECT_SCENE: opaqueDepthTex is then the depth buffer of the scene, not the packed copy.
uniform bool opaqueDepthRaw;

float sampleSceneDepth(vec2 uv)
{
    return opaqueDepthRaw ? texture2D(opaqueDepthTex, uv).r : sampleOpaqueDepthTex(uv).r;
}

bool hasOpaqueGeometry(vec2 coords)
'''),
    ],
}

WATER = 'files/shaders/compatibility/water.frag'


def use_scene_depth(text):
    # Every read of the packed depth copy, also those that another patcher added.
    call = 'sampleOpaqueDepthTex('
    count = 0
    start = text.find(call)
    while start >= 0:
        end = start + len(call)
        depth = 1
        while depth:
            depth += {'(': 1, ')': -1}.get(text[end], 0)
            end += 1
        if text[end:end + 2] != '.r':
            raise SystemExit(f'{WATER}: unexpected use of the depth copy: {text[start:end + 10]!r}')
        text = text[:start] + 'sampleSceneDepth(' + text[start + len(call):end] + text[end + 2:]
        count += 1
        start = text.find(call, start)
    if count < 3:
        raise SystemExit(f'{WATER}: expected at least 3 reads of the depth copy, found {count}')
    return text


results = {}
applied = 0
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f'missing expected OpenMW 0.52 source: {path}')
    raw = path.read_bytes().decode('utf-8')
    text = raw.replace('\r\n', '\n')
    if MARKER in text:
        applied += 1
        continue
    if name == WATER:
        text = use_scene_depth(text)
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f'{name}: expected exactly one anchor, found {text.count(old)}: {old[:70]!r}')
        text = text.replace(old, new, 1)
    if MARKER not in text:
        raise SystemExit(f'{name}: marker missing after the edit')
    results[path] = text.replace('\n', '\r\n') if '\r\n' in raw else text

if applied and results:
    raise SystemExit('the direct scene is only partly applied; restore the OpenMW 0.52 source first')
if results:
    for name in NEW_FILES:
        results[root / RENDER / name] = Path(__file__).with_name(name).read_text(encoding='utf-8')

for path, text in results.items():
    path.write_bytes(text.encode('utf-8'))
    print(f'{path.relative_to(root)}: patched')

print('OpenMW 0.52 Android direct scene: READY')
