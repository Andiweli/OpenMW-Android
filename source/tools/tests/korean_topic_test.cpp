#include <apps/openmw/mwdialogue/keywordsearch.hpp>
#include <components/translation/translation.hpp>
#ifdef KOREAN_PORT
#include <apps/openmw/mwgui/journalindex.hpp>
#include <components/translation/koreantext.hpp>
#endif

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <string_view>
#include <vector>

using namespace std::literals;
using MWDialogue::KeywordSearch;

int main(int argc, char** argv)
{
    if (argc != 2)
        return 2;
    int checks = 0, failures = 0;
    const auto check = [&](bool ok, std::string_view label) {
        ++checks;
        if (!ok)
        {
            ++failures;
            std::cerr << "FAIL: " << label << '\n';
        }
    };
    Translation::Storage storage;
    const auto match = [&](const std::string& text,
                           std::initializer_list<std::string_view> keys,
                           const std::vector<std::string>& expected,
                           std::string_view label, bool discovery = false) {
        KeywordSearch search;
        for (auto key : keys)
            search.seed(key, key);
#ifdef KOREAN_PORT
        const auto result = search.parseHyperText(text, storage, discovery);
#else
        (void)discovery;
        const auto result = search.parseHyperText(text, storage);
#endif
        std::vector<std::string> ids;
        for (const auto& m : result)
            ids.push_back(m.mTopicId);
        std::sort(ids.begin(), ids.end());
        auto sorted = expected;
        std::sort(sorted.begin(), sorted.end());
        if (ids != sorted)
        {
            std::cerr << "Actual IDs:";
            for (const auto& id : ids)
                std::cerr << " [" << id << "]";
            std::cerr << '\n';
        }
        check(ids == sorted, label);
    };

    // Same expectations on the unmodified pinned engine and patched source.
    for (bool discovery : {false, true})
    {
        match("foo bar lock switch", {"foo bar", "bar lock", "lock switch"}, {"foo bar", "lock switch"}, "English overlaps", discovery);
        match("the dwemer language", {"the dwemer", "dwemer language"}, {"dwemer language"}, "English longest", discovery);
        match("Bring the Force, Lucan!", {"orc", "ring"}, {}, "English internal substring", discovery);
        match("Bring the Orcs some gold-rings.", {"orc", "ring"}, {"orc"}, "English prefix", discovery);
        match("traçages et forces", {"ages", "orc"}, {}, "French internal substring", discovery);
        match("états units inclus", {"états"}, {"états"}, "French word", discovery);
        match(" [gildia wojowników] ", {"gildia wojowników"}, {"gildia wojowników"}, "Polish word", discovery);
        match("Что? 'Доложить Каю Косадесу'", {"Доложить Каю Косадесу"}, {"Доложить Каю Косадесу"}, "Russian word", discovery);
        match("x東京", {"東京"}, {}, "Japanese internal boundary", discovery);
        match("x中文", {"中文"}, {}, "Chinese internal boundary", discovery);
        match("x😀", {"😀"}, {}, "Emoji internal boundary", discovery);
        match("Go to @Balmora#.", {}, {"balmora"}, "English explicit link", discovery);
        match("This is @broken text.", {"text"}, {"text"}, "Broken explicit marker", discovery);
        storage.addPhraseForm("Балмору", "Балмора");
        match("Поезжайте в @Балмору#.", {}, {"Балмора"}, "Russian explicit translation", discovery);
    }

    const auto work = std::filesystem::path(argv[1]);
    const auto write = [&](std::string_view file, std::string_view data) {
        std::ofstream out(work / file, std::ios::binary);
        out.write(data.data(), static_cast<std::streamsize>(data.size()));
        if (!out)
            throw std::runtime_error("fixture write failed");
    };
    write("legacy.top", "legacy\t\xec\x95\x88\n");
    write("legacy.mrk", "old\t\xec\x95\x88\n");
    for (auto page : {ToUTF8::WINDOWS_1250, ToUTF8::WINDOWS_1251, ToUTF8::WINDOWS_1252})
    {
        ToUTF8::Utf8Encoder encoder(page);
        const std::string expected(encoder.getUtf8("\xec\x95\x88"));
        Translation::Storage legacy;
        legacy.setEncoder(&encoder);
        const Files::Collections files(Files::PathContainer{work});
        legacy.loadTranslationData(files, "legacy.esp");
        check(legacy.topicStandardForm("legacy") == expected, "legacy TOP unchanged");
        check(legacy.topicKeyword("old") == expected, "legacy MRK unchanged");
#ifdef KOREAN_PORT
        check(legacy.canonicalTopicId("legacy") == "legacy", "non-Hangul legacy mapping not canonicalized");
        check(legacy.topicDisplayName("old") == "old", "legacy MRK not used as caption");
#endif
    }

#ifdef KOREAN_PORT
    for (bool discovery : {false, true})
    {
        match("발모라에서 만나요.", {"발모라"}, {"발모라"}, "locative particle", discovery);
        match("발모라에서도 만나요.", {"발모라"}, {"발모라"}, "any ending after a longer topic", discovery);
        match("모로윈드로부터", {"모로윈드"}, {"모로윈드"}, "unlisted ending after a longer topic", discovery);
        match("말씀하세요", {"말"}, {}, "one-syllable topic inside a longer word", discovery);
        match("길드원들에게 전달해.", {"길드원"}, {"길드원"}, "plural particle", discovery);
        match("카이우스께서는", {"카이우스"}, {"카이우스"}, "honorific particle", discovery);
        match("도망친 노예요", {"도망친 노예"}, {"도망친 노예"}, "zero-coda predicate", discovery);
        match("아내지", {"아내"}, {"아내"}, "zero-coda ending", discovery);
        match("할 수 있겠소", {"할 수 있겠"}, {"할 수 있겠"}, "future verb ending", discovery);
        match("칼데라라는 도시", {"칼데라"}, {"칼데라"}, "quotative", discovery);
        match("명예와의 관계", {"명예"}, {"명예"}, "contextual noun", discovery);
        match("싫은", {"은"}, {}, "internal Hangul substring rejected", discovery);
        match("하지-에이", {"하지", "에이"}, {}, "compound fragments rejected", discovery);
        match("빛나", {"빛"}, {}, "short ambiguous verb rejected", discovery);
        match("말라는", {"말"}, {}, "short quotative rejected", discovery);
        match("훌륭한 일이었네", {"일"}, {}, "ambiguous work noun rejected", discovery);
        match("@일#을 맡아줘", {"일"}, {"일"}, "explicit work link preserved", discovery);
        match("전사 길드에서", {"전사 길드", "길드"},
            discovery ? std::vector<std::string>{"전사 길드", "길드"} : std::vector<std::string>{"전사 길드"},
            "Korean discovery only overlaps", discovery);
        match("한국어 foo bar lock switch", {"foo bar", "bar lock", "lock switch"}, {"foo bar", "lock switch"}, "mixed text preserves English overlaps", discovery);
        match("x,발모라", {"발모라"}, {"발모라"}, "Korean punctuation", discovery);
    }
    storage.addPhraseForm("작동", "일");
    match("@작동#", {}, {""}, "bad work link still strips visible markup");
    match("@작동#", {}, {}, "bad work link excluded from discovery", true);
    match("만@일#", {}, {}, "embedded work link excluded", true);
    {
        const std::string text = "@작동#";
        KeywordSearch search;
        const auto result = search.parseHyperText(text, storage);
        check(result.size() == 1 && result[0].getDisplayName() == "작동",
            "suppressed explicit link retains display");
    }

    const std::string bom = "\xef\xbb\xbf";
    write("korean.top", bom + "talos\t탈로스\r\nroman\tМосква\n");
    write("korean.mrk", bom + "talos\t탈로스\n");
    write("korean.cel", bom + "Balmora\t발모라\n");
    write("korean.jrn", bom + "일거리\t일\n");
    write("korean.dsp", bom + "English title\t한국어 제목\n");
    for (auto page : {ToUTF8::WINDOWS_1250, ToUTF8::WINDOWS_1251, ToUTF8::WINDOWS_1252})
    {
        ToUTF8::Utf8Encoder encoder(page);
        Translation::Storage korean;
        korean.setEncoder(&encoder);
        const Files::Collections files(Files::PathContainer{work});
        korean.loadTranslationData(files, "korean.esp");
        check(korean.topicStandardForm("talos") == "탈로스", "BOM TOP");
        check(korean.topicKeyword("talos") == "탈로스", "BOM MRK");
        check(korean.translateCellName("Balmora") == "발모라", "BOM CEL");
        check(korean.journalKeywords("일") == std::vector<std::string_view>{"일거리"}, "BOM JRN");
        check(korean.topicDisplayName("English title") == "한국어 제목", "BOM DSP");
        check(korean.topicDisplayName("talos") == "탈로스", "Korean MRK caption");
        check(korean.canonicalTopicId("talos") == "탈로스", "canonical Korean alias");
        check(korean.canonicalTopicId("roman") == "roman", "non-Korean alias untouched");
        auto aliases = korean.topicKeywordAliases("탈로스");
        check(std::find(aliases.begin(), aliases.end(), "talos") != aliases.end(), "regional English alias retained");
        check(korean.topicKeywordAliases("roman").empty(), "no non-Korean extra aliases");
    }
    check(MWGui::koreanJournalInitial(0xac00) == 0x3131, "journal first Hangul");
    check(MWGui::koreanJournalInitial(0xae4c) == 0x3131, "journal double initial");
    check(MWGui::koreanJournalInitial(0xd7a3) == 0x314e, "journal last Hangul");
    check(MWGui::journalIndexMatches('A', '*'), "journal ASCII group");
    check(MWGui::journalIndexMatches(0x0410, '#'), "journal other-script group");
    check(MWGui::journalIndexMatches(0x0410, 0x0430), "journal Cyrillic lookup preserved");
    bool allHangul = true;
    for (unsigned int cp = 0xac00; cp <= 0xd7a3; ++cp)
    {
        const auto initial = MWGui::koreanJournalInitial(cp);
        allHangul &= initial != 0 && MWGui::journalIndexMatches(cp, initial);
    }
    check(allHangul, "journal all 11172 syllables grouped");
#endif

    std::cout << checks << " checks, " << failures << " failures\n";
    return failures ? 1 : 0;
}
