#!/usr/bin/env python3
"""OpenMW-Android 0.51.0-22 performance patch.

1. Swap interval override: OPENMW_ANDROID_SWAP_INTERVAL=N (1..4) replaces
   eglSwapInterval(1) when [Video] vsync mode = 1. The launcher pins the
   display mode and uses this for vsync-locked 60/30/20 fps pacing instead of
   the sleep-based frame limiter.
2. CPU sun occlusion also runs for the unified optics technique
   (android_optics_051), which replaced lensflare_android_051_rayocc.
3. OPENMW_ANDROID_SUN_RAY=bullet casts the 20 Hz sun-visibility ray through
   Bullet instead of the OSG scene graph (A/B measurement switch).
4. OPENMW_ANDROID_PERF_LOG=1 logs frame-time statistics and sun-ray cost to
   logcat tag OpenMW-Perf every 5 seconds. Off by default.
5. Present pacing: many Android drivers (Adreno included) reject
   eglSwapInterval > 1. For N > 1 the engine keeps interval 1 and gives every
   frame a display time N vblanks after the previous one through
   EGL_ANDROID_presentation_time, phase-locked to real present timestamps
   (EGL_ANDROID_get_frame_timestamps) when the driver reports them - the
   technique Android's Swappy library uses. OPENMW_ANDROID_REFRESH_HZ carries
   the pinned display refresh rate from the launcher.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-performance-0522.py <openmw-source-dir>")

root = Path(sys.argv[1])
window = root / "components" / "sdlutil" / "sdlgraphicswindow.cpp"
rendering = root / "apps" / "openmw" / "mwrender" / "renderingmanager.cpp"

MARKER = "OPENMW_ANDROID_0522_PERFORMANCE"

for path in (window, rendering):
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.51 source file: {path}")


def replace_once(text, anchor, replacement, what):
    count = text.count(anchor)
    if count != 1:
        raise SystemExit(f"{what}: expected exactly one match, found {count}")
    return text.replace(anchor, replacement, 1)


# --------------------------------------------------------------- swap interval
text = window.read_text(encoding="utf-8").replace("\r\n", "\n")
if MARKER in text:
    print("Swap-interval override is already applied.")
else:
    text = replace_once(
        text,
        '''        else if (mode == VSyncMode::Enabled)
        {
            if (SDL_GL_SetSwapInterval(1) == -1)
''',
        '''        else if (mode == VSyncMode::Enabled)
        {
            int interval = 1;
#ifdef ANDROID
            // OPENMW_ANDROID_0522_PERFORMANCE
            // The launcher pins the display refresh rate and requests N vblanks
            // per frame (e.g. 30 fps on a 60 Hz panel = 2).
            if (const char* env = getenv("OPENMW_ANDROID_SWAP_INTERVAL"))
            {
                const int requested = atoi(env);
                if (requested >= 1 && requested <= 4)
                    interval = requested;
            }
#endif
            if (SDL_GL_SetSwapInterval(interval) == -1)
''',
        "sdlgraphicswindow.cpp/setSwapInterval",
    )
    if "#include <cstdlib>" not in text:
        text = replace_once(text, "#include <SDL_video.h>\n", "#include <SDL_video.h>\n\n#include <cstdlib>\n",
            "sdlgraphicswindow.cpp/includes")
    window.write_text(text, encoding="utf-8")
    print("Applied swap-interval override.")


# ------------------------------------------------------------ present pacing
PACING_MARKER = "OPENMW_ANDROID_0522_PRESENT_PACING"
text = window.read_text(encoding="utf-8").replace("\r\n", "\n")
if PACING_MARKER in text:
    print("Present pacing is already applied.")
else:
    text = replace_once(
        text,
        """#ifdef OPENMW_GL4ES_MANUAL_INIT
#include "gl4esinit.h"
#endif
""",
        """#ifdef OPENMW_GL4ES_MANUAL_INIT
#include "gl4esinit.h"
#endif

#ifdef ANDROID
#include <android/log.h>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <dlfcn.h>
#include <time.h>

namespace
{
    // OPENMW_ANDROID_0522_PRESENT_PACING
    // eglSwapInterval(N > 1) is rejected by many Android drivers (Adreno:
    // "SetSwapInterval: Invalid Swap interval"). With interval 1 the frame is
    // instead given an explicit display time on a grid of N vblanks through
    // EGL_ANDROID_presentation_time. When EGL_ANDROID_get_frame_timestamps is
    // available, the grid is phase-locked to the real display present time of
    // an earlier frame, so a frame never lands on a vblank boundary and the
    // cadence stays even (the approach of Android's Swappy library).
    // EGL is used through dlsym to stay independent of gl4es' EGL headers.
    class AndroidPresentPacer
    {
    public:
        void configure(int vblanks)
        {
            mVblanks.store(vblanks < 1 ? 1 : vblanks);
            mReset.store(true);
        }

