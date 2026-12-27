// Host test for {male|female} in faction rank names (issue #30).
// Uses the real header from a patched OpenMW source tree.
#include "components/misc/gendermarkers.hpp"

#include <cstdio>
#include <string>

static int failures = 0;
static int checks = 0;

static void check(const std::string& text, const std::string& male, const std::string& female)
{
    for (const bool isMale : { true, false })
    {
        ++checks;
        const std::string& expected = isMale ? male : female;
        const std::string actual = Misc::resolveGenderMarkers(text, isMale);
        if (actual != expected)
        {
            ++failures;
            std::printf("FAIL: '%s' (%s) gives '%s', expected '%s'\n", text.c_str(), isMale ? "male" : "female",
                actual.c_str(), expected.c_str());
        }
    }
}

static void unchanged(const std::string& text)
{
    check(text, text, text);
}

int main()
{
    check("Irm{ão|ã} da Casa", "Irmão da Casa", "Irmã da Casa");
    check("{Senhor|Senhora} da Casa", "Senhor da Casa", "Senhora da Casa");
    check("Primo{|na}", "Primo", "Primona");
    check("Mestr{e|a} {Mago|Maga}", "Mestre Mago", "Mestra Maga");
    check("{a|b}{c|d}", "ac", "bd");
    check("{Герой|Героиня}", "Герой", "Героиня");
    check("{x{a|b}", "{xa", "{xb");
    check("{x} {a|b}", "{x} a", "{x} b");
    check("#{sRank} {a|b}", "#{sRank} a", "#{sRank} b");

    unchanged("");
    unchanged("Hireling");
    unchanged("Irmão");
    unchanged("혈족");
    unchanged("a|b");
    unchanged("{a}");
    unchanged("{}");
    unchanged("{a|b|c}");
    unchanged("#{a|b}");
    unchanged("{a|b");
    unchanged("a|b}");
    unchanged("}{");
    unchanged("{");
    unchanged(std::string("\xc0{\xff|", 4));

    // Every string of up to 7 of these characters: no crash, and the same text if there is no bar or brace.
    const char letters[] = "a{|}#";
    long combinations = 0;
    for (int length = 1; length <= 7; ++length)
    {
        long total = 1;
        for (int i = 0; i < length; ++i)
            total *= 5;
        for (long n = 0; n < total; ++n)
        {
            std::string text;
            for (long i = 0, rest = n; i < length; ++i, rest /= 5)
                text += letters[rest % 5];
            const std::string male = Misc::resolveGenderMarkers(text, true);
            const std::string female = Misc::resolveGenderMarkers(text, false);
            const bool plain = text.find('{') == std::string::npos || text.find('|') == std::string::npos
                || text.find('}') == std::string::npos;
            if (male.size() > text.size() || female.size() > text.size()
                || (plain && (male != text || female != text)))
            {
                ++failures;
                std::printf("FAIL: '%s'\n", text.c_str());
            }
            ++combinations;
        }
    }

    std::printf("%d checks and %ld generated texts, %d failures\n", checks, combinations, failures);
    return failures != 0;
}
