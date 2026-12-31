#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: the Home button while the game loads.

In the background Android takes the window surface away. The GL context was
released then, but the loading screen and the startup screen went on drawing.
Without a context every GL call is ignored, while OSG takes the textures,
buffers and terrain maps of these frames for uploaded: black or missing ground
after the return ("Error attaching FBO" in the log).

Now the context stays bound to the old surface until the new one exists
(androidsurface.hpp), and both screens do not draw without a surface. The
loading itself goes on in the background. SDLActivity.java belongs to this
patch: it reports the loss before SDL destroys the EGL surface and the return
after SDL has created the new one.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-surface-lifecycle.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SURFACE_LIFECYCLE"
NEW_FILE = "apps/openmw/androidsurface.hpp"
EDITS = {
    "apps/openmw/androidmain.cpp": [
        ("""#include "SDL_main.h"
""", """#include "SDL_main.h"
#include "androidsurface.hpp"
"""),
        ("""#include <osg/GraphicsContext>
#include <osg/OperationThread>
#include <osgViewer/Viewer>

""", ""),
        ("""    // Do not stall the SDL thread while Android is paused. Surface ownership is
    // coordinated explicitly below with OSG's GraphicsContext operation queue.
""", """    // Do not stall the SDL thread while Android is paused. The change of the
    // window surface is handled in androidsurface.hpp.
"""),
        ("""extern osg::ref_ptr<osgViewer::Viewer> g_viewer;
extern bool g_androidWindowManagerReady;
static osg::GraphicsContext* g_androidContext = nullptr;

class CtxReleaseOperation : public osg::Operation
{
public:
    CtxReleaseOperation()
        : osg::Operation("OpenMW Android release GL context", false)
    {
    }

    void operator()(osg::Object*) override
    {
        if (g_androidContext)
            g_androidContext->releaseContext();
    }
};

class CtxAcquireOperation : public osg::Operation
{
public:
    CtxAcquireOperation()
        : osg::Operation("OpenMW Android acquire GL context", false)
    {
    }

    void operator()(osg::Object*) override
    {
        if (g_androidContext)
            g_androidContext->makeCurrent();
    }
};

extern "C" void Java_org_libsdl_app_SDLActivity_omwSurfaceDestroyed(JNIEnv*, jclass)
{
    if (!g_viewer)
        return;

    g_androidContext = g_viewer->getCamera()->getGraphicsContext();
    if (g_androidContext)
        g_androidContext->add(new CtxReleaseOperation());

    if (g_androidWindowManagerReady)
        MWBase::Environment::get().getWindowManager()->windowVisibilityChange(false);
}

extern "C" void Java_org_libsdl_app_SDLActivity_omwSurfaceRecreated(JNIEnv*, jclass)
{
    if (!g_viewer)
        return;

    g_androidContext = g_viewer->getCamera()->getGraphicsContext();
    if (g_androidContext)
        g_androidContext->add(new CtxAcquireOperation());

    if (g_androidWindowManagerReady)
""", """extern bool g_androidWindowManagerReady;

// OPENMW_ANDROID_052_SURFACE_LIFECYCLE
// Called before SDL destroys the EGL surface.
extern "C" void Java_org_libsdl_app_SDLActivity_omwSurfaceDestroyed(JNIEnv*, jclass)
{
    OMW::AndroidSurface::onDestroyed();

    if (g_androidWindowManagerReady)
        MWBase::Environment::get().getWindowManager()->windowVisibilityChange(false);
}

// Called whenever the surface changes, after SDL has created the EGL surface.
extern "C" void Java_org_libsdl_app_SDLActivity_omwSurfaceRecreated(JNIEnv*, jclass)
{
    if (!OMW::AndroidSurface::onCreated())
        return;

    if (g_androidWindowManagerReady)
"""),
    ],
    "apps/openmw/engine.cpp": [
        ("""#include <SDL.h>
""", """#include <SDL.h>

#ifdef ANDROID
#include "androidsurface.hpp" // OPENMW_ANDROID_052_SURFACE_LIFECYCLE
#endif
"""),
        ("""        void draw()
        {
            // The window events are left to be handled once the input is set up, so the viewport of the main camera
""", """        void draw()
        {
#ifdef ANDROID
            // OPENMW_ANDROID_052_SURFACE_LIFECYCLE
            if (!OMW::AndroidSurface::isAvailable())
                return;
#endif

            // The window events are left to be handled once the input is set up, so the viewport of the main camera
"""),
        ("""// Shared with androidmain.cpp. Android can destroy/recreate the Surface while
// the native OpenMW process and viewer remain alive.
osg::ref_ptr<osgViewer::Viewer> g_viewer;
bool g_androidWindowManagerReady = false;
""", """// Shared with androidmain.cpp. Android can destroy/recreate the Surface while
// the native OpenMW process and viewer remain alive.
bool g_androidWindowManagerReady = false;
"""),
        ("""    // Keep a strong viewer reference for the Java Surface lifecycle bridge.
    g_viewer = mViewer;
""", """    // OPENMW_ANDROID_052_SURFACE_LIFECYCLE
    mViewer->getCamera()->addInitialDrawCallback(new AndroidSurface::RebindCallback);
"""),
        ("""    g_androidWindowManagerReady = false;
    g_viewer.release();
""", """    g_androidWindowManagerReady = false;
"""),
    ],
    "apps/openmw/mwgui/loadingscreen.cpp": [
        ("""#include "../mwbase/windowmanager.hpp"
""", """#include "../mwbase/windowmanager.hpp"

#ifdef ANDROID
#include "../androidsurface.hpp"
#endif
"""),
        ("""        MWBase::Environment::get().getInputManager()->update(0, true, true);
""", """        MWBase::Environment::get().getInputManager()->update(0, true, true);

#ifdef ANDROID
        // OPENMW_ANDROID_052_SURFACE_LIFECYCLE
        // In the background the game goes on loading without drawing. WindowManager::isWindowVisible() does not help
        // here: SDL reports the return to the game only after the loading.
        if (!OMW::AndroidSurface::isAvailable())
        {
            mLastRenderTime = mTimer.time_m();
            return;
        }
#endif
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
    if MARKER in text:
        applied += 1
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
        text = text.replace(old, new, 1)
    if MARKER not in text:
        raise SystemExit(f"{name}: marker missing after the edit")
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text

if applied and results:
    raise SystemExit("Surface lifecycle: only partly applied, restore the OpenMW 0.52 source first")
if results:
    source = Path(__file__).with_name(Path(NEW_FILE).name)
    results[root / NEW_FILE] = source.read_text(encoding="utf-8")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Surface lifecycle: " + ("applied" if results else "already applied"))
