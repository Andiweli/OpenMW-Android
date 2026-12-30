#ifndef OPENMW_MWRENDER_ANDROIDBACKBUFFERCOPY_H
#define OPENMW_MWRENDER_ANDROIDBACKBUFFERCOPY_H

// OPENMW_ANDROID_052_DIRECT_SCENE
#include <functional>

namespace MWRender
{
    /// Draws the colour and depth textures of the bound framebuffer into the back buffer of the window.
    /// gl4es cannot write gl_FragDepth, so this calls the OpenGL ES 3 driver and restores every state it touches.
    /// Draw thread only. Expects the scene framebuffer to be bound and leaves the back buffer bound; the given
    /// function binds it through gl4es, which keeps track of the framebuffer.
    namespace AndroidBackBufferCopy
    {
        /// Returns false if the driver or the window cannot hold the scene, and on GPUs other than Adreno
        /// unless anyGpu is set: this has only been tested on Adreno.
        bool init(const std::function<void()>& bindBackBuffer, bool anyGpu);

        /// Returns false if the driver reported an error.
        bool draw(const std::function<void()>& bindBackBuffer);
    }
}

#endif
