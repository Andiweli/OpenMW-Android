# Optional Korean OpenMW UI resources (#22)

The \`korean-ui\` Android asset directory is a resource-only VFS overlay. It contains the eight requested OpenMW 0.51.0 localization contexts, the unmodified Galmuri11 2.404 font under SIL OFL 1.1, the license, and two MyGUI font definitions. It contains no game records, translation plugin, Bethesda data, or engine code.

## Launcher integration contract

Keep this directory opt-in; do not overlay the font definitions globally. When Korean game UI is selected, copy the \`korean-ui\` asset directory to a dedicated app-private data directory and append its absolute path as a \`data=\` entry in the generated \`openmw.cfg\`. The normal game data paths remain intact. Use the existing TrueType font path (omit bitmap \`Fonts_Font_*\` overrides imported from Morrowind.ini) so \`MysticCards.omwfont\` is selected. The overlay also supplies \`DejaVuLGCSansMono.omwfont\` because the stock engine loads this name for its console/debug font. Preserve the stock Daedric \`DemonicLetters\` definition. Set \`[General] preferred locales = ko, en\` when Korean game UI is selected; preserve other locale preferences otherwise. When Korean UI is disabled, omit the overlay data path rather than changing the global fonts or existing code pages. No plugin or load-order entry is needed for this directory. A user-provided font-size overlay must not replace these definitions with the original Latin-only definitions; apply scaling to the selected definitions if the existing font-size override is used.

This PR packages the resources only; activation and locale/UTF-8 selection are separate integration work. Existing KR translation data can still be loaded as an independent addon. The asset directory is kept outside the generated and ignored runtime assets in the same way as handheld/cheats assets.

## Memory and licensing

Galmuri11.ttf is the original 5,376,428-byte font, already used by the KR15 translation pack. Its two definitions cover 11,743 codepoints each, including all 11,172 precomposed Hangul syllables and 94 compatibility jamo. Other locales do not need to load either of these definitions. Font atlas memory at different resolutions is not measured yet; avoid enabling them by default for other locales. The font is not relicensed under the engine license. See \`korean-ui/fonts/Galmuri11-OFL-1.1.md\`.

Validation against pinned OpenMW 0.51.0 (\`f4bec41444214a7903bebd178389ca22ca13f646\`): all 456 localization keys match English; ICU argument names/counts match, YAML has no duplicate keys, and every codepoint requested in the font definitions exists in the font cmap. These are static asset checks, not an Android build or runtime memory/visual test.
