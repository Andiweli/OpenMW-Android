#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: opaque scene copy for water, soft particles, distortion.

OpenMW 0.52 no longer renders the scene a second time for the water refraction.
It copies the colour AND the depth of the opaque scene instead. GLES2 (gl4es)
cannot copy a depth buffer: glBlitFramebuffer silently drops the depth bit and
the water would read an empty depth texture. The colour part of the blit fails as
well (measured on Adreno 650: the target keeps its clear colour, so the water
showed plain fog colour instead of the ground), so both copies are drawn.

On Android Tex_OpaqueDepth is therefore an RGBA8 colour texture. A fullscreen
triangle reads the scene depth texture and writes it as packed 24 bit depth;
sampleOpaqueDepthTex() in lib/core/fragment.h.glsl unpacks it. The copy is
skipped in frames in which nothing can read it (no water in view, no soft
particles, no distortion), which saves two render target switches.

The transparent post pass and the first person depth pass only fill the depth
attachment of the stock copy. Post-processing reads the scene depth directly on
Android, so both passes are not needed.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit('usage: apply-android-opaque-depth.py <openmw-source-dir>')

root = Path(sys.argv[1])
MARKER = 'OPENMW_ANDROID_052_OPAQUE_DEPTH_COPY'
RENDER = 'apps/openmw/mwrender/'

