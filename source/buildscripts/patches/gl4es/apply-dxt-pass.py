#!/usr/bin/env python3
"""OpenMW-Android: hand DXT textures to the driver compressed.

gl4es decodes every DXT1/DXT3/DXT5 texture on the CPU and uploads it as RGBA8,
which takes 4 to 8 times the memory and texture bandwidth, and it rebuilds the
smaller mipmaps itself. Adreno and some other GPUs read DXT directly.

With this patch such a texture goes to the driver as it is, with the mipmaps of
the file. The driver is asked in the game's own context, at the first DXT
texture: it must report OpenGL ES 3 (a mip chain that stops early needs
GL_TEXTURE_MAX_LEVEL) and GL_EXT_texture_compression_s3tc. Everything else keeps
the decoder: other GPUs, sRGB formats, sizes that are not a multiple of 4,
texture shrinking, and all textures after the first upload the driver refuses.

What GLES cannot do with a compressed texture (glGenerateMipmap, writing
uncompressed pixels into it) turns it back into a decoded one first.

LIBGL_DXTPASS=0 in the launcher's environment line turns it off.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-dxt-pass.py <gl4es-source-dir>")

root = Path(sys.argv[1]) / "src" / "gl"
MARKER = "OPENMW_ANDROID_GL4ES_DXT_PASS"


def load(name: str) -> str:
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected gl4es source file: {path}")
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


EDITS = {
    "texture.h": [
        ('''    float fbtex_ratio; // Lower rendering resolution
} gltexture_t;''',
         '''    float fbtex_ratio; // Lower rendering resolution
    int dxtlevels;     // OPENMW_ANDROID_GL4ES_DXT_PASS: mip levels stored as DXT in GLES, 0 = decoded texture
    GLsizei dxtsize;
    GLvoid *dxtdata;   // compressed level 0, until a second level arrives
} gltexture_t;'''),
        ('''GLboolean isDXTc(GLenum format);
''',
         '''GLboolean isDXTc(GLenum format);
void dxt_forget(gltexture_t *bound);
void dxt_decode(gltexture_t *bound);
'''),
    ],
    "texture_compressed.c": [
        ('''GLvoid *uncompressDXTc(GLsizei width,''',
         '''// OPENMW_ANDROID_GL4ES_DXT_PASS
static int dxt_on = -1;         // -1: driver not asked yet
static int dxt_decoding = 0;

static int has_extension(const char *list, const char *name) {
    size_t l = strlen(name);
    for (const char *p=list; p && (p=strstr(p, name)); p+=l)
        if ((p==list || p[-1]==' ') && (p[l]==' ' || !p[l]))
            return 1;
    return 0;
}

// hardext comes from an ES2 test context, where some drivers hide what the game's context has.
static int dxt_supported(void) {
    if (dxt_on<0) {
        LOAD_GLES(glGetString);
        const char *version = (const char*)gles_glGetString(GL_VERSION);
        dxt_on = ReturnEnvVarIntDef("LIBGL_DXTPASS", 1) && version && strstr(version, "OpenGL ES 3")
            && has_extension((const char*)gles_glGetString(GL_EXTENSIONS), "GL_EXT_texture_compression_s3tc");
        LOGD("DXT textures are %s\\n", dxt_on?"passed to the driver":"decoded");
    }
    return dxt_on;
}

static GLsizei dxt_size(GLenum format, GLsizei width, GLsizei height) {
    int dxt1 = (format==GL_COMPRESSED_RGB_S3TC_DXT1_EXT || format==GL_COMPRESSED_RGBA_S3TC_DXT1_EXT);
    return ((width+3)>>2)*((height+3)>>2)*(dxt1?8:16);
}

// The texture must be bound.
void dxt_forget(gltexture_t *bound) {
    if (!bound->dxtlevels)
        return;
    if (bound->dxtlevels>1) {
        LOAD_GLES(glTexParameteri);
        gles_glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, 1000);
    }
    free(bound->dxtdata);
    bound->dxtdata = NULL;
    bound->dxtlevels = 0;
    bound->mipmap_auto = bound->mipmap_need = bound->mipmap_done = 0;
}

// Turns a passed texture into the decoded one that gl4es would have made. The texture must be bound.
void dxt_decode(gltexture_t *bound) {
    if (!bound->dxtlevels)
        return;
    int levels = bound->dxtlevels;
    GLvoid *data = bound->dxtdata, *pixels = NULL;
    glbuffer_t *pack = glstate->vao->pack, *unpack = glstate->vao->unpack;
    glstate->vao->pack = glstate->vao->unpack = NULL;
    if (!data) {
        GLuint read = glstate->fbo.fbo_read->id, draw = glstate->fbo.fbo_draw->id;
        pixels = calloc(bound->width*bound->height, 4);
        gl4es_glGetTexImage(GL_TEXTURE_2D, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
        if (read!=draw) {
            gl4es_glBindFramebuffer(GL_DRAW_FRAMEBUFFER, draw);
            gl4es_glBindFramebuffer(GL_READ_FRAMEBUFFER, read);
        }
        realize_bound(glstate->texture.active, GL_TEXTURE_2D);
    }
    bound->dxtdata = NULL;
    dxt_forget(bound);
    if (data) {
        dxt_decoding = 1;
        gl4es_glCompressedTexImage2D(GL_TEXTURE_2D, 0, bound->internalformat, bound->width, bound->height, 0, bound->dxtsize, data);
        dxt_decoding = 0;
    } else {
        int max_level = bound->max_level;
        bound->max_level = -1;
        bound->mipmap_auto = bound->mipmap_need = (levels>1);   // gl4es then makes the levels from level 0
        gl4es_glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, bound->width, bound->height, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
        bound->max_level = max_level;
    }
    free(data);
    free(pixels);
    glstate->vao->pack = pack;
    glstate->vao->unpack = unpack;
}

// Returns 0 if the decoder has to take the texture.
static int dxt_pass(GLenum target, GLint level, GLenum format, GLsizei width, GLsizei height, GLsizei size, const GLvoid *data, gltexture_t *bound) {
    if (dxt_decoding)
        return 0;
    if (level) {
        if (!bound->dxtlevels)
            return 0;
        if (!data || format!=bound->internalformat || level>bound->dxtlevels || size!=dxt_size(format, width, height)
         || width!=nlevel(bound->width, level) || height!=nlevel(bound->height, level)) {
            dxt_decode(bound);
            return 0;
        }
    } else {
        int generate = (!bound->dxtlevels && bound->mipmap_auto);
        dxt_forget(bound);
        if (!data || target!=GL_TEXTURE_2D || !isDXTc(format) || isDXTcSRGB(format)
         || (width&3) || (height&3) || size!=dxt_size(format, width, height)
         || (hardext.npot!=3 && ((width&(width-1)) || (height&(height-1))))
         || generate || bound->base_level>0 || bound->binded_fbo || bound->streamed
         || globals4es.texshrink || globals4es.automipmap || globals4es.texstream || globals4es.texcopydata || globals4es.force16bits
         || glstate->list.compiling || glstate->list.pending || !dxt_supported())
            return 0;
    }

    LOAD_GLES(glCompressedTexImage2D);
    LOAD_GLES(glGetError);
    gles_glGetError();
    gles_glCompressedTexImage2D(GL_TEXTURE_2D, level, format, width, height, 0, size, data);
    if (gles_glGetError()!=GL_NO_ERROR) {
        LOGE("the driver refused a DXT texture (%s, level %d, %dx%d), decoding from now on\\n", PrintEnum(format), level, width, height);
        dxt_on = 0;
        dxt_decode(bound);
        return 0;
    }

    if (!level) {
        bound->dxtlevels = 1;
        bound->dxtsize = size;
        bound->dxtdata = malloc(size);
        if (bound->dxtdata)
            memcpy(bound->dxtdata, data, size);
        // the same description that the decoded texture has
        bound->width = bound->nwidth = width;
        bound->height = bound->nheight = height;
        bound->npot = ((width&(width-1)) || (height&(height-1)));
        bound->adjust = bound->shrink = bound->useratio = 0;
        bound->adjustxy[0] = bound->adjustxy[1] = 1.0f;
        bound->format = bound->inter_format = GL_RGBA;
        bound->type = bound->inter_type = GL_UNSIGNED_BYTE;
        bound->fpe_format = FPE_TEX_RGBA;
        bound->alpha = (format!=GL_COMPRESSED_RGB_S3TC_DXT1_EXT);
        bound->orig_internal = GL_COMPRESSED_RGBA;
        bound->wanted_internal = bound->internalformat = format;
        bound->compressed = 1;
        bound->valid = 1;
        bound->mipmap_auto = bound->mipmap_need = bound->mipmap_done = 0;
    } else if (level==bound->dxtlevels) {
        LOAD_GLES(glTexParameteri);
        gles_glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, level);
        ++bound->dxtlevels;
        free(bound->dxtdata);
        bound->dxtdata = NULL;
        bound->mipmap_auto = bound->mipmap_need = 1;    // lets the min filter use the levels
    }
    if (glstate->bound_changed < glstate->texture.active+1)
        glstate->bound_changed = glstate->texture.active+1;
    noerrorShim();
    return 1;
}

GLvoid *uncompressDXTc(GLsizei width,'''),
        ('''    if (isDXTc(internalformat)) {
        if(level && bound->mipmap_auto==1)
''',
         '''    if (dxt_pass(target, level, internalformat, width, height, imageSize, unpack?NULL:datab, bound)) {
        glstate->vao->unpack = unpack;
        return;
    }
    if (isDXTc(internalformat)) {
        if(level && bound->mipmap_auto==1)
'''),
        ('''    int transparent0 = (format==GL_COMPRESSED_RGBA_S3TC_DXT1_EXT || format==GL_COMPRESSED_SRGB_ALPHA_S3TC_DXT1_EXT)?1:0;
    if (isDXTc(format)) {
        if(level) {
''',
         '''    int transparent0 = (format==GL_COMPRESSED_RGBA_S3TC_DXT1_EXT || format==GL_COMPRESSED_SRGB_ALPHA_S3TC_DXT1_EXT)?1:0;
    if (bound->dxtlevels>level) {
        if (datab && format==bound->internalformat && imageSize==dxt_size(format, width, height)
         && !((xoffset|yoffset)&3)
         && (!(width&3) || xoffset+width==nlevel(bound->width, level))
         && (!(height&3) || yoffset+height==nlevel(bound->height, level))) {
            gles_glCompressedTexSubImage2D(GL_TEXTURE_2D, level, xoffset, yoffset, width, height, format, imageSize, datab);
            if (!level && bound->dxtdata) {
                if (imageSize==bound->dxtsize)
                    memcpy(bound->dxtdata, datab, imageSize);
                else {
                    free(bound->dxtdata);
                    bound->dxtdata = NULL;
                }
            }
            glstate->vao->unpack = unpack;
            return;
        }
        dxt_decode(bound);
    }
    if (isDXTc(format)) {
        if(level) {
'''),
    ],
    "texture.c": [
        ('''    gltexture_t *bound = glstate->texture.bound[glstate->texture.active][itarget];

    //Special case when resizing''',
         '''    gltexture_t *bound = glstate->texture.bound[glstate->texture.active][itarget];
    if (level) dxt_decode(bound); else dxt_forget(bound);

    //Special case when resizing'''),
        ('''    gltexture_t *bound = glstate->texture.bound[glstate->texture.active][itarget];
    if (globals4es.automipmap) {
''',
         '''    gltexture_t *bound = glstate->texture.bound[glstate->texture.active][itarget];
    dxt_decode(bound);
    if (globals4es.automipmap) {
'''),
    ],
    "texture_read.c": [
        ('''        DBG(printf("glCopyTexImage2D skipped.\\n"));
        return;
    }
''',
         '''        DBG(printf("glCopyTexImage2D skipped.\\n"));
        return;
    }
    if (level) dxt_decode(glstate->texture.bound[glstate->texture.active][itarget]);
    else dxt_forget(glstate->texture.bound[glstate->texture.active][itarget]);
'''),
        ('''    LOAD_GLES(glCopyTexSubImage2D);
    errorGL();
    realize_bound(glstate->texture.active, target);
''',
         '''    LOAD_GLES(glCopyTexSubImage2D);
    realize_bound(glstate->texture.active, target);
    dxt_decode(glstate->texture.bound[glstate->texture.active][itarget]);
    errorGL();
'''),
        ('''bound->format==GL_ALPHA) && (shrink==0)) {''',
         '''bound->format==GL_ALPHA) && (shrink==0) && !bound->dxtlevels) {'''),
        ('''            gl4es_glClearColor(0.0f, 0.0f, 0.0f, 0.0f);
            gl4es_glClear(GL_COLOR_BUFFER_BIT);
''',
         '''            gl4es_glPushAttrib(GL_VIEWPORT_BIT | GL_SCISSOR_BIT | GL_COLOR_BUFFER_BIT | GL_ENABLE_BIT);
            gl4es_glViewport(0, 0, nwidth<<shrink, nheight<<shrink);
            gl4es_glDisable(GL_SCISSOR_TEST);
            gl4es_glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
            gl4es_glClearColor(0.0f, 0.0f, 0.0f, 0.0f);
            gl4es_glClear(GL_COLOR_BUFFER_BIT);
'''),
        ('''nwidth<<shrink, nheight<<shrink, 0, 0, BLIT_OPAQUE);
''',
         '''nwidth<<shrink, nheight<<shrink, 0, 0, BLIT_OPAQUE);
            gl4es_glPopAttrib();
'''),
    ],
    "framebuffers.c": [
        ('''    errorGL();
    if(globals4es.automipmap != 3) {
        gles_glGenerateMipmap(rtarget);''',
         '''    if(bound->dxtlevels>1) {
        noerrorShim();
        return; // the file brought its mipmaps
    }
    dxt_decode(bound);
    errorGL();
    if(globals4es.automipmap != 3) {
        gles_glGenerateMipmap(rtarget);'''),
    ],
    "texture_params.c": [
        ('''                if (tex->data) free(tex->data);
                free(tex);
''',
         '''                if (tex->data) free(tex->data);
                free(tex->dxtdata);
                free(tex);
'''),
    ],
    "glstate.c": [
        ('''        free(tex->data);
    // renderbuffer linked''',
         '''        free(tex->data);
    free(tex->dxtdata);
    // renderbuffer linked'''),
    ],
}

if MARKER in load("texture_compressed.c"):
    print("gl4es DXT pass-through is already applied.")
    raise SystemExit(0)

result = {}
for name, edits in EDITS.items():
    text = load(name)
    for anchor, replacement in edits:
        count = text.count(anchor)
        if count != 1:
            raise SystemExit(f"{name}: expected exactly one match, found {count}: {anchor.strip().splitlines()[0]}")
        text = text.replace(anchor, replacement, 1)
    result[name] = text

anchor = '#include "decompress.h"\n'
if result["texture_compressed.c"].count(anchor) != 1:
    raise SystemExit("texture_compressed.c: include anchor not found")
result["texture_compressed.c"] = result["texture_compressed.c"].replace(
    anchor, anchor + '#include "envvars.h"\n')

for name, text in result.items():
    (root / name).write_bytes(text.encode("utf-8"))
print("Applied gl4es DXT pass-through.")
