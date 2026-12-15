# Optional voice subtitle synchronization (#22)

A language-independent port of KR15 native patch 0012. It is disabled
by default. To activate it, the Android launcher may set the environment
variable OPENMW_SYNC_VOICE_SUBTITLES to 1 before native engine startup.
The existing in-game subtitles option must also be enabled. Unset or
set the variable to 0 to preserve stock timing and the existing
dialogue/script message paths. Do not derive this option from UI locale.

Each queued or active utterance receives a nonzero ID. The caption follows
that utterance, not a stored reference to an actor. Stopped/replaced speech
expires its caption; a failed/missing sound uses the normal timed message.
The existing OpenAL stream-playing check considers paused streams active.
The existing dialogue window path remains a normal message. The original
three-message cap is retained for ordinary notifications, with a separate
cap of three for synchronized captions. No caption is automatically translated.
Explicit NPC dialogue markup uses the existing KeywordSearch display-name
parser rather than hardcoded replacements. Script Say strings are left intact.
The standard subtitle switch still controls whether subtitles are emitted.

No new mandatory setting, font, locale, game data or translation is installed.
The optional launcher control is left to the maintainer. The native option
is documented here so it can be offered identically to all locales.
The patch does not depend on the other localization PRs.

## Host tests

    python source/buildscripts/patches/openmw051-final/apply-android-voice-subtitles.py /path/to/disposable/openmw
    python source/tools/tests/run-voice-subtitle-tests.py /path/to/disposable/openmw

35 checks passed with the actual pinned KeywordSearch/Translation::Storage
and the voice subtitle helper (MinGW GCC 16.2, C++20). Tests cover opt-in,
utterance ID replacement/failure, timed and synchronized lifetimes,
independent capacity, plain captions and explicit link markup in English,
Korean, Japanese, Chinese, Russian, Polish and French. They use synthetic
data. The same 35 checks passed with the combined local Android patch
chain including the proposed UTF-8, Korean topic and video subtitle patches.
Exact-source application and idempotence passed on clean and combined
trees, including both orders relative to the topic patch.

These are host helper/parser and source-patching checks, not live audio
or GUI tests. Android compilation, actual queued/paused/stopped audio,
caption display, script execution, and crowded-screen behavior still need
device validation. When integrating the independent PRs, retain every
patcher command, required-file check and stale-source marker check.

Legacy Korean save migration and Korean-only spell-duration formatting
are deliberately outside this generic feature.
