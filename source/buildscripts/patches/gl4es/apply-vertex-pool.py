#!/usr/bin/env python3
"""OpenMW-Android: static meshes share one vertex and one index buffer.

Almost every draw had its own buffers, and the driver rebuilds the vertex state
whenever they change. vertexpool.c copies static meshes into two large buffers,
which stay mapped for good. Meshes with the same vertex format then differ only
in the base vertex and the place of the indices. A few meshes are copied per
frame, the others are drawn from their own buffers until it is their turn. A
buffer that changes leaves the pool. Once a mesh is in the pool, the driver's
own copy of it is released.

Vertex buffers that change in every frame (skinned meshes, particles) are
written into one mapped ring instead of a glBufferSubData for each of them.

The game's own context is asked: OpenGL ES 3 and GL_EXT_buffer_storage, for the
pool also glDrawElementsBaseVertex, a 64 bit process and 4 GB of memory.
Everything else keeps its own buffers. Only tested on Adreno, so other GPUs need
LIBGL_VERTEXPOOL=1 and LIBGL_STREAMRING=1 in the launcher's environment line; 0
turns them off. The engine reports the end of a frame with glHint
(apply-android-frame-hint.py); without it nothing changes.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-vertex-pool.py <gl4es-source-dir>")

root = Path(sys.argv[1])
MARKER = "OPENMW_ANDROID_GL4ES_VERTEX_POOL"
FILES = ("vertexpool.c", "vertexpool.h")
ARRAY = "(buff->type==GL_ARRAY_BUFFER || buff->type==GL_ELEMENT_ARRAY_BUFFER)"


def before(anchor: str, text: str, count: int = 1):
    return anchor, text + anchor, count


def after(anchor: str, text: str, count: int = 1):
    return anchor, anchor + text, count


EDITS = {
    "Android.mk": [
        after("\tsrc/gl/vertexattrib.c \\\n", "\tsrc/gl/vertexpool.c \\\n"),
    ],
    "src/CMakeLists.txt": [
        after("    ${CMAKE_CURRENT_SOURCE_DIR}/gl/vertexattrib.c\n", "    ${CMAKE_CURRENT_SOURCE_DIR}/gl/vertexpool.c\n"),
    ],
    "include/gl4eshint.h": [
        after("#define GL_GAMMA_HINT_GL4ES             0xA10F\n",
              "// " + MARKER + ": the buffers were swapped, the mode is not used\n"
              "#define GL_FRAME_HINT_GL4ES             0xA130\n"),
    ],
    "src/gl/hint.c": [
        after('#include "glstate.h"\n', '#include "vertexpool.h"\n'),
        before("        case GL_SHRINK_HINT_GL4ES:\n",
               "        case GL_FRAME_HINT_GL4ES:\n"
               "            vertexpool_frame();\n"
               "            break;\n"),
    ],
    "src/gl/buffers.h": [
        ("""    GLsizeiptr  length;
    GLvoid     *data;
} glbuffer_t;
""", """    GLsizeiptr  length;
    GLvoid     *data;
    // """ + MARKER + """
    int          stale;         // real_buffer does not have the content
    int          ring_heat;     // updates in close frames
    unsigned int ring_frame;    // last update
    unsigned int ring_lap;      // lap of the ring that has a copy, 0 if none
    GLintptr     ring_offset;
    unsigned int pool_id;       // 0 if nothing of the content is in the pool
    unsigned int pool_frame;    // last change of the content
    int          pool_hint;     // entry of the last draw with these indices
    int          pool_changes;  // changes soon after a copy was made
    int          pool_released; // real_buffer was emptied once
} glbuffer_t;
""", 1),
        ("""    const GLvoid*   real_pointer;   // the pointer related to real VBO
    int             integer;
} vertexattrib_t;
""", """    const GLvoid*   real_pointer;   // the pointer related to real VBO
    glbuffer_t      *source;        // buffer that real_buffer belonged to when the pointer was set
    int             integer;
} vertexattrib_t;
""", 1),
    ],
    "src/gl/vertexattrib.c": [
        after("    v->buffer = glstate->vao->vertex;\n", "    v->source = v->buffer;\n", 2),
    ],
    "src/gl/gl4es.c": [
        ("    t.normalized=n; t.divisor=0\n", "    t.source=glstate->vao->vertex; t.normalized=n; t.divisor=0\n", 1),
    ],
    "src/gl/buffers.c": [
        after('#include "loader.h"\n', '#include "vertexpool.h"\n'),
        ("malloc(sizeof(glbuffer_t))", "calloc(1, sizeof(glbuffer_t))", 2),
        # glBufferData
        ("""    if(go_real) {
        if(!buff->real_buffer) {
            LOAD_GLES(glGenBuffers);
            gles_glGenBuffers(1, &buff->real_buffer);
        }
        LOAD_GLES(glBufferData);
        LOAD_GLES(glBindBuffer);
        bindBuffer(target, buff->real_buffer);
""", """    buff->stale = 0;
    if(go_real && !(target==GL_ARRAY_BUFFER && ring_takes_data(buff, size))) {
        if(!buff->real_buffer) {
            LOAD_GLES(glGenBuffers);
            gles_glGenBuffers(1, &buff->real_buffer);
        }
        LOAD_GLES(glBufferData);
        LOAD_GLES(glBindBuffer);
        bindBuffer(target, buff->real_buffer);
""", 1),
        # glNamedBufferData
        after("""    if (buff->data) {
        free(buff->data);

    }
""", "    buff->stale = 0;\n"),
        after("    buff->size = size;\n    buff->usage = usage;\n", "    vertexpool_forget(buff);\n", 2),
        # glBufferSubData
        before("    if((target==GL_ARRAY_BUFFER || target==GL_ELEMENT_ARRAY_BUFFER) && buff->real_buffer) {\n",
               """    vertexpool_forget(buff);
    if(target==GL_ARRAY_BUFFER && ring_takes_subdata(buff)) {
        memcpy((char*)buff->data + offset, data, size);
        noerrorShim();
        return;
    }
    buffer_settle(buff);

"""),
        # glNamedBufferSubData
        before(f"    if({ARRAY} && buff->real_buffer) {{\n",
               "    vertexpool_forget(buff);\n    buffer_settle(buff);\n"),
        # glDeleteBuffers
        after("                    if (buff->data) free(buff->data);\n",
              """                    vertexpool_forget(buff);
                    for (int j = 0; j < hardext.maxvattrib; j++)
                        if (glstate->vao->vertexattrib[j].source == buff)
                            glstate->vao->vertexattrib[j].source = NULL;
"""),
        # glMapBuffer, glMapNamedBuffer, glMapBufferRange
        after("\tbuff->mapped = 1;\n", "\tvertexpool_forget(buff);\n", 3),
        # glUnmapBuffer, glUnmapNamedBuffer, glFlushMappedBufferRange
        before(f"    if(buff->real_buffer && {ARRAY} && buff->mapped && !buff->ranged && (", "    buffer_settle(buff);\n"),
        before(f"    if(buff->real_buffer && {ARRAY} && buff->mapped && (buff->access==", "    buffer_settle(buff);\n"),
        before(f"    if(buff->real_buffer && {ARRAY} && (buff->access&GL_MAP_WRITE_BIT_EXT)) {{\n", "    buffer_settle(buff);\n"),
        # glCopyBufferSubData
        after("    memcpy((char*)writebuff->data+writeOffset, (char*)readbuff->data+readOffset, size);\n",
              "    vertexpool_forget(writebuff);\n    buffer_settle(writebuff);\n"),
        # the driver may give the name to a new buffer
        before("   gles_glDeleteBuffers(1, &buffer);\n",
               """   for(int i=0; i<hardext.maxvattrib; ++i)
      if(glstate->gleshard->vertexattrib[i].real_buffer == buffer) glstate->gleshard->vertexattrib[i].size = 0;
"""),
    ],
    "src/gl/fpe.c": [
        after('#include "fpe_cache.h"\n#include "fpe.h"\n', '#include "vertexpool.h"\n'),
        ("""    realize_glenv(mode==GL_POINTS, 0, count, type, indices, &scratch);
    LOAD_GLES(glDrawElements);
""", """    vertexpool.pending = vertexpool.on;
    realize_glenv(mode==GL_POINTS, 0, count, type, indices, &scratch);
    vertexpool.pending = 0;
    if(vertexpool.mask) {
        vertexpool.mask = 0;
        vertexpool_draw(mode, count);
        free_scratch(&scratch);
        return;
    }
    LOAD_GLES(glDrawElements);
""", 1),
        before("    // set VertexAttrib if needed\n    for(",
               """    if(vertexpool.pending) vertexpool.mask = vertexpool_select(glprogram->va_size, count, type, indices);
    const unsigned int pooled = vertexpool.mask;
    if(type && !pooled && glstate->vao->elements) buffer_settle(glstate->vao->elements);
"""),
        ("""    if(glprogram->va_size[i])   // only check used VA...
    {
        vertexattrib_t *v = &glstate->gleshard->vertexattrib[i];
        vertexattrib_t *w = &glstate->vao->vertexattrib[i];
""", """    if(glprogram->va_size[i])   // only check used VA...
    {
        vertexattrib_t *v = &glstate->gleshard->vertexattrib[i];
        const vertexattrib_t *w = (pooled&(1u<<i))?vertexpool.attrib[i]:&glstate->vao->vertexattrib[i];
""", 1),
        before("            if(dirty || v->size!=w->size ",
               """            GLuint real_buffer = w->real_buffer;
            const GLvoid *real_pointer = w->real_pointer;
            if(w->source && w->source->stale && w->source->real_buffer==real_buffer && w->size!=GL_BGRA && w->type!=GL_DOUBLE)
                ring_source(w->source, &real_buffer, &real_pointer);
"""),
        ("(w->real_buffer==0 && v->pointer!=ptr)", "(real_buffer==0 && v->pointer!=ptr)", 1),
        ("|| v->real_buffer!=w->real_buffer || (w->real_buffer!=0 && v->real_pointer != w->real_pointer)",
         "|| v->real_buffer!=real_buffer || (real_buffer!=0 && v->real_pointer != real_pointer)", 1),
        ("|| w->real_buffer!=glstate->bind_buffer.array)", "|| real_buffer!=glstate->bind_buffer.array)", 1),
        ("""                    v->real_buffer = w->real_buffer;
                    v->real_pointer = w->real_pointer;
""", """                    v->real_buffer = real_buffer;
                    v->real_pointer = real_pointer;
""", 1),
    ],
}


def load(name: str) -> str:
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected gl4es source file: {path}")
    return path.read_bytes().decode("utf-8", "surrogateescape").replace("\r\n", "\n")


folder = Path(__file__).resolve().parent
sources = {root / "src" / "gl" / name: (folder / name).read_bytes().replace(b"\r\n", b"\n") for name in FILES}

if MARKER in load("src/gl/buffers.h"):
    if all(path.is_file() and path.read_bytes() == source for path, source in sources.items()):
        print("gl4es vertex pool is already applied.")
    else:
        for path, source in sources.items():
            path.write_bytes(source)
        print("Updated gl4es vertexpool.c and vertexpool.h.")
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

for path, source in sources.items():
    path.write_bytes(source)
for name, text in result.items():
    (root / name).write_bytes(text.encode("utf-8", "surrogateescape"))
print("Applied gl4es vertex pool.")
