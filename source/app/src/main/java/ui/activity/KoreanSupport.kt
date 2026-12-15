package ui.activity

import android.content.Context
import android.content.SharedPreferences
import android.util.Log
import java.io.File
import java.io.IOException

/**
 * Korean in the game (issue #22, contributed by munument1).
 *
 * - "Korean game text" installs the korean-ui folder (Galmuri11 font with Hangul,
 *   Korean l10n for OpenMW's own menus) as an extra data folder, forces the
 *   TrueType fonts and sets [General] preferred locales = ko,en.
 * - "UTF-8 plugins" names the plugins the engine reads as UTF-8
 *   (OPENMW_UTF8_CONTENT_FILES, engine patch apply-android-utf8-content.py). All
 *   other plugins keep the character set chosen in the launcher.
 * - "Subtitles follow the voice" sets OPENMW_SYNC_VOICE_SUBTITLES
 *   (engine patch apply-android-voice-subtitles.py).
 *
 * The translation itself (plugins, .top/.mrk files) is a mod the player installs.
 */
object KoreanSupport {
    private const val TAG = "KoreanSupport"
    const val PREF_KOREAN_UI = "pref_korean_ui"
    const val PREF_UTF8_PLUGINS = "pref_utf8_plugins"
    const val PREF_VOICE_SYNC = "pref_voice_subtitles_sync"
    // The preferred locales from before "Korean game text" was switched on.
    private const val PREF_SAVED_LOCALES = "korean_saved_preferred_locales"
    private const val ASSET_ROOT = "korean-ui"
    private const val STAMP = ".installed"
    const val KOREAN_LOCALES = "ko,en"

    /** Plugin types the engine can read as UTF-8. */
    private val UTF8_EXTENSIONS = setOf("esm", "esp", "omwaddon")

    fun koreanUi(prefs: SharedPreferences): Boolean = prefs.getBoolean(PREF_KOREAN_UI, false)

    fun utf8Plugins(prefs: SharedPreferences): Set<String> =
        prefs.getStringSet(PREF_UTF8_PLUGINS, null)?.toSortedSet(String.CASE_INSENSITIVE_ORDER) ?: emptySet()

    fun canBeUtf8(filename: String): Boolean =
        filename.substringAfterLast('.', "").lowercase() in UTF8_EXTENSIONS

    /** LF-separated plugin names, the format the engine expects. */
    fun utf8PluginsEnv(prefs: SharedPreferences): String =
        utf8Plugins(prefs).filter { canBeUtf8(it) && '\n' !in it && '\r' !in it }.joinToString("\n")

    fun voiceSyncEnv(prefs: SharedPreferences): String =
        if (prefs.getBoolean(PREF_VOICE_SYNC, false)) "1" else "0"

    /**
     * Copies the korean-ui assets to files/korean-ui and returns that folder for a
     * data= line, or removes it and returns null when Korean is off. The 5 MB font
     * is copied again only after an app update.
     */
    fun installUi(context: Context, enabled: Boolean): File? {
        val root = File(context.filesDir, ASSET_ROOT)
        if (!enabled) {
            if (root.exists())
                root.deleteRecursively()
            return null
        }
        val stamp = File(root, STAMP)
        val version = installStamp(context)
        if (stamp.isFile && stamp.readText() == version)
            return root
        return try {
            root.deleteRecursively()
            copyAssets(context, ASSET_ROOT, root)
            stamp.writeText(version)
            root
        } catch (e: IOException) {
            Log.e(TAG, "Could not install the Korean UI resources", e)
            root.deleteRecursively()
            null
        }
    }

    /**
     * Sets preferred locales to ko,en while Korean is on, and puts the previous
     * value back when it is switched off (unless the player changed it in the game).
     */
    fun applyLocales(
        prefs: SharedPreferences,
        current: String?,
        write: (String?) -> Unit
    ) {
        val currentIsKorean = current?.trim()?.startsWith("ko") == true
        if (koreanUi(prefs)) {
            if (!currentIsKorean)
                prefs.edit().putString(PREF_SAVED_LOCALES, current ?: "").apply()
            if (current?.replace(" ", "") != KOREAN_LOCALES)
                write(KOREAN_LOCALES)
        } else if (prefs.contains(PREF_SAVED_LOCALES)) {
            if (currentIsKorean)
                write(prefs.getString(PREF_SAVED_LOCALES, "").orEmpty().ifEmpty { null })
            prefs.edit().remove(PREF_SAVED_LOCALES).apply()
        }
    }

    private fun installStamp(context: Context): String {
        val info = context.packageManager.getPackageInfo(context.packageName, 0)
        return "${info.lastUpdateTime}"
    }

    private fun copyAssets(context: Context, path: String, target: File) {
        val children = context.assets.list(path) ?: emptyArray()
        if (children.isEmpty()) {
            target.parentFile?.mkdirs()
            context.assets.open(path).use { input ->
                target.outputStream().use { input.copyTo(it) }
            }
            return
        }
        if (!target.isDirectory && !target.mkdirs())
            throw IOException("Could not create ${target.absolutePath}")
        for (child in children)
            copyAssets(context, "$path/$child", File(target, child))
    }
}
