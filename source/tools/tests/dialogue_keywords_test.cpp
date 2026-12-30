// Dialogue topics in translations: issues #39 (whole words), #40 (upper and lower case), #42 (word forms) and
// #43 (topics inside longer topics). Runs on a patched engine tree, see run-dialogue-keywords-tests.py.
#include <apps/openmw/mwdialogue/keywordsearch.hpp>
#include <components/translation/lettercase.hpp>
#include <components/translation/translation.hpp>

#include <algorithm>
#include <iostream>
#include <string>
#include <string_view>
#include <vector>

using MWDialogue::KeywordSearch;

namespace
{
    int checks = 0;
    int failures = 0;

    void check(bool ok, std::string_view label)
    {
        ++checks;
        if (!ok)
        {
            ++failures;
            std::cerr << "FAIL: " << label << '\n';
        }
    }

    struct Setup
    {
        std::vector<std::string_view> mTopics;
        std::vector<std::pair<std::string_view, std::string_view>> mForms; // .top: form, topic ID
        bool mWholeWords = false;
        bool mInnerTopics = false;
    };

    using Found = std::vector<std::string>; // "text=topic ID"

    Found find(const Setup& setup, const std::string& text, bool discovery = false)
    {
        Translation::Storage storage;
        for (const auto& [form, topic] : setup.mForms)
            storage.addPhraseForm(form, topic);
        KeywordSearch search;
        search.setWholeWords(setup.mWholeWords);
        search.setInnerTopics(setup.mInnerTopics);
        // The same order as in the game: all topics first, then their forms.
        for (std::string_view topic : setup.mTopics)
            search.seed(storage.topicKeyword(topic), topic);
        for (std::string_view topic : setup.mTopics)
            for (std::string_view form : storage.topicForms(topic))
                search.seedForm(form, topic);
        Found result;
        for (const auto& match : search.parseHyperText(text, storage, discovery))
            result.push_back(std::string(match.getDisplayName()) + "=" + match.mTopicId);
        return result;
    }

    void expect(const Setup& setup, const std::string& text, Found expected, std::string_view label,
        bool discovery = false)
    {
        Found actual = find(setup, text, discovery);
        std::sort(actual.begin(), actual.end());
        std::sort(expected.begin(), expected.end());
        if (actual != expected)
        {
            std::cerr << "  found:";
            for (const std::string& match : actual)
                std::cerr << " [" << match << "]";
            std::cerr << '\n';
        }
        check(actual == expected, label);
    }
}

