#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: opaque shadow casters use a program without discard.

The shadow bin collects all casters that need no alpha test in one group. They
were drawn with the casting program of the alpha tested ones, whose fragment
shader contains a discard, so the GPU had to run it for every pixel of the map.
The group now has its own program: the same position in the vertex shader and an
empty fragment shader. Leaves, fences and faded objects keep their programs.

If one of the two shader files is missing, the group is drawn as before.
OPENMW_ANDROID_OPAQUE_CASTERS=0 switches this off.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-opaque-casters.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_OPAQUE_CASTERS"
SHADERS = "files/shaders/compatibility/"
NEW_FILES = {
    SHADERS + "shadowcasting_opaque.vert": f"""#version 120

// {MARKER}: the position has to match shadowcasting.vert.
void main(void)
{{
    gl_Position = gl_ModelViewProjectionMatrix * gl_Vertex;
}}
""",
    SHADERS + "shadowcasting_opaque.frag": f"""#version 120

// {MARKER}: only the depth is written.
void main(void)
{{
}}
""",
}
EDITS = {
    "files/shaders/CMakeLists.txt": [
        ("""    compatibility/shadowcasting.frag
""", """    compatibility/shadowcasting.frag
    compatibility/shadowcasting_opaque.vert
    compatibility/shadowcasting_opaque.frag
"""),
    ],
    "components/sceneutil/shadowsbin.hpp": [
        ("""        ShadowsBin(const CastingPrograms& castingPrograms);
""", f"""        /// {MARKER}
        /// @param opaqueProgram for casters without an alpha test, null to use the general program
        ShadowsBin(const CastingPrograms& castingPrograms, osg::Program* opaqueProgram);
"""),
    ],
    "components/sceneutil/shadowsbin.cpp": [
        ("""    ShadowsBin::ShadowsBin(const CastingPrograms& castingPrograms)
""", """    ShadowsBin::ShadowsBin(const CastingPrograms& castingPrograms, osg::Program* opaqueProgram)
"""),
        ("""        mNoTestStateSet->addUniform(new osg::Uniform("alphaTestShadows", false));
""", f"""        mNoTestStateSet->addUniform(new osg::Uniform("alphaTestShadows", false));
        // {MARKER}
        if (opaqueProgram != nullptr)
            mNoTestStateSet->setAttribute(opaqueProgram,
                osg::StateAttribute::ON | osg::StateAttribute::PROTECTED | osg::StateAttribute::OVERRIDE);
"""),
    ],
    "components/sceneutil/mwshadowtechnique.hpp": [
        ("""        std::array<osg::ref_ptr<osg::Program>, GL_ALWAYS - GL_NEVER + 1> _castingPrograms;
""", f"""        std::array<osg::ref_ptr<osg::Program>, GL_ALWAYS - GL_NEVER + 1> _castingPrograms;
        osg::ref_ptr<osg::Program> _opaqueCastingProgram; // {MARKER}
"""),
    ],
    "components/sceneutil/mwshadowtechnique.cpp": [
        ("""#include <sstream>
""", """#include <cstdlib>
#include <sstream>
#include <string_view>
"""),
        ("""    , _castingPrograms(vdsm._castingPrograms)
""", """    , _castingPrograms(vdsm._castingPrograms)
    , _opaqueCastingProgram(vdsm._opaqueCastingProgram)
"""),
        ("""                { { "alphaFunc", std::to_string(alphaFunc) }, { "alphaToCoverage", "0" }, { "adjustCoverage", "1" },
                    { "useGPUShader4", useGPUShader4 } }));
    }
""", f"""                {{ {{ "alphaFunc", std::to_string(alphaFunc) }}, {{ "alphaToCoverage", "0" }}, {{ "adjustCoverage", "1" }},
                    {{ "useGPUShader4", useGPUShader4 }} }}));
    }}

    // {MARKER}
    const char* const value = std::getenv("OPENMW_ANDROID_OPAQUE_CASTERS");
    if (value != nullptr && std::string_view(value) == "0")
        return;
    osg::ref_ptr<osg::Shader> opaqueVertexShader = shaderManager.getShader("shadowcasting_opaque.vert");
    osg::ref_ptr<osg::Shader> opaqueFragmentShader = shaderManager.getShader("shadowcasting_opaque.frag");
    if (opaqueVertexShader && opaqueFragmentShader)
        _opaqueCastingProgram = shaderManager.getProgram(opaqueVertexShader, opaqueFragmentShader);
"""),
        ("""new ShadowsBin(_castingPrograms);
""", """new ShadowsBin(_castingPrograms, _opaqueCastingProgram.get());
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
    if MARKER in text or "shadowcasting_opaque" in text:
        applied += 1
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old.strip()[:70]}")
        text = text.replace(old, new, 1)
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text

if applied == len(EDITS) and all((root / name).is_file() for name in NEW_FILES):
    print("The opaque casters patch is already applied.")
    raise SystemExit(0)
if applied:
    raise SystemExit("the opaque casters patch is only partly applied, start from a fresh tree")
for name, text in NEW_FILES.items():
    (root / name).write_bytes(text.encode("utf-8"))
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Applied the opaque casters patch.")
