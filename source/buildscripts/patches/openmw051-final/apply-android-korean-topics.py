#!/usr/bin/env python3
"""Port Korean topic matching, BOM sidecars, captions and journal index to OpenMW 0.51.

Derived from the tested KR15 native patches (see source/tools/KOREAN-TOPICS.md).
Require exact source anchors, validate all edits before writing, and fail closed
on a partially applied patch. Unrelated source edits are preserved.
"""
from pathlib import Path
import sys

MARKER = "OPENMW_ANDROID_051_KOREAN_TOPICS"
MARKER_FILE = "apps/openmw/mwdialogue/keywordsearch.cpp"

EDITS = {
    'apps/openmw/mwdialogue/keywordsearch.cpp': [
        (
'''#include "keywordsearch.hpp"

#include <algorithm>
#include <stdexcept>

#include <components/misc/strings/algorithm.hpp>
#include <components/misc/strings/lower.hpp>
#include <components/translation/translation.hpp>

namespace
''',
'''#include "keywordsearch.hpp"

#include <algorithm>
#include <iterator>
#include <stdexcept>

#include <components/misc/strings/algorithm.hpp>
#include <components/misc/strings/lower.hpp>
#include <components/translation/koreantext.hpp>
#include <components/translation/translation.hpp>

namespace
''',
        ),
        (
'''        if (lastNonAsteriskPos == std::string_view::npos)
            return {};
        return phrase.substr(0, lastNonAsteriskPos + 1);
    }
}

''',
'''        if (lastNonAsteriskPos == std::string_view::npos)
            return {};
        return phrase.substr(0, lastNonAsteriskPos + 1);
    }

    // OPENMW_ANDROID_051_KOREAN_TOPICS
    using Translation::isHangulSyllable;

    // Permit Korean inflections without turning arbitrary word prefixes into hyperlinks.
    // Ambiguous inflections can still be linked explicitly with @...#.
    bool isKoreanParticle(std::string_view ending)
    {
        constexpr std::string_view endings[] = {
            "은", "는", "이", "가", "을", "를", "의", "에", "에서", "에게", "께", "께서", "께서는",
            "한테", "한테서", "로", "으로", "와", "과", "랑", "이랑", "하고", "도", "만",
            "라는", "이라는", "란", "이란",
            "까지", "부터", "조차", "마저", "처럼", "같이", "보다", "밖에", "라도",
            "이라도", "나", "이나", "든", "이든", "든지", "이든지", "라고", "이라고",
            "이라", "이라면", "에서부터", "에게서", "에는", "에서는", "에게는",
            "에게도", "으로는", "로는", "들의", "들은", "들을", "들이", "들과", "들"
        };
        return std::find(std::begin(endings), std::end(endings), ending) != std::end(endings);
    }

    bool hasKoreanDisplayBoundary(std::string_view keyword, std::string_view before, std::string_view after)
    {
        if (!isHangulSyllable(keyword))
            return true;

        // The Korean work topic shares its spelling with the generic noun
        // meaning "thing/event". Spelling boundaries cannot disambiguate it.
        // Keep explicit @일# links and the unambiguous keyword "일거리".
        if (keyword == "일")
            return false;

        // "싫은" must not match "은", nor may a compound name like
        // "하지-에이" link its second half to the independent topic "에이".
        if (before.size() >= 3 && isHangulSyllable(before.substr(before.size() - 3)))
            return false;
        constexpr std::string_view joiners[] = { "-", "·", "‐", "‑", "–", "—" };
        for (std::string_view joiner : joiners)
        {
            if (before.size() >= joiner.size() + 3 && before.ends_with(joiner)
                && isHangulSyllable(before.substr(before.size() - joiner.size() - 3, 3)))
                return false;
        }

        // Only a trailing Hangul syllable needs Korean suffix handling.
        if (!isHangulSyllable(keyword.substr(keyword.size() - 3)))
            return true;

        std::size_t suffixBytes = 0;
        while (suffixBytes + 3 <= after.size() && isHangulSyllable(after.substr(suffixBytes, 3)))
            suffixBytes += 3;

        if (suffixBytes == 0)
        {
            // Keep prefixes from being linked inside hyphenated Korean compounds.
            for (std::string_view joiner : joiners)
            {
                if (after.starts_with(joiner) && after.size() >= joiner.size() + 3
                    && isHangulSyllable(after.substr(joiner.size(), 3)))
                    return false;
            }
            return true;
        }

        const std::string_view suffix = after.substr(0, suffixBytes);
        // "빛나" is a verb, not the independent topic "빛" + a particle.
        // For one-syllable topics, bare "나" is especially ambiguous.
        if (keyword.size() == 3 && suffix == "나")
            return false;

        // Common attached particles and noun-predicate endings.
        constexpr std::string_view extendedSuffixes[] = {
            "에서만", "에서부터", "으로부터", "에게만", "에만", "에도",
            "이라고", "이라서", "이다", "입니다", "이었다", "이었던",
            "이었지만", "이지만", "였고", "였다", "였습니다",
            "이군", "이군요", "이오", "이요", "이네", "이네요", "이지",
            "이지요", "이죠", "이야", "이랍니다", "이라네", "이라오",
            "인가", "입니까", "입죠", "일세", "이더군", "이더군요",
            "이었소", "이었네", "이었지", "이었어", "이었습니다"
        };
        const auto isEnding = [&](std::string_view ending) {
            return isKoreanParticle(ending)
                || std::find(std::begin(extendedSuffixes), std::end(extendedSuffixes), ending)
                    != std::end(extendedSuffixes);
        };
        // Short topic nouns such as "말" also occur inside the verb "말라는"
        // ("do not..."); avoid introducing false links for one-syllable topics.
        if (keyword.size() == 3
            && (suffix == "라는" || suffix == "이라는" || suffix == "란" || suffix == "이란"))
            return false;
        if (isEnding(suffix))
            return true;

        // Common Korean predicate/relationship endings, but only for longer noun
        // topics: the single-syllable "말" inside "말인" is too ambiguous.
        constexpr std::string_view contextualNounEndings[] = {
            "와의", "과의", "인", "이자", "임을", "였어", "야"
        };
        if (keyword.size() >= 6
            && std::find(std::begin(contextualNounEndings), std::end(contextualNounEndings), suffix)
                != std::end(contextualNounEndings))
            return true;

        // A few translated topic keywords themselves end in a conjugated verb
        // stem ("...하겠", "...이끈다"). Treat their attested following
        // endings as verbal grammar, not noun particles (issue #42).
        constexpr std::string_view futureVerbEndings[] = { "소", "네", "다면", "습니다", "다고", "어요", "다" };
        if (keyword.size() >= 6 && keyword.ends_with("겠")
            && std::find(std::begin(futureVerbEndings), std::end(futureVerbEndings), suffix)
                != std::end(futureVerbEndings))
            return true;
        if (keyword.find(' ') != std::string_view::npos && keyword.ends_with("다") && suffix == "면")
            return true;

        // Zero-coda nouns take predicate and vocative endings WITHOUT "이":
        // "도망친 노예요", "아내지", "아주라의 바보다", "생명 없는 자여".
        // Do not accept these after one-syllable topics (말/행), nouns with a
        // final consonant, or before longer unrecognized compound tails.
        if (keyword.size() >= 6)
        {
            const std::string_view last = keyword.substr(keyword.size() - 3);
            const auto a = static_cast<unsigned char>(last[0]);
            const auto b = static_cast<unsigned char>(last[1]);
            const auto c = static_cast<unsigned char>(last[2]);
            const char32_t syllable = ((a & 0x0f) << 12) | ((b & 0x3f) << 6) | (c & 0x3f);
            if ((syllable - 0xac00) % 28 == 0)
            {
                constexpr std::string_view zeroCodaNounEndings[] = {
                    "다", "요", "지", "지만", "라", "라면", "여", "로서"
                };
                if (std::find(std::begin(zeroCodaNounEndings), std::end(zeroCodaNounEndings), suffix)
                    != std::end(zeroCodaNounEndings))
                    return true;
            }
        }

        // Plural nouns take case particles too: "블레이드 교관들에", "길드원들에게".
        // Keep the longest noun topic rather than falling back to a short prefix.
        return suffix.starts_with("들") && suffix.size() > std::string_view("들").size()
            && isEnding(suffix.substr(std::string_view("들").size()));
    }
}

''',
        ),
        (
'''        mRoot.mKeyword.clear();
    }

    void KeywordSearch::highlightKeywords(Point beg, Point end, std::vector<Match>& out) const
    {
        std::vector<Match> matches;
        for (Point i = beg; i != end; ++i)
''',
'''        mRoot.mKeyword.clear();
    }

    void KeywordSearch::highlightKeywords(Point beg, Point end, std::vector<Match>& out, bool overlaps) const
    {
        std::vector<Match> matches;
        for (Point i = beg; i != end; ++i)
''',
        ),
        (
'                Point prev = i;\n                --prev;\n                constexpr std::string_view wordSeparators = "\\n\\r \\t\'\\"([";\n                if (wordSeparators.find(*prev) == std::string_view::npos)\n                    continue;\n            }\n\n',
'                Point prev = i;\n                --prev;\n                constexpr std::string_view wordSeparators = "\\n\\r \\t\'\\"([";\n                if (wordSeparators.find(*prev) == std::string_view::npos\n                    && !isHangulSyllable(std::string_view(i, end)))\n                    continue;\n            }\n\n',
        ),
        (
'''                {
                    std::string_view remainingText(it + 1, end);
                    std::string_view remainingKeyword = std::string_view(current->mKeyword).substr(it + 1 - i);
                    if (Misc::StringUtils::ciStartsWith(remainingText, remainingKeyword))
                        matches.emplace_back(i, i + current->mKeyword.size(), current->mTopicId);
                }
            }
        }
        // resolve overlapping keywords
        while (!matches.empty())
        {
''',
'''                {
                    std::string_view remainingText(it + 1, end);
                    std::string_view remainingKeyword = std::string_view(current->mKeyword).substr(it + 1 - i);
                    if (Misc::StringUtils::ciStartsWith(remainingText, remainingKeyword)
                        && hasKoreanDisplayBoundary(current->mKeyword, std::string_view(beg, i),
                            std::string_view(i + current->mKeyword.size(), end)))
                        matches.emplace_back(i, i + current->mKeyword.size(), current->mTopicId);
                }
            }
        }
        // Discovery retains additional Korean matches, but all other
        // languages still use the original longest-match resolution.
        std::vector<Match> koreanDiscovery;
        if (overlaps)
            for (const Match& match : matches)
                if (isHangulSyllable(match.getDisplayName()))
                    koreanDiscovery.push_back(match);
        // resolve overlapping keywords
        while (!matches.empty())
        {
''',
        ),
        (
'''                matches, [&](const Match& match) { return match.mBeg < keyword.mEnd && match.mEnd > keyword.mBeg; });
        }

        std::sort(out.begin(), out.end(), [](const Match& left, const Match& right) { return left.mBeg < right.mBeg; });
    }

''',
'''                matches, [&](const Match& match) { return match.mBeg < keyword.mEnd && match.mEnd > keyword.mBeg; });
        }

        for (const Match& match : koreanDiscovery)
            if (std::none_of(out.begin(), out.end(), [&](const Match& existing) {
                    return existing.mBeg == match.mBeg && existing.mEnd == match.mEnd
                        && existing.mTopicId == match.mTopicId;
                }))
                out.push_back(match);
        std::sort(out.begin(), out.end(), [](const Match& left, const Match& right) { return left.mBeg < right.mBeg; });
    }

''',
        ),
        (
'''    }

    std::vector<KeywordSearch::Match> KeywordSearch::parseHyperText(
        const std::string& text, const Translation::Storage& storage) const
    {
        std::vector<Match> matches;
        size_t posEnd = std::string::npos;
''',
'''    }

    std::vector<KeywordSearch::Match> KeywordSearch::parseHyperText(
        const std::string& text, const Translation::Storage& storage, bool overlaps) const
    {
        std::vector<Match> matches;
        size_t posEnd = std::string::npos;
''',
        ),
        (
'''            if (posBegin != std::string::npos && posEnd != std::string::npos)
            {
                if (posBegin != iterationPos)
                    highlightKeywords(text.begin() + iterationPos, text.begin() + posBegin, matches);

                Match token;
                token.mExplicit = true;
''',
'''            if (posBegin != std::string::npos && posEnd != std::string::npos)
            {
                if (posBegin != iterationPos)
                    highlightKeywords(text.begin() + iterationPos, text.begin() + posBegin, matches, overlaps);

                Match token;
                token.mExplicit = true;
''',
        ),
        (
'''                token.mTopicId.append(id.size() - token.mTopicId.size(), '*');
                token.mTopicId = Misc::StringUtils::lowerCase(storage.topicStandardForm(token.mTopicId));

                matches.push_back(std::move(token));

                iterationPos = posEnd + 1;
            }
            else
            {
                if (iterationPos < text.size())
                    highlightKeywords(text.begin() + iterationPos, text.end(), matches);
                break;
            }
        }
''',
'''                token.mTopicId.append(id.size() - token.mTopicId.size(), '*');
                token.mTopicId = Misc::StringUtils::lowerCase(storage.topicStandardForm(token.mTopicId));

                // Old translation data marked verbs such as "작동" as the work
                // topic, and even marked the last syllable of "만일"/"소행일".
                // Strip their visible markup but do not make them clickable.
                const bool invalidWorkTag = token.mTopicId == "일"
                    && ((id != "일" && id != "일거리")
                        || (posBegin >= 3 && isHangulSyllable(std::string_view(text).substr(posBegin - 3, 3))));
                if (invalidWorkTag)
                    token.mTopicId.clear();

                if (!invalidWorkTag || !overlaps)
                    matches.push_back(std::move(token));

                iterationPos = posEnd + 1;
            }
            else
            {
                if (iterationPos < text.size())
                    highlightKeywords(text.begin() + iterationPos, text.end(), matches, overlaps);
                break;
            }
        }
''',
        ),
    ],
    'apps/openmw/mwdialogue/keywordsearch.hpp': [
        (
'''
        void seed(std::string_view keyword, std::string_view value);
        void clear();
        void highlightKeywords(Point beg, Point end, std::vector<Match>& out) const;
        std::vector<KeywordSearch::Match> parseHyperText(
            const std::string& text, const Translation::Storage& storage) const;
    };

}
''',
'''
        void seed(std::string_view keyword, std::string_view value);
        void clear();
        void highlightKeywords(Point beg, Point end, std::vector<Match>& out, bool overlaps = false) const;
        std::vector<KeywordSearch::Match> parseHyperText(
            const std::string& text, const Translation::Storage& storage, bool overlaps = false) const;
    };

}
''',
        ),
    ],
    'apps/openmw/mwdialogue/dialoguemanagerimp.cpp': [
        (
'''            mKeywordSearch.clear();

            for (const ESM::Dialogue& topic : dialogue)
                mKeywordSearch.seed(mTranslationDataStorage.topicKeyword(topic.mStringId), topic.mStringId);

            mKeywordSearchInitialized = true;
        }
''',
'''            mKeywordSearch.clear();

            for (const ESM::Dialogue& topic : dialogue)
            {
                mKeywordSearch.seed(mTranslationDataStorage.topicKeyword(topic.mStringId), topic.mStringId);
                const std::string topicId = Misc::StringUtils::lowerCase(topic.mStringId);
                for (std::string_view alias : mTranslationDataStorage.topicKeywordAliases(topicId))
                    mKeywordSearch.seed(alias, topicId);
            }

            mKeywordSearchInitialized = true;
        }
''',
        ),
        (
'''    {
        std::vector<ESM::RefId> topicIdList;

        std::vector<KeywordSearch::Match> matches = getKeywordSearch().parseHyperText(text, mTranslationDataStorage);

        for (const auto& match : matches)
            topicIdList.push_back(ESM::RefId::stringRefId(match.mTopicId));

        return topicIdList;
    }
''',
'''    {
        std::vector<ESM::RefId> topicIdList;

        std::vector<KeywordSearch::Match> matches = getKeywordSearch().parseHyperText(text, mTranslationDataStorage, true);

        for (const auto& match : matches)
        {
            auto topicId = ESM::RefId::stringRefId(match.mTopicId);
            if (!match.mExplicit)
            {
                const auto canonical = ESM::RefId::stringRefId(
                    mTranslationDataStorage.canonicalTopicId(Misc::StringUtils::lowerCase(match.mTopicId)));
                if (canonical != topicId && mActorKnownTopics.contains(canonical))
                    topicId = canonical;
            }
            topicIdList.push_back(topicId);
        }

        return topicIdList;
    }
''',
        ),
    ],
    'components/translation/translation.cpp': [
        (
'''#include "translation.hpp"

#include <fstream>

#include <components/misc/pathhelpers.hpp>

namespace Translation
{
''',
'''#include "translation.hpp"

#include "koreantext.hpp"

#include <fstream>
#include <algorithm>

#include <components/misc/pathhelpers.hpp>
#include <components/misc/strings/lower.hpp>

namespace Translation
{
''',
        ),
        (
'''        loadData(mCellNamesTranslations, esmNameNoExtension, "cel", dataFileCollections);
        loadData(mPhraseForms, esmNameNoExtension, "top", dataFileCollections);
        loadData(mKeywords, esmNameNoExtension, "mrk", dataFileCollections);
    }

    void Storage::loadData(ContainerType& container, std::string_view fileNameNoExtension, std::string_view extension,
''',
'''        loadData(mCellNamesTranslations, esmNameNoExtension, "cel", dataFileCollections);
        loadData(mPhraseForms, esmNameNoExtension, "top", dataFileCollections);
        loadData(mKeywords, esmNameNoExtension, "mrk", dataFileCollections);
        loadData(mJournalKeywords, esmNameNoExtension, "jrn", dataFileCollections);
        loadData(mTopicDisplayNames, esmNameNoExtension, "dsp", dataFileCollections);
    }

    void Storage::loadData(ContainerType& container, std::string_view fileNameNoExtension, std::string_view extension,
''',
        ),
        (
'''        const Files::MultiDirCollection& collection = dataFileCollections.getCollection(extension);
        if (collection.doesExist(fileName))
        {
            std::ifstream stream(collection.getPath(fileName));

            if (!stream.is_open())
                throw std::runtime_error("failed to open translation file: " + fileName);
''',
'''        const Files::MultiDirCollection& collection = dataFileCollections.getCollection(extension);
        if (collection.doesExist(fileName))
        {
            std::ifstream stream(collection.getPath(fileName), std::ios::binary);

            if (!stream.is_open())
                throw std::runtime_error("failed to open translation file: " + fileName);
''',
        ),
        (
"    void Storage::loadDataFromStream(ContainerType& container, std::istream& stream)\n    {\n        std::string line;\n        while (!stream.eof() && !stream.fail())\n        {\n            std::getline(stream, line);\n            if (!line.empty() && *line.rbegin() == '\\r')\n                line.resize(line.size() - 1);\n\n            if (!line.empty())\n            {\n                const std::string_view utf8 = mEncoder->getUtf8(line);\n\n                size_t tabPos = utf8.find('\\t');\n                if (tabPos != std::string::npos && tabPos > 0 && tabPos < utf8.size() - 1)\n",
'    void Storage::loadDataFromStream(ContainerType& container, std::istream& stream)\n    {\n        std::string line;\n        bool firstLine = true;\n        bool utf8BomMode = false;\n        while (!stream.eof() && !stream.fail())\n        {\n            std::getline(stream, line);\n            if (!line.empty() && *line.rbegin() == \'\\r\')\n                line.resize(line.size() - 1);\n\n            if (firstLine)\n            {\n                firstLine = false;\n                if (line.compare(0, 3, "\\xEF\\xBB\\xBF") == 0)\n                {\n                    utf8BomMode = true;\n                    line.erase(0, 3);\n                }\n            }\n\n            if (!line.empty())\n            {\n                const std::string_view utf8 = utf8BomMode ? std::string_view(line) : mEncoder->getUtf8(line);\n\n                size_t tabPos = utf8.find(\'\\t\');\n                if (tabPos != std::string::npos && tabPos > 0 && tabPos < utf8.size() - 1)\n',
        ),
        (
'''        return entry->second;
    }

    void Storage::addPhraseForm(std::string_view phrase, std::string_view topicId)
    {
        mPhraseForms.emplace(phrase, topicId);
    }

    void Storage::setEncoder(ToUTF8::Utf8Encoder* encoder)
''',
'''        return entry->second;
    }

    std::string_view Storage::topicDisplayName(std::string_view topicId) const
    {
        const auto entry = mTopicDisplayNames.find(topicId);
        if (entry != mTopicDisplayNames.end())
            return entry->second;

        const auto keyword = topicKeyword(topicId);
        return containsHangulSyllable(keyword) ? keyword : topicId;
    }

    std::vector<std::string_view> Storage::topicKeywordAliases(std::string_view topicId) const
    {
        std::vector<std::string_view> result;
        if (!containsHangulSyllable(topicId))
            return result;
        for (const auto& [source, keyword] : mKeywords)
        {
            const std::string sourceId = Misc::StringUtils::lowerCase(source);
            if (canonicalTopicId(sourceId) == topicId)
            {
                if (sourceId != topicId)
                    result.emplace_back(keyword);
                if (std::none_of(source.begin(), source.end(), [](unsigned char c) { return c >= 0x80; })
                    && containsHangulSyllable(keyword))
                    result.emplace_back(source);
            }
        }
        return result;
    }

    std::string_view Storage::canonicalTopicId(std::string_view topicId) const
    {
        const auto nonAscii = [](unsigned char c) { return c >= 0x80; };
        if (std::any_of(topicId.begin(), topicId.end(), nonAscii))
            return topicId;
        const auto found = mPhraseForms.find(Misc::StringUtils::lowerCase(topicId));
        if (found == mPhraseForms.end())
            return topicId;
        const std::string_view target = found->second;
        // TOP phrase forms also contain Korean homonyms and inflections. They
        // must not reinterpret an already canonical Korean dialogue ID.
        return containsHangulSyllable(target) ? target : topicId;
    }

    void Storage::addPhraseForm(std::string_view phrase, std::string_view topicId)
    {
        mPhraseForms.emplace(phrase, topicId);
    }

    std::vector<std::string_view> Storage::journalKeywords(std::string_view topicId) const
    {
        std::vector<std::string_view> result;
        for (const auto& [phrase, target] : mJournalKeywords)
        {
            if (target == topicId)
                result.emplace_back(phrase);
        }
        return result;
    }

    void Storage::setEncoder(ToUTF8::Utf8Encoder* encoder)
''',
        ),
    ],
    'components/translation/translation.hpp': [
        (
'''
#include <components/files/collections.hpp>
#include <components/toutf8/toutf8.hpp>

namespace Translation
{
''',
'''
#include <components/files/collections.hpp>
#include <components/toutf8/toutf8.hpp>
#include <vector>

namespace Translation
{
''',
        ),
        (
'''        // The phrase that will act as the hyperlink for the given topic ID
        std::string_view topicKeyword(std::string_view phrase) const;

        // Manual population for testing
        void addPhraseForm(std::string_view phrase, std::string_view topicId);

''',
'''        // The phrase that will act as the hyperlink for the given topic ID
        std::string_view topicKeyword(std::string_view phrase) const;

        // Optional display-only title; does not affect dialogue IDs or keyword matching.
        std::string_view topicDisplayName(std::string_view topicId) const;

        // Regional English IDs may share a canonical Korean core topic.
        std::vector<std::string_view> topicKeywordAliases(std::string_view topicId) const;

        std::string_view canonicalTopicId(std::string_view topicId) const;

        // Explicit, reviewed aliases for journal text, including text stored in older saves.
        std::vector<std::string_view> journalKeywords(std::string_view topicId) const;

        // Manual population for testing
        void addPhraseForm(std::string_view phrase, std::string_view topicId);

''',
        ),
        (
'''        void loadDataFromStream(ContainerType& container, std::istream& stream);

        ToUTF8::Utf8Encoder* mEncoder;
        ContainerType mCellNamesTranslations, mKeywords, mPhraseForms;
    };
}

''',
'''        void loadDataFromStream(ContainerType& container, std::istream& stream);

        ToUTF8::Utf8Encoder* mEncoder;
        ContainerType mCellNamesTranslations, mKeywords, mPhraseForms, mJournalKeywords, mTopicDisplayNames;
    };
}

''',
        ),
    ],
    'apps/openmw/mwgui/dialogue.cpp': [
        (
'''#include <components/debug/debuglog.hpp>
#include <components/esm3/loadcrea.hpp>
#include <components/settings/values.hpp>
#include <components/translation/translation.hpp>
#include <components/widgets/box.hpp>
#include <components/widgets/list.hpp>
''',
'''#include <components/debug/debuglog.hpp>
#include <components/esm3/loadcrea.hpp>
#include <components/settings/values.hpp>
#include <components/translation/koreantext.hpp>
#include <components/translation/translation.hpp>
#include <components/widgets/box.hpp>
#include <components/widgets/list.hpp>
''',
        ),
        (
'''        if (!mTitle.empty())
        {
            BookTypesetter::Style* title = typesetter->createStyle({}, colors.header, false);
            typesetter->write(title, mTitle);
            typesetter->sectionBreak();
        }

''',
'''        if (!mTitle.empty())
        {
            BookTypesetter::Style* title = typesetter->createStyle({}, colors.header, false);
            typesetter->write(title, translationStorage.topicDisplayName(mTitle));
            typesetter->sectionBreak();
        }

''',
        ),
        (
'''        MWBase::WindowManager& windowManager = *MWBase::Environment::get().getWindowManager();
        const Translation::Storage& translationStorage = windowManager.getTranslationDataStorage();

        for (const auto& keyword : mKeywords)
        {
            std::string topicId = Misc::StringUtils::lowerCase(keyword);
            mTopicsList->addItem(keyword, sVerticalPadding);

            auto t = std::make_unique<Topic>(keyword);
            mKeywordSearch.seed(translationStorage.topicKeyword(keyword), topicId);
''',
'''        MWBase::WindowManager& windowManager = *MWBase::Environment::get().getWindowManager();
        const Translation::Storage& translationStorage = windowManager.getTranslationDataStorage();

        // Prefer a known canonical topic over its old English ID when their
        // translated keywords coincide; retain English-only saved topics below.
        for (const auto& keyword : mKeywords)
        {
            const std::string topicId = Misc::StringUtils::lowerCase(keyword);
            if (Translation::containsHangulSyllable(topicId)
                && translationStorage.canonicalTopicId(topicId) == topicId)
            {
                mKeywordSearch.seed(translationStorage.topicKeyword(keyword), topicId);
                for (std::string_view alias : translationStorage.topicKeywordAliases(topicId))
                    mKeywordSearch.seed(alias, topicId);
            }
        }

        for (const auto& keyword : mKeywords)
        {
            std::string topicId = Misc::StringUtils::lowerCase(keyword);
            // Keep the original dialogue ID for selection and saved games.
            // Use optional display-only aliases, then fall back to regional MRK.
            mTopicsList->addItem(keyword, sVerticalPadding, translationStorage.topicDisplayName(keyword));

            auto t = std::make_unique<Topic>(keyword);
            mKeywordSearch.seed(translationStorage.topicKeyword(keyword), topicId);
''',
        ),
    ],
    'apps/openmw/mwgui/journalviewmodel.cpp': [
        (
'''#include "journalviewmodel.hpp"

#include <unordered_map>

#include <MyGUI_LanguageManager.h>

#include <components/misc/strings/algorithm.hpp>
#include <components/translation/translation.hpp>

#include "../mwbase/environment.hpp"
''',
'''#include "journalviewmodel.hpp"
#include "journalindex.hpp"

#include <unordered_map>

#include <MyGUI_LanguageManager.h>

#include <components/misc/strings/algorithm.hpp>
#include <components/translation/koreantext.hpp>
#include <components/translation/translation.hpp>

#include "../mwbase/environment.hpp"
''',
        ),
        (
'''                for (const auto& [_, topic] : journal->getTopics())
                {
                    const std::string topicId = Misc::StringUtils::lowerCase(topic.getName());
                    mTopics[topicId] = &topic;
                    mKeywordSearch.seed(translationStorage.topicKeyword(topic.getName()), topicId);
                }

                mKeywordSearchLoaded = true;
''',
'''                for (const auto& [_, topic] : journal->getTopics())
                {
                    const std::string topicId = Misc::StringUtils::lowerCase(topic.getName());
                    if (Translation::containsHangulSyllable(topicId)
                        && translationStorage.canonicalTopicId(topicId) == topicId)
                    {
                        mKeywordSearch.seed(translationStorage.topicKeyword(topic.getName()), topicId);
                        mKeywordSearch.seed(topic.getName(), topicId);
                        for (std::string_view alias : translationStorage.topicKeywordAliases(topicId))
                            mKeywordSearch.seed(alias, topicId);
                        for (std::string_view alias : translationStorage.journalKeywords(topic.getName()))
                            mKeywordSearch.seed(alias, topicId);
                    }
                }

                for (const auto& [_, topic] : journal->getTopics())
                {
                    const std::string topicId = Misc::StringUtils::lowerCase(topic.getName());
                    mTopics[topicId] = &topic;
                    mKeywordSearch.seed(translationStorage.topicKeyword(topic.getName()), topicId);
                    // .mrk can replace the keyword with a dialogue-specific phrase.
                    // Keep the canonical name and reviewed journal aliases searchable too,
                    // without rewriting the text or timestamps stored in saved games.
                    if (Translation::containsHangulSyllable(topicId))
                        mKeywordSearch.seed(topic.getName(), topicId);
                    for (std::string_view keyword : translationStorage.journalKeywords(topic.getName()))
                        mKeywordSearch.seed(keyword, topicId);
                }

                mKeywordSearchLoaded = true;
''',
        ),
        (
'''        void visitTopicName(
            const MWDialogue::Topic& topic, std::function<void(std::string_view)> visitor) const override
        {
            visitor(topic.getName());
        }

        void visitTopicNamesStartingWith(
            Utf8Stream::UnicodeChar character, std::function<void(std::string_view)> visitor) const override
        {
            MWBase::Journal* journal = MWBase::Environment::get().getJournal();

            for (const auto& [_, topic] : journal->getTopics())
            {
                Utf8Stream stream(topic.getName());
                Utf8Stream::UnicodeChar first = Utf8Stream::toLowerUtf8(stream.peek());

                if (first != Utf8Stream::toLowerUtf8(character))
                    continue;

                visitor(topic.getName());
''',
'''        void visitTopicName(
            const MWDialogue::Topic& topic, std::function<void(std::string_view)> visitor) const override
        {
            const auto& translationStorage
                = MWBase::Environment::get().getWindowManager()->getTranslationDataStorage();
            visitor(translationStorage.topicDisplayName(topic.getName()));
        }

        void visitTopicNamesStartingWith(
            Utf8Stream::UnicodeChar character, std::function<void(std::string_view)> visitor) const override
        {
            MWBase::Journal* journal = MWBase::Environment::get().getJournal();
            const auto& translationStorage
                = MWBase::Environment::get().getWindowManager()->getTranslationDataStorage();

            for (const auto& [_, topic] : journal->getTopics())
            {
                // Group by the caption the player sees, not the stable DIAL ID.
                Utf8Stream stream(translationStorage.topicDisplayName(topic.getName()));
                if (stream.eof())
                    continue;
                Utf8Stream::UnicodeChar first = Utf8Stream::toLowerUtf8(stream.peek());

                if (!journalIndexMatches(first, character))
                    continue;

                visitor(topic.getName());
''',
        ),
    ],
    'apps/openmw/mwgui/journalbooks.cpp': [
        (
'''#include "journalbooks.hpp"

#include "../mwbase/environment.hpp"
#include "../mwbase/windowmanager.hpp"
''',
'''#include "journalbooks.hpp"
#include "journalindex.hpp"

#include "../mwbase/environment.hpp"
#include "../mwbase/windowmanager.hpp"
''',
        ),
        (
'''
    std::shared_ptr<TypesetBook> JournalBooks::createTopicIndexBook()
    {
        bool isRussian = (mEncoding == ToUTF8::WINDOWS_1251);

        std::shared_ptr<BookTypesetter> typesetter
            = isRussian ? createCyrillicJournalIndex() : createLatinJournalIndex();

        return typesetter->complete();
    }

    std::shared_ptr<BookTypesetter> JournalBooks::createLatinJournalIndex()
''',
'''
    std::shared_ptr<TypesetBook> JournalBooks::createTopicIndexBook()
    {
        mKoreanIndex = false;
        bool hasKoreanTopics = false;
        for (auto initial : koreanJournalInitials)
            mModel->visitTopicNamesStartingWith(initial, [&](std::string_view) { hasKoreanTopics = true; });
        if (hasKoreanTopics)
        {
            mKoreanIndex = true;
            return createKoreanJournalIndex()->complete();
        }

        bool isRussian = (mEncoding == ToUTF8::WINDOWS_1251);

        std::shared_ptr<BookTypesetter> typesetter
            = isRussian ? createCyrillicJournalIndex() : createLatinJournalIndex();

        return typesetter->complete();
    }

    std::shared_ptr<BookTypesetter> JournalBooks::createKoreanJournalIndex()
    {
        auto typesetter = BookTypesetter::create(92, 260);
        typesetter->setSectionAlignment(BookTypesetter::AlignCenter);
        mIndexPagesCount = 2;
        auto* body = typesetter->createStyle({}, MyGUI::Colour::Black);
        const auto& colours = MWBase::Environment::get().getWindowManager()->getTextColours();
        constexpr std::array<std::string_view, 16> labels{
            "ㄱ", "ㄴ", "ㄷ", "ㄹ", "ㅁ", "ㅂ", "ㅅ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ", "A-Z", "#" };
        for (size_t i = 0; i < labels.size(); ++i)
        {
            if (i == 8)
                typesetter->sectionBreak(260); // Force the second column even with a small font.
            auto id = i < koreanJournalInitials.size() ? koreanJournalInitials[i]
                                                     : Utf8Stream::UnicodeChar(i == 14 ? '*' : '#');
            auto* style = typesetter->createHotStyle(
                body, colours.journalTopic, colours.journalTopicOver, colours.journalTopicPressed, id);
            typesetter->write(style, "( " + std::string(labels[i]) + " )");
            typesetter->lineBreak();
        }
        return typesetter;
    }

    std::shared_ptr<BookTypesetter> JournalBooks::createLatinJournalIndex()
''',
        ),
    ],
    'apps/openmw/mwgui/journalbooks.hpp': [
        (
'''
        ToUTF8::FromType mEncoding;
        int mIndexPagesCount;

    private:
        std::shared_ptr<BookTypesetter> createTypesetter();
        std::shared_ptr<BookTypesetter> createLatinJournalIndex();
        std::shared_ptr<BookTypesetter> createCyrillicJournalIndex();
    };
}
''',
'''
        ToUTF8::FromType mEncoding;
        int mIndexPagesCount;
        bool mKoreanIndex{ false };

    private:
        std::shared_ptr<BookTypesetter> createTypesetter();
        std::shared_ptr<BookTypesetter> createLatinJournalIndex();
        std::shared_ptr<BookTypesetter> createKoreanJournalIndex();
        std::shared_ptr<BookTypesetter> createCyrillicJournalIndex();
    };
}
''',
        ),
    ],
    'apps/openmw/mwgui/journalwindow.cpp': [
        (
'''#include "journalwindow.hpp"

#include <set>
#include <stack>
''',
'''#include "journalwindow.hpp"
#include "journalindex.hpp"

#include <set>
#include <stack>
''',
        ),
        (
'''#include <MyGUI_TextBox.h>

#include <components/misc/strings/algorithm.hpp>
#include <components/widgets/imagebutton.hpp>
#include <components/widgets/list.hpp>

''',
'''#include <MyGUI_TextBox.h>

#include <components/misc/strings/algorithm.hpp>
#include <components/translation/translation.hpp>
#include <components/widgets/imagebutton.hpp>
#include <components/widgets/list.hpp>

''',
        ),
        (
'''            if (!mTopicIndexBook)
                mTopicIndexBook = createTopicIndexBook();

            if (mIndexPagesCount == 3)
            {
                getPage(LeftTopicIndex)->showPage(mTopicIndexBook, 0);
''',
'''            if (!mTopicIndexBook)
                mTopicIndexBook = createTopicIndexBook();

            if (mKoreanIndex)
            {
                mIndexRowCount = 8;
                mSelectedIndex %= 16;
            }
            else
            {
                mIndexRowCount = mEncoding == ToUTF8::WINDOWS_1251 ? MWGui::getCyrillicIndexPageCount() : 13;
                mSelectedIndex %= mEncoding == ToUTF8::WINDOWS_1251 ? 30 : 26;
            }

            if (mIndexPagesCount == 3)
            {
                getPage(LeftTopicIndex)->showPage(mTopicIndexBook, 0);
''',
        ),
        (
'''            Gui::MWList* list = getWidget<Gui::MWList>(TopicsList);
            list->clear();

            AddNamesToList add(list);

            mModel->visitTopicNamesStartingWith(index, add);

            list->adjustSize();

''',
'''            Gui::MWList* list = getWidget<Gui::MWList>(TopicsList);
            list->clear();

            const auto& translationStorage
                = MWBase::Environment::get().getWindowManager()->getTranslationDataStorage();
            mModel->visitTopicNamesStartingWith(index, [list, &translationStorage](std::string_view topicId) {
                // Clicks still use the original ID; only the caption is localized.
                list->addItem(topicId, 0, translationStorage.topicDisplayName(topicId));
            });

            list->adjustSize();

''',
        ),
        (
'''        {
            setIndexControllerFocus(false);

            int numChars = mEncoding == ToUTF8::WINDOWS_1251 ? 30 : 26;
            size_t col = mSelectedIndex / mIndexRowCount;

            if (offset == -1) // Up
''',
'''        {
            setIndexControllerFocus(false);

            int numChars = mKoreanIndex ? 16 : (mEncoding == ToUTF8::WINDOWS_1251 ? 30 : 26);
            size_t col = mSelectedIndex / mIndexRowCount;

            if (offset == -1) // Up
''',
        ),
        (
'''                        russianOffset++; // 27, not 28, because of skipping char 26
                    bool isRussian = (mEncoding == ToUTF8::WINDOWS_1251);
                    size_t ch = isRussian ? mSelectedIndex + russianOffset : mSelectedIndex + 'A';
                    notifyIndexLinkClicked(static_cast<Utf8Stream::UnicodeChar>(ch));
                }
            }
''',
'''                        russianOffset++; // 27, not 28, because of skipping char 26
                    bool isRussian = (mEncoding == ToUTF8::WINDOWS_1251);
                    size_t ch = isRussian ? mSelectedIndex + russianOffset : mSelectedIndex + 'A';
                    if (mKoreanIndex)
                        ch = mSelectedIndex < MWGui::koreanJournalInitials.size() ? MWGui::koreanJournalInitials[mSelectedIndex]
                                                                         : (mSelectedIndex == 14 ? '*' : '#');
                    notifyIndexLinkClicked(static_cast<Utf8Stream::UnicodeChar>(ch));
                }
            }
''',
        ),
    ],
    'components/widgets/list.cpp': [
        (
'''                MyGUI::Align::Top | MyGUI::Align::Left | MyGUI::Align::Stretch, getName() + "_ScrollView");
    }

    void MWList::addItem(std::string_view name, int verticalPadding)
    {
        mItems.emplace_back(name, verticalPadding);
    }

    void MWList::addSeparator()
''',
'''                MyGUI::Align::Top | MyGUI::Align::Left | MyGUI::Align::Stretch, getName() + "_ScrollView");
    }

    void MWList::addItem(std::string_view name, int verticalPadding, std::string_view caption)
    {
        mItems.emplace_back(name, verticalPadding, caption);
    }

    void MWList::addSeparator()
''',
        ),
        (
'''                MyGUI::Button* button = mScrollView->createWidget<MyGUI::Button>(mListItemSkin,
                    MyGUI::IntCoord(0, mItemHeight, mScrollView->getSize().width - scrollBarWidth - 2, 24),
                    MyGUI::Align::Left | MyGUI::Align::Top, getName() + "_item_" + item.mName);
                button->setCaption(item.mName);
                button->getSubWidgetText()->setWordWrap(true);
                button->getSubWidgetText()->setTextAlign(MyGUI::Align::Left);
                button->eventMouseWheel += MyGUI::newDelegate(this, &MWList::onMouseWheelMoved);
''',
'''                MyGUI::Button* button = mScrollView->createWidget<MyGUI::Button>(mListItemSkin,
                    MyGUI::IntCoord(0, mItemHeight, mScrollView->getSize().width - scrollBarWidth - 2, 24),
                    MyGUI::Align::Left | MyGUI::Align::Top, getName() + "_item_" + item.mName);
                button->setCaption(item.mCaption);
                button->getSubWidgetText()->setWordWrap(true);
                button->getSubWidgetText()->setTextAlign(MyGUI::Align::Left);
                button->eventMouseWheel += MyGUI::newDelegate(this, &MWList::onMouseWheelMoved);
''',
        ),
        (
'''
    void MWList::onItemSelected(MyGUI::Widget* sender)
    {
        std::string name = sender->castType<MyGUI::Button>()->getCaption();
        int id = *sender->getUserData<int>();
        eventItemSelected(name, id);
        eventWidgetSelected(sender);
    }
''',
'''
    void MWList::onItemSelected(MyGUI::Widget* sender)
    {
        int id = *sender->getUserData<int>();
        // The callback may rebuild the list; keep its original ID alive.
        const auto& item = mItems.at(static_cast<size_t>(id));
        std::string name = sender->castType<MyGUI::Button>()->getCaption();
        if (item.mCaption != item.mName)
            name = item.mName;
        eventItemSelected(name, id);
        eventWidgetSelected(sender);
    }
''',
        ),
    ],
    'components/widgets/list.hpp': [
        (
'''        void adjustSize();

        void sort();
        void addItem(std::string_view name, int verticalPadding = 0);
        void addSeparator(); ///< add a seperator between the current and the next item.
        void removeItem(const std::string& name);
        size_t getItemCount();
''',
'''        void adjustSize();

        void sort();
        void addItem(std::string_view name, int verticalPadding = 0, std::string_view caption = {});
        void addSeparator(); ///< add a seperator between the current and the next item.
        void removeItem(const std::string& name);
        size_t getItemCount();
''',
        ),
        (
'''        struct ListItemData
        {
            std::string mName;
            int mVPadding;

            ListItemData(std::string_view name, int verticalPadding)
                : mName(name)
                , mVPadding(verticalPadding)
            {
            }
''',
'''        struct ListItemData
        {
            std::string mName;
            std::string mCaption;
            int mVPadding;

            ListItemData(std::string_view name, int verticalPadding, std::string_view caption)
                : mName(name)
                , mCaption(caption.empty() ? name : caption)
                , mVPadding(verticalPadding)
            {
            }
''',
        ),
    ],
}

