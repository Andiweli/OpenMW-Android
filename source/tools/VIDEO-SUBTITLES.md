# Optional UTF-8 SRT video subtitles (OpenMW 0.51)

Ports the KR15 video subtitle patch independently of the Korean locale and
content-decoding changes. When a video has a sibling .srt in the virtual
filesystem, the widget renders its captions using the active GUI font and
the video player's current playback time. No SRT means no subtitle widgets
are allocated for that video. Captions are cleared at playback start,
stop, completion, and between cues. The user can omit the SRT files.

The parser accepts UTF-8, an optional BOM, CRLF/LF, numbered or unnumbered
cues, comma/dot milliseconds and multiline captions. Malformed ranges,
empty blocks, invalid UTF-8 and NUL-containing captions are skipped.
Overlapping cues use the first matching cue. Start is inclusive and end
exclusive. This is plain-text SRT support, not a general subtitle styling
or language-selection system.

## Validation

Apply the patch to a disposable pinned OpenMW 0.51 checkout and compile
the actual parser header:

    python3 source/buildscripts/patches/openmw051-final/apply-android-video-subtitles.py /path/to/openmw
    g++ -std=c++20 -Wall -Wextra -Werror -I /path/to/openmw source/tools/tests/video_subtitles_test.cpp -o video_subtitles_test
    ./video_subtitles_test

Optional positional SRT paths exercise the same parser on local data.
27 synthetic checks passed. All 10 KR15 SRT files (73 cues) were read
successfully, with cue counts independently checked against timestamps.
No game data is included in this pull request. Source patch application
and idempotence were verified on clean pinned source and the local
combined Android + per-content UTF-8 + Korean topic patch chain.
The Windows runtime preparation script also completed.

The full Android native build, GUI rendering, actual video playback and
pause/resume synchronization are not yet verified for this port.
This change does not alter spoken dialogue/message timing, save migration
or font assets. Hangul captions require a compatible active font.
If merging other independent patch-chain PRs, retain each patch command,
required-file check and stale-source marker check.