        void beforeSwap()
        {
            const int vblanks = mVblanks.load();
            if (vblanks <= 1 || !load())
                return;

            void* display = mGetCurrentDisplay();
            void* surface = mGetCurrentSurface(EglDraw);
            if (display == nullptr || surface == nullptr)
                return;

            if (mReset.exchange(false) || surface != mSurface)
                start(display, surface, vblanks);

            const int64_t now = monotonicNs();
            if (mTimestamps)
                updateAnchor(display, surface);

            // Earliest vblank this frame can still make, then keep the cadence.
            int64_t target = mNextPresent;
            const int64_t earliest = now + mPeriodNs / 2;
            if (target < earliest)
                target = earliest;
            if (mAnchor > 0)
            {
                // Snap onto the real vblank grid (absorbs refresh-rate drift).
                const double slots = std::ceil(double(target - mAnchor) / double(mPeriodNs) - 0.25);
                target = mAnchor + int64_t(slots) * mPeriodNs;
            }

            // Request half a vblank early: the compositor shows the buffer at
            // the first vblank at or after the requested time, i.e. at target.
            mPresentationTime(display, surface, target - mPeriodNs / 2);
            mNextPresent = target + int64_t(vblanks) * mPeriodNs;

            if (mTimestamps)
            {
                uint64_t id = 0;
                if (mGetNextFrameId(display, surface, &id))
                    mFrameIds[mFrameCount++ % FrameRing] = id;
            }
        }

    private:
        static constexpr int32_t EglDraw = 0x3059;
        static constexpr int32_t EglTimestampsAndroid = 0x3430;
        static constexpr int32_t EglDisplayPresentTimeAndroid = 0x343A;
        static constexpr unsigned FrameRing = 8;
        static constexpr unsigned AnchorAge = 4;

        using GetCurrentDisplay = void* (*)();
        using GetCurrentSurface = void* (*)(int32_t);
        using GetProcAddress = void* (*)(const char*);
        using SurfaceAttrib = unsigned (*)(void*, void*, int32_t, int32_t);
        using PresentationTime = unsigned (*)(void*, void*, int64_t);
        using GetNextFrameId = unsigned (*)(void*, void*, uint64_t*);
        using GetFrameTimestamps
            = unsigned (*)(void*, void*, uint64_t, int32_t, const int32_t*, int64_t*);
        using GetFrameTimestampSupported = unsigned (*)(void*, void*, int32_t);

        static int64_t monotonicNs()
        {
            timespec ts{};
            clock_gettime(CLOCK_MONOTONIC, &ts);
            return int64_t(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
        }

        bool load()
        {
            if (mLoaded)
                return mPresentationTime != nullptr;
            mLoaded = true;
            void* egl = dlopen("libEGL.so", RTLD_NOW | RTLD_LOCAL);
            if (egl == nullptr)
                return false;
            mGetCurrentDisplay = reinterpret_cast<GetCurrentDisplay>(dlsym(egl, "eglGetCurrentDisplay"));
            mGetCurrentSurface = reinterpret_cast<GetCurrentSurface>(dlsym(egl, "eglGetCurrentSurface"));
            mSurfaceAttrib = reinterpret_cast<SurfaceAttrib>(dlsym(egl, "eglSurfaceAttrib"));
            auto getProc = reinterpret_cast<GetProcAddress>(dlsym(egl, "eglGetProcAddress"));
            if (getProc != nullptr)
            {
                mPresentationTime = reinterpret_cast<PresentationTime>(getProc("eglPresentationTimeANDROID"));
                mGetNextFrameId = reinterpret_cast<GetNextFrameId>(getProc("eglGetNextFrameIdANDROID"));
                mGetFrameTimestamps
                    = reinterpret_cast<GetFrameTimestamps>(getProc("eglGetFrameTimestampsANDROID"));
                mGetFrameTimestampSupported = reinterpret_cast<GetFrameTimestampSupported>(
                    getProc("eglGetFrameTimestampSupportedANDROID"));
            }
            if (mGetCurrentDisplay == nullptr || mGetCurrentSurface == nullptr || mPresentationTime == nullptr)
            {
                mPresentationTime = nullptr;
                __android_log_print(ANDROID_LOG_WARN, "OpenMW-Pacing",
                    "EGL_ANDROID_presentation_time unavailable; N-vblank pacing disabled");
                return false;
            }
            return true;
        }

        void start(void* display, void* surface, int vblanks)
        {
            mSurface = surface;
            mNextPresent = 0;
            mAnchor = 0;
            mFrameCount = 0;

            double hz = 60.0;
            if (const char* env = getenv("OPENMW_ANDROID_REFRESH_HZ"))
            {
                const double requested = atof(env);
                if (requested >= 20.0 && requested <= 240.0)
                    hz = requested;
            }
            mPeriodNs = int64_t(1e9 / hz + 0.5);

            mTimestamps = mSurfaceAttrib != nullptr && mGetNextFrameId != nullptr
                && mGetFrameTimestamps != nullptr && mGetFrameTimestampSupported != nullptr
                && mGetFrameTimestampSupported(display, surface, EglDisplayPresentTimeAndroid)
                && mSurfaceAttrib(display, surface, EglTimestampsAndroid, 1);

            __android_log_print(ANDROID_LOG_INFO, "OpenMW-Pacing",
                "present pacing: %d vblanks at %.3f Hz, vblank phase lock %s", vblanks, hz,
                mTimestamps ? "on" : "off (frame timestamps unavailable)");
        }

        void updateAnchor(void* display, void* surface)
        {
            if (mFrameCount < AnchorAge)
                return;
            const uint64_t id = mFrameIds[(mFrameCount - AnchorAge) % FrameRing];
            const int32_t what = EglDisplayPresentTimeAndroid;
            int64_t presented = 0;
            if (mGetFrameTimestamps(display, surface, id, 1, &what, &presented) && presented > 0)
                mAnchor = presented;
        }

        std::atomic<int> mVblanks{ 1 };
        std::atomic<bool> mReset{ true };
        bool mLoaded = false;
        bool mTimestamps = false;
        void* mSurface = nullptr;
        int64_t mPeriodNs = 16666667;
        int64_t mNextPresent = 0;
        int64_t mAnchor = 0;
        uint64_t mFrameIds[FrameRing] = {};
        unsigned mFrameCount = 0;

        GetCurrentDisplay mGetCurrentDisplay = nullptr;
        GetCurrentSurface mGetCurrentSurface = nullptr;
        SurfaceAttrib mSurfaceAttrib = nullptr;
        PresentationTime mPresentationTime = nullptr;
        GetNextFrameId mGetNextFrameId = nullptr;
        GetFrameTimestamps mGetFrameTimestamps = nullptr;
        GetFrameTimestampSupported mGetFrameTimestampSupported = nullptr;
    };