int main()
{
    // Issue #40: always on
    expect({ .mTopics = { "Última" } }, "A última casa.", { "última=Última" }, "Portuguese, capital in the topic");
    expect({ .mTopics = { "última" } }, "Última casa.", { "Última=última" }, "Portuguese, capital in the text");
    expect({ .mTopics = { "Ébano" } }, "uma espada de ébano, ÉBANO!", { "ébano=Ébano", "ÉBANO=Ébano" }, "Portuguese");
    expect({ .mTopics = { "árvore" } }, "Árvore", { "Árvore=árvore" }, "Portuguese tree");
    expect({ .mTopics = { "ação" } }, "AÇÃO", { "AÇÃO=ação" }, "accents inside the word");
    expect({ .mTopics = { "Überfall" } }, "Es gab einen überfall.", { "überfall=Überfall" }, "German");
    expect({ .mTopics = { "Straße" } }, "STRAßE", { "STRAßE=Straße" }, "sharp s stays");
    expect({ .mTopics = { "œuvre" } }, "Œuvre", { "Œuvre=œuvre" }, "French ligature");
    expect({ .mTopics = { "Łowca" } }, "łowca", { "łowca=Łowca" }, "Polish");
    expect({ .mTopics = { "Żółć" } }, "żÓŁĆ", { "żÓŁĆ=Żółć" }, "Polish, all accents");
    expect({ .mTopics = { "Åsa" } }, "åsa", { "åsa=Åsa" }, "Swedish");
    expect({ .mTopics = { "Балмора" } }, "В городе БАЛМОРА и балмора", { "БАЛМОРА=Балмора", "балмора=Балмора" }, "Russian");
    expect({ .mTopics = { "Ёлка" } }, "ёлка", { "ёлка=Ёлка" }, "Russian io");
    expect({ .mTopics = { "Σωκράτης" } }, "ΣΩΚΡΆΤΗΣ", { "ΣΩΚΡΆΤΗΣ=Σωκράτης" }, "Greek final sigma");
    expect({ .mTopics = { "a×b" } }, "a÷b", {}, "multiplication and division signs are not letters");
    expect({ .mTopics = { "İstanbul" } }, "istanbul", {}, "letters of a different length stay as they are");
    // Two topics that differ only in an accented capital keep their own exact spelling.
    expect({ .mTopics = { "Última", "última" } }, "Última última ÚLTIMA",
        { "Última=Última", "última=última", "ÚLTIMA=Última" }, "two spellings, two topics");
    expect({ .mTopics = { "última", "Última", "última casa" } }, "Última última casa",
        { "Última=Última", "última casa=última casa" }, "two spellings and a longer topic");
    expect({ .mTopics = { "Última casa", "última casa", "Última cor" } }, "última casa Última casa última cor",
        { "última casa=última casa", "Última casa=Última casa", "última cor=Última cor" }, "split of a leaf with variants");

    // Issue #39
    const Setup portuguese{ .mTopics = { "nord", "guarda", "cama", "última" } };
    Setup portugueseWords = portuguese;
    portugueseWords.mWholeWords = true;
    expect(portuguese, "nordeste guardar camaleão nords", { "nord=nord", "guarda=guarda", "cama=cama", "nord=nord" },
        "word beginnings match without the option");
    expect(portugueseWords, "nordeste guardar camaleão nords", {}, "word beginnings do not match with the option");
    expect(portugueseWords, "O nord, a guarda e a cama. (última) \"Nord\" nord's guarda-chuva",
        { "nord=nord", "guarda=guarda", "cama=cama", "última=última", "Nord=nord", "nord=nord", "guarda=guarda" },
        "whole words with punctuation");
    expect(portugueseWords, "nord", { "nord=nord" }, "word at the end of the text");
    expect(portugueseWords, "nord7 nordã nordñ nordа nord\xCC\x83", {}, "digit, accents, Cyrillic, combining accent");
    expect({ .mTopics = { "guarda", "guarda imperial" }, .mWholeWords = true }, "guarda imperiales",
        { "guarda=guarda" }, "a shorter topic at the same place is still found");
    expect({ .mTopics = { "guarda", "guarda imperial" } }, "guarda imperiales",
        { "guarda imperial=guarda imperial" }, "longest topic without the option");
    expect({ .mTopics = { "Quem é você?" }, .mWholeWords = true }, "Quem é você?Sim",
        { "Quem é você?=Quem é você?" }, "a topic that ends with punctuation has no word end to check");
    expect({ .mTopics = { "дом" }, .mWholeWords = true }, "домой дом", { "дом=дом" }, "Cyrillic word end");
    expect({ .mTopics = { "nord" }, .mWholeWords = true }, "@nord#este", { "nord=nord" }, "explicit link");

    // Issue #42
    const std::vector<std::pair<std::string_view, std::string_view>> nordForms{ { "Nórdica", "Nord" },
        { "nórdicos", "nord" }, { "nords", "Nord" }, { "Ingressar na Guilda dos Magos", "Join the Mages Guild" },
        { "Entrar para a Guilda dos Magos", "join the mages guild" }, { "fantasma", "no such topic" },
        { "guarda", "Nord" }, { "Última", "Nord" } };
    const Setup forms{ .mTopics = { "Nord", "Join the Mages Guild", "Guarda", "última" }, .mForms = nordForms };
    expect(forms, "a nórdica, os Nórdicos, um nord", { "nórdica=Nord", "Nórdicos=Nord", "nord=Nord" }, "word forms");
    expect(forms, "Quer ingressar na guilda dos magos ou entrar para a Guilda dos Magos?",
        { "ingressar na guilda dos magos=Join the Mages Guild", "entrar para a Guilda dos Magos=Join the Mages Guild" },
        "several phrases for one English topic");
    expect(forms, "um fantasma", {}, "a form of an unknown topic is no keyword");
    expect(forms, "a guarda, a última, ÚLTIMA", { "guarda=Guarda", "última=última", "ÚLTIMA=última" },
        "topics come before forms");
    expect(forms, "@Nórdica# @nords#", { "Nórdica=nord", "nords=nord" }, "explicit links use the .top file as before");
    expect({ .mTopics = { "Nord" }, .mWholeWords = true }, "nords", {}, "plural without a form, whole words");
    expect({ .mTopics = { "Nord" }, .mForms = nordForms, .mWholeWords = true }, "nords nordeste", { "nords=Nord" },
        "plural with a form, whole words");
    {
        Translation::Storage storage;
        storage.addPhraseForm("nórdico", "Última");
        storage.addPhraseForm("ÚLTIMA", "Última");
        storage.addPhraseForm("작동", "일");
        storage.addPhraseForm("talos", "탈로스");
        using Views = std::vector<std::string_view>;
        check(storage.topicForms("última") == Views{ "nórdico" }, "topic IDs in any case, no form equal to the topic");
        check(storage.topicForms("일").empty() && storage.topicForms("탈로스").empty(), "no forms for Korean topics");
        storage.addPhraseForm("nórdica", "última");
        check(storage.topicForms("Última") == Views{ "nórdica", "nórdico" }, "forms added later");
    }

    // Issue #43
    const Setup guild{ .mTopics = { "Quer ingressar na Guilda dos Magos?", "Guilda dos Magos", "Magos", "guar",
                           "guarda", "guarda imperial" } };
    Setup guildInner = guild;
    guildInner.mInnerTopics = true;
    const std::string question = "Quer ingressar na Guilda dos Magos?";
    const std::string whole = question + "=" + question;
    expect(guild, question, { whole }, "only the longest topic is learned without the option", true);
    expect(guildInner, question, { whole, "Guilda dos Magos=Guilda dos Magos", "Magos=Magos" }, "inner topics", true);
    expect(guildInner, question, { whole }, "links stay with the longest topic");
    expect(guildInner, "A guarda imperial", { "guarda imperial=guarda imperial", "guarda=guarda" },
        "the beginning of a word is no inner topic", true);
    expect(guildInner, "A guar", { "guar=guar" }, "no topic twice", true);
    expect({ .mTopics = { "join the mages guild", "mages guild" }, .mInnerTopics = true }, "Join the Mages Guilds",
        { "Join the Mages Guild=join the mages guild", "Mages Guild=mages guild" },
        "inner topic with the same end as the longer one", true);
    guildInner.mWholeWords = true;
    expect(guildInner, question, { whole, "Guilda dos Magos=Guilda dos Magos", "Magos=Magos" },
        "inner topics and whole words", true);

    // Korean: none of the options changes anything.
    for (const bool on : { false, true })
        for (const bool discovery : { false, true })
        {
            const Setup korean{ .mTopics = { "발모라", "전사 길드", "길드", "말", "일" }, .mForms = { { "작동", "일" } },
                .mWholeWords = on, .mInnerTopics = on };
            expect(korean, "발모라에서도 만나요.", { "발모라=발모라" }, "Korean ending", discovery);
            expect(korean, "말씀하세요", {}, "Korean one-syllable topic", discovery);
            expect(korean, "작동 일", {}, "Korean forms and the work topic", discovery);
            expect(korean, "전사 길드에서",
                discovery ? Found{ "전사 길드=전사 길드", "길드=길드" } : Found{ "전사 길드=전사 길드" },
                "Korean inner topics", discovery);
            expect({ .mTopics = { "Balmora" }, .mWholeWords = on, .mInnerTopics = on }, "Balmora에서",
                { "Balmora=Balmora" }, "Latin topic with a Korean particle", discovery);
            expect({ .mTopics = { "東京" }, .mWholeWords = on, .mInnerTopics = on }, "東京に", { "東京=東京" },
                "Japanese has no word ends", discovery);
        }

    // Case folding: same length, and the same as Python's str.lower for all pairs of equal length.
    // The runner writes the expected pairs to standard input.
    {
        unsigned int from = 0, to = 0;
        bool ok = true;
        int pairs = 0;
        while (std::cin >> std::hex >> from >> to)
        {
            ++pairs;
            const auto encode = [](unsigned int c) {
                return std::string{ static_cast<char>(0xC0 | (c >> 6)), static_cast<char>(0x80 | (c & 0x3F)) };
            };
            const std::string folded = Translation::foldLetterCase(encode(from));
            if (folded != encode(to))
            {
                ok = false;
                std::cerr << "  U+0" << std::hex << from << " is not folded to U+0" << to << std::dec << '\n';
            }
        }
        std::cout << pairs << " letters compared with Python\n";
        check(ok && pairs > 500, "case folding table");
    }
    {
        const std::string broken = "\xC3\xC3\x89\x89 \xE2\x82 \xF0\x9F\x98\x80\xC3";
        check(Translation::foldLetterCase(broken) == "\xC3\xC3\xA9\x89 \xE2\x82 \xF0\x9F\x98\x80\xC3", "broken UTF-8");
        expect({ .mTopics = { "É" }, .mWholeWords = true, .mInnerTopics = true }, broken, {}, "search in broken UTF-8");
        expect({ .mTopics = { "É" }, .mWholeWords = true }, "é\xC3", { "é=É" }, "cut off character after a word");
    }

    std::cout << checks << " checks, " << failures << " failures\n";
    return failures ? 1 : 0;
}
