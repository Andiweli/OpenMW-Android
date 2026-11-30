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

package ui.controls

import android.content.SharedPreferences
import android.view.KeyEvent
import com.libopenmw.openmw.R
import org.json.JSONArray
import org.json.JSONObject

/**
 * On-screen buttons the player adds in the layout editor. Each one holds a
 * keyboard key down while it is touched (press = key down, release = key up),
 * for mods and Lua scripts with their own hotkeys. Position, size and opacity
 * are stored like those of the built-in buttons, under the button's id.
 */
object CustomKeys {
    private const val PREF = "osc_custom_keys"

    data class CustomKey(
        val id: String,
        val keyCode: Int,
        /** Shown on the button when no icon is chosen. */
        val label: String,
        /** One of [ICONS], or "" for the label. */
        val icon: String,
        /** Also shown while a menu is open, e.g. to bind the key in a mod's settings. */
        val menus: Boolean = false
    )

    /** The keys offered in the editor, with the name shown for them. */
    val KEYS: List<Pair<Int, String>> by lazy {
        val keys = ArrayList<Pair<Int, String>>()
        for (c in 'A'..'Z')
            keys += (KeyEvent.KEYCODE_A + (c - 'A')) to c.toString()
        for (d in 0..9)
            keys += (KeyEvent.KEYCODE_0 + d) to d.toString()
        for (f in 1..12)
            keys += (KeyEvent.KEYCODE_F1 + f - 1) to "F$f"
        keys += listOf(
            KeyEvent.KEYCODE_SPACE to "Space",
            KeyEvent.KEYCODE_ENTER to "Enter",
            KeyEvent.KEYCODE_TAB to "Tab",
            KeyEvent.KEYCODE_ESCAPE to "Esc",
            KeyEvent.KEYCODE_DEL to "Backspace",
            KeyEvent.KEYCODE_FORWARD_DEL to "Delete",
            KeyEvent.KEYCODE_INSERT to "Insert",
            KeyEvent.KEYCODE_MOVE_HOME to "Home",
            KeyEvent.KEYCODE_MOVE_END to "End",
            KeyEvent.KEYCODE_PAGE_UP to "Page Up",
            KeyEvent.KEYCODE_PAGE_DOWN to "Page Down",
            KeyEvent.KEYCODE_DPAD_UP to "↑",
            KeyEvent.KEYCODE_DPAD_DOWN to "↓",
            KeyEvent.KEYCODE_DPAD_LEFT to "←",
            KeyEvent.KEYCODE_DPAD_RIGHT to "→",
            KeyEvent.KEYCODE_SHIFT_LEFT to "Shift",
            KeyEvent.KEYCODE_CTRL_LEFT to "Ctrl",
            KeyEvent.KEYCODE_ALT_LEFT to "Alt",
            KeyEvent.KEYCODE_MINUS to "-",
            KeyEvent.KEYCODE_EQUALS to "=",
            KeyEvent.KEYCODE_LEFT_BRACKET to "[",
            KeyEvent.KEYCODE_RIGHT_BRACKET to "]",
            KeyEvent.KEYCODE_SEMICOLON to ";",
            KeyEvent.KEYCODE_APOSTROPHE to "'",
            KeyEvent.KEYCODE_GRAVE to "`",
            KeyEvent.KEYCODE_BACKSLASH to "\\",
            KeyEvent.KEYCODE_COMMA to ",",
            KeyEvent.KEYCODE_PERIOD to ".",
            KeyEvent.KEYCODE_SLASH to "/"
        )
        for (d in 0..9)
            keys += (KeyEvent.KEYCODE_NUMPAD_0 + d) to "Num $d"
        keys
    }

    /** The built-in button icons a custom button can use, by name. */
    val ICONS: List<Pair<String, Int>> = listOf(
        "attack" to R.drawable.attack,
        "use" to R.drawable.use,
        "jump" to R.drawable.jump,
        "sneak" to R.drawable.sneak,
        "toggle_weapon" to R.drawable.toggle_weapon,
        "toggle_magic" to R.drawable.toggle_magic,
        "inventory" to R.drawable.inventory,
        "journal" to R.drawable.journal,
        "wait" to R.drawable.wait,
        "save" to R.drawable.save,
        "third_person" to R.drawable.third_person,
        "pause" to R.drawable.pause,
        "keyboard" to R.drawable.keyboard,
        "mouse" to R.drawable.mouse
    )

    fun keyName(keyCode: Int): String =
        KEYS.firstOrNull { it.first == keyCode }?.second ?: keyCode.toString()

    fun iconRes(icon: String): Int? = ICONS.firstOrNull { it.first == icon }?.second

    fun load(prefs: SharedPreferences): List<CustomKey> {
        val text = prefs.getString(PREF, null) ?: return emptyList()
        return try {
            val array = JSONArray(text)
            (0 until array.length()).mapNotNull { index ->
                val item = array.optJSONObject(index) ?: return@mapNotNull null
                val id = item.optString("id")
                val keyCode = item.optInt("key", -1)
                if (id.isEmpty() || keyCode < 0)
                    null
                else
                    CustomKey(id, keyCode, item.optString("label"), item.optString("icon"), item.optBoolean("menus", false))
            }
        } catch (e: Exception) {
            emptyList()
        }
    }

    fun save(prefs: SharedPreferences, keys: List<CustomKey>) {
        val array = JSONArray()
        keys.forEach {
            array.put(JSONObject()
                .put("id", it.id)
                .put("key", it.keyCode)
                .put("label", it.label)
                .put("icon", it.icon)
                .put("menus", it.menus))
        }
        prefs.edit().putString(PREF, array.toString()).apply()
    }

    /** A new id that no stored button uses yet. */
    fun newId(prefs: SharedPreferences): String {
        val used = load(prefs).map { it.id }.toSet()
        var n = 1
        while ("custom$n" in used)
            n++
        return "custom$n"
    }
}
