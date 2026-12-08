# Korean dialogue topics and journal index (#22)

This patch ports the existing KR15 topic support to the pinned OpenMW
0.51.0 source (f4bec41444214a7903bebd178389ca22ca13f646). It does not
require any modifications to the translation plugins or their existing
sidecar files.

## Included

- Korean particles, honorifics, noun/predicate endings and compound-word
  boundaries from KR15 patches 0001, 0008, 0009, 0011, 0014-0016.
  The extra start-boundary rule is narrowed to Hangul syllables, not all
  three- and four-byte UTF-8 characters. Additional overlapping matches
  are retained only for Korean topic discovery, while the normal display
  path and non-Korean discovery keep the stock longest-match resolution.
  Explicit work-topic markup is preserved visually; known ambiguous
  Korean work-topic tags do not unlock unrelated topics.
- Explicit UTF-8 BOM support for translation sidecars (0002); unmarked
  files retain the configured legacy decoder.
- Optional journal aliases (.jrn), regional topic aliases, display-only
  captions (.dsp), stable original topic IDs for list selection, and Korean
  journal initial groups (0006, 0007, 0017-0019). Regional canonical aliases
  are restricted to ASCII source IDs mapped to Hangul targets. Discovery
  prefers the canonical topic only when it is available from the actor.
  Non-Korean MRK entries remain search keywords, not new display captions.
- The journal uses the 14 Hangul initial groups, A-Z, and an other-script
  group only when Korean topic captions are present. The original Latin
  and Cyrillic index paths remain available.

The Korean game translation is still supplied separately. This patch does not
include or modify any translation addon or Bethesda game data. It does not
change the global encoding setting or depend on the proposed UTF-8 PR #24.
The independent PRs touch the same build-chain declarations; append both
patchers and retain both stale-source marker checks when merging.

## Validation

The host harness compiles the actual KeywordSearch, Translation::Storage,
Files::Collections and ToUTF8 sources (GCC/MinGW C++20). It also exercises
the Korean initial-index helper. Use an untouched pinned source tree and
a disposable copy to run it:

```sh
python source/buildscripts/patches/openmw051-final/apply-android-korean-topics.py /path/to/patched-copy
python source/tools/tests/run-korean-topic-tests.py /path/to/stock /path/to/patched-copy
```

Results: 34 stock checks and 115 patched checks, all passed. Tests cover
English/French/Polish/Russian discovery, Japanese/Chinese/emoji boundary
regressions, explicit links, Korean particles and false positives,
overlapping topic discovery, all three legacy code pages, BOM sidecars,
regional aliases/captions, and grouping all 11,172 precomposed Hangul
syllables. The patch was applied twice with identical hashes on both
clean source and the existing Android native patch chain plus #24.

The GUI call sites and journal/controller integration have been ported
from KR15; a full Android build and in-game visual/quest/save validation
are still required. Old legacy Korean glyph-component save migration
(0004/0010), historical journal text/markup repair (part of 0011), video
and voice subtitle changes (0005/0012 and subtitle portion of 0018), and
Korean spell-duration formatting (0013) are deliberately outside this PR.
