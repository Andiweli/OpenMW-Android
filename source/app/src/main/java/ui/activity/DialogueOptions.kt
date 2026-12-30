package ui.activity

import android.content.SharedPreferences

/**
 * How the engine finds dialogue topics in translated texts (issues #39, #42, #43),
 * Game settings > Advanced > Language. The engine reads the options from
 * environment variables, see tools/DIALOGUE-KEYWORDS.md.
 */
object DialogueOptions {
    private val OPTIONS = mapOf(
        "OPENMW_DIALOGUE_WHOLE_WORDS" to "pref_dialogue_whole_words",
        "OPENMW_DIALOGUE_WORD_FORMS" to "pref_dialogue_word_forms",
        "OPENMW_DIALOGUE_INNER_TOPICS" to "pref_dialogue_inner_topics"
    )

    /** Environment variable -> "1" or "0". */
    fun environment(prefs: SharedPreferences): Map<String, String> =
        OPTIONS.mapValues { (_, pref) -> if (prefs.getBoolean(pref, false)) "1" else "0" }
}
