#!/usr/bin/env python3
"""Opt-in per-content-file UTF-8 decoding for OpenMW Android 0.51."""
from pathlib import Path
import sys

MARKER = "OPENMW_ANDROID_051_UTF8_CONTENT"


def replace_once(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {count}")
    return text.replace(old, new, 1)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply-android-utf8-content.py <openmw-source-dir>")
    root = Path(sys.argv[1])
    cpp = root / "components/esm3/esmreader.cpp"
    hpp = root / "components/esm3/esmreader.hpp"
    helper = root / "components/esm3/androidcontentencoding.hpp"
    helper_source = Path(__file__).with_name("androidcontentencoding.hpp").read_bytes()
    c = cpp.read_text(encoding="utf-8")
    h = hpp.read_text(encoding="utf-8")
    if MARKER in c or MARKER in h or helper.exists():
        if MARKER in c and MARKER in h and helper.is_file() and helper.read_bytes() == helper_source:
            print("Per-content UTF-8 patch is already applied.")
            return
        raise SystemExit("Partial or conflicting per-content UTF-8 patch; use a clean source tree.")

    c = replace_once(c, '#include "esmreader.hpp"\n',
        '#include "esmreader.hpp"\n\n#include "androidcontentencoding.hpp"\n', str(cpp))
    c = replace_once(c, '#include <components/esm3/cellid.hpp>\n',
        '#include <components/debug/debuglog.hpp>\n#include <components/esm3/cellid.hpp>\n', str(cpp))
    c = replace_once(c, '#include <filesystem>\n',
        '#include <cstdlib>\n#include <filesystem>\n', str(cpp))
    c = replace_once(c, '        mCtx.filename.clear();\n',
        '        mCtx.filename.clear();\n        mReadUtf8Content = false;\n        mWarnedMalformedUtf8 = false;\n', str(cpp))
    c = replace_once(c, '        mCtx.filename = name;\n',
        '''        mCtx.filename = name;
        // OPENMW_ANDROID_051_UTF8_CONTENT
        // Set before engine startup; recompute on every open, including
        // ReadersCache reopen and restoreContext.
        if (const char* selected = std::getenv("OPENMW_UTF8_CONTENT_FILES"); selected && *selected)
            mReadUtf8Content = AndroidContentEncoding::isSelected(
                Files::pathToUnicodeString(name.filename()), selected);
''', str(cpp))
    c = replace_once(c,
        '''        // Convert to UTF8 and return
        if (mEncoder != nullptr)
            return mEncoder->getUtf8(std::string_view(ptr, size));

        return std::string_view(ptr, size);
''',
        '''        const auto decoded = AndroidContentEncoding::decode(
            mReadUtf8Content, std::string_view(ptr, size), mEncoder);
        if (!decoded)
            fail("Malformed UTF-8 string in explicitly UTF-8 content file");
        if (decoded->usedLegacyFallback && !mWarnedMalformedUtf8)
        {
            Log(Debug::Warning) << "Invalid UTF-8 in opted-in content file "
                                << mCtx.filename << "; using the configured legacy encoding for this string."
                                << " Check the plugin for mixed encodings.";
            mWarnedMalformedUtf8 = true;
        }
        return decoded->text;
''', str(cpp))
    h = replace_once(h, '        ToUTF8::Utf8Encoder* mEncoder;\n',
        '''        ToUTF8::Utf8Encoder* mEncoder;
        // OPENMW_ANDROID_051_UTF8_CONTENT
        bool mReadUtf8Content = false;
        bool mWarnedMalformedUtf8 = false;
''', str(hpp))

    # Validate all anchors before changing any file.
    cpp.write_text(c, encoding="utf-8", newline="\n")
    hpp.write_text(h, encoding="utf-8", newline="\n")
    helper.write_bytes(helper_source)
    print("Applied opt-in per-content-file UTF-8 decoding.")


if __name__ == "__main__":
    main()
