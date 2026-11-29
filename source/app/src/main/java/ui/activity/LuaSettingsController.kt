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

package ui.activity

import android.content.Context
import android.util.Log
import java.io.File
import java.io.IOException

/**
 * Launcher settings that OpenMW 0.51 keeps in Lua settings storage instead of
 * settings.cfg, such as "Toggle sneak" (Settings > Scripts > OpenMW Controls).
 * A small menu script, written on every start, stores the launcher's values there.
 *
 * Like the Handheld mode scripts, the content file is always listed in openmw.cfg.
 */
object LuaSettingsController {
    private const val TAG = "LuaSettingsController"
    const val CONTENT_FILE = "launcher-settings.omwscripts"
    private const val SCRIPT = "scripts/launcher/settings.lua"

    /** @return the folder to add as data= directory, or null if it could not be written */
    fun install(context: Context, toggleSneak: Boolean): File? {
        val root = File(context.filesDir, "launcher-settings")
        return try {
            val script = File(root, SCRIPT)
            script.parentFile?.let { if (!it.isDirectory && !it.mkdirs()) throw IOException("Could not create $it") }
            script.writeText("""
                -- Written by the OpenMW-Android launcher on every start; change these in the launcher.
                local storage = require('openmw.storage')
                storage.playerSection('SettingsOMWControls'):set('toggleSneak', $toggleSneak)
                return {}
            """.trimIndent() + "\n")
            File(root, CONTENT_FILE).writeText("MENU: $SCRIPT\n")
            root
        } catch (e: IOException) {
            Log.e(TAG, "Could not write the launcher settings script", e)
            null
        }
    }
}
