#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string_view>

namespace AndroidContentEncoding
{
    inline unsigned char lowerAscii(unsigned char c)
    {
        return c >= 'A' && c <= 'Z' ? c + ('a' - 'A') : c;
    }

    inline bool equalFilename(std::string_view a, std::string_view b)
    {
        if (a.size() != b.size())
            return false;
        for (std::size_t i = 0; i < a.size(); ++i)
            if (lowerAscii(a[i]) != lowerAscii(b[i]))
                return false;
        return true;
    }

    // The launcher supplies LF-separated plugin basenames, not paths.
    // Use ASCII case-insensitive filename matching; leave saves untouched.
    inline bool isSelected(std::string_view filename, std::string_view selected)
    {
        const auto dot = filename.rfind('.');
        if (dot == std::string_view::npos)
            return false;
        const auto ext = filename.substr(dot);
        if (!equalFilename(ext, ".esm") && !equalFilename(ext, ".esp") && !equalFilename(ext, ".omwaddon"))
            return false;
        if (filename.find_first_of("/\\\r\n") != std::string_view::npos)
            return false;

        while (!selected.empty())
        {
            const auto end = selected.find('\n');
            if (equalFilename(filename, selected.substr(0, end)))
                return true;
            if (end == std::string_view::npos)
                break;
            selected.remove_prefix(end + 1);
        }
        return false;
    }

    // Validate Unicode scalar values without any language heuristic.
    inline bool isValidUtf8(std::string_view input)
    {
        for (std::size_t i = 0; i < input.size();)
        {
            const auto first = static_cast<unsigned char>(input[i]);
            if (first < 0x80)
            {
                ++i;
                continue;
            }

            std::size_t length;
            std::uint32_t codepoint, minimum;
            if (first >= 0xc2 && first <= 0xdf)
            {
                length = 2;
                codepoint = first & 0x1f;
                minimum = 0x80;
            }
            else if (first >= 0xe0 && first <= 0xef)
            {
                length = 3;
                codepoint = first & 0x0f;
                minimum = 0x800;
            }
            else if (first >= 0xf0 && first <= 0xf4)
            {
                length = 4;
                codepoint = first & 0x07;
                minimum = 0x10000;
            }
            else
                return false;

            if (length > input.size() - i)
                return false;
            for (std::size_t j = 1; j < length; ++j)
            {
                const auto next = static_cast<unsigned char>(input[i + j]);
                if ((next & 0xc0) != 0x80)
                    return false;
                codepoint = (codepoint << 6) | (next & 0x3f);
            }
            if (codepoint < minimum || codepoint > 0x10ffff || (codepoint >= 0xd800 && codepoint <= 0xdfff))
                return false;
            i += length;
        }
        return true;
    }

    struct DecodedString
    {
        std::string_view text;
        bool usedLegacyFallback;
    };

    // Never inspect strings in unselected files. In a selected file, valid
    // UTF-8 is authoritative. Some translation plugins retain individual
    // legacy-encoded record IDs or scripts; preserve the stock decoder for
    // malformed strings and let the caller log that compatibility fallback.
    // Without a legacy decoder, malformed selected text must be rejected.
    template <class Encoder>
    inline std::optional<DecodedString> decode(bool utf8, std::string_view raw, Encoder* legacy)
    {
        if (utf8 && isValidUtf8(raw))
            return DecodedString{ raw, false };
        if (legacy != nullptr)
            return DecodedString{ legacy->getUtf8(raw), utf8 };
        if (utf8)
            return std::nullopt;
        return DecodedString{ raw, false };
    }
}
