#include <apps/openmw/mwgui/voicesubtitles.hpp>
#include <components/translation/translation.hpp>

#include <iostream>
#include <stdexcept>
#include <vector>

using namespace MWGui::VoiceSubtitles;
int checks = 0;
void check(bool pass, const char* label)
{
    ++checks;
    if (!pass)
        throw std::runtime_error(label);
}
int main()
{
    check(!isEnabled(nullptr), "unset opt-in");
    check(!isEnabled(""), "empty opt-in");
    check(!isEnabled("0"), "disabled opt-in");
    check(!isEnabled("true"), "strict flag");
    check(isEnabled("1"), "enabled flag");
    check(newSpeechId(0, 0) == 0, "no voice");
    check(newSpeechId(9, 9) == 0, "old voice remains after failed request");
    check(newSpeechId(9, 0) == 0, "no replacement voice");
    check(newSpeechId(9, 10) == 10, "replacement voice");
    check(newSpeechId(0, 1) == 1, "first voice");
    check(!expired(1, 2, 0, false), "ordinary timed message");
    check(expired(2, 2, 0, true), "ordinary exact timeout");
    check(!expired(100, 2, 10, true), "speech retained past text timeout");
    check(!expired(0, 2, 10, false), "speech stopped before the text time");
    check(expired(2, 2, 10, false), "speech stopped after the text time");
    check(!expired(0, 2, 10, true), "speech queued or paused");
    std::vector<std::uint64_t> messages;
    const auto push = [&](std::uint64_t id) {
        messages.push_back(id);
        const auto it = overflowCandidate(messages,id,[](auto n){return n;});
        if (it != messages.end())
            messages.erase(it);
    };
    for (int i=0;i<4;++i) push(0);
    check(messages == std::vector<std::uint64_t>{0,0,0}, "stock ordinary cap");
    push(1);push(2);push(3);
    check(messages == std::vector<std::uint64_t>{0,0,0,1,2,3}, "separate capacity");
    push(0);
    check(messages == std::vector<std::uint64_t>{0,0,1,2,3,0}, "notifications do not evict voices");
    push(4);
    check(messages == std::vector<std::uint64_t>{0,0,2,3,0,4}, "voices do not evict notifications");
    const Translation::Storage storage;
    check(plainDialogueCaption("Hello, world!",storage)=="Hello, world!","plain English");
    check(plainDialogueCaption("Go to @Balmora#.",storage)=="Go to Balmora.","English hyperlink");
    check(plainDialogueCaption("mail@example.com",storage)=="mail@example.com","unclosed marker");
    check(plainDialogueCaption("A @first# and @second\x7f#.",storage)=="A first and second.","two links and padding");
    const std::string korean = "\xed\x95\x9c\xea\xb5\xad\xec\x96\xb4";
    const std::string japanese = "\xe6\x97\xa5\xe6\x9c\xac\xe8\xaa\x9e";
    const std::string chinese = "\xe4\xb8\xad\xe6\x96\x87";
    const std::string russian = "\xd0\x9f\xd1\x80\xd0\xb8\xd0\xb2\xd0\xb5\xd1\x82";
    const std::string polish = "\xc5\xbb\xc3\xb3\xc5\x82\xc4\x87";
    const std::string french = "caf\xc3\xa9";
    for (const auto& word : {korean,japanese,chinese,russian,polish,french})
    {
        check(plainDialogueCaption(word,storage)==word,"plain multilingual bytes");
        check(plainDialogueCaption("["+std::string("@")+word+"\x7f#]",storage)=="["+word+"]",
            "explicit multilingual display bytes");
    }
    std::cout << "PASS: " << checks << " voice subtitle checks\n";
}
