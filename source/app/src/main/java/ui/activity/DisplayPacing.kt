package ui.activity

import android.content.SharedPreferences
import android.os.Build
import android.util.DisplayMetrics
import android.view.Display
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * 0.51.0-22 frame pacing and render scale.
 *
 * Frame pacing: instead of OpenMW's sleep-based frame limiter running without
 * vsync (uneven on 90/120 Hz panels), pick a display mode whose refresh rate is
 * an integer multiple of the selected FPS limit, pin it for the game window and
 * present every N-th vblank (OPENMW_ANDROID_SWAP_INTERVAL, native patch
 * apply-android-performance-0522.py). Example: 30 FPS on a 60 Hz panel = 2.
 *
 * Render scale: renders the game at a fraction of the native resolution and
 * lets the compositor upscale it (SurfaceHolder.setFixedSize), only when no
 * custom resolution is set.
 */
object DisplayPacing {
    const val PREF_VSYNC_PACING = "gs_vsync_pacing"
    const val PREF_RENDER_SCALE = "pref_render_scale"
    const val ENV_SWAP_INTERVAL = "OPENMW_ANDROID_SWAP_INTERVAL"
    /** Pinned display refresh rate; the engine paces N > 1 vblanks with it. */
    const val ENV_REFRESH_HZ = "OPENMW_ANDROID_REFRESH_HZ"

    data class Plan(
        val targetFps: Int,
        val modeId: Int,
        val refreshRate: Float,
        val swapInterval: Int
    ) {
        /**
         * OpenMW limiter as a safety cap only: above the target so it never
         * delays a vsync-paced frame, but still caps the game if a device
         * ignores the preferred display mode.
         */
        val safetyLimit: Int get() = (targetFps * 1.15f).roundToInt()
    }

    fun targetFps(prefs: SharedPreferences): Int =
        prefs.getString("gs_framerate_limit", "60")?.toIntOrNull()?.takeIf { it > 0 } ?: 60

    /** Returns null when pacing is off or no display mode fits the target. */
    fun plan(display: Display?, prefs: SharedPreferences): Plan? {
        if (display == null || !prefs.getBoolean(PREF_VSYNC_PACING, true) ||
            Build.VERSION.SDK_INT < Build.VERSION_CODES.M) {
            return null
        }
        val target = targetFps(prefs)
        val current = display.mode
        return display.supportedModes
            .filter {
                it.physicalWidth == current.physicalWidth &&
                    it.physicalHeight == current.physicalHeight
            }
            .mapNotNull { mode ->
                val interval = (mode.refreshRate / target).roundToInt()
                if (interval in 1..4 && abs(mode.refreshRate / interval - target) < 1.0f) {
                    Plan(target, mode.modeId, mode.refreshRate, interval)
                } else {
                    null
                }
            }
            // Lowest refresh rate that fits: least power, fewest vblanks per frame.
            .minByOrNull { it.refreshRate }
    }

    /**
     * Render scale in percent (33..100). 40 % and 33 % were added in 0.51.0-23;
     * the automatic UI scaling is multiplied by the same factor and OpenMW
     * clamps it at 0.5 (1080p: 1.875 * 0.33 = 0.62).
     */
    fun renderScalePercent(prefs: SharedPreferences): Int =
        (prefs.getString(PREF_RENDER_SCALE, "100")?.toIntOrNull() ?: 100).coerceIn(33, 100)

    /**
     * Landscape render size for the selected scale, or null at 100 %.
     * Sizes are rounded to even numbers for the video encoder/compositor.
     */
    fun scaledLandscapeSize(metrics: DisplayMetrics, prefs: SharedPreferences): Pair<Int, Int>? {
        val percent = renderScalePercent(prefs)
        if (percent >= 100) {
            return null
        }
        val longSide = maxOf(metrics.widthPixels, metrics.heightPixels)
        val shortSide = minOf(metrics.widthPixels, metrics.heightPixels)
        fun scale(value: Int) = ((value * percent / 100f / 2f).roundToInt() * 2).coerceAtLeast(2)
        return scale(longSide) to scale(shortSide)
    }
}
