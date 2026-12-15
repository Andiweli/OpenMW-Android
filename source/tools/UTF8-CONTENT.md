# Opt-in UTF-8 content decoding (issue #22)

## Launcher interface

Before starting the native engine, set the environment variable
OPENMW_UTF8_CONTENT_FILES to the selected plugin basenames separated by LF.
For example, Kotlin can use:

```kotlin
Os.setenv("OPENMW_UTF8_CONTENT_FILES", selectedNames.joinToString("\n"), true)
```

The launcher can provide a multiple-selection or select-all-in-directory action,
then pass the resulting **individual enabled plugin basenames**. Do not select
all files based on the UI locale. Clear the variable (set it to an empty string)
when no plugins are selected. Keep the value stable during an engine session.

- Example value: Korean Translation.esp\nTR_Translation.omwaddon
  (an actual LF separates the filenames).
- The selected names must be the filenames as resolved by OpenMW, not absolute
  paths or display labels. Matching is ASCII case-insensitive; non-ASCII
  filename bytes and whitespace are significant. Do not include CR/LF in names.
- Only .esm, .esp and .omwaddon are eligible. Save files and other file types
  retain their original behavior.
- Keep the global encoding option set to the original game's code page.
- The launcher setting and bulk selection UI are intentionally not part of this
  native patch; the maintainer can implement them using this interface.
- No header tags, sidecar files or modifications to existing translation
  plugins are necessary to opt in.

## Decoder policy

Unselected files use the original decoder without inspecting their bytes.
Selected files pass through well-formed UTF-8 strings, regardless of language.
The selected state is recomputed on every open, including reader-cache reopens
and cross-file context restoration.

For compatibility with existing translations that retain a few legacy-encoded
record IDs or scripts, malformed strings in selected files use the configured
legacy decoder if available. The engine emits a warning on the first fallback
per open. Without a legacy decoder, malformed selected content fails with
the file/record context instead of returning malformed UTF-8.

This fallback is intentional and is proposed for review. An existing KR15
translation ESP had 4 non-UTF-8 strings among 238,057 inspected textual
subrecords (two NPC IDs, one spell ID and one dialogue result script).
Strict rejection would prevent those existing records from loading.
No user game or translation data is included in this PR.

This is not a guarantee that an arbitrarily mixed-encoding plugin will work.
A legacy byte sequence that is also valid UTF-8 remains ambiguous within an
explicitly selected plugin. A single string that combines UTF-8 and invalid
legacy bytes is decoded as a whole by the legacy decoder. Mixed data should
still be audited. No automatic Hangul detection or global code-page change
is performed.

## Host regression tests

Use a disposable source checkout at the pinned OpenMW 0.51 commit
f4bec41444214a7903bebd178389ca22ca13f646. The runner applies the patch
idempotently and compiles the actual OpenMW ToUTF8 implementation:

```sh
python source/tools/tests/run-utf8-content-tests.py /path/to/openmw
```

With configured OpenSceneGraph headers (including osg/Config), also run the
actual ESMReader and ReadersCache integration test:

```sh
python source/tools/tests/run-utf8-content-tests.py /path/to/openmw --osg-include /path/to/osg/include
```

Tested on a Windows host with MinGW GCC 16.2.0, C++20, pinned OpenMW source,
and configured headers from the Android project's pinned OSG revision.
850 decoder/selection checks and 44 ESMReader integration checks passed.
The latter uses synthetic TES3/GMST fixtures, tests three code pages,
header decoding, multiple selected addons, malformed-string fallback,
reader reuse, cross-file restoreContext, and ReadersCache eviction/reopen.
Patch idempotence, the complete existing native source patch chain, and
the Windows runtime preparation script were checked. A full Android NDK
build, launcher integration, real game load, all translation addons, and
in-game rendering remain to be verified.
