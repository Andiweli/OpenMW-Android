# Male and female faction rank names (#30)

Morrowind stores one name per faction rank, so a translation has to use the
same word for men and women. With this patch the parts that differ can be
written as `{male|female}`:

| Name in the plugin | Man | Woman |
|---|---|---|
| `Irm{ão\|ã} da Casa` | Irmão da Casa | Irmã da Casa |
| `{Senhor\|Senhora}` | Senhor | Senhora |
| `Primo{\|na}` | Primo | Primona |

(In the plugin the bar is a plain `|` without a backslash.)

- Several markers in one name are allowed, and one side may be empty.
- The player's sex is used in the statistics window (rank and next rank) and for
  `%PCRank` and `%NextPCRank` in dialogue. `%Rank` uses the speaker's sex. The
  owner rank in the extended tooltip (`tfh` in the console) shows the male form.
- Names without a marker do not change. Braces without exactly one bar and
  OpenMW tags such as `#{sRank}` stay as they are.
- Lua scripts read the name as it is in the plugin, with the markers.

Limits:

- This is an extension of the Android version. The original game and other
  OpenMW versions show the markers as plain text, so a translation should offer
  such a plugin as an extra file.
- The original file format has 32 bytes for a rank name. OpenMW reads longer
  names, but some editors cut them off.

## Host tests

    python tools/tests/run-gender-markers-tests.py /path/to/patched/openmw
