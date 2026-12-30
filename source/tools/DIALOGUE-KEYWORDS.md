# Dialogue topics in translations (#39, #40, #42, #43)

OpenMW finds dialogue topics by looking for their names in the text. That works
well for English. These options help translations; they are under Game settings
> Advanced > Language and are off by default.

| Launcher | Environment variable | What it does |
|---|---|---|
| (always on) | - | Upper and lower case are the same for accented, Greek and Cyrillic letters, too: `Última` = `última` |
| Topics as whole words | `OPENMW_DIALOGUE_WHOLE_WORDS=1` | The word must end where the topic ends: `guarda` is not found in `guardar` |
| Word forms from .top files | `OPENMW_DIALOGUE_WORD_FORMS=1` | A topic is also found in the forms listed for it |
| Topics inside topics | `OPENMW_DIALOGUE_INNER_TOPICS=1` | A longer topic also teaches the topics inside it |

Topic IDs, scripts, quests and saved games do not change. Explicit links
(`@topic#`) and the rules for Korean topics (`KOREAN-TOPICS.md`) stay as they are.

## Whole words

- A letter, digit or combining accent right after the topic means that the word
  goes on. This covers Latin, Greek and Cyrillic. An apostrophe or a hyphen ends
  the word, as in `nord's`.
- A shorter topic at the same place is still found.
- Endings no longer match by themselves: with this option the topic `Nord` is
  not found in `Nords` or `Nórdica`. List such forms in a `.top` file.

## Word forms

`<plugin name>.top` lies next to the plugin, for example `Morrowind_pt.top` for
`Morrowind_pt.esp`. OpenMW already reads this file for explicit links. Each line
is a form, a tab and the ID of the topic:

    Nórdico	Nord
    Nórdica	Nord
    Nórdicos	Nord
    Ingressar na Guilda dos Magos	Join the Mages Guild
    Entrar para a Guilda dos Magos	Join the Mages Guild

- With the option the forms work in normal text, without `@...#`: topics are
  learned from them, they are links, and they are links in the journal.
- Upper and lower case do not matter, neither in the form nor in the topic ID.
- A form for a topic that does not exist does nothing.
- Topics come first: a form that is itself the name of a topic stays with that
  topic.
- The file uses the character set of the game (Latin, Cyrillic, Central and
  Eastern European), or UTF-8 if it starts with a byte order mark.
- Other OpenMW versions use the file only for explicit links.

## Topics inside topics

In "Quer ingressar na Guilda dos Magos?" the longest topic is the link. With the
option the player also learns the topic `Guilda dos Magos`, provided that the
person has something to say about it.

- The inner topic must be a word of its own, or end together with the longer
  topic: `guarda` does not teach the topic `guar`.
- There are no overlapping links.

## Two topics with the same letters

If two topics differ only in the case of an accented letter (`Última` and
`última`), each one keeps its exact spelling. Any other spelling belongs to the
topic that comes first.

Letters whose other form has a different length in UTF-8, such as the Turkish
`İ`, are compared as they are.

## Host tests

    python tools/tests/run-dialogue-keywords-tests.py /path/to/patched/openmw --before /path/to/old/openmw

`--before` is an engine tree without `apply-android-dialogue-keywords.py`. The
test then compares about 380,000 matches in random texts: without options and
accented capitals they must be the same as before.