    AndroidPresentPacer sAndroidPresentPacer;
}
#endif
""",
        "sdlgraphicswindow.cpp/present pacer",
    )
    text = replace_once(
        text,
        """        SDL_GL_SwapWindow(mWindow);
""",
        """#ifdef ANDROID
        sAndroidPresentPacer.beforeSwap();
#endif
        SDL_GL_SwapWindow(mWindow);
""",
        "sdlgraphicswindow.cpp/swap hook",
    )
    text = replace_once(
        text,
        """#endif
            if (SDL_GL_SetSwapInterval(interval) == -1)
""",
        """            // Pace N > 1 through presentation times; the swap itself stays at
            // one vblank, which every driver supports.
            sAndroidPresentPacer.configure(interval);
            interval = 1;
#endif
            if (SDL_GL_SetSwapInterval(interval) == -1)
""",
        "sdlgraphicswindow.cpp/pacer configure",
    )
    text = replace_once(
        text,
        """        else
        {
            SDL_GL_SetSwapInterval(0);
        }
""",
        """        else
        {
#ifdef ANDROID
            sAndroidPresentPacer.configure(1);
#endif
            SDL_GL_SetSwapInterval(0);
        }
""",
        "sdlgraphicswindow.cpp/pacer off",
    )
    window.write_text(text, encoding="utf-8")
    print("Applied N-vblank present pacing.")

# ------------------------------------------------ sun occlusion + perf logging
text = rendering.read_text(encoding="utf-8").replace("\r\n", "\n")
if MARKER in text:
    print("Sun-occlusion/perf patch is already applied.")
    sys.exit(0)

text = replace_once(
    text,
    '#include "../mwbase/world.hpp"\n',
    '''#include "../mwbase/world.hpp"

#ifdef ANDROID
#include "../mwphysics/collisiontype.hpp"
#include "../mwphysics/raycasting.hpp"

#include <android/log.h>

#include <algorithm>
#include <chrono>
#include <string_view>
#include <vector>

namespace
{
    // OPENMW_ANDROID_0522_PERFORMANCE
    // Opt-in measurement log (OPENMW_ANDROID_PERF_LOG=1, logcat tag OpenMW-Perf).
    struct AndroidPerfLog
    {
        bool mEnabled = false;
        bool mStarted = false;
        std::chrono::steady_clock::time_point mLastFrame;
        std::chrono::steady_clock::time_point mWindowStart;
        std::vector<float> mFrameMs;
        double mRayMsSum = 0.0;
        double mRayMsMax = 0.0;
        int mRays = 0;

        AndroidPerfLog()
        {
            const char* env = std::getenv("OPENMW_ANDROID_PERF_LOG");
            mEnabled = env != nullptr && env[0] == '1';
            mFrameMs.reserve(2048);
        }
    };

    AndroidPerfLog& androidPerfLog()
    {
        static AndroidPerfLog sLog;
        return sLog;
    }

    void androidPerfRecordSunRay(double ms)
    {
        AndroidPerfLog& log = androidPerfLog();
        if (!log.mEnabled)
            return;
        log.mRayMsSum += ms;
        log.mRayMsMax = std::max(log.mRayMsMax, ms);
        ++log.mRays;
    }

    void androidPerfFrame()
    {
        AndroidPerfLog& log = androidPerfLog();
        if (!log.mEnabled)
            return;

        const auto now = std::chrono::steady_clock::now();
        if (!log.mStarted)
        {
            log.mStarted = true;
            log.mLastFrame = now;
            log.mWindowStart = now;
            return;
        }

        log.mFrameMs.push_back(std::chrono::duration<float, std::milli>(now - log.mLastFrame).count());
        log.mLastFrame = now;

        if (now - log.mWindowStart < std::chrono::seconds(5) || log.mFrameMs.empty())
            return;

        std::vector<float> sorted = log.mFrameMs;
        std::sort(sorted.begin(), sorted.end());
        double sum = 0.0;
        for (float ms : sorted)
            sum += ms;
        const double avg = sum / sorted.size();
        const auto at = [&](double q) { return sorted[std::min(sorted.size() - 1, size_t(q * sorted.size()))]; };

        __android_log_print(ANDROID_LOG_INFO, "OpenMW-Perf",
            "frames=%zu fps=%.1f avg=%.2fms p50=%.2f p95=%.2f p99=%.2f max=%.2f sunRay n=%d avg=%.3fms max=%.3fms",
            sorted.size(), 1000.0 / avg, avg, at(0.50), at(0.95), at(0.99), sorted.back(), log.mRays,
            log.mRays > 0 ? log.mRayMsSum / log.mRays : 0.0, log.mRayMsMax);

        log.mFrameMs.clear();
        log.mWindowStart = now;
        log.mRayMsSum = 0.0;
        log.mRayMsMax = 0.0;
        log.mRays = 0;
    }
}
#endif
''',
    "renderingmanager.cpp/includes",
)

text = replace_once(
    text,
    '''            && std::find(postProcessingChain.begin(), postProcessingChain.end(), "lensflare_android_051_rayocc")
                != postProcessingChain.end();
''',
    '''            && (std::find(postProcessingChain.begin(), postProcessingChain.end(), "lensflare_android_051_rayocc")
                    != postProcessingChain.end()
                // OPENMW_ANDROID_0522_PERFORMANCE: unified optics technique.
                || std::find(postProcessingChain.begin(), postProcessingChain.end(), "android_optics_051")
                    != postProcessingChain.end());
''',
    "renderingmanager.cpp/sun-occlusion chain",
)

text = replace_once(
    text,
    '''            const RayResult hit = castRay(origin, dest, true, false);

            mAndroidSunOcclusionTarget = hit.mHit ? 0.f : 1.f;
''',
    '''            // OPENMW_ANDROID_0522_PERFORMANCE: optional Bullet backend for A/B.
            static const bool sBulletSunRay = [] {
                const char* env = std::getenv("OPENMW_ANDROID_SUN_RAY");
                return env != nullptr && std::string_view(env) == "bullet";
            }();

            const auto rayStart = std::chrono::steady_clock::now();
            bool sunBlocked = false;
            if (sBulletSunRay)
            {
                const std::vector<MWWorld::ConstPtr> ignore{ MWWorld::ConstPtr(MWMechanics::getPlayer()) };
                const int mask = MWPhysics::CollisionType_World | MWPhysics::CollisionType_HeightMap
                    | MWPhysics::CollisionType_Door | MWPhysics::CollisionType_Actor
                    | MWPhysics::CollisionType_VisualOnly;
                sunBlocked = MWBase::Environment::get()
                                 .getWorld()
                                 ->getRayCasting()
                                 ->castRay(origin, dest, ignore, {}, mask)
                                 .mHit;
            }
            else
                sunBlocked = castRay(origin, dest, true, false).mHit;
            androidPerfRecordSunRay(
                std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - rayStart).count());

            mAndroidSunOcclusionTarget = sunBlocked ? 0.f : 1.f;
''',
    "renderingmanager.cpp/sun ray",
)

text = replace_once(
    text,
    '''#ifdef ANDROID
        updateAndroidSunOcclusion(dt);
#endif
''',
    '''#ifdef ANDROID
        updateAndroidSunOcclusion(dt);
        androidPerfFrame();
#endif
''',
    "renderingmanager.cpp/update hook",
)

rendering.write_text(text, encoding="utf-8")
print("Applied unified-optics sun occlusion, Bullet sun-ray switch and perf log.")
