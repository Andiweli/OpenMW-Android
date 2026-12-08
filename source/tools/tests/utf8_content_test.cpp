#include "androidcontentencoding.hpp"
#include <components/toutf8/toutf8.hpp>

#include <cstdlib>
#include <iostream>
#include <string>
#include <string_view>

using namespace std::literals;

int main()
{
    int checks = 0;
    int failures = 0;
    const auto check = [&](bool ok, const char* label) {
        ++checks;
        if (!ok)
        {
            ++failures;
            std::cerr << "FAIL: " << label << '\n';
        }
    };
    using AndroidContentEncoding::decode;
    using AndroidContentEncoding::isSelected;
    using AndroidContentEncoding::isValidUtf8;
    const auto list = "Korean Translation.esp\nJapanese.omwaddon\nChinese.esm"sv;
    check(isSelected("korean translation.ESP", list), "ASCII case-insensitive filename");
    check(isSelected("Japanese.omwaddon", list), "omwaddon");
    check(isSelected("Chinese.esm", list), "esm");
    check(!isSelected("Morrowind.esm", list), "unselected master");
    check(!isSelected("Korean Translation.esp.backup", list), "exact extension");
    check(!isSelected("save.omwsave", "save.omwsave"), "save untouched");
    check(!isSelected("Morrowind.esm", ""), "empty list");
    check(!isSelected("Mod.esp", "OtherMod.esp"), "no substring matches");
    check(!isSelected("Data Files/Mod.esp", "Data Files/Mod.esp"), "basename only");
    check(isSelected("\xec\x95\x88.esp", "\xec\x95\x88.esp"), "UTF-8 filename");
    check(!isSelected("Mod.esp", " Mod.esp"), "whitespace significant");

    for (const auto text : { ""sv, "ASCII"sv, "\xec\x95\x88\xeb\x85\x95"sv, "\xe6\x97\xa5\xe6\x9c\xac\xe8\xaa\x9e"sv,
             "\xe4\xb8\xad\xe6\x96\x87"sv, "caf\xc3\xa9"sv, "\xf0\x9f\x98\x80"sv, "\xf4\x8f\xbf\xbf"sv })
    {
        check(isValidUtf8(text), "valid UTF-8");
        ToUTF8::Utf8Encoder enc(ToUTF8::WINDOWS_1252);
        const auto decoded = decode(true, text, &enc);
        check(decoded && decoded->text == text && !decoded->usedLegacyFallback, "selected content retains bytes");
    }
    for (const auto text : { "\x80"sv, "\xff"sv, "\xc0\xaf"sv, "\xc2"sv, "\xe0\x80\x80"sv,
             "\xed\xa0\x80"sv, "\xf0\x80\x80\x80"sv, "\xf4\x90\x80\x80"sv, "\xf5\x80\x80\x80"sv,
             "\xec\x95"sv, "\xec\x41\x88"sv, "\xec\x95\x88\xff"sv })
    {
        check(!isValidUtf8(text), "invalid UTF-8");
        ToUTF8::Utf8Encoder enc(ToUTF8::WINDOWS_1252);
        const std::string expected(enc.getUtf8(text));
        const auto got = decode(true, text, &enc);
        check(got && got->text == expected && got->usedLegacyFallback, "selected malformed text uses legacy fallback");
        check(!decode(true, text, static_cast<ToUTF8::Utf8Encoder*>(nullptr)),
            "selected malformed text without legacy encoder rejected");
    }
    struct LegacyCase
    {
        ToUTF8::FromType codepage;
        std::string_view bytes;
        std::string_view utf8;
    };
    const LegacyCase legacyCases[] = {
        {ToUTF8::WINDOWS_1250, "\xaf\xf3\xb3\xe6"sv, "\xc5\xbb\xc3\xb3\xc5\x82\xc4\x87"sv},
        {ToUTF8::WINDOWS_1251, "\xcf\xf0\xe8\xe2\xe5\xf2"sv, "\xd0\x9f\xd1\x80\xd0\xb8\xd0\xb2\xd0\xb5\xd1\x82"sv},
        {ToUTF8::WINDOWS_1252, "Gr\xfc\xdf" "e"sv, "Gr\xc3\xbc\xc3\x9f" "e"sv},
        // These legacy byte sequences are also valid UTF-8 Hangul.
        {ToUTF8::WINDOWS_1251, "\xec\x95\x88"sv, "\xd0\xbc\xe2\x80\xa2\xe2\x82\xac"sv},
        {ToUTF8::WINDOWS_1252, "\xec\x95\x88"sv, "\xc3\xac\xe2\x80\xa2\xcb\x86"sv}
    };
    for (const auto& c : legacyCases)
    {
        ToUTF8::Utf8Encoder enc(c.codepage);
        const auto decoded = decode(false, c.bytes, &enc);
        check(decoded && decoded->text == c.utf8 && !decoded->usedLegacyFallback, "legacy decoding matches expected Unicode");
        auto mixed = decode(isSelected("Korean Translation.esp", list), "\xec\x95\x88"sv, &enc);
        check(mixed && mixed->text == "\xec\x95\x88"sv && !mixed->usedLegacyFallback, "mixed content: selected addon");
        mixed = decode(isSelected("Morrowind.esm", list), c.bytes, &enc);
        check(mixed && mixed->text == c.utf8 && !mixed->usedLegacyFallback, "mixed content: legacy master unchanged");
    }
    for (auto page : {ToUTF8::WINDOWS_1250, ToUTF8::WINDOWS_1251, ToUTF8::WINDOWS_1252})
    {
        ToUTF8::Utf8Encoder baseline(page), patched(page);
        for (int i = 1; i < 256; ++i)
        {
            const std::string raw(1, static_cast<char>(i));
            const std::string expected(baseline.getUtf8(raw));
            const auto got = decode(false, raw, &patched);
            check(got && got->text == expected && !got->usedLegacyFallback, "unselected byte equals stock encoder");
        }
    }
    const auto save = decode(false, "save"sv, static_cast<ToUTF8::Utf8Encoder*>(nullptr));
    check(save && save->text == "save"sv && !save->usedLegacyFallback, "unencoded save path unchanged");
    // Representative malformed legacy bytes retained in otherwise UTF-8 KR15
    // identifiers/scripts (synthetic strings, no original game content).
    ToUTF8::Utf8Encoder legacy(ToUTF8::WINDOWS_1252);
    for (const auto text : {"legacy\xfa"sv, "legacy\x92"sv, "legacy\xef"sv})
    {
        const std::string expected(legacy.getUtf8(text));
        const auto got = decode(true, text, &legacy);
        check(got && got->text == expected && got->usedLegacyFallback, "mixed-encoding addon compatibility");
        const auto utf8 = decode(true, "\xec\x95\x88"sv, &legacy);
        check(utf8 && utf8->text == "\xec\x95\x88"sv && !utf8->usedLegacyFallback,
            "following UTF-8 string unaffected by fallback");
    }
    std::cout << checks << " checks, " << failures << " failures\n";
    return failures ? EXIT_FAILURE : EXIT_SUCCESS;
}
