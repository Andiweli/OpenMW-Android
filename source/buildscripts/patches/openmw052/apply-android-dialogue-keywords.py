#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: dialogue topics in translations (issues #39, #40, #42, #43).

- Upper and lower case are the same for Latin, Greek and Cyrillic letters, not
  only for A-Z ("Última" / "última"). Always on.
- OPENMW_DIALOGUE_WHOLE_WORDS=1: a topic must end where the word ends.
- OPENMW_DIALOGUE_WORD_FORMS=1: the word forms of the .top files are keywords.
- OPENMW_DIALOGUE_INNER_TOPICS=1: a topic inside a longer one is learned, too.

The launcher sets the three variables; without them the matches in texts without
accented capitals are the same as before. The Korean rules and explicit @links#
are unchanged. Topic IDs, saves and scripts are not touched.

See tools/DIALOGUE-KEYWORDS.md.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-dialogue-keywords.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_DIALOGUE_KEYWORDS"
SEARCH = "apps/openmw/mwdialogue/keywordsearch"
STORAGE = "components/translation/translation"

NEW_FILES = {
    "components/translation/lettercase.hpp": f"""#pragma once

#include <string>
#include <string_view>

#include <components/misc/strings/lower.hpp>

namespace Translation
{{
    // {MARKER}
    /// The lower case form of a Latin, Greek or Cyrillic letter between U+0080 and U+07FF, where UTF-8 uses two bytes.
    /// Letters whose other form has a different length in UTF-8 (such as the Turkish dotted I) stay as they are, so
    /// that positions in a folded text are positions in the original text.
    constexpr char32_t foldTwoByteLetter(char32_t c)
    {{
        const auto even = [&] {{ return c % 2 == 0 ? c + 1 : c; }};
        const auto odd = [&] {{ return c % 2 == 1 ? c + 1 : c; }};
        // Latin-1
        if (c >= 0xC0 && c <= 0xDE)
            return c == 0xD7 ? c : c + 0x20;
        // Latin Extended-A, and the Romanian letters with a comma below
        if ((c >= 0x100 && c <= 0x12F) || (c >= 0x132 && c <= 0x137) || (c >= 0x14A && c <= 0x177)
            || (c >= 0x218 && c <= 0x21B))
            return even();
        if ((c >= 0x139 && c <= 0x148) || (c >= 0x179 && c <= 0x17E))
            return odd();
        if (c == 0x178)
            return 0xFF;
        // Greek; both forms of the small sigma are one letter
        if (c == 0x386)
            return 0x3AC;
        if (c >= 0x388 && c <= 0x38A)
            return c + 0x25;
        if (c == 0x38C)
            return 0x3CC;
        if (c == 0x38E || c == 0x38F)
            return c + 0x3F;
        if (c >= 0x391 && c <= 0x3AB && c != 0x3A2)
            return c + 0x20;
        if (c == 0x3C2)
            return 0x3C3;
        // Cyrillic
        if (c >= 0x400 && c <= 0x40F)
            return c + 0x50;
        if (c >= 0x410 && c <= 0x42F)
            return c + 0x20;
        if ((c >= 0x460 && c <= 0x481) || (c >= 0x48A && c <= 0x4BF) || (c >= 0x4D0 && c <= 0x52F))
            return even();
        if (c == 0x4C0)
            return 0x4CF;
        if (c >= 0x4C1 && c <= 0x4CE)
            return odd();
        return c;
    }}

    /// Lower case of a UTF-8 text for comparisons, always as long as the text. Same as Misc::StringUtils::lowerCase
    /// for ASCII.
    inline std::string foldLetterCase(std::string_view text)
    {{
        std::string result = Misc::StringUtils::lowerCase(text);
        for (std::size_t i = 0; i + 1 < result.size(); ++i)
        {{
            const auto lead = static_cast<unsigned char>(result[i]);
            const auto trail = static_cast<unsigned char>(result[i + 1]);
            if (lead < 0xC2 || lead > 0xDF || (trail & 0xC0) != 0x80)
                continue;
            const char32_t folded = foldTwoByteLetter(((lead & 0x1Fu) << 6) | (trail & 0x3Fu));
            result[i] = static_cast<char>(0xC0 | (folded >> 6));
            result[i + 1] = static_cast<char>(0x80 | (folded & 0x3F));
            ++i;
        }}
        return result;
    }}

    /// Letters and digits of the scripts that separate words with spaces, and combining accents. Korean has its own
    /// rules in the keyword search; Chinese and Japanese do not separate words.
    constexpr bool isWordCharacter(char32_t c)
    {{
        if (c < 0x80)
            return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z');
        if (c < 0x2B0)
            return c == 0xAA || c == 0xB5 || c == 0xBA || (c >= 0xC0 && c != 0xD7 && c != 0xF7);
        if (c < 0x370)
            return c >= 0x300;
        if (c < 0x400)
            return c != 0x375 && c != 0x37E && c != 0x384 && c != 0x385 && c != 0x387;
        return (c < 0x530 && c != 0x482) || (c >= 0x1E00 && c < 0x2000);
    }}

    inline bool startsWithWordCharacter(std::string_view text)
    {{
        if (text.empty())
            return false;
        const auto byte = [&](std::size_t i) {{ return static_cast<unsigned char>(text[i]); }};
        if (byte(0) < 0x80)
            return isWordCharacter(byte(0));
        if ((byte(0) & 0xE0) == 0xC0 && text.size() >= 2)
            return isWordCharacter(((byte(0) & 0x1Fu) << 6) | (byte(1) & 0x3Fu));
        if ((byte(0) & 0xF0) == 0xE0 && text.size() >= 3)
            return isWordCharacter(((byte(0) & 0x0Fu) << 12) | ((byte(1) & 0x3Fu) << 6) | (byte(2) & 0x3Fu));
        return false;
    }}

    inline bool endsWithWordCharacter(std::string_view text)
    {{
        std::size_t start = text.size();
        while (start > 0)
        {{
            --start;
            if ((static_cast<unsigned char>(text[start]) & 0xC0) != 0x80)
                break;
        }}
        return startsWithWordCharacter(text.substr(start));
    }}

    /// Whether a word that ends with keyword also ends there when the text goes on with after.
    inline bool isWordEnd(std::string_view keyword, std::string_view after)
    {{
        return !endsWithWordCharacter(keyword) || !startsWithWordCharacter(after);
    }}
}}
""",
    "apps/openmw/mwdialogue/keywordoptions.hpp": f"""#ifndef GAME_MWDIALOGUE_KEYWORDOPTIONS_H
#define GAME_MWDIALOGUE_KEYWORDOPTIONS_H

#include <cstdlib>
#include <string_view>

#include <components/esm3/loaddial.hpp>
#include <components/translation/translation.hpp>

#include "../mwbase/environment.hpp"
#include "../mwworld/esmstore.hpp"

#include "keywordsearch.hpp"

namespace MWDialogue
{{
    // {MARKER}
    /// The launcher sets these options before the engine starts.
    inline bool isKeywordOptionOn(const char* name)
    {{
        const char* const value = std::getenv(name);
        return value != nullptr && std::string_view(value) == "1";
    }}

    inline void applyKeywordOptions(KeywordSearch& search)
    {{
        search.setWholeWords(isKeywordOptionOn("OPENMW_DIALOGUE_WHOLE_WORDS"));
        search.setInnerTopics(isKeywordOptionOn("OPENMW_DIALOGUE_INNER_TOPICS"));
    }}

    /// Adds the word forms that the .top files list for a topic. Call it after all topics have been added: a form that
    /// is itself the name of a topic, known to the player or not, stays with that topic.
    inline void seedWordForms(
        KeywordSearch& search, const Translation::Storage& storage, std::string_view topicId, std::string_view value)
    {{
        static const bool enabled = isKeywordOptionOn("OPENMW_DIALOGUE_WORD_FORMS");
        if (!enabled)
            return;
        const auto& dialogue = MWBase::Environment::get().getESMStore()->get<ESM::Dialogue>();
        for (std::string_view form : storage.topicForms(topicId))
            if (dialogue.search(ESM::RefId::stringRefId(form)) == nullptr)
                search.seedForm(form, value);
    }}
}}

#endif
""",
}

