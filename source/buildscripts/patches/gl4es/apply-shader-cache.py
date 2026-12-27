#!/usr/bin/env python3
"""OpenMW-Android: keep converted shaders between sessions.

gl4es rewrites every desktop shader for GLES before the driver compiles it. The
result is the same in every session, but the work was repeated each time a
shader was first needed, during loading and while playing.

shadercache.c keeps the converted text in one file, gl4es.shadercache, in the
folder named by LIBGL_SHADERCACHE (GameActivity.kt sets the app's code cache
folder, which Android empties on every app and system update). A record is used
only for the same source text, shader stage, gl4es settings and GPU features,
and only by the same build of libGL.so (GNU build id). Records have a checksum;
a damaged tail is cut off, and any file error turns the cache off for the
session. Without the variable gl4es behaves as before.

LIBGL_SHADERCACHE=0 in the launcher's environment line turns it off.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-shader-cache.py <gl4es-source-dir>")

root = Path(sys.argv[1])
MARKER = "OPENMW_ANDROID_GL4ES_SHADER_CACHE"

EDITS = {
    "Android.mk": [
        ("\tsrc/gl/shaderconv.c \\\n",
         "\tsrc/gl/shaderconv.c \\\n\tsrc/gl/shadercache.c \\\n", 1),
    ],
    "src/CMakeLists.txt": [
        ("    ${CMAKE_CURRENT_SOURCE_DIR}/gl/shaderconv.c\n",
         "    ${CMAKE_CURRENT_SOURCE_DIR}/gl/shaderconv.c\n    ${CMAKE_CURRENT_SOURCE_DIR}/gl/shadercache.c\n", 1),
    ],
    "src/gl/shader.c": [
        ("glshader->converted = ConvertShader(", "glshader->converted = ConvertShaderCached(", 2),
    ],
    "src/gl/shaderconv.h": [
        ("char* ConvertShader(const char* pBuffer, int isVertex, shaderconv_need_t *need);\n",
         "char* ConvertShader(const char* pBuffer, int isVertex, shaderconv_need_t *need);\n"
         "char* ConvertShaderCached(const char* source, int isVertex, shaderconv_need_t *need); // " + MARKER + "\n"
         "void InitVertexAttribNames(void);\n", 1),
    ],
    "src/gl/shaderconv.c": [
        ('''char* ConvertShader(const char* pEntry, int isVertex, shaderconv_need_t *need)
{
  #define ShadAppend(S) Tmp = gl4es_append(Tmp, &tmpsize, S)

  if(gl_VA[0][0]=='\\0') {
    for (int i=0; i<MAX_VATTRIB; ++i) {
      sprintf(gl_VA[i], "%s%d", gl_VertexAttrib, i);
      sprintf(gl4es_VA[i], "%s%d", gl4es_VertexAttrib, i);
    }
  }
''',
         '''void InitVertexAttribNames(void)
{
  if(gl_VA[0][0]=='\\0') {
    for (int i=0; i<MAX_VATTRIB; ++i) {
      sprintf(gl_VA[i], "%s%d", gl_VertexAttrib, i);
      sprintf(gl4es_VA[i], "%s%d", gl4es_VertexAttrib, i);
    }
  }
}

char* ConvertShader(const char* pEntry, int isVertex, shaderconv_need_t *need)
{
  #define ShadAppend(S) Tmp = gl4es_append(Tmp, &tmpsize, S)

  InitVertexAttribNames();
''', 1),
    ],
}


def load(name: str) -> str:
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected gl4es source file: {path}")
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


source = Path(__file__).resolve().with_name("shadercache.c").read_bytes().replace(b"\r\n", b"\n")
target = root / "src" / "gl" / "shadercache.c"

if MARKER in load("src/gl/shaderconv.h"):
    if target.is_file() and target.read_bytes() == source:
        print("gl4es shader cache is already applied.")
    else:
        target.write_bytes(source)
        print("Updated gl4es shadercache.c.")
    raise SystemExit(0)

result = {}
for name, edits in EDITS.items():
    text = load(name)
    for anchor, replacement, expected in edits:
        count = text.count(anchor)
        if count != expected:
            raise SystemExit(f"{name}: expected {expected} match(es), found {count}: {anchor.strip().splitlines()[0]}")
        text = text.replace(anchor, replacement)
    result[name] = text

target.write_bytes(source)
for name, text in result.items():
    (root / name).write_bytes(text.encode("utf-8"))
print("Applied gl4es shader cache.")
