#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: draw the texture layers of the terrain in one pass.

OpenMW draws a near terrain chunk once per texture layer and adds the results
in the framebuffer. Each of these draws repeats the vertex work, the shadow
lookup, the lighting and the fog for the same pixels.

Lighting and fog are the same in every layer without a normal or specular map:

    sum of w * ((texture * light + specular) * fogScale + fogOffset)
      = ((sum of w * texture) * light + specular * W) * fogScale + fogOffset * W

with w = blend map * vertex alpha of a layer and W = sum of all w. The merged
pass reads up to four textures and four blend maps and lights the sum once.
Chunks with more layers use several merged passes. They all run the same
program, filled up with an empty blend map, because the later passes test for
equal depth and two programs need not agree on it bit for bit in GLES2.

One draw per layer, as before, remains for:
- layers with a normal, parallax or specular map (also next to merged ones),
- composite maps (distant terrain) and ESM4 terrain,
- devices with fewer than 8 texture units left after shadow, sky and water maps.

OPENMW_ANDROID_TERRAIN_LAYERS=0 switches the merged pass off.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-terrain-single-pass.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_TERRAIN_SINGLE_PASS"
EDITS = {
    "components/terrain/material.cpp": [
        ("""#include <mutex>

namespace
{
""", """#include <algorithm>
#include <cstdlib>
#include <mutex>

namespace
{
"""),
        ("""    class UniformCollection
    {
""", f"""    // {MARKER}
    class BlendFuncAdd
    {{
    public:
        static const osg::ref_ptr<osg::BlendFunc>& value()
        {{
            static BlendFuncAdd instance;
            return instance.mValue;
        }}

    private:
        osg::ref_ptr<osg::BlendFunc> mValue;

        BlendFuncAdd()
            : mValue(new osg::BlendFunc(osg::BlendFunc::ONE, osg::BlendFunc::ONE))
        {{
        }}
    }};

    // Merged pass: diffuse maps on units 0-3, blend maps on units 4-7.
    class MergedSamplers
    {{
    public:
        static const MergedSamplers& value()
        {{
            static MergedSamplers instance;
            return instance;
        }}

        osg::ref_ptr<osg::Uniform> mDiffuse[4];
        osg::ref_ptr<osg::Uniform> mBlend[4];

        MergedSamplers()
        {{
            static const char* const diffuse[] = {{ "diffuseMap", "diffuseMap1", "diffuseMap2", "diffuseMap3" }};
            static const char* const blend[] = {{ "blendMap", "blendMap1", "blendMap2", "blendMap3" }};
            for (int i = 0; i < 4; ++i)
            {{
                mDiffuse[i] = new osg::Uniform(diffuse[i], i);
                mBlend[i] = new osg::Uniform(blend[i], 4 + i);
            }}
        }}
    }};

    class UniformCollection
    {{
"""),
        ("""        unsigned int blendmapIndex = 0;
        for (std::vector<TextureLayer>::const_iterator it = layers.begin(); it != layers.end(); ++it)
        {
            bool firstLayer = (it == layers.begin());
""", f"""        // {MARKER}: OPENMW_ANDROID_TERRAIN_LAYERS=0 draws one pass per layer.
        static const bool mergeEnabled = [] {{
            const char* env = std::getenv("OPENMW_ANDROID_TERRAIN_LAYERS");
            return !(env && env[0] == '0');
        }}();
        std::vector<char> merged(layers.size(), 0);
        if (mergeEnabled && !isComposite && !esm4terrain && layers.size() > 1 && blendmaps.size() == layers.size()
            && shaderManager.getAvailableTextureUnits() >= 8)
        {{
            std::vector<std::size_t> plain;
            for (std::size_t i = 0; i < layers.size(); ++i)
                if (!layers[i].mNormalMap && !layers[i].mSpecular)
                    plain.push_back(i);
            osg::ref_ptr<osg::Texture2D> noBlend;
            if (plain.size() > 4 && plain.size() % 4 != 0)
            {{
                osg::ref_ptr<osg::Image> image(new osg::Image);
                image->allocateImage(1, 1, 1, GL_ALPHA, GL_UNSIGNED_BYTE);
                *image->data() = 0;
                noBlend = new osg::Texture2D(image);
                noBlend->setFilter(osg::Texture::MIN_FILTER, osg::Texture::NEAREST);
                noBlend->setFilter(osg::Texture::MAG_FILTER, osg::Texture::NEAREST);
            }}
            // Passes that test for equal depth share one program: only that guarantees equal depth in GLES2.
            const std::size_t count = std::min<std::size_t>(4, plain.size());
            for (std::size_t begin = 0; count > 1 && begin < plain.size(); begin += 4)
            {{
                const bool first = passes.empty();
                osg::ref_ptr<osg::StateSet> stateset(new osg::StateSet);
                stateset->setRenderBinDetails(first ? 0 : 1, "RenderBin");
                if (first)
                    stateset->setAttributeAndModes(LequalDepth::value(), osg::StateAttribute::ON);
                else
                {{
                    stateset->setMode(GL_BLEND, osg::StateAttribute::ON);
                    if (sceneManager->getSupportsNormalsRT())
                        stateset->setAttribute(new osg::Enablei(GL_BLEND, 1));
                    stateset->setAttributeAndModes(BlendFuncAdd::value(), osg::StateAttribute::ON);
                    stateset->setAttributeAndModes(EqualDepth::value(), osg::StateAttribute::ON);
                }}
                for (std::size_t k = 0; k < count; ++k)
                {{
                    const bool used = begin + k < plain.size();
                    const std::size_t index = plain[used ? begin + k : begin];
                    merged[index] = 1;
                    stateset->setTextureAttribute(static_cast<unsigned>(k), layers[index].mDiffuseMap);
                    stateset->setTextureAttribute(
                        static_cast<unsigned>(4 + k), used ? blendmaps[index].get() : noBlend.get());
                    stateset->addUniform(MergedSamplers::value().mDiffuse[k]);
                    stateset->addUniform(MergedSamplers::value().mBlend[k]);
                }}
                if (layerTileSize != 1.f)
                    stateset->addUniform(LayerTexMat::value(layerTileSize));
                stateset->addUniform(BlendmapTexMat::value(blendmapScale));

                Shader::ShaderManager::DefineMap defineMap;
                defineMap["normalMap"] = "0";
                defineMap["blendMap"] = "1";
                defineMap["specularMap"] = "0";
                defineMap["parallax"] = "0";
                defineMap["reconstructNormalZ"] = "0";
                defineMap["terrainMulti"] = "1";
                defineMap["terrainLayers3"] = count >= 3 ? "1" : "0";
                defineMap["terrainLayers4"] = count >= 4 ? "1" : "0";
                Stereo::shaderStereoDefines(defineMap);
                stateset->setAttributeAndModes(shaderManager.getProgram("terrain", defineMap));
                stateset->addUniform(UniformCollection::value().mColorMode);
                passes.push_back(stateset);
            }}
        }}

        for (std::vector<TextureLayer>::const_iterator it = layers.begin(); it != layers.end(); ++it)
        {{
            if (merged[it - layers.begin()])
                continue;
            bool firstLayer = passes.empty();
"""),
        ("""blendmaps.at(blendmapIndex++);
""", """blendmaps.at(it - layers.begin());
"""),
        ("""                defineMap["reconstructNormalZ"] = reconstructNormalZ ? "1" : "0";
""", """                defineMap["reconstructNormalZ"] = reconstructNormalZ ? "1" : "0";
                defineMap["terrainMulti"] = "0";
                defineMap["terrainLayers3"] = "0";
                defineMap["terrainLayers4"] = "0";
"""),
    ],
    "files/shaders/compatibility/terrain.frag": [
        ("""#if @blendMap
uniform sampler2D blendMap;
#endif
""", f"""#if @blendMap
uniform sampler2D blendMap;
#endif

// {MARKER}
#if @terrainMulti
uniform sampler2D diffuseMap1;
uniform sampler2D blendMap1;
#if @terrainLayers3
uniform sampler2D diffuseMap2;
uniform sampler2D blendMap2;
#endif
#if @terrainLayers4
uniform sampler2D diffuseMap3;
uniform sampler2D blendMap3;
#endif
#endif
"""),
        ("""    gl_FragData[0].a *= diffuseColor.a;

#if @blendMap
    vec2 blendMapUV = (texMat1 * vec4(uv, 0.0, 1.0)).xy;
    gl_FragData[0].a *= texture2D(blendMap, blendMapUV).a;
#endif
""", """#if @terrainMulti
    // Same result as one additive pass per layer; alpha keeps the sum of w * w that blending left there.
    vec2 blendMapUV = (texMat1 * vec4(uv, 0.0, 1.0)).xy;
    float w = diffuseColor.a * texture2D(blendMap, blendMapUV).a;
    float weightSum = w;
    float weightSq = w * w;
    vec3 weightedTex = diffuseTex.xyz * w;
    w = diffuseColor.a * texture2D(blendMap1, blendMapUV).a;
    weightSum += w;
    weightSq += w * w;
    weightedTex += texture2D(diffuseMap1, adjustedUV).xyz * w;
#if @terrainLayers3
    w = diffuseColor.a * texture2D(blendMap2, blendMapUV).a;
    weightSum += w;
    weightSq += w * w;
    weightedTex += texture2D(diffuseMap2, adjustedUV).xyz * w;
#endif
#if @terrainLayers4
    w = diffuseColor.a * texture2D(blendMap3, blendMapUV).a;
    weightSum += w;
    weightSq += w * w;
    weightedTex += texture2D(diffuseMap3, adjustedUV).xyz * w;
#endif
    gl_FragData[0] = vec4(weightedTex, weightSq);
#else
    gl_FragData[0].a *= diffuseColor.a;

#if @blendMap
    vec2 blendMapUV = (texMat1 * vec4(uv, 0.0, 1.0)).xy;
    gl_FragData[0].a *= texture2D(blendMap, blendMapUV).a;
#endif
#endif
"""),
        ("""    gl_FragData[0].xyz = gl_FragData[0].xyz * lighting + specular;

    gl_FragData[0] = applyFogAtDist(gl_FragData[0], passViewPos, euclideanDepth, linearDepth, near, far);
""", """#if @terrainMulti
    float fogScale;
    vec3 fogOffset;
    computeFog(passViewPos, euclideanDepth, linearDepth, near, far, fogScale, fogOffset);
    gl_FragData[0].xyz = (gl_FragData[0].xyz * lighting + specular * weightSum) * fogScale + fogOffset * weightSum;
#else
    gl_FragData[0].xyz = gl_FragData[0].xyz * lighting + specular;

    gl_FragData[0] = applyFogAtDist(gl_FragData[0], passViewPos, euclideanDepth, linearDepth, near, far);
#endif
"""),
        ("""    gl_FragData[1] = vec4(viewNormal * 0.5 + 0.5, gl_FragData[0].a);
""", """#if @terrainMulti
    gl_FragData[1] = vec4((viewNormal * 0.5 + 0.5) * weightSum, gl_FragData[0].a);
#else
    gl_FragData[1] = vec4(viewNormal * 0.5 + 0.5, gl_FragData[0].a);
#endif
"""),
    ],
}

root = Path(sys.argv[1])
results = {}
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
    raw = path.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    if MARKER in text:
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
        text = text.replace(old, new, 1)
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text

for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Applied the terrain single pass." if results else "The terrain single pass is already applied.")