EDITS = {
    SEARCH + ".hpp": [
        ("""            std::string mKeyword;
            std::string mTopicId;
            std::map<char, Entry> mChildren;
        };

        void buildTrie(std::string_view keyword, std::string_view value, std::size_t depth, Entry& entry);
        Entry mRoot;
""", f"""            std::string mKeyword;
            std::string mTopicId;
            std::map<char, Entry> mChildren;
            // {MARKER}
            std::string mFolded; // mKeyword in lower case, also as long as mKeyword
            // Topics that differ from mKeyword only in the case of letters outside ASCII: spelling and topic ID
            std::vector<std::pair<std::string, std::string>> mVariants;

            const std::string& getTopicId(std::string_view spelling) const;
        }};

        void buildTrie(std::string_view keyword, std::string_view folded, std::string_view value, std::size_t depth,
            Entry& entry, bool isForm);
        Entry mRoot;
        bool mWholeWords = false;
        bool mInnerTopics = false;
"""),
        ("""        void seed(std::string_view keyword, std::string_view value);
""", """        void seed(std::string_view keyword, std::string_view value);
        /// Another spelling for a topic; does nothing if there is such a keyword already.
        void seedForm(std::string_view form, std::string_view value);
        /// Keywords only match where the word ends, too.
        void setWholeWords(bool value) { mWholeWords = value; }
        /// With overlaps, keep topics inside longer ones in all languages, not only in Korean.
        void setInnerTopics(bool value) { mInnerTopics = value; }
"""),
        ("#include <string_view>\n#include <vector>\n", "#include <string_view>\n#include <utility>\n#include <vector>\n"),
    ],
    SEARCH + ".cpp": [
        ("#include <components/translation/koreantext.hpp>\n",
         "#include <components/translation/koreantext.hpp>\n#include <components/translation/lettercase.hpp>\n"),
        ("""        if (keyword.empty())
            return;
        buildTrie(keyword, value, 0, mRoot);
    }
""", f"""        if (keyword.empty())
            return;
        buildTrie(keyword, Translation::foldLetterCase(keyword), value, 0, mRoot, false);
    }}

    // {MARKER}
    void KeywordSearch::seedForm(std::string_view form, std::string_view value)
    {{
        if (form.empty())
            return;
        buildTrie(form, Translation::foldLetterCase(form), value, 0, mRoot, true);
    }}

    const std::string& KeywordSearch::Entry::getTopicId(std::string_view spelling) const
    {{
        if (!mVariants.empty() && !Misc::StringUtils::ciEqual(spelling, mKeyword))
        {{
            for (const auto& [keyword, topicId] : mVariants)
                if (Misc::StringUtils::ciEqual(spelling, keyword))
                    return topicId;
        }}
        return mTopicId;
    }}
"""),
        ("""        std::vector<Match> matches;
        for (Point i = beg; i != end; ++i)
""", f"""        std::vector<Match> matches;
        // {MARKER}: lower case of the text with the same positions.
        const std::string foldedText = Translation::foldLetterCase(std::string_view(beg, end));
        for (Point i = beg; i != end; ++i)
"""),
        ("""                auto found = current->mChildren.find(Misc::StringUtils::toLower(*it));
""", """                auto found = current->mChildren.find(foldedText[it - beg]);
"""),
        ("""                    std::string_view remainingText(it + 1, end);
                    std::string_view remainingKeyword = std::string_view(current->mKeyword).substr(it + 1 - i);
                    if (Misc::StringUtils::ciStartsWith(remainingText, remainingKeyword)
                        && hasKoreanDisplayBoundary(current->mKeyword, std::string_view(beg, i),
                            std::string_view(i + current->mKeyword.size(), end)))
                        matches.emplace_back(i, i + current->mKeyword.size(), current->mTopicId);
""", """                    const std::string_view remainingText = std::string_view(foldedText).substr(it + 1 - beg);
                    const std::string_view remainingKeyword = std::string_view(current->mFolded).substr(it + 1 - i);
                    if (!remainingText.starts_with(remainingKeyword))
                        continue;
                    const Point matchEnd = i + current->mKeyword.size();
                    if (hasKoreanDisplayBoundary(
                            current->mKeyword, std::string_view(beg, i), std::string_view(matchEnd, end))
                        && (!mWholeWords || Translation::isWordEnd(current->mKeyword, std::string_view(matchEnd, end))))
                        matches.emplace_back(i, matchEnd, current->getTopicId(std::string_view(i, matchEnd)));
"""),
        ("""        // Discovery retains additional Korean matches, but all other
        // languages still use the original longest-match resolution.
        std::vector<Match> koreanDiscovery;
        if (overlaps)
            for (const Match& match : matches)
                if (isHangulSyllable(match.getDisplayName()))
                    koreanDiscovery.push_back(match);
""", """        // Discovery retains additional Korean matches. All other languages use
        // the original longest-match resolution unless mInnerTopics is set.
        std::vector<Match> discovery;
        if (overlaps)
            for (const Match& match : matches)
                if (mInnerTopics || isHangulSyllable(match.getDisplayName()))
                    discovery.push_back(match);
"""),
        ("""        for (const Match& match : koreanDiscovery)
            if (std::none_of(out.begin(), out.end(), [&](const Match& existing) {
                    return existing.mBeg == match.mBeg && existing.mEnd == match.mEnd
                        && existing.mTopicId == match.mTopicId;
                }))
                out.push_back(match);
""", """        // An inner topic must be a word of the longer one: "guarda" does not teach "guar".
        const std::size_t longestMatches = out.size();
        const auto isInnerWord = [&](const Match& match) {
            return isHangulSyllable(match.getDisplayName())
                || Translation::isWordEnd(match.getDisplayName(), std::string_view(match.mEnd, end))
                || std::any_of(out.begin(), out.begin() + longestMatches,
                    [&](const Match& longer) { return longer.mEnd == match.mEnd; });
        };
        for (const Match& match : discovery)
            if (std::none_of(out.begin(), out.end(), [&](const Match& existing) {
                    return existing.mBeg == match.mBeg && existing.mEnd == match.mEnd
                        && existing.mTopicId == match.mTopicId;
                }) && isInnerWord(match))
                out.push_back(match);
"""),
        ("""    void KeywordSearch::buildTrie(std::string_view keyword, std::string_view topicId, size_t depth, Entry& entry)
    {
        const char ch = Misc::StringUtils::toLower(keyword[depth]);
""", """    void KeywordSearch::buildTrie(std::string_view keyword, std::string_view folded, std::string_view topicId,
        size_t depth, Entry& entry, bool isForm)
    {
        const char ch = folded[depth];
"""),
        ("""            entry.mChildren[ch].mTopicId = topicId;
            entry.mChildren[ch].mKeyword = keyword;
""", """            Entry& leaf = entry.mChildren[ch];
            leaf.mTopicId = topicId;
            leaf.mKeyword = keyword;
            leaf.mFolded = folded;
"""),
        ("""                std::string_view existingKeyword = found->second.mKeyword;
                if (Misc::StringUtils::ciEqual(keyword, existingKeyword))
                    return;
                if (depth >= existingKeyword.size())
                    throw std::runtime_error("unexpected trie depth");
                // Turn this Entry into a branch and append a leaf to hold its current ID
                if (depth + 1 < existingKeyword.size())
                {
                    buildTrie(existingKeyword, found->second.mTopicId, depth + 1, found->second);
                    found->second.mKeyword.clear();
                }
""", """                const std::string_view existingKeyword = found->second.mKeyword;
                if (folded == found->second.mFolded)
                {
                    // Two topics can differ only in the case of an accented letter. The first one is used for all
                    // spellings except the exact one of the other.
                    auto& variants = found->second.mVariants;
                    if (!isForm && !Misc::StringUtils::ciEqual(keyword, existingKeyword)
                        && std::none_of(variants.begin(), variants.end(),
                            [&](const auto& variant) { return Misc::StringUtils::ciEqual(keyword, variant.first); }))
                        variants.emplace_back(keyword, topicId);
                    return;
                }
                if (depth >= existingKeyword.size())
                    throw std::runtime_error("unexpected trie depth");
                // Turn this Entry into a branch and append a leaf to hold its current ID
                if (depth + 1 < existingKeyword.size())
                {
                    Entry& branch = found->second;
                    Entry leaf;
                    leaf.mKeyword.swap(branch.mKeyword);
                    leaf.mTopicId.swap(branch.mTopicId);
                    leaf.mFolded.swap(branch.mFolded);
                    leaf.mVariants.swap(branch.mVariants);
                    const char next = leaf.mFolded[depth + 1];
                    branch.mChildren.emplace(next, std::move(leaf));
                }
"""),
        ("""                found->second.mTopicId = topicId;
                found->second.mKeyword = keyword;
""", """                found->second.mTopicId = topicId;
                found->second.mKeyword = keyword;
                found->second.mFolded = folded;
"""),
        ("""                buildTrie(keyword, topicId, depth + 1, found->second);
""", """                buildTrie(keyword, folded, topicId, depth + 1, found->second, isForm);
"""),
    ],
    STORAGE + ".hpp": [
        ("""        std::string_view canonicalTopicId(std::string_view topicId) const;
""", f"""        std::string_view canonicalTopicId(std::string_view topicId) const;

        // {MARKER}
        // The other forms of a topic's name in the .top files, upper and lower case being the same. Korean topics
        // have none here, they use topicKeywordAliases.
        std::vector<std::string_view> topicForms(std::string_view topicId) const;
"""),
        ("""        mutable bool mTopicAliasesBuilt = false;
""", """        mutable bool mTopicAliasesBuilt = false;
        // Topic ID in lower case -> phrase forms, built on first use.
        mutable std::map<std::string, std::vector<std::string_view>, std::less<>> mTopicForms;
        mutable bool mTopicFormsBuilt = false;
"""),
    ],
    STORAGE + ".cpp": [
        ("""#include "koreantext.hpp"
""", """#include "koreantext.hpp"
#include "lettercase.hpp"
"""),
        ("""        loadData(mTopicDisplayNames, esmNameNoExtension, "dsp", dataFileCollections);
        mTopicAliasesBuilt = false;
""", """        loadData(mTopicDisplayNames, esmNameNoExtension, "dsp", dataFileCollections);
        mTopicAliasesBuilt = false;
        mTopicFormsBuilt = false;
"""),
        ("""        mPhraseForms.emplace(phrase, topicId);
        mTopicAliasesBuilt = false;
    }
""", f"""        mPhraseForms.emplace(phrase, topicId);
        mTopicAliasesBuilt = false;
        mTopicFormsBuilt = false;
    }}

    // {MARKER}
    std::vector<std::string_view> Storage::topicForms(std::string_view topicId) const
    {{
        if (!mTopicFormsBuilt)
        {{
            mTopicForms.clear();
            for (const auto& [form, topic] : mPhraseForms)
            {{
                if (containsHangulSyllable(form) || containsHangulSyllable(topic))
                    continue;
                std::string target = foldLetterCase(topic);
                if (foldLetterCase(form) != target)
                    mTopicForms[std::move(target)].emplace_back(form);
            }}
            mTopicFormsBuilt = true;
        }}
        const auto found = mTopicForms.find(foldLetterCase(topicId));
        if (found == mTopicForms.end())
            return {{}};
        return found->second;
    }}
"""),
    ],
    "apps/openmw/mwdialogue/dialoguemanagerimp.cpp": [
        ("""#include "keywordsearch.hpp"
""", """#include "keywordoptions.hpp"
#include "keywordsearch.hpp"
"""),
        ("""                    mKeywordSearch.seed(alias, topicId);
            }

            mKeywordSearchInitialized = true;
""", f"""                    mKeywordSearch.seed(alias, topicId);
            }}

            // {MARKER}
            applyKeywordOptions(mKeywordSearch);
            for (const ESM::Dialogue& topic : dialogue)
                seedWordForms(mKeywordSearch, mTranslationDataStorage, topic.mStringId, topic.mStringId);

            mKeywordSearchInitialized = true;
"""),
    ],
    "apps/openmw/mwgui/dialogue.cpp": [
        ("""#include "../mwdialogue/keywordsearch.hpp"
""", """#include "../mwdialogue/keywordoptions.hpp"
#include "../mwdialogue/keywordsearch.hpp"
"""),
        ("""                mControllerFocus = mTopicsList->getItemCount() - 1;
        }

        redrawTopicsList();
        updateHistory();
""", f"""                mControllerFocus = mTopicsList->getItemCount() - 1;
        }}

        // {MARKER}
        MWDialogue::applyKeywordOptions(mKeywordSearch);
        for (const auto& keyword : mKeywords)
            MWDialogue::seedWordForms(
                mKeywordSearch, translationStorage, keyword, Misc::StringUtils::lowerCase(keyword));

        redrawTopicsList();
        updateHistory();
"""),
    ],
    "apps/openmw/mwgui/journalviewmodel.cpp": [
        ("""#include "../mwdialogue/keywordsearch.hpp"
""", """#include "../mwdialogue/keywordoptions.hpp"
#include "../mwdialogue/keywordsearch.hpp"
"""),
        ("""                        mKeywordSearch.seed(keyword, topicId);
                }

                mKeywordSearchLoaded = true;
""", f"""                        mKeywordSearch.seed(keyword, topicId);
                }}

                // {MARKER}
                MWDialogue::applyKeywordOptions(mKeywordSearch);
                for (const auto& [_, topic] : journal->getTopics())
                    MWDialogue::seedWordForms(mKeywordSearch, translationStorage, topic.getName(),
                        Misc::StringUtils::lowerCase(topic.getName()));

                mKeywordSearchLoaded = true;
"""),
    ],
}

root = Path(sys.argv[1])
if MARKER in (root / (SEARCH + ".cpp")).read_text(encoding="utf-8"):
    print("The dialogue keyword options are already applied.")
    raise SystemExit

results = {}
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
    raw = path.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
        text = text.replace(old, new, 1)
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text
for name, text in NEW_FILES.items():
    results[root / name] = text

for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Applied the dialogue keyword options.")
