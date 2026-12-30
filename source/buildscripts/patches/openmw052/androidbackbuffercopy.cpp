#ifdef ANDROID

// OPENMW_ANDROID_052_DIRECT_SCENE
#include "androidbackbuffercopy.hpp"

#include <cstdlib>
#include <cstring>

#include <GLES3/gl3.h>
#include <dlfcn.h>

#include <components/debug/debuglog.hpp>

namespace
{
    constexpr const char* sVertexShader = R"glsl(#version 300 es
void main()
{
    gl_Position = vec4(float((gl_VertexID & 1) << 2) - 1.0, float((gl_VertexID & 2) << 1) - 1.0, 0.0, 1.0);
}
)glsl";

    // One 24 bit step farther, so that decals on the same surface still pass the depth test.
    constexpr const char* sFragmentShader = R"glsl(#version 300 es
precision highp float;
uniform highp sampler2D sceneColor;
uniform highp sampler2D sceneDepth;
out vec4 color;
void main()
{
    ivec2 texel = ivec2(gl_FragCoord.xy);
    color = texelFetch(sceneColor, texel, 0);
    gl_FragDepth = min(texelFetch(sceneDepth, texel, 0).r + 1.0 / 16777215.0, 1.0);
}
)glsl";

    // The plain names belong to gl4es in this process, so the driver is reached through dlsym.
    struct Driver
    {
        void* mLibrary = dlopen("libGLESv2.so", RTLD_NOW | RTLD_LOCAL);
        bool mComplete = mLibrary != nullptr;

        template <class Function>
        Function find(const char* name)
        {
            void* const function = mLibrary ? dlsym(mLibrary, name) : nullptr;
            if (function == nullptr)
                mComplete = false;
            return reinterpret_cast<Function>(function);
        }

#define OPENMW_GLES(name) decltype(&::name) name = find<decltype(&::name)>(#name)
        OPENMW_GLES(glActiveTexture);
        OPENMW_GLES(glAttachShader);
        OPENMW_GLES(glBindFramebuffer);
        OPENMW_GLES(glBindSampler);
        OPENMW_GLES(glBindTexture);
        OPENMW_GLES(glBindVertexArray);
        OPENMW_GLES(glClear);
        OPENMW_GLES(glColorMask);
        OPENMW_GLES(glCompileShader);
        OPENMW_GLES(glCreateProgram);
        OPENMW_GLES(glCreateShader);
        OPENMW_GLES(glDeleteShader);
        OPENMW_GLES(glDepthFunc);
        OPENMW_GLES(glDepthMask);
        OPENMW_GLES(glDisable);
        OPENMW_GLES(glDrawArrays);
        OPENMW_GLES(glEnable);
        OPENMW_GLES(glGenSamplers);
        OPENMW_GLES(glGenVertexArrays);
        OPENMW_GLES(glGetBooleanv);
        OPENMW_GLES(glGetError);
        OPENMW_GLES(glGetFramebufferAttachmentParameteriv);
        OPENMW_GLES(glGetIntegerv);
        OPENMW_GLES(glGetProgramiv);
        OPENMW_GLES(glGetString);
        OPENMW_GLES(glGetUniformLocation);
        OPENMW_GLES(glIsEnabled);
        OPENMW_GLES(glLinkProgram);
        OPENMW_GLES(glSamplerParameteri);
        OPENMW_GLES(glShaderSource);
        OPENMW_GLES(glStencilMaskSeparate);
        OPENMW_GLES(glUniform1i);
        OPENMW_GLES(glUseProgram);
#undef OPENMW_GLES

        GLint get(GLenum name) const
        {
            GLint value = 0;
            glGetIntegerv(name, &value);
            return value;
        }

        GLint getAttachment(GLenum attachment, GLenum name) const
        {
            GLint value = 0;
            glGetFramebufferAttachmentParameteriv(GL_FRAMEBUFFER, attachment, name, &value);
            return value;
        }

        void clearErrors() const
        {
            // Bounded: a lost context may report its error for ever.
            for (int i = 0; i < 16 && glGetError() != GL_NO_ERROR; ++i)
            {
            }
        }
    };

    const Driver& getDriver()
    {
        static const Driver driver;
        return driver;
    }

    GLuint sProgram = 0;
    GLuint sVertexArray = 0;
    GLuint sSampler = 0;
    bool sDrawChecked = false;

    GLuint createProgram(const Driver& gl)
    {
        const GLuint program = gl.glCreateProgram();
        for (const auto& [type, source] : { std::pair{ GL_VERTEX_SHADER, sVertexShader },
                 std::pair{ GL_FRAGMENT_SHADER, sFragmentShader } })
        {
            const GLuint shader = gl.glCreateShader(type);
            gl.glShaderSource(shader, 1, &source, nullptr);
            gl.glCompileShader(shader);
            gl.glAttachShader(program, shader);
            gl.glDeleteShader(shader);
        }
        gl.glLinkProgram(program);
        GLint linked = 0;
        gl.glGetProgramiv(program, GL_LINK_STATUS, &linked);
        if (!linked)
            return 0;

        const GLint oldProgram = gl.get(GL_CURRENT_PROGRAM);
        gl.glUseProgram(program);
        gl.glUniform1i(gl.glGetUniformLocation(program, "sceneColor"), 0);
        gl.glUniform1i(gl.glGetUniformLocation(program, "sceneDepth"), 1);
        gl.glUseProgram(oldProgram);
        return program;
    }
}

