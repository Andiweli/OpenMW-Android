#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: GL4ES/GLES2 inlining of the shader helper objects.

OpenMW links helper-only shader objects (@link lib/core/*.glsl) into every
program. Mobile GLSL compilers reject a shader object without main(), so the
helpers become part of the consuming shader instead. OpenMW 0.52 moved the
material and the whole lighting code into those helpers as well.

Rules that keep the result valid GLSL ES 1.00 (no repeated declarations, no
implicit int -> float conversion, no #extension in the middle of a shader):
  - only the non-clustered lighting path is inlined; clustered lighting needs
    compute shaders and stays off on Android;
  - "sun" and "screenRes" are declared once per shader, by the core headers;
  - groundcover defines GROUNDCOVER before the helpers, so it keeps its own
    (two-sided, translucent) lighting as in OpenMW 0.51.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit('usage: apply-android-gl4es-core-inline.py <openmw-source-dir>')

root = Path(sys.argv[1])
shaders = root / 'files' / 'shaders'
MARKER = 'OPENMW_ANDROID_052_GL4ES_CORE_INLINE'

HEADERS = {
    'lib/core/vertex.h.glsl': ('''@link "lib/core/vertex.glsl" if !@useOVR_multiview
@link "lib/core/vertex_multiview.glsl" if @useOVR_multiview
@link "lib/core/lighting_vertex.glsl" if @lightingMethodClustered
@link "lib/core/lighting_vertex_legacy.glsl" if !@lightingMethodClustered

#include "lib/material/struct.glsl"

vec4 modelToClip(vec4 pos);
vec4 modelToView(vec4 pos);
vec4 viewToClip(vec4 pos);
vec2 clipToScreen(vec4 pos);
void directionalLighting(vec3 viewDir, vec3 viewNormal, float shininess, out vec3 diffuseLight, out vec3 ambientLight, out vec3 specularLight);
void pointLighting(vec2 screenCoord, vec3 viewDir, vec3 viewPos, vec3 viewNormal, float shininess, out vec3 diffuseLight, out vec3 ambientLight, out vec3 specularLight);
Material getMaterial();
''', '''#ifndef OPENMW_VERTEX_H_GLSL
#define OPENMW_VERTEX_H_GLSL

// OPENMW_ANDROID_052_GL4ES_CORE_INLINE
// GL4ES/GLES2 compatibility: keep helper implementations in the consuming
// shader instead of linking a helper-only shader object without main().
#include "lib/material/struct.glsl"
#include "lib/light/bindings-legacy.glsl"
#include "lib/light/util.glsl"

uniform mat4 projectionMatrix;
uniform vec2 screenRes;
uniform Material material;

vec4 modelToView(vec4 pos)
{
    return gl_ModelViewMatrix * pos;
}

vec4 modelToClip(vec4 pos)
{
    return projectionMatrix * modelToView(pos);
}

vec4 viewToClip(vec4 pos)
{
    return projectionMatrix * pos;
}

vec2 clipToScreen(vec4 pos)
{
    return ((pos.xy / pos.w) * 0.5 + 0.5) * screenRes;
}

Material getMaterial()
{
    return Material(material.diffuse, material.ambient, material.specular, material.emission, material.shininess,
        material.emissiveMult, material.specStrength, material.vertexColorMode);
}

void directionalLighting(vec3 viewDir, vec3 viewNormal, float shininess, out vec3 diffuseLight, out vec3 ambientLight, out vec3 specularLight)
{
    diffuseLight = vec3(0.0);
    ambientLight = vec3(0.0);
    specularLight = vec3(0.0);

    calcDirectionalLighting(DirectionalLight(sun.position, sun.diffuse, sun.ambient, sun.specular), viewDir, viewNormal,
        shininess, diffuseLight, ambientLight, specularLight);
}

void pointLighting(vec2 screenCoord, vec3 viewDir, vec3 viewPos, vec3 viewNormal, float shininess, out vec3 diffuseLight, out vec3 ambientLight, out vec3 specularLight)
{
    diffuseLight = vec3(0.0);
    ambientLight = vec3(0.0);
    specularLight = vec3(0.0);

#if !(@simpleLighting || (@particle && !@particlePointLighting))
    for (int i = 0; i < PointLightCount; ++i)
        calcPointLighting(getPointLight(i), viewDir, viewPos, viewNormal, shininess, diffuseLight, ambientLight, specularLight);
#endif
}

#endif  // OPENMW_VERTEX_H_GLSL
'''),
    'lib/core/fragment.h.glsl': ('''#ifndef OPENMW_FRAGMENT_H_GLSL
#define OPENMW_FRAGMENT_H_GLSL

@link "lib/core/fragment.glsl" if !@useOVR_multiview
@link "lib/core/fragment_multiview.glsl" if @useOVR_multiview
@link "lib/core/lighting_fragment.glsl" if @lightingMethodClustered
@link "lib/core/lighting_fragment_legacy.glsl" if !@lightingMethodClustered

#include "lib/material/struct.glsl"

vec4 sampleReflectionMap(vec2 uv);
vec4 samplerLastShader(vec2 uv);

#if @skyBlending
vec3 sampleSkyColor(vec2 uv);
#endif

vec4 sampleOpaqueDepthTex(vec2 uv);
vec4 sampleOpaqueColorTex(vec2 uv);

void doLighting(vec2 screenCoord, vec3 viewPos, vec3 viewNormal, float shininess, float shadowing, out vec3 diffuseLight, out vec3 ambientLight, out vec3 specularLight);

vec3 doSpecularLighting(vec2 screenCoord, vec3 viewPos, vec3 viewNormal);

Material getMaterial();

#endif  // OPENMW_FRAGMENT_H_GLSL
''', '''#ifndef OPENMW_FRAGMENT_H_GLSL
#define OPENMW_FRAGMENT_H_GLSL

// OPENMW_ANDROID_052_GL4ES_CORE_INLINE
// GL4ES/GLES2 compatibility: inline the helper implementations. The stock
// OpenMW 0.52 helper-link path creates helper-only shader objects which the
// tested Adreno GLES compiler rejects because they contain no main().
#include "lib/material/struct.glsl"
#include "lib/light/bindings-legacy.glsl"
#include "lib/light/util.glsl"

uniform Material material;
uniform sampler2D reflectionMap;
uniform sampler2D lastShader;

vec4 sampleReflectionMap(vec2 uv)
{
    return texture2D(reflectionMap, uv);
}

vec4 samplerLastShader(vec2 uv)
{
    return texture2D(lastShader, uv);
}

#if @skyBlending
uniform sampler2D sky;

vec3 sampleSkyColor(vec2 uv)
{
    return texture2D(sky, uv).xyz;
}
#endif

uniform highp sampler2D opaqueDepthTex;
uniform sampler2D opaqueColorTex;

// OPENMW_ANDROID_052_PACKED_OPAQUE_DEPTH
// GLES2 cannot copy a depth buffer. The engine writes the opaque depth into an
// RGBA8 texture (24 bit, see opaqueblit.cpp); white is the cleared far plane.
vec4 sampleOpaqueDepthTex(vec2 uv)
{
    vec3 packedDepth = texture2D(opaqueDepthTex, uv).rgb;
    return vec4(min(dot(packedDepth, vec3(1.0, 1.0 / 255.0, 1.0 / 65025.0)), 1.0));
}

vec4 sampleOpaqueColorTex(vec2 uv)
{
    return texture2D(opaqueColorTex, uv);
}

Material getMaterial()
{
    return Material(material.diffuse, material.ambient, material.specular, material.emission, material.shininess,
        material.emissiveMult, material.specStrength, material.vertexColorMode);
}

void doLighting(vec2 screenCoord, vec3 viewPos, vec3 viewNormal, float shininess, float shadowing, out vec3 diffuseLight, out vec3 ambientLight, out vec3 specularLight)
{
    vec3 viewDir = normalize(viewPos);
    float safeShininess = max(shininess, 1e-4);

    diffuseLight = vec3(0.0);
    ambientLight = vec3(0.0);
    specularLight = vec3(0.0);

    calcDirectionalLighting(DirectionalLight(sun.position, sun.diffuse, sun.ambient, sun.specular), viewDir, viewNormal,
        safeShininess, diffuseLight, ambientLight, specularLight);

    diffuseLight *= shadowing;
    specularLight *= shadowing;

    for (int i = 0; i < PointLightCount; ++i)
        calcPointLighting(getPointLight(i), viewDir, viewPos, viewNormal, safeShininess, diffuseLight, ambientLight, specularLight);
}

// Point light highlights on the water plane exist only with clustered lighting.
vec3 doSpecularLighting(vec2 screenCoord, vec3 viewPos, vec3 viewNormal)
{
    return vec3(0.0);
}

#endif  // OPENMW_FRAGMENT_H_GLSL
'''),
}

EDITS = {
    'lib/light/bindings-legacy.glsl': [
        ('#include "lib/light/struct.glsl"\n', '''#ifndef LIB_LIGHT_BINDINGS_LEGACY
#define LIB_LIGHT_BINDINGS_LEGACY

#include "lib/light/struct.glsl"
'''),
        ('uniform DirectionalLight sun;\n', '''// OPENMW_ANDROID_052_GL4ES_CORE_INLINE: shared by both core headers.
PointLight getPointLight(int lightIndex)
{
    return PointLight(
        vec4(lcalcPosition(lightIndex), 1.0),
        vec4(lcalcDiffuse(lightIndex), 0.0),
        vec4(lcalcAmbient(lightIndex), 0.0),
        lcalcSpecular(lightIndex),
        lcalcConstantAttenuation(lightIndex),
        lcalcLinearAttenuation(lightIndex),
        lcalcQuadraticAttenuation(lightIndex),
        lcalcRadius(lightIndex)
    );
}

uniform DirectionalLight sun;

#endif
'''),
    ],
    'lib/light/util.glsl': [
        ('int getClusterTileIndex(', '''// OPENMW_ANDROID_052_GL4ES_CORE_INLINE: mixes int and float, not valid in GLSL ES.
#if @lightingMethodClustered
int getClusterTileIndex('''),
        ('''    return tileIndex;
}
''', '''    return tileIndex;
}
#endif
'''),
    ],
    'compatibility/fog.glsl': [
        # The core header declares "sun". It is included in every case: the GL4ES preprocessor also runs the #define
        # of an include guard inside a skipped #if block, so a second guarded declaration would vanish.
        ('''#if @skyBlending
#include "lib/core/fragment.h.glsl"

uniform''', '''// OPENMW_ANDROID_052_GL4ES_CORE_INLINE: also provides "sun".
#include "lib/core/fragment.h.glsl"

#if @skyBlending
uniform'''),
        ('uniform DirectionalLight sun;\n', ''),
    ],
    'compatibility/objects.vert': [
        ('uniform vec2 screenRes;\n', '// OPENMW_ANDROID_052_GL4ES_CORE_INLINE: screenRes comes from vertex.h.glsl.\n'),
    ],
    'compatibility/groundcover.vert': [
        ('#include "lib/core/vertex.h.glsl"\n\n#define GROUNDCOVER\n',
         '// OPENMW_ANDROID_052_GL4ES_CORE_INLINE: before the inlined lighting.\n#define GROUNDCOVER\n\n#include "lib/core/vertex.h.glsl"\n'),
    ],
    'compatibility/groundcover.frag': [
        ('#include "lib/core/fragment.h.glsl"\n\n#define GROUNDCOVER\n',
         '// OPENMW_ANDROID_052_GL4ES_CORE_INLINE: before the inlined lighting.\n#define GROUNDCOVER\n\n#include "lib/core/fragment.h.glsl"\n'),
    ],
}


def read(name):
    path = shaders / name
    if not path.is_file():
        raise SystemExit(f'missing expected OpenMW 0.52 shader: {path}')
    return path.read_text(encoding='utf-8').replace('\r\n', '\n')


results = {}
for name, (pristine, android) in HEADERS.items():
    text = read(name)
    if text != android:
        if MARKER in text:
            raise SystemExit(f'{name}: marker exists but the file differs from the expected Android form')
        if text != pristine:
            raise SystemExit(f'{name}: source does not match the exact OpenMW 0.52.0 core header')
        results[name] = android

for name, edits in EDITS.items():
    text = read(name)
    if MARKER in text:
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f'{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}')
        text = text.replace(old, new, 1)
    results[name] = text

for name, text in results.items():
    (shaders / name).write_text(text, encoding='utf-8', newline='\n')
    print(f'{name}: applied GL4ES core helper inlining')

for name in list(HEADERS) + list(EDITS):
    body = read(name)
    if MARKER not in body or '@link "lib/core/' in body:
        raise SystemExit(f'{name}: GL4ES core-inline verification failed')

print('OpenMW 0.52 Android GL4ES core shader inlining: READY')
