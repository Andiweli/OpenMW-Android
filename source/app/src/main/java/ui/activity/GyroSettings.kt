package ui.activity

import android.content.Context
import android.content.SharedPreferences
import android.hardware.Sensor
import android.hardware.SensorManager
import java.util.Locale

/**
 * Gyro aiming (issue #38). The engine has the settings in [Input] of settings.cfg;
 * the launcher shows them under Controls.
 *
 * The axis settings name an axis and its sign. The launcher only offers the sign
 * ("invert") and keeps an axis that was set by hand.
 */
object GyroSettings {
    const val PREF_ENABLED = "pref_gyro_enabled"
    const val PREF_HORIZONTAL = "pref_gyro_horizontal_sensitivity"
    const val PREF_VERTICAL = "pref_gyro_vertical_sensitivity"
    private const val PREF_INVERT_HORIZONTAL = "pref_gyro_invert_horizontal"
    private const val PREF_INVERT_VERTICAL = "pref_gyro_invert_vertical"
    private const val MIGRATION_KEY = "migration_openmw052_gyro_v1"

    private const val HORIZONTAL_AXIS = "gyro horizontal axis"
    private const val VERTICAL_AXIS = "gyro vertical axis"
    private const val HORIZONTAL_SENSITIVITY = "gyro horizontal sensitivity"
    private const val VERTICAL_SENSITIVITY = "gyro vertical sensitivity"
    private const val THRESHOLD = "gyro input threshold"

    const val SECTION = "Input"

    fun hasGyroscope(context: Context): Boolean =
        (context.getSystemService(Context.SENSOR_SERVICE) as? SensorManager)
            ?.getDefaultSensor(Sensor.TYPE_GYROSCOPE) != null

    /** Takes over once what a player has set in settings.cfg by hand. */
    fun importOnce(prefs: SharedPreferences, read: (String) -> String?) {
        if (prefs.getBoolean(MIGRATION_KEY, false))
            return
        val editor = prefs.edit()
        read("enable gyroscope")?.let { editor.putBoolean(PREF_ENABLED, it.equals("true", ignoreCase = true)) }
        read(HORIZONTAL_AXIS)?.let { editor.putBoolean(PREF_INVERT_HORIZONTAL, !it.startsWith("-")) }
        read(VERTICAL_AXIS)?.let { editor.putBoolean(PREF_INVERT_VERTICAL, it.startsWith("-")) }
        listOf(PREF_HORIZONTAL to HORIZONTAL_SENSITIVITY, PREF_VERTICAL to VERTICAL_SENSITIVITY).forEach { (pref, key) ->
            read(key)?.toFloatOrNull()?.takeIf { it > 0f }?.let { editor.putString(pref, it.toString()) }
        }
        editor.putBoolean(MIGRATION_KEY, true).apply()
    }

    /** The engine settings for the launcher's choices; [read] returns what settings.cfg has now. */
    fun engineSettings(prefs: SharedPreferences, read: (String) -> String?): Map<String, String?> {
        // The engine turns with "-x" and "y"; the other sign inverts.
        fun axis(key: String, standard: String, minus: Boolean): String {
            val name = read(key)?.removePrefix("-")?.takeIf { it in setOf("x", "y", "z") } ?: standard
            return if (minus) "-$name" else name
        }
        fun sensitivity(pref: String): String =
            String.format(Locale.ROOT, "%.2f", prefs.getString(pref, "")?.toFloatOrNull()?.coerceAtLeast(0.01f) ?: 1f)

        return linkedMapOf(
            "enable gyroscope" to prefs.getBoolean(PREF_ENABLED, false).toString(),
            HORIZONTAL_AXIS to axis(HORIZONTAL_AXIS, "x", !prefs.getBoolean(PREF_INVERT_HORIZONTAL, false)),
            VERTICAL_AXIS to axis(VERTICAL_AXIS, "y", prefs.getBoolean(PREF_INVERT_VERTICAL, false)),
            HORIZONTAL_SENSITIVITY to sensitivity(PREF_HORIZONTAL),
            VERTICAL_SENSITIVITY to sensitivity(PREF_VERTICAL),
            // A lying device still reports tiny turns (radians per second); they would move the view.
            THRESHOLD to (read(THRESHOLD) ?: "0.01")
        )
    }
}
