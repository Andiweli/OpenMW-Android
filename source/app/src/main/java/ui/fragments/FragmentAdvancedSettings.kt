/*
    This file is part of OpenMW-Android.

    OpenMW-Android is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    OpenMW-Android is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with OpenMW-Android.  If not, see <https://www.gnu.org/licenses/>.
*/

package ui.fragments

import android.app.AlertDialog
import android.content.SharedPreferences
import android.content.SharedPreferences.OnSharedPreferenceChangeListener
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.preference.EditTextPreference
import android.preference.PreferenceFragment
import android.util.Log
import com.libopenmw.openmw.BuildConfig
import com.libopenmw.openmw.R
import constants.Constants
import file.UserDataLocation
import java.io.File
import mods.ModType
import mods.ModsCollection
import mods.ModsDatabaseOpenHelper
import mods.ModsPaths
import ui.activity.KoreanSupport

/**
 * Game settings > Advanced: the saves folder, the game language, the in-game
 * cheats switch and the start options (skip the launcher, extra command line
 * and environment).
 */
class FragmentAdvancedSettings : PreferenceFragment(), OnSharedPreferenceChangeListener {

    private var page: ui.launcher.PreferencePageView? = null

    override fun onCreateView(
        inflater: android.view.LayoutInflater,
        container: android.view.ViewGroup?,
        savedInstanceState: Bundle?
    ): android.view.View {
        // "Lateinisch (win1252)" reads "Lateinisch"; the code means nothing to players.
        (findPreference("pref_encoding") as? android.preference.ListPreference)?.let { language ->
            language.entries = language.entries.map { it.toString().substringBefore(" (").trim() }.toTypedArray()
        }
        val view = ui.launcher.PreferencePageView(
            activity, preferenceScreen,
            notes = mapOf(
                "pref_user_data_dir" to getString(R.string.user_data_dir_hint),
                KoreanSupport.PREF_UTF8_PLUGINS to getString(R.string.pref_utf8_plugins_note)
            )
        )
        page = view
        return view
    }

    override fun onDestroyView() {
        page = null
        super.onDestroyView()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        addPreferencesFromResource(R.xml.gs_advanced)
        preferenceScreen.sharedPreferences.registerOnSharedPreferenceChangeListener(this)

        // A saves folder in shared storage lets sync tools such as Syncthing reach the
        // saves. Automotive targets API 35 with scoped storage, where the engine cannot
        // write to such folders, so it keeps the app-specific folder.
        val userDataPreference = findPreference(UserDataLocation.PREF_USER_DATA_DIR)
        if (BuildConfig.IS_AUTOMOTIVE_BUILD) {
            preferenceScreen.removePreference(userDataPreference)
        } else {
            userDataPreference?.setOnPreferenceClickListener {
                showUserDataDialog()
                true
            }
        }
        findPreference(KoreanSupport.PREF_UTF8_PLUGINS)?.setOnPreferenceClickListener {
            showUtf8PluginsDialog()
            true
        }
        updateSummaries()
    }

    override fun onResume() {
        super.onResume()
        updateSummaries()
    }

    override fun onDestroy() {
        preferenceScreen.sharedPreferences.unregisterOnSharedPreferenceChangeListener(this)
        super.onDestroy()
    }

    override fun onSharedPreferenceChanged(sharedPreferences: SharedPreferences, key: String?) {
        updateSummaries()
    }

    private fun updateSummaries() {
        // Show the entered text, as the main launcher screen did.
        listOf("commandLine", "envLine").forEach { key ->
            (findPreference(key) as? EditTextPreference)?.let { it.summary = it.text }
        }
        // Automotive builds have no saves folder option.
        findPreference(UserDataLocation.PREF_USER_DATA_DIR)?.let { preference ->
            val path = preferenceScreen.sharedPreferences
                .getString(UserDataLocation.PREF_USER_DATA_DIR, "").orEmpty()
            preference.summary = if (path.isEmpty()) getString(R.string.user_data_dir_default_summary) else path
        }
        findPreference(KoreanSupport.PREF_UTF8_PLUGINS)?.let { preference ->
            val names = KoreanSupport.utf8Plugins(preferenceScreen.sharedPreferences)
            preference.summary = if (names.isEmpty()) getString(R.string.pref_utf8_plugins_none) else names.joinToString(", ")
        }
        page?.refresh()
    }

