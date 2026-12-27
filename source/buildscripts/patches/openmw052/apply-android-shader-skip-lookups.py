#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: skip texture lookups whose result is not used.

1. Shadow map: with vertex lighting a surface that the sun does not reach has
   the same colour with and without the shadow, and on water the shadow only
   dims the sun glint, which most water pixels do not have. The PCF taps (4 to
   16 per pixel, depending on the shadow quality) are left out there.
2. Water depth: hasOpaqueGeometry reads the depth copy nine times. In deep
   water both of its answers give the same colour, and elsewhere the middle
   texel often decides alone.
3. Water shore: two reads of the wave texture are multiplied by the rain
   intensity, so they are needed only while it rains.

Resource files only, no engine code.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-shader-skip-lookups.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SKIP_UNUSED_LOOKUPS"
LIT_BY_SUN = "passLighting != shadedLighting || passSpecular != shadedSpecular"


def shadow_call(distance, needed):
    old = f"    float shadowing = unshadowedLightRatio({distance});\n"
    return old, f"""    // {MARKER}
#if !PER_PIXEL_LIGHTING
    float shadowing = unshadowedLightRatio({distance}, {needed});
#else
{old}#endif
"""


SHADERS = "files/shaders/compatibility/"
EDITS = {
    SHADERS + "objects.frag": [shadow_call("-passViewPos.z", LIT_BY_SUN)],
    SHADERS + "terrain.frag": [shadow_call("linearDepth", LIT_BY_SUN)],
    SHADERS + "groundcover.frag": [shadow_call("linearDepth", "passLighting != shadedLighting")],
    SHADERS + "shadows_fragment.glsl": [
        ("""float unshadowedLightRatio(float distance)
{
""", f"""// {MARKER}: needed is false where the caller's result does not depend on the shadow.
float unshadowedLightRatio(float distance, bool needed)
{{
"""),
        ("""    @endforeach
#if @limitShadowMapDistance
    float fade =""", """    @endforeach
    if (!needed)
        return shadowing;
#if @limitShadowMapDistance
    float fade ="""),
        ("""    return shadowing;
}

void applyShadowDebugOverlay()
""", """    return shadowing;
}

float unshadowedLightRatio(float distance)
{
    return unshadowedLightRatio(distance, true);
}

void applyShadowDebugOverlay()
"""),
    ],
    SHADERS + "water.frag": [
        ("""    vec2 texel = vec2(1.0) / screenRes;
    float backgroundDepth = 1.0;
    for (int y = -1; y <= 1; ++y)
        for (int x = -1; x <= 1; ++x)
            backgroundDepth = min(backgroundDepth,
                abs(sampleOpaqueDepthTex(coords + vec2(float(x), float(y)) * texel).r - clearDepth));
""", f"""    // {MARKER}: one cleared texel among the nine decides, often the middle one.
    if (abs(sampleOpaqueDepthTex(coords).r - clearDepth) <= 0.0)
        return false;
    vec2 texel = vec2(1.0) / screenRes;
    float backgroundDepth = 1.0;
    for (int y = -1; y <= 1; ++y)
        for (int x = -1; x <= 1; ++x)
        {{
            if (x == 0 && y == 0)
                continue;
            backgroundDepth = min(backgroundDepth,
                abs(sampleOpaqueDepthTex(coords + vec2(float(x), float(y)) * texel).r - clearDepth));
        }}
"""),
        ("""    float shadow = unshadowedLightRatio(linearDepth);

""", ""),
        ("""    specular = clamp(specular, 0.0, 1.0) * shadow * sunSpec.a;
""", """    specular = clamp(specular, 0.0, 1.0) * sunSpec.a;
    // 0.0004 is a tenth of an 8-bit colour step.
    specular *= unshadowedLightRatio(linearDepth, specular > 0.0004);
"""),
        ("""        if (!hasOpaqueGeometry(refractionCoords))
            refraction = deepWaterColor;
        else
            refraction = mix(refraction, deepWaterColor, clamp(realWaterDepth / VISIBILITY - 1.0, 0.0, 1.0));
""", """        float deepBlend = clamp(realWaterDepth / VISIBILITY - 1.0, 0.0, 1.0);
        if (deepBlend >= 1.0 || !hasOpaqueGeometry(refractionCoords))
            refraction = deepWaterColor;
        else
            refraction = mix(refraction, deepWaterColor, deepBlend);
"""),
        ("""    vec3 normalShoreRippleRain = texture2D(normalMap,normalCoords(UV, 2.0, 2.7, -1.0*waterTimer,  0.05,  0.1,  normal3)).rgb - 0.5
                               + texture2D(normalMap,normalCoords(UV, 2.0, 2.7,      waterTimer,  0.04, -0.13, normal4)).rgb - 0.5;
""", """    float shoreRippleRain = 0.0;
    if (rainIntensity > 0.0)
        shoreRippleRain = (texture2D(normalMap,normalCoords(UV, 2.0, 2.7, -1.0*waterTimer,  0.05,  0.1,  normal3)).r - 0.5
                         + texture2D(normalMap,normalCoords(UV, 2.0, 2.7,      waterTimer,  0.04, -0.13, normal4)).r - 0.5) * rainIntensity;
"""),
        ("""(normal2.r + mix(0.0, normalShoreRippleRain.r, rainIntensity) + 0.15)*8.0;
""", """(normal2.r + shoreRippleRain + 0.15)*8.0;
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
print("Applied the shader lookup skips." if results else "The shader lookup skips are already applied.")