namespace MWRender::AndroidBackBufferCopy
{
    bool init(const std::function<void()>& bindBackBuffer, bool anyGpu)
    {
        const Driver& gl = getDriver();
        if (!gl.mComplete)
            return false;
        // An ES 2 context is requested; most drivers return the newest compatible one.
        const char* const version = reinterpret_cast<const char*>(gl.glGetString(GL_VERSION));
        const char* const es = version ? std::strstr(version, "OpenGL ES ") : nullptr;
        if (es == nullptr || std::atoi(es + 10) < 3)
            return false;
        const char* const renderer = reinterpret_cast<const char*>(gl.glGetString(GL_RENDERER));
        if (!anyGpu && (renderer == nullptr || std::strstr(renderer, "Adreno") == nullptr))
            return false;

        for (const GLenum attachment : { GL_COLOR_ATTACHMENT0, GL_DEPTH_ATTACHMENT })
            if (gl.getAttachment(attachment, GL_FRAMEBUFFER_ATTACHMENT_OBJECT_TYPE) != GL_TEXTURE)
                return false;

        bindBackBuffer();
        if (gl.get(GL_FRAMEBUFFER_BINDING) != 0)
            return false;
        const GLint red = gl.get(GL_RED_BITS);
        const GLint green = gl.get(GL_GREEN_BITS);
        const GLint blue = gl.get(GL_BLUE_BITS);
        const GLint depth = gl.get(GL_DEPTH_BITS);
        const GLint stencil = gl.get(GL_STENCIL_BITS);
        Log(Debug::Info) << "Back buffer: colour " << red << "/" << green << "/" << blue << ", depth " << depth
                         << ", stencil " << stencil;
        if (red != 8 || green != 8 || blue != 8 || depth != 24 || stencil != 8)
            return false;

        // Errors of earlier calls say nothing about the ones below.
        gl.clearErrors();
        sProgram = createProgram(gl);
        if (sProgram == 0)
            return false;
        gl.glGenVertexArrays(1, &sVertexArray);
        gl.glGenSamplers(1, &sSampler);
        gl.glSamplerParameteri(sSampler, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        gl.glSamplerParameteri(sSampler, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
        return gl.glGetError() == GL_NO_ERROR;
    }

    bool draw(const std::function<void()>& bindBackBuffer)
    {
        const Driver& gl = getDriver();
        const GLint textures[2] = { gl.getAttachment(GL_COLOR_ATTACHMENT0, GL_FRAMEBUFFER_ATTACHMENT_OBJECT_NAME),
            gl.getAttachment(GL_DEPTH_ATTACHMENT, GL_FRAMEBUFFER_ATTACHMENT_OBJECT_NAME) };
        bindBackBuffer();
        if (!sDrawChecked)
            gl.clearErrors();

        const GLint program = gl.get(GL_CURRENT_PROGRAM);
        const GLint vertexArray = gl.get(GL_VERTEX_ARRAY_BINDING);
        const GLint activeTexture = gl.get(GL_ACTIVE_TEXTURE);
        const GLint depthFunc = gl.get(GL_DEPTH_FUNC);
        const GLint stencilMask = gl.get(GL_STENCIL_WRITEMASK);
        const GLint stencilBackMask = gl.get(GL_STENCIL_BACK_WRITEMASK);
        GLboolean depthMask = GL_FALSE;
        GLboolean colorMask[4] = {};
        gl.glGetBooleanv(GL_DEPTH_WRITEMASK, &depthMask);
        gl.glGetBooleanv(GL_COLOR_WRITEMASK, colorMask);
        constexpr GLenum modes[5] = { GL_DEPTH_TEST, GL_BLEND, GL_CULL_FACE, GL_STENCIL_TEST, GL_SCISSOR_TEST };
        bool enabled[5];
        for (int i = 0; i < 5; ++i)
            enabled[i] = gl.glIsEnabled(modes[i]) == GL_TRUE;

        gl.glEnable(GL_DEPTH_TEST);
        for (int i = 1; i < 5; ++i)
            gl.glDisable(modes[i]);
        gl.glDepthFunc(GL_ALWAYS);
        gl.glDepthMask(GL_TRUE);
        gl.glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        gl.glStencilMaskSeparate(GL_FRONT_AND_BACK, ~0u);
        // Clearing first keeps tile based GPUs from loading the old contents.
        gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);

        gl.glUseProgram(sProgram);
        gl.glBindVertexArray(sVertexArray);
        GLint oldTextures[2];
        GLint oldSamplers[2];
        for (int i = 0; i < 2; ++i)
        {
            gl.glActiveTexture(GL_TEXTURE0 + i);
            oldTextures[i] = gl.get(GL_TEXTURE_BINDING_2D);
            oldSamplers[i] = gl.get(GL_SAMPLER_BINDING);
            gl.glBindTexture(GL_TEXTURE_2D, textures[i]);
            gl.glBindSampler(i, sSampler);
        }
        gl.glDrawArrays(GL_TRIANGLES, 0, 3);

        for (int i = 0; i < 2; ++i)
        {
            gl.glActiveTexture(GL_TEXTURE0 + i);
            gl.glBindTexture(GL_TEXTURE_2D, oldTextures[i]);
            gl.glBindSampler(i, oldSamplers[i]);
        }
        gl.glActiveTexture(activeTexture);
        gl.glBindVertexArray(vertexArray);
        gl.glUseProgram(program);
        for (int i = 0; i < 5; ++i)
            enabled[i] ? gl.glEnable(modes[i]) : gl.glDisable(modes[i]);
        gl.glDepthFunc(depthFunc);
        gl.glDepthMask(depthMask);
        gl.glColorMask(colorMask[0], colorMask[1], colorMask[2], colorMask[3]);
        gl.glStencilMaskSeparate(GL_FRONT, stencilMask);
        gl.glStencilMaskSeparate(GL_BACK, stencilBackMask);

        if (sDrawChecked)
            return true;
        sDrawChecked = true;
        return gl.glGetError() == GL_NO_ERROR;
    }
}

#endif
