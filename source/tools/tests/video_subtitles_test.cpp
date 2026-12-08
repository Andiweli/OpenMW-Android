#include "apps/openmw/mwgui/videosubtitles.hpp"
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>

using namespace MWGui::VideoSubtitles;
int checks = 0;
void check(bool condition, const char* label)
{
    if (!condition)
        throw std::runtime_error(label);
    ++checks;
}

int main(int argc, char** argv)
{
    check(parseTime(" 00:00:01,500 ") == 1.5, "comma milliseconds");
    check(parseTime("01:02:03.250") == 3723.25, "dot milliseconds");
    for (const auto* bad : {"", ":00:00,000", "-1:00:00,000", "00:60:00,000", "00:00:60,000",
                            "00:00:00,00", "00:00:00,1000", "00:00:00,000x", "999999999999:00:00,000"})
        check(!parseTime(bad), "invalid timestamp");
    std::istringstream stream(
        "\xef\xbb\xbf" "1\r\n00:00:01,000 --> 00:00:02,000\r\n"
        "\xed\x95\x9c\xea\xb8\x80\r\nSecond line\r\n \r\n"
        "2\n00:00:03,000 --> 00:00:02,000\nReversed\n\n"
        "3\n00:00:04,000 --> 00:00:05,000\n\xff\n\n"
        "4\n00:00:06,000 --> 00:00:07,000\n\xc0\xaf\n\n"
        "00:00:08,000 --> 00:00:09,000\nLast");
    const auto cues = readSrt(stream);
    check(cues.size() == 2, "malformed blocks skipped");
    check(cues[0].mText == "\xed\x95\x9c\xea\xb8\x80\nSecond line", "UTF-8 multiline");
    check(captionAt(cues, 0.999).empty(), "before first cue");
    check(captionAt(cues, 1) == cues[0].mText, "inclusive start");
    check(captionAt(cues, 1.999) == cues[0].mText, "inside first cue");
    check(captionAt(cues, 2).empty(), "exclusive end");
    check(captionAt(cues, 5).empty(), "gap");
    check(captionAt(cues, 8) == "Last", "final cue without newline or index");
    check(captionAt(cues, 9).empty(), "after last cue");
    check(!validUtf8("\xed\xa0\x80"), "surrogate");
    check(!validUtf8("\xf4\x90\x80\x80"), "out-of-range scalar");
    check(!validUtf8("\xe2\x82"), "truncated UTF-8");
    check(!validUtf8(std::string_view("a\0b", 3)), "embedded NUL");
    check(validUtf8("\xf0\x9f\x98\x80"), "four-byte UTF-8");
    std::istringstream empty;
    check(readSrt(empty).empty(), "empty stream");
    std::istringstream malformed("bad\n00:00:01,000 --> 00:00:02,000\nx\n\n");
    check(readSrt(malformed).empty(), "invalid index");
    std::cout << "PASS: " << checks << " synthetic checks\n";
    for (int i = 1; i < argc; ++i)
    {
        std::ifstream input(argv[i], std::ios::binary);
        if (!input)
            throw std::runtime_error("cannot open SRT");
        const auto parsed = readSrt(input);
        for (const auto& cue : parsed)
            check(captionAt(parsed, cue.mStart).size() > 0, "cue is reachable");
        std::cout << "SRT " << parsed.size() << "\n";
    }
}