NEW_FILES = {
    'components/translation/koreantext.hpp': '''#pragma once

#include <string_view>

namespace Translation
{
    // Korean Hangul syllables occupy three bytes in UTF-8.
    inline bool isHangulSyllable(std::string_view text)
    {
        if (text.size() < 3)
            return false;
        const auto a = static_cast<unsigned char>(text[0]);
        const auto b = static_cast<unsigned char>(text[1]);
        const auto c = static_cast<unsigned char>(text[2]);
        if ((a & 0xf0) != 0xe0 || (b & 0xc0) != 0x80 || (c & 0xc0) != 0x80)
            return false;
        const char32_t codepoint = ((a & 0x0f) << 12) | ((b & 0x3f) << 6) | (c & 0x3f);
        return codepoint >= 0xac00 && codepoint <= 0xd7a3;
    }

    inline bool containsHangulSyllable(std::string_view text)
    {
        for (std::size_t i = 0; i < text.size(); ++i)
            if (isHangulSyllable(text.substr(i)))
                return true;
        return false;
    }
}
''',
    'apps/openmw/mwgui/journalindex.hpp': '''#ifndef OPENMW_MWGUI_JOURNALINDEX_H
#define OPENMW_MWGUI_JOURNALINDEX_H

#include <array>
#include <components/misc/utf8stream.hpp>

namespace MWGui
{
    inline constexpr std::array<Utf8Stream::UnicodeChar, 14> koreanJournalInitials{
        0x3131, 0x3134, 0x3137, 0x3139, 0x3141, 0x3142, 0x3145,
        0x3147, 0x3148, 0x314a, 0x314b, 0x314c, 0x314d, 0x314e };

    constexpr Utf8Stream::UnicodeChar koreanJournalInitial(Utf8Stream::UnicodeChar first)
    {
        constexpr std::array<unsigned, 19> groups{ 0, 0, 1, 2, 2, 3, 4, 5, 5, 6, 6, 7, 8, 8, 9, 10, 11, 12, 13 };
        if (first >= 0xac00 && first <= 0xd7a3)
            return koreanJournalInitials[groups[(first - 0xac00) / (21 * 28)]];
        if (first >= 0x1100 && first <= 0x1112)
            return koreanJournalInitials[groups[first - 0x1100]];
        for (auto initial : koreanJournalInitials)
            if (first == initial)
                return initial;
        switch (first)
        {
            case 0x3132: return 0x3131;
            case 0x3138: return 0x3137;
            case 0x3143: return 0x3142;
            case 0x3146: return 0x3145;
            case 0x3149: return 0x3148;
            default: return 0;
        }
    }

    inline bool journalIndexMatches(Utf8Stream::UnicodeChar first, Utf8Stream::UnicodeChar selected)
    {
        first = Utf8Stream::toLowerUtf8(first);
        if (selected == '*')
            return first >= 'a' && first <= 'z';
        if (selected == '#')
            return !koreanJournalInitial(first) && !(first >= 'a' && first <= 'z');
        if (koreanJournalInitial(selected))
            return koreanJournalInitial(first) == koreanJournalInitial(selected);
        return first == Utf8Stream::toLowerUtf8(selected);
    }
}
#endif
''',
}


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply-android-korean-topics.py <openmw-source-dir>")
    root = Path(sys.argv[1])
    marker_file = root / MARKER_FILE
    sources = {name: (root / name).read_text(encoding="utf-8") for name in EDITS}
    if MARKER in sources[MARKER_FILE]:
        if not all(new in sources[name] for name, edits in EDITS.items() for _, new in edits):
            raise SystemExit("Incomplete or conflicting Korean topic patch")
        for name, new in NEW_FILES.items():
            path = root / name
            if not path.is_file() or path.read_text(encoding="utf-8") != new:
                raise SystemExit(f"Missing or conflicting Korean topic helper: {name}")
        print("Korean topic patch already applied.")
        return

    for name in NEW_FILES:
        if (root / name).exists():
            raise SystemExit(f"Conflicting pre-existing file: {name}")
    for name, edits in EDITS.items():
        text = sources[name]
        for old, new in edits:
            count = text.count(old)
            if count != 1:
                raise SystemExit(f"{name}: expected one exact source anchor, found {count}")
            text = text.replace(old, new, 1)
        sources[name] = text

    for name, text in sources.items():
        (root / name).write_text(text, encoding="utf-8", newline="\n")
    for name, text in NEW_FILES.items():
        (root / name).write_text(text, encoding="utf-8", newline="\n")
    print("Applied Korean topic matching, sidecars, captions and journal index.")


if __name__ == "__main__":
    main()
