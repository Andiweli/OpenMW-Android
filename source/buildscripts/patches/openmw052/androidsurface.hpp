#ifndef OPENMW_ANDROIDSURFACE_H
#define OPENMW_ANDROIDSURFACE_H

#include <atomic>
#include <mutex>

#include <osg/Camera>
#include <osg/GraphicsContext>
#include <osg/RenderInfo>
#include <osg/State>

/// Android takes the window surface away when the game goes to the background and hands out a new one afterwards, while
/// the game keeps running. The Java side reports both (androidmain.cpp).
///
/// The GL context stays bound to the old surface until the new one exists: EGL keeps a destroyed surface alive for as
/// long as it is current. Without a bound context every GL call is ignored, but OSG still takes the textures, buffers
/// and terrain maps of that frame for uploaded and never sends them again.
namespace OMW::AndroidSurface
{
    inline std::mutex sMutex;
    inline std::atomic<bool> sAvailable{ true };
    inline std::atomic<bool> sRebind{ false };

    /// Whether there is a surface to draw to.
    inline bool isAvailable()
    {
        return sAvailable;
    }

    /// To be called before the EGL surface is destroyed.
    inline void onDestroyed()
    {
        // Waits for a rebind that is still using the surface.
        const std::lock_guard lock(sMutex);
        sAvailable = false;
    }

    /// To be called once there is an EGL surface again.
    /// @return false if the surface was not gone
    inline bool onCreated()
    {
        const std::lock_guard lock(sMutex);
        if (sAvailable)
            return false;
        sRebind = true;
        sAvailable = true;
        return true;
    }

    /// Binds the context to the new surface in the thread that draws, right before a frame draws to the window.
    class RebindCallback final : public osg::Camera::DrawCallback
    {
    public:
        void operator()(osg::RenderInfo& renderInfo) const override
        {
            if (!sRebind)
                return;

            const std::lock_guard lock(sMutex);
            // The surface may be gone again. The next one asks for another rebind.
            if (!sAvailable)
                return;

            osg::GraphicsContext* const context = renderInfo.getState()->getGraphicsContext();
            // SDL does nothing for a context that is already current, even if its surface is another one now.
            context->releaseContext();
            if (context->makeCurrent())
                sRebind = false;
        }
    };
}

#endif
