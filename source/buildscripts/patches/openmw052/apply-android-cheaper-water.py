#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: water with the same picture and a shorter shader.

The length of the water shader costs GPU time, even the parts that are skipped.

- rain_ripples.glsl (next to this script) replaces the original. Every ring of
  every drop worked out the place of its drop again with four pow(), for each
  water pixel. Now each drop is hashed once, without pow(), pixels outside the
  rings leave early and the layers are a loop. Same formula for the rings; only
  the random places of the drops are others.
- Without rain the water uses a second program that has no rain code.
- The test for empty background behind the refraction reads the raw depth.
- The sun glint and the scattering, which are multiplied by the visibility of
  the sun, are skipped while it is zero, and two reads of the rain are skipped
  in deep water.
"""
from hashlib import sha256
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-cheaper-water.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_CHEAPER_WATER"
RIPPLES = "files/shaders/lib/water/rain_ripples.glsl"
RIPPLES_SHA256 = "5bba0fe7e50a9e333dbfc2b7f1e4a4965fb116e487a99e3b17d76c00333a4805"
EDITS = {
    "apps/openmw/mwrender/water.cpp": [
        ("""            Ripples* ripples, osg::ref_ptr<osg::Program> program, osg::ref_ptr<osg::Texture2D> normalMap)
""", """            Ripples* ripples, osg::ref_ptr<osg::Program> program, osg::ref_ptr<osg::Program> calmProgram,
            osg::ref_ptr<osg::Texture2D> normalMap)
"""),
        ("""            , mProgram(std::move(program))
""", """            , mProgram(std::move(program))
            , mCalmProgram(std::move(calmProgram))
"""),
        ("""            stateset->getUniform("nodePosition")->set(osg::Vec3f(mWater->getPosition()));

""", """            stateset->getUniform("nodePosition")->set(osg::Vec3f(mWater->getPosition()));

            // OPENMW_ANDROID_052_CHEAPER_WATER
            // The rain code is a quarter of the water shader and slows it down even when it is skipped. The first
            // two frames with water use the program that has it, so that both are built when the water comes into
            // view and not when the rain starts. Without rain the two draw the same picture.
            if (cv->getTraversalNumber() != mLastFrame && mFrames < 3)
                ++mFrames;
            mLastFrame = cv->getTraversalNumber();
            const bool rain = mFrames < 3 || mWater->getRainIntensity() > 0.f;
            stateset->setAttributeAndModes(rain ? mProgram : mCalmProgram, osg::StateAttribute::ON);

"""),
        ("""        osg::ref_ptr<osg::Program> mProgram;
""", """        osg::ref_ptr<osg::Program> mProgram;
        osg::ref_ptr<osg::Program> mCalmProgram;
        unsigned int mLastFrame = 0;
        unsigned int mFrames = 0;
"""),
        ("""        osg::ref_ptr<osg::Program> program = shaderMgr.getProgram("water", defineMap);
""", """        defineMap["rainRipples"] = "1";
        osg::ref_ptr<osg::Program> program = shaderMgr.getProgram("water", defineMap);
        defineMap["rainRipples"] = "0";
        osg::ref_ptr<osg::Program> calmProgram = shaderMgr.getProgram("water", defineMap);
"""),
        ("""            this, mResourceSystem, mReflection, mRipples, std::move(program), std::move(normalMap));
""", """            this, mResourceSystem, mReflection, mRipples, std::move(program), std::move(calmProgram),
            std::move(normalMap));