    /**
     * Issue #22: choose the plugins the engine reads as UTF-8 (a Korean translation,
     * for example). Lists the enabled plugins in load order, plus names chosen
     * earlier that are no longer enabled, so they can be unticked.
     */
    private fun showUtf8PluginsDialog() {
        val hostActivity = activity ?: return
        val prefs = preferenceScreen.sharedPreferences
        val selected = KoreanSupport.utf8Plugins(prefs)
        val enabled = try {
            ModsCollection(
                ModType.Plugin,
                ModsPaths.allDataDirectories(hostActivity),
                ModsDatabaseOpenHelper.getInstance(hostActivity)
            ).mods
                .filter { it.enabled && KoreanSupport.canBeUtf8(it.filename) }
                .sortedBy { it.order }
                .map { it.filename }
        } catch (e: Exception) {
            Log.e(TAG, "Could not list the plugins", e)
            emptyList()
        }
        val names = enabled + selected.filter { name -> enabled.none { it.equals(name, ignoreCase = true) } }
        if (names.isEmpty()) {
            showMessage(getString(R.string.pref_utf8_plugins_title), getString(R.string.pref_utf8_plugins_empty))
            return
        }
        val checked = BooleanArray(names.size) { i -> selected.any { it.equals(names[i], ignoreCase = true) } }
        AlertDialog.Builder(hostActivity)
            .setTitle(R.string.pref_utf8_plugins_title)
            .setMultiChoiceItems(names.toTypedArray(), checked) { _, which, isChecked -> checked[which] = isChecked }
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(android.R.string.ok) { _, _ ->
                prefs.edit()
                    .putStringSet(KoreanSupport.PREF_UTF8_PLUGINS, names.filterIndexed { i, _ -> checked[i] }.toSet())
                    .apply()
            }
            .show()
    }

    private fun showUserDataDialog() {
        val hostActivity = activity ?: return
        val options = arrayOf(
            getString(R.string.user_data_dir_choose),
            getString(R.string.user_data_dir_use_default)
        )
        AlertDialog.Builder(hostActivity)
            .setTitle(R.string.user_data_dir_title)
            .setItems(options) { _, which ->
                when (which) {
                    0 -> FolderChooser.show(hostActivity, fragmentManager) { path ->
                        changeUserDataDir(File(path).absolutePath)
                    }
                    else -> changeUserDataDir("")
                }
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    /**
     * Switches the saves folder to [path] (empty for the default app folder). The
     * folder is checked for write access, and the saves and the user config
     * (settings.cfg) from the current folder are copied over without replacing
     * any file already there.
     */
    private fun changeUserDataDir(path: String) {
        val hostActivity = activity ?: return
        val sharedPref = preferenceScreen.sharedPreferences
        val currentPath = sharedPref.getString(UserDataLocation.PREF_USER_DATA_DIR, "").orEmpty()
        if (path == currentPath)
            return

        val defaultDir = File(Constants.USER_FILE_STORAGE)
        val from = if (currentPath.isEmpty()) defaultDir else File(currentPath)
        val to = if (path.isEmpty()) defaultDir else File(path)

        val progress = AlertDialog.Builder(hostActivity)
            .setMessage(R.string.user_data_dir_copying)
            .setCancelable(false)
            .show()
        val mainHandler = Handler(Looper.getMainLooper())

        Thread({
            var error: String? = null
            var copied = 0
            try {
                UserDataLocation.ensureWritable(to)
                copied = UserDataLocation.copySaves(from, to) + UserDataLocation.copyConfig(from, to)
                sharedPref.edit()
                    .putString(UserDataLocation.PREF_USER_DATA_DIR, path)
                    .putString(UserDataLocation.PREF_CONFIG_ADOPTED, path)
                    .commit()
                // The launcher now edits the settings.cfg in the new folder, as OpenMW will.
                UserDataLocation.useConfigOf(if (path.isEmpty()) null else to)
            } catch (e: Exception) {
                Log.e(TAG, "Could not switch the saves folder to ${to.absolutePath}", e)
                error = e.message ?: e.javaClass.simpleName
            }

            mainHandler.post {
                progress.dismiss()
                if (!isAdded)
                    return@post
                if (error != null) {
                    showMessage(
                        getString(R.string.user_data_dir_error_title),
                        getString(R.string.user_data_dir_error_message, to.absolutePath, error)
                    )
                } else {
                    showMessage(
                        getString(R.string.user_data_dir_title),
                        getString(R.string.user_data_dir_changed_message, to.absolutePath, copied)
                    )
                }
            }
        }, "OpenMW-saves-folder").start()
    }

    private fun showMessage(title: String, message: String) {
        AlertDialog.Builder(activity)
            .setTitle(title)
            .setMessage(message)
            .setPositiveButton(android.R.string.ok, null)
            .show()
    }

    companion object {
        private const val TAG = "OpenMW-Storage"
    }
}
