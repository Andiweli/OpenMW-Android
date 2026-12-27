#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: male and female faction rank names (issue #30).

Morrowind has one name per faction rank. A translation can now write the parts
that differ as {male|female}, e.g. "Irm{ão|ã} da Casa". The statistics window
and %PCRank / %NextPCRank use the player's sex, %Rank the speaker's. Names
without such a marker are used byte for byte as before. ESM data and the names
that Lua scripts read stay as they are in the plugin.

See tools/GENDERED-RANKS.md.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-gendered-ranks.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_GENDERED_RANKS"
MARKER_FILE = "apps/openmw/mwgui/statswindow.cpp"

NEW_FILES = {
    "components/misc/gendermarkers.hpp": f"""#ifndef OPENMW_COMPONENTS_MISC_GENDERMARKERS_H
#define OPENMW_COMPONENTS_MISC_GENDERMARKERS_H

#include <string>
#include <string_view>

namespace Misc
{{
    // {MARKER}
    /// Replaces every {{male|female}} in the text by one of its two forms. Everything else stays as it is, also
    /// #{{tags}} and braces with no or several bars. Safe for UTF-8: only ASCII characters are looked for.
    inline std::string resolveGenderMarkers(std::string_view text, bool male)
    {{
        std::string result;
        result.reserve(text.size());
        std::size_t copied = 0;
        std::size_t open = text.find('{{');
        while (open != std::string_view::npos)
        {{
            const std::size_t close = text.find_first_of("{{}}", open + 1);
            if (close == std::string_view::npos)
                break;
            if (text[close] == '{{')
            {{
                open = close;
                continue;
            }}

            const std::string_view content = text.substr(open + 1, close - open - 1);
            const std::size_t bar = content.find('|');
            const bool isTag = open > 0 && text[open - 1] == '#';
            if (!isTag && bar != std::string_view::npos && content.find('|', bar + 1) == std::string_view::npos)
            {{
                result += text.substr(copied, open - copied);
                result += male ? content.substr(0, bar) : content.substr(bar + 1);
                copied = close + 1;
            }}
            open = text.find('{{', close + 1);
        }}
        result += text.substr(copied);
        return result;
    }}
}}

#endif
""",
}

STATS = "apps/openmw/mwgui/statswindow.cpp"
SCRIPT = "apps/openmw/mwscript/interpretercontext"
EDITS = {
    STATS: [
        ("#include <components/esm3/loadrace.hpp>\n",
         "#include <components/esm3/loadnpc.hpp>\n#include <components/esm3/loadrace.hpp>\n#include <components/misc/gendermarkers.hpp>\n"),
        ("""                    const auto rank = static_cast<size_t>(std::max(0, factionRank));
                    if (rank < faction->mRanks.size())
                        text += std::string("\\n#{fontcolourhtml=normal}") + faction->mRanks[rank];
""", f"""                    // {MARKER}
                    const bool male = MWMechanics::getPlayer().get<ESM::NPC>()->mBase->isMale();
                    const auto rank = static_cast<size_t>(std::max(0, factionRank));
                    if (rank < faction->mRanks.size())
                        text += std::string("\\n#{{fontcolourhtml=normal}}")
                            + Misc::resolveGenderMarkers(faction->mRanks[rank], male);
"""),
        ("""                        text += std::string("\\n\\n#{fontcolourhtml=header}#{sNextRank} ") + faction->mRanks[rank + 1];
""", """                        text += std::string("\\n\\n#{fontcolourhtml=header}#{sNextRank} ")
                            + Misc::resolveGenderMarkers(faction->mRanks[rank + 1], male);
"""),
    ],
    "apps/openmw/mwgui/tooltips.cpp": [
        ("#include <components/misc/resourcehelpers.hpp>\n",
         "#include <components/misc/gendermarkers.hpp>\n#include <components/misc/resourcehelpers.hpp>\n"),
        ("""                        ret += getMiscString(rankName, "Rank");
""", f"""                        ret += getMiscString(Misc::resolveGenderMarkers(rankName, true), "Rank"); // {MARKER}
"""),
    ],
    SCRIPT + ".hpp": [
        ("#include <memory>\n#include <stdexcept>\n", "#include <memory>\n#include <stdexcept>\n#include <string>\n"),
        ("""        std::shared_ptr<GlobalScriptDesc> mGlobalScriptDesc;

""", f"""        std::shared_ptr<GlobalScriptDesc> mGlobalScriptDesc;
        // {MARKER}: the rank getters return views, these keep the resolved names.
        mutable std::string mNPCRankName;
        mutable std::string mPCRankName;
        mutable std::string mPCNextRankName;

"""),
    ],
    SCRIPT + ".cpp": [
        ("#include <components/esm/records.hpp>\n",
         "#include <components/esm/records.hpp>\n#include <components/misc/gendermarkers.hpp>\n"),
        ("""    std::string_view InterpreterContext::getNPCRank() const
    {
""", f"""    // {MARKER}
    static std::string_view getRankName(const std::string& name, const MWWorld::Ptr& actor, std::string& storage)
    {{
        if (name.find('{{') == std::string::npos)
            return name;
        const bool male = !actor.getClass().isNpc() || actor.get<ESM::NPC>()->mBase->isMale();
        storage = Misc::resolveGenderMarkers(name, male);
        return storage;
    }}

    std::string_view InterpreterContext::getNPCRank() const
    {{
"""),
        ("""                                << " in faction " << factionId;
            return "%";
        }
        return faction->mRanks[rank];
""", """                                << " in faction " << factionId;
            return "%";
        }
        return getRankName(faction->mRanks[rank], ptr, mNPCRankName);
"""),
        ("""        if (rank < 0 || rank > 9) // there are only 10 ranks
            return {};

        return faction->mRanks[rank];
""", """        if (rank < 0 || rank > 9) // there are only 10 ranks
            return {};

        return getRankName(faction->mRanks[rank], player, mPCRankName);
"""),
        ("""        if (rank < 0)
            return {};

        return faction->mRanks[rank];
""", """        if (rank < 0)
            return {};

        return getRankName(faction->mRanks[rank], player, mPCNextRankName);
"""),
    ],
}

root = Path(sys.argv[1])
if MARKER in (root / MARKER_FILE).read_text(encoding="utf-8"):
    print("The gendered rank names are already applied.")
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
print("Applied the gendered rank names.")