EDITS = {
    RENDER + 'opaqueblit.hpp': [
        ('#include <osg/FrameBufferObject>\n', '''#include <osg/FrameBufferObject>
#ifdef ANDROID
#include <osg/Geometry>
#include <osg/StateSet>
#endif
'''),
        ('namespace MWRender\n{\n', '''namespace MWRender
{
#ifdef ANDROID
    class Water;
#endif

'''),
        ('''        void resolve(osgUtil::RenderBin*, osg::RenderInfo&);
''', '''        void resolve(osgUtil::RenderBin*, osg::RenderInfo&);

#ifdef ANDROID
        // OPENMW_ANDROID_052_OPAQUE_DEPTH_COPY
        void setWater(const Water* water) { mWater = water; }

        // Colour target that receives the packed depth of the opaque scene.
        osg::ref_ptr<osg::FrameBufferObject> mPackedDepthFbo[2];
#endif
'''),
        ('''        std::array<std::unique_ptr<Stereo::MultiviewFramebufferResolve>, 2> mMultiviewResolve;
''', '''        std::array<std::unique_ptr<Stereo::MultiviewFramebufferResolve>, 2> mMultiviewResolve;

#ifdef ANDROID
    private:
        bool isCopyNeeded(osgUtil::RenderBin* bin) const;
        void createDepthPackPass();

        const Water* mWater = nullptr;
        osg::ref_ptr<osg::Geometry> mDepthPackTriangle;
        osg::ref_ptr<osg::StateSet> mDepthPackStateSet[2];
        osg::ref_ptr<osg::StateSet> mColorCopyStateSet[2];
#endif
'''),
    ],
    RENDER + 'opaqueblit.cpp': [
        ('''#include <components/stereo/stereomanager.hpp>

namespace MWRender
{
''', '''#include <components/stereo/stereomanager.hpp>

#ifdef ANDROID
#include <algorithm>

#include <osg/AlphaFunc>
#include <osg/BlendFunc>
#include <osg/ColorMask>
#include <osg/CullFace>
#include <osg/Depth>
#include <osg/Program>
#include <osg/Texture2D>

#include <components/settings/values.hpp>

#include "renderbin.hpp"
#include "water.hpp"
#endif

namespace MWRender
{
#ifdef ANDROID
    // OPENMW_ANDROID_052_OPAQUE_DEPTH_COPY
    // GLES2 cannot blit depth. Write it into an RGBA8 texture as 24 bit packed depth instead; see
    // sampleOpaqueDepthTex() in files/shaders/lib/core/fragment.h.glsl for the reader.
    namespace
    {
        constexpr const char* sDepthPackVertex = R"glsl(#version 120
varying vec2 uv;
void main()
{
    gl_Position = vec4(gl_Vertex.xy, 0.0, 1.0);
    uv = gl_Vertex.xy * 0.5 + 0.5;
}
)glsl";

        // The cleared far plane stays exactly 1.0 (white): the water shader compares against it.
        constexpr const char* sDepthPackFragment = R"glsl(#version 120
varying vec2 uv;
uniform highp sampler2D sceneDepth;
void main()
{
    highp float depth = texture2D(sceneDepth, uv).r;
    highp vec3 packedDepth = fract(depth * vec3(1.0, 255.0, 65025.0));
    packedDepth.xy -= packedDepth.yz * (1.0 / 255.0);
    gl_FragColor = depth >= 1.0 ? vec4(1.0) : vec4(packedDepth, 1.0);
}
)glsl";

        // Drawn as well: on the device gl4es' glBlitFramebuffer leaves the target at its clear colour.
        constexpr const char* sColorCopyFragment = R"glsl(#version 120
varying vec2 uv;
uniform sampler2D sceneColor;
void main()
{
    gl_FragColor = texture2D(sceneColor, uv);
}
)glsl";
    }

    bool OpaqueColorBinCallback::isCopyNeeded(osgUtil::RenderBin* bin) const
    {
        if (Settings::shaders().mSoftParticles)
            return true;

        const osgUtil::RenderBin::RenderBinList& bins = bin->getStage()->getRenderBinList();

        const auto distortion = bins.find(RenderBin_Distortion);
        if (distortion != bins.end()
            && (!distortion->second->getRenderLeafList().empty() || !distortion->second->getStateGraphList().empty()))
            return true;

        if (!mWater || !Settings::water().mShader)
            return false;

        const auto depthSorted = bins.find(RenderBin_DepthSorted);
        if (depthSorted == bins.end())
            return false;

        const osg::Drawable* water = mWater->getDrawable();
        const auto& leaves = depthSorted->second->getRenderLeafList();
        return std::any_of(leaves.begin(), leaves.end(),
            [&](const osgUtil::RenderLeaf* leaf) { return leaf && leaf->_drawable.get() == water; });
    }

    void OpaqueColorBinCallback::createDepthPackPass()
    {
        osg::ref_ptr<osg::Vec3Array> vertices = new osg::Vec3Array;
        vertices->push_back(osg::Vec3f(-1, -1, 0));
        vertices->push_back(osg::Vec3f(3, -1, 0));
        vertices->push_back(osg::Vec3f(-1, 3, 0));

        mDepthPackTriangle = new osg::Geometry;
        mDepthPackTriangle->setUseDisplayList(false);
        mDepthPackTriangle->setUseVertexBufferObjects(true);
        mDepthPackTriangle->setVertexArray(vertices);
        mDepthPackTriangle->addPrimitiveSet(new osg::DrawArrays(osg::PrimitiveSet::TRIANGLES, 0, 3));

        const auto createProgram = [](const char* name, const char* fragment) {
            osg::ref_ptr<osg::Program> program = new osg::Program;
            program->setName(name);
            program->addShader(new osg::Shader(osg::Shader::VERTEX, sDepthPackVertex));
            program->addShader(new osg::Shader(osg::Shader::FRAGMENT, fragment));
            return program;
        };
        const osg::ref_ptr<osg::Program> depthProgram = createProgram("AndroidDepthPack", sDepthPackFragment);
        const osg::ref_ptr<osg::Program> colorProgram = createProgram("AndroidColorCopy", sColorCopyFragment);

        constexpr osg::StateAttribute::OverrideValue on
            = osg::StateAttribute::ON | osg::StateAttribute::OVERRIDE | osg::StateAttribute::PROTECTED;
        constexpr osg::StateAttribute::OverrideValue off
            = osg::StateAttribute::OFF | osg::StateAttribute::OVERRIDE | osg::StateAttribute::PROTECTED;

        const auto createStateSet = [&](osg::Program* program, const char* sampler) {
            osg::ref_ptr<osg::StateSet> stateset = new osg::StateSet;
            stateset->setAttributeAndModes(program, on);
            stateset->addUniform(new osg::Uniform(sampler, 0), on);
            stateset->setAttribute(new osg::ColorMask(true, true, true, true), on);
            osg::ref_ptr<osg::Depth> depth = new osg::Depth(osg::Depth::ALWAYS);
            depth->setWriteMask(false);
            stateset->setAttributeAndModes(depth, off);
            stateset->setMode(GL_BLEND, off);
            stateset->setMode(GL_ALPHA_TEST, off);
            stateset->setMode(GL_CULL_FACE, off);
            stateset->setMode(GL_STENCIL_TEST, off);
            stateset->setMode(GL_CLIP_PLANE0, off);
            stateset->setMode(GL_CLIP_PLANE1, off);
            return stateset;
        };
        for (int i = 0; i < 2; ++i)
        {
            mDepthPackStateSet[i] = createStateSet(depthProgram, "sceneDepth");
            mColorCopyStateSet[i] = createStateSet(colorProgram, "sceneColor");
        }
    }
#endif

'''),
        ('''        resolve(bin, renderInfo);
        bin->drawImplementation(renderInfo, previous);
''', '''#ifdef ANDROID
        if (isCopyNeeded(bin))
#endif
            resolve(bin, renderInfo);
        bin->drawImplementation(renderInfo, previous);
'''),
        ('''        const osg::Texture* colorTex
            = opaqueFbo->getAttachment(osg::FrameBufferObject::BufferComponent::COLOR_BUFFER0).getTexture();
''', '''#ifdef ANDROID
        if (!mDepthPackTriangle)
            createDepthPackPass();

        const auto drawCopy = [&](osg::StateSet* copyState, osg::FrameBufferObject::BufferComponent source,
                                  osg::FrameBufferObject& target) {
            // The state sets only change when the render size changes.
            osg::Texture* sourceTex = const_cast<osg::Texture*>(fbo->getAttachment(source).getTexture());
            if (copyState->getTextureAttribute(0, osg::StateAttribute::TEXTURE) != sourceTex)
                copyState->setTextureAttribute(0, sourceTex,
                    osg::StateAttribute::ON | osg::StateAttribute::OVERRIDE | osg::StateAttribute::PROTECTED);

            state.pushStateSet(copyState);
            state.apply();
            target.apply(state);
            // Clearing first keeps tile based GPUs from loading the old contents of the target.
            glClear(GL_COLOR_BUFFER_BIT);
            mDepthPackTriangle->draw(renderInfo);
            state.popStateSet();
        };
        drawCopy(mColorCopyStateSet[frameId], osg::FrameBufferObject::BufferComponent::COLOR_BUFFER0, *opaqueFbo);
        drawCopy(mDepthPackStateSet[frameId], osg::FrameBufferObject::BufferComponent::PACKED_DEPTH_STENCIL_BUFFER,
            *mPackedDepthFbo[frameId]);
        state.apply();

        (msaaFbo ? msaaFbo : fbo)->apply(state);
#else
        const osg::Texture* colorTex
            = opaqueFbo->getAttachment(osg::FrameBufferObject::BufferComponent::COLOR_BUFFER0).getTexture();
'''),
        ('''        (msaaFbo ? msaaFbo : fbo)->apply(state, osg::FrameBufferObject::DRAW_FRAMEBUFFER);
    }
''', '''        (msaaFbo ? msaaFbo : fbo)->apply(state, osg::FrameBufferObject::DRAW_FRAMEBUFFER);
#endif
    }
'''),
    ],
    RENDER + 'postprocessor.hpp': [
        ('std::array<osg::ref_ptr<osg::FrameBufferObject>, 6>;', 'std::array<osg::ref_ptr<osg::FrameBufferObject>, 7>;'),
        ('''            FBO_Distortion,
        };
''', '''            FBO_Distortion,
            FBO_PackedDepth, // OPENMW_ANDROID_052_OPAQUE_DEPTH_COPY, only used on Android
        };
'''),
    ],
    RENDER + 'postprocessor.cpp': [
        ('''        mOpaqueColorResolve->mOpaqueFbo[frameId] = mFbos[frameId][FBO_OpaqueDepth];
''', '''        mOpaqueColorResolve->mOpaqueFbo[frameId] = mFbos[frameId][FBO_OpaqueDepth];
#ifdef ANDROID
        mOpaqueColorResolve->mPackedDepthFbo[frameId] = mFbos[frameId][FBO_PackedDepth];
#endif
'''),
        ('''        mTransparentDepthPostPass->setWater(water);
''', '''        mTransparentDepthPostPass->setWater(water);
#ifdef ANDROID
        mOpaqueColorResolve->setWater(water);
#endif
'''),
        ('''        setupDepth(textures[Tex_OpaqueDepth]);
''', '''#ifdef ANDROID
        // OPENMW_ANDROID_052_OPAQUE_DEPTH_COPY
        // RGBA8 with packed depth, written by OpaqueColorBinCallback.
        textures[Tex_OpaqueDepth]->setFilter(osg::Texture2D::MIN_FILTER, osg::Texture::NEAREST);
        textures[Tex_OpaqueDepth]->setFilter(osg::Texture2D::MAG_FILTER, osg::Texture::NEAREST);
#else
        setupDepth(textures[Tex_OpaqueDepth]);
#endif
'''),
        ('''        fbos[FBO_OpaqueDepth]->setAttachment(osg::FrameBufferObject::BufferComponent::PACKED_DEPTH_STENCIL_BUFFER,
            Stereo::createMultiviewCompatibleAttachment(textures[Tex_OpaqueDepth]));
''', '''#ifdef ANDROID
        fbos[FBO_PackedDepth] = new osg::FrameBufferObject;
        fbos[FBO_PackedDepth]->setAttachment(osg::FrameBufferObject::BufferComponent::COLOR_BUFFER0,
            Stereo::createMultiviewCompatibleAttachment(textures[Tex_OpaqueDepth]));
#else
        fbos[FBO_OpaqueDepth]->setAttachment(osg::FrameBufferObject::BufferComponent::PACKED_DEPTH_STENCIL_BUFFER,
            Stereo::createMultiviewCompatibleAttachment(textures[Tex_OpaqueDepth]));
#endif
'''),
    ],
    RENDER + 'transparentpass.cpp': [
        ('''        if (!mPostPass)
            return;
''', '''#ifdef ANDROID
        // OPENMW_ANDROID_052_OPAQUE_DEPTH_COPY
        // The post pass fills the depth copy for post-processing. Android post-processing samples the scene depth,
        // which already contains the alpha-tested geometry.
        return;
#endif

        if (!mPostPass)
            return;
'''),
    ],
    RENDER + 'npcanimation.cpp': [
        ('''            postProcessor->getFbo(PostProcessor::FBO_OpaqueDepth, frameId)->apply(*state);

            // depth accumulation pass
''', '''#ifndef ANDROID
            postProcessor->getFbo(PostProcessor::FBO_OpaqueDepth, frameId)->apply(*state);

            // depth accumulation pass
'''),
        ('''            bin->setStateSet(restore);

            primaryFBO->apply(*state);
''', '''            bin->setStateSet(restore);

            primaryFBO->apply(*state);
#else
            // OPENMW_ANDROID_052_OPAQUE_DEPTH_COPY: there is no depth attachment to accumulate into.
#endif
'''),
    ],
    # GLSL ES has no implicit int -> float conversion.
    'files/shaders/compatibility/water.frag': [
        ('    if (cameraPos.z < 0)\n', '    // OPENMW_ANDROID_052_OPAQUE_DEPTH_COPY: float literals for GLSL ES.\n    if (cameraPos.z < 0.0)\n'),
        ('    if (cameraPos.z >= 0)\n', '    if (cameraPos.z >= 0.0)\n'),
        ('varying float linearDepth;\n', '''varying float linearDepth;
varying vec4 screenPosition; // OPENMW_ANDROID_052_WATER_PROJECTIVE_SCREEN_COORDS
'''),
        ('    vec2 screenCoords = gl_FragCoord.xy / screenRes;\n', '''    // OPENMW_ANDROID_052_WATER_PROJECTIVE_SCREEN_COORDS
    // With a custom resolution the shared screenRes uniform can briefly hold the
    // native display size during startup. The clip position is always right.
    vec2 screenCoords = (screenPosition.xy / screenPosition.w) * 0.5 + 0.5;
'''),
    ],
    'files/shaders/compatibility/water.vert': [
        ('varying vec3 passViewPos;\n', '''varying vec3 passViewPos;
varying vec4 screenPosition; // OPENMW_ANDROID_052_WATER_PROJECTIVE_SCREEN_COORDS
                             // (part of OPENMW_ANDROID_052_OPAQUE_DEPTH_COPY)
'''),
        ('    gl_Position = modelToClip(gl_Vertex);\n', '''    gl_Position = modelToClip(gl_Vertex);
    screenPosition = gl_Position;
'''),
    ],
}

results = {}
applied = 0
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f'missing expected OpenMW 0.52 source: {path}')
    text = path.read_text(encoding='utf-8').replace('\r\n', '\n')
    if MARKER in text:
        applied += 1
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f'{name}: expected exactly one anchor, found {text.count(old)}: {old[:70]!r}')
        text = text.replace(old, new, 1)
    if MARKER not in text:
        raise SystemExit(f'{name}: marker missing after the edit')
    results[path] = text

if applied and results:
    raise SystemExit('opaque depth copy is only partly applied; restore the OpenMW 0.52 source first')

for path, text in results.items():
    path.write_text(text, encoding='utf-8', newline='\n')
    print(f'{path.relative_to(root)}: patched')

print('OpenMW 0.52 Android opaque depth copy: READY')
