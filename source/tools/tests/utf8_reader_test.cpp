#include <components/esm3/esmreader.hpp>
#include <components/esm3/readerscache.hpp>

#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>

using namespace std::literals;

namespace
{
    void appendU32(std::string& data, std::uint32_t n)
    {
        for (unsigned int i = 0; i < 4; ++i)
            data.push_back(static_cast<char>((n >> (i * 8)) & 0xff));
    }

    std::string subrecord(std::string_view tag, std::string_view value)
    {
        std::string data(tag);
        appendU32(data, static_cast<std::uint32_t>(value.size()));
        data += value;
        return data;
    }

    std::string record(std::string_view tag, std::string_view value)
    {
        std::string data(tag);
        appendU32(data, static_cast<std::uint32_t>(value.size()));
        appendU32(data, 0);
        appendU32(data, 0);
        data += value;
        return data;
    }

    // Synthetic TES3 fixture, using the original fixed-size HEDR layout.
    void writePlugin(const std::filesystem::path& path, std::string_view text)
    {
        std::string hedr;
        appendU32(hedr, 0x3fa66666); // version 1.3
        appendU32(hedr, 0);
        hedr.append(32, '\0');
        hedr += text;
        hedr.resize(8 + 32 + 256, '\0');
        appendU32(hedr, 1);
        const auto data = record("TES3", subrecord("HEDR", hedr))
            + record("GMST", subrecord("NAME", "sEncodingTest\0"sv)
                + subrecord("STRV", std::string(text) + '\0'));
        std::ofstream out(path, std::ios::binary);
        out.write(data.data(), static_cast<std::streamsize>(data.size()));
        if (!out)
            throw std::runtime_error("Could not write synthetic fixture");
    }

    std::string readText(ESM::ESMReader& reader)
    {
        if (reader.getRecName() != "GMST")
            throw std::runtime_error("Expected synthetic GMST record");
        reader.getRecHeader();
        if (reader.getHNString("NAME") != "sEncodingTest")
            throw std::runtime_error("ASCII record ID changed");
        return reader.getHNString("STRV");
    }
}

int main(int argc, char** argv)
{
    if (argc != 2)
        return 2;
    const auto root = std::filesystem::path(argv[1]);
    int checks = 0, failures = 0;
    const auto check = [&](bool ok, const char* label) {
        ++checks;
        if (!ok)
        {
            ++failures;
            std::cerr << "FAIL: " << label << '\n';
        }
    };
    // The runner sets OPENMW_UTF8_CONTENT_FILES before starting this process:
    // Korean Translation.esp, Second Translation.omwaddon, and invalid.esp.
    const std::string utf8 = "\xec\x95\x88";
    const std::string mixedLegacy = "legacy\xfa";
    const auto master = root / "Morrowind.esm";
    const auto addon = root / "Korean Translation.esp";
    const auto second = root / "Second Translation.omwaddon";
    const auto invalid = root / "invalid.esp";
    writePlugin(master, utf8); // deliberately ambiguous raw legacy bytes
    writePlugin(addon, utf8);
    writePlugin(second, utf8);
    writePlugin(invalid, mixedLegacy);

    for (auto page : {ToUTF8::WINDOWS_1250, ToUTF8::WINDOWS_1251, ToUTF8::WINDOWS_1252})
    {
        ToUTF8::Utf8Encoder encoder(page);
        const std::string expectedLegacy(encoder.getUtf8(utf8));
        const std::string expectedFallback(encoder.getUtf8(mixedLegacy));
        ESM::ESMReader reader;
        reader.setEncoder(&encoder);

        reader.open(master);
        check(reader.getDesc() == expectedLegacy, "legacy TES3 header");
        const auto masterContext = reader.getContext();
        check(readText(reader) == expectedLegacy, "legacy record");

        reader.open(addon);
        check(reader.getDesc() == utf8, "selected UTF-8 TES3 header");
        const auto addonContext = reader.getContext();
        check(readText(reader) == utf8, "selected UTF-8 record");

        reader.restoreContext(masterContext);
        check(readText(reader) == expectedLegacy, "restore legacy context after selected file");
        reader.restoreContext(addonContext);
        check(readText(reader) == utf8, "restore UTF-8 context after legacy file");

        reader.open(second);
        check(readText(reader) == utf8, "second selected addon");
        reader.open(invalid);
        check(reader.getDesc() == expectedFallback, "malformed header compatibility fallback");
        check(readText(reader) == expectedFallback, "malformed record compatibility fallback");
        reader.open(master);
        check(readText(reader) == expectedLegacy, "legacy reader reused after fallback");

        ESM::ReadersCache cache(1);
        {
            const auto first = cache.get(0);
            first->setEncoder(&encoder);
            first->open(addon);
            check(readText(*first) == utf8, "cached selected file");
        }
        {
            const auto other = cache.get(1);
            other->setEncoder(&encoder);
            other->open(master);
            check(readText(*other) == expectedLegacy, "cached legacy file");
        }
        {
            const auto reopened = cache.get(0);
            check(readText(*reopened) == utf8, "evicted selected reader reopened correctly");
        }
        {
            const auto reopened = cache.get(1);
            check(readText(*reopened) == expectedLegacy, "evicted legacy reader reopened correctly");
        }
    }

    // With no legacy decoder, invalid selected content must fail rather than
    // returning ill-formed Unicode. An unselected raw save remains unchanged.
    ESM::ESMReader reader;
    reader.openRaw(std::make_unique<std::istringstream>(utf8), "test.omwsave");
    check(reader.getStringView(utf8.size()) == utf8, "raw save unchanged");
    bool rejected = false;
    try
    {
        reader.open(invalid);
    }
    catch (const std::runtime_error& err)
    {
        rejected = std::string_view(err.what()).find("Malformed UTF-8 string") != std::string_view::npos;
    }
    check(rejected, "malformed selected file without legacy decoder rejected");
    std::cout << checks << " ESMReader checks, " << failures << " failures\n";
    return failures == 0 ? 0 : 1;
}
