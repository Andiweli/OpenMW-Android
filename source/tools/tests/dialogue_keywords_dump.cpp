// Prints all matches for the topics and texts of a file; built once with the old and once with the new engine code.
// Input lines: "N" starts a new set of topics, "K<TAB>topic", "T<TAB>text".
#include <apps/openmw/mwdialogue/keywordsearch.hpp>
#include <components/translation/translation.hpp>

#include <fstream>
#include <iostream>
#include <string>

int main(int argc, char** argv)
{
    if (argc != 2)
        return 2;
    std::ifstream in(argv[1], std::ios::binary);
    Translation::Storage storage;
    MWDialogue::KeywordSearch search;
    std::string line;
    int set = 0, number = 0;
    while (std::getline(in, line))
    {
        if (line == "N")
        {
            search.clear();
            ++set;
            number = 0;
        }
        else if (line.starts_with("K\t"))
            search.seed(std::string_view(line).substr(2), std::string_view(line).substr(2));
        else if (line.starts_with("T\t"))
        {
            const std::string text = line.substr(2);
            ++number;
            for (const bool discovery : { false, true })
                for (const auto& match : search.parseHyperText(text, storage, discovery))
                    std::cout << set << ' ' << number << ' ' << discovery << ' ' << match.mBeg - text.begin() << ' '
                              << match.mEnd - text.begin() << ' ' << match.mTopicId << '\n';
        }
    }
}