"""),
        ("""    void Water::setRainIntensity(float rainIntensity)
    {
""", """    void Water::setRainIntensity(float rainIntensity)
    {
        mRainIntensity = rainIntensity;
"""),
    ],
    "apps/openmw/mwrender/water.hpp": [
        ("""        float mTop;
""", """        float mTop;
        // OPENMW_ANDROID_052_CHEAPER_WATER
        float mRainIntensity = 0.f;
"""),
        ("""        void setRainIntensity(const float rainIntensity);
""", """        void setRainIntensity(const float rainIntensity);
        float getRainIntensity() const { return mRainIntensity; }
"""),
    ],
    "files/shaders/compatibility/water.frag": [
        ("""#include "lib/water/rain_ripples.glsl"
""", """// OPENMW_ANDROID_052_CHEAPER_WATER: 0 in the program the engine uses while it does not rain.
#if @rainRipples
#include "lib/water/rain_ripples.glsl"
#endif
"""),
        ("""    const float clearDepth = 0.0;
#else
    const float clearDepth = 1.0;
#endif
    // OPENMW_ANDROID_052_SKIP_UNUSED_LOOKUPS: one cleared texel among the nine decides, often the middle one.
    if (abs(sampleSceneDepth(coords) - clearDepth) <= 0.0)
        return false;
""", """"""),
        ("""        {
            if (x == 0 && y == 0)
                continue;
            backgroundDepth = min(backgroundDepth,
                abs(sampleSceneDepth(coords + vec2(float(x), float(y)) * texel) - clearDepth));
        }
    return backgroundDepth > 0.0;
""", """            backgroundDepth = min(backgroundDepth, abs(sampleSceneDepth(coords + vec2(float(x), float(y)) * texel)));
    return backgroundDepth > 0.0;
#else
    // OPENMW_ANDROID_052_SKIP_UNUSED_LOOKUPS: no unpacking of the depth.
    // The cleared far plane is 1.0 in the depth buffer and in the red channel of the packed copy. Any other
    // depth has 254/255 or less in that channel, so the copy needs no unpacking here.
    vec2 texel = vec2(1.0) / screenRes;
    float farthest = 0.0;
    for (int y = -1; y <= 1; ++y)
        for (int x = -1; x <= 1; ++x)
            farthest = max(farthest, texture2D(opaqueDepthTex, coords + vec2(float(x), float(y)) * texel).r);
    return farthest < 1.0;
#endif
"""),
        ("""    vec4 rainRipple;

    if (rainIntensity > 0.01)
        rainRipple = rainCombined(position.xy/1000.0, waterTimer) * clamp(rainIntensity, 0.0, 1.0);
    else
        rainRipple = vec4(0.0);
""", """    vec4 rainRipple = vec4(0.0);
#if @rainRipples
    if (rainIntensity > 0.01)
        rainRipple = rainCombined(position.xy/1000.0, waterTimer) * clamp(rainIntensity, 0.0, 1.0);
#endif
"""),
        ("""    vec3 viewReflectDir = reflect(viewDir, specNormal);
    float phongTerm = max(dot(viewReflectDir, sunWorldDir), 0.0);
    float specular = pow(atan(phongTerm * SPEC_MAGIC), SPEC_HARDNESS) * SPEC_BRIGHTNESS;
    specular = clamp(specular, 0.0, 1.0) * sunSpec.a;
""", """    float specular = 0.0;
    // OPENMW_ANDROID_052_CHEAPER_WATER: no glint and no scattering while the weather or the night hides the sun.
    if (sunSpec.a > 0.0)
    {
        vec3 viewReflectDir = reflect(viewDir, specNormal);
        float phongTerm = max(dot(viewReflectDir, sunWorldDir), 0.0);
        specular = pow(atan(phongTerm * SPEC_MAGIC), SPEC_HARDNESS) * SPEC_BRIGHTNESS;
        specular = clamp(specular, 0.0, 1.0) * sunSpec.a;
    }
"""),
        ("""    vec3 scatterNormal = (normal0 * bigWaves.x * 0.5 + normal1 * bigWaves.y * 0.5 + normal2 * midWaves.x * 0.2 +
                          normal3 * midWaves.y * 0.2 + normal4 * smallWaves.x * 0.1 + normal5 * smallWaves.y * 0.1 + rippleAdd);
    scatterNormal = normalize(vec3(-scatterNormal.xy * bump, scatterNormal.z));
    float sunHeight = sunWorldDir.z;
    vec3 scatterColour = mix(SCATTER_COLOUR * vec3(1.0, 0.4, 0.0), SCATTER_COLOUR, max(1.0 - exp(-sunHeight * SUN_EXT), 0.0));
    float scatterLambert = max(dot(sunWorldDir, scatterNormal) * 0.7 + 0.3, 0.0);
    float scatterReflectAngle = max(dot(reflect(sunWorldDir, scatterNormal), viewDir) * 2.0 - 1.2, 0.0);
    float lightScatter = scatterLambert * scatterReflectAngle * SCATTER_AMOUNT * sunFade * sunSpec.a * max(1.0 - exp(-sunHeight), 0.0);
    refraction = mix(refraction, scatterColour * fogScale + fogOffset, lightScatter);
""", """    if (sunSpec.a > 0.0)
    {
        vec3 scatterNormal = (normal0 * bigWaves.x * 0.5 + normal1 * bigWaves.y * 0.5 + normal2 * midWaves.x * 0.2 +
                              normal3 * midWaves.y * 0.2 + normal4 * smallWaves.x * 0.1 + normal5 * smallWaves.y * 0.1 + rippleAdd);
        scatterNormal = normalize(vec3(-scatterNormal.xy * bump, scatterNormal.z));
        float sunHeight = sunWorldDir.z;
        vec3 scatterColour = mix(SCATTER_COLOUR * vec3(1.0, 0.4, 0.0), SCATTER_COLOUR, max(1.0 - exp(-sunHeight * SUN_EXT), 0.0));
        float scatterLambert = max(dot(sunWorldDir, scatterNormal) * 0.7 + 0.3, 0.0);
        float scatterReflectAngle = max(dot(reflect(sunWorldDir, scatterNormal), viewDir) * 2.0 - 1.2, 0.0);
        float lightScatter = scatterLambert * scatterReflectAngle * SCATTER_AMOUNT * sunFade * sunSpec.a * max(1.0 - exp(-sunHeight), 0.0);
        refraction = mix(refraction, scatterColour * fogScale + fogOffset, lightScatter);
    }
"""),
        ("""    float shoreRippleRain = 0.0;
    if (rainIntensity > 0.0)
        shoreRippleRain = (texture2D(normalMap,normalCoords(UV, 2.0, 2.7, -1.0*waterTimer,  0.05,  0.1,  normal3)).r - 0.5
                         + texture2D(normalMap,normalCoords(UV, 2.0, 2.7,      waterTimer,  0.04, -0.13, normal4)).r - 0.5) * rainIntensity;
    float viewFactor = mix(abs(viewDir.z), 1.0, 0.2);
    float verticalWaterDepth = realWaterDepth * viewFactor; // an estimate
    float shoreOffset = verticalWaterDepth - (normal2.r + shoreRippleRain + 0.15)*8.0;
    float fuzzFactor = min(1.0, 1000.0 / surfaceDepth) * viewFactor;
""", """    float viewFactor = mix(abs(viewDir.z), 1.0, 0.2);
    float verticalWaterDepth = realWaterDepth * viewFactor; // an estimate
    float fuzzFactor = min(1.0, 1000.0 / surfaceDepth) * viewFactor;
    float shoreRippleRain = 0.0;
#if @rainRipples
    // Only where the deepest wobble (1.0 + 1.0 + 0.15) can reach the bottom; elsewhere shoreOffset ends at 1.0 anyway.
    if (rainIntensity > 0.0 && linearDepth < WOBBLY_SHORE_FADE_DISTANCE && (verticalWaterDepth - 2.15*8.0) * fuzzFactor < 1.0)
        shoreRippleRain = (texture2D(normalMap,normalCoords(UV, 2.0, 2.7, -1.0*waterTimer,  0.05,  0.1,  normal3)).r - 0.5
                         + texture2D(normalMap,normalCoords(UV, 2.0, 2.7,      waterTimer,  0.04, -0.13, normal4)).r - 0.5) * rainIntensity;
#endif
    float shoreOffset = verticalWaterDepth - (normal2.r + shoreRippleRain + 0.15)*8.0;
"""),
    ],
}


def read(path):
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
    raw = path.read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n"), "\r\n" in raw


root = Path(sys.argv[1])
results = {}
applied = 0
text, crlf = read(root / RIPPLES)
if MARKER in text:
    applied += 1
elif sha256(text.encode("utf-8")).hexdigest() != RIPPLES_SHA256:
    raise SystemExit(f"{RIPPLES}: not the file of OpenMW 0.52.0")
else:
    results[root / RIPPLES] = Path(__file__).with_name("rain_ripples.glsl").read_text(encoding="utf-8")
for name, edits in EDITS.items():
    text, crlf = read(root / name)
    if MARKER in text:
        applied += 1
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old.strip()[:70]}")
        text = text.replace(old, new, 1)
    results[root / name] = text.replace("\n", "\r\n") if crlf else text

if applied and results:
    raise SystemExit("Cheaper water: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Cheaper water: " + ("applied" if results else "already applied"))
