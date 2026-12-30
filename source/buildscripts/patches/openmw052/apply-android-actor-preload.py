#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: cell preloading also loads the models of actors that do not exist yet.

The background preloader lists the models of a cell before the cell is loaded.
Two groups were missing and were read from storage inside the frame that adds
the cell:

- the equipment of an NPC: his inventory is filled when he is created. It is
  now read from his record. Traders are left out, their stock is mostly not worn.
- the actor of a levelled creature list: he is chosen when the cell is added.
  All candidates for the level of the player are loaded, but only on devices
  with more than 6 GB of memory. Guards share their armour and body parts, so
  every model is requested once per cell, however long the lists are.

Only models are requested. Nothing is chosen or created earlier than before.
"preload enabled = false" also switches this off, and so does
OPENMW_ANDROID_PRELOAD_ACTORS=0.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-actor-preload.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_ACTOR_PRELOAD"
NAME = "apps/openmw/mwworld/cellpreloader.cpp"
EDITS = [
    ("""#include <atomic>
#include <limits>
#include <span>
""", """#include <atomic>
#include <cstdlib>
#include <limits>
#include <optional>
#include <set>
#include <span>
#include <string_view>
#include <utility>

#include <unistd.h>
"""),
    ("""#include <components/esm3/loadcell.hpp>
""", """#include <components/esm3/loadarmo.hpp>
#include <components/esm3/loadbody.hpp>
#include <components/esm3/loadcell.hpp>
#include <components/esm3/loadclot.hpp>
#include <components/esm3/loadlevlist.hpp>
#include <components/esm3/loadnpc.hpp>
#include <components/esm3/loadweap.hpp>
"""),
    ("""#include "../mwrender/landmanager.hpp"

#include "cellstore.hpp"
#include "class.hpp"
""", """#include "../mwbase/environment.hpp"

#include "../mwmechanics/actorutil.hpp"
#include "../mwmechanics/creaturestats.hpp"

#include "../mwrender/landmanager.hpp"

#include "cellstore.hpp"
#include "class.hpp"
#include "esmstore.hpp"
#include "manualref.hpp"
"""),
    ("""            return std::ranges::all_of(contained, predicate);
        }
    }
""", f"""            return std::ranges::all_of(contained, predicate);
        }}

        // {MARKER}
        bool isActorPreloadEnabled()
        {{
            static const char* const value = std::getenv("OPENMW_ANDROID_PRELOAD_ACTORS");
            return value == nullptr || std::string_view(value) != "0";
        }}

        // Most candidates of a levelled list are never shown. Devices sold with 6 GB report less than the limit.
        std::size_t getMaxLevelledCandidates()
        {{
            static const double memory
                = static_cast<double>(sysconf(_SC_PHYS_PAGES)) * static_cast<double>(sysconf(_SC_PAGESIZE));
            return memory > 6.5e9 ? 1024 : 0;
        }}
    }}
"""),
    ("""            ptr.getClass().getModelsToPreload(ptr, mOut);

            return true;
        }

        std::vector<VFS::Path::NormalizedView>& mOut;
""", """            ptr.getClass().getModelsToPreload(ptr, mOut);

            // Without custom data the inventory is not filled and the levelled actor is not chosen yet.
            if (ptr.getRefData().getCustomData() != nullptr || !isActorPreloadEnabled())
                return true;

            const std::size_t first = mOut.size();
            try
            {
                if (ptr.getType() == ESM::NPC::sRecordId)
                    addEquipment(ptr);
                else if (ptr.getType() == ESM::CreatureLevList::sRecordId)
                    addRecord(ptr.getCellRef().getRefId(), false);
            }
            catch (const std::exception& e)
            {
                Log(Debug::Warning) << "Failed to list the models of " << ptr.getCellRef().getRefId()
                                    << " to preload: " << e.what();
            }

            std::size_t last = first;
            for (std::size_t i = first; i < mOut.size(); ++i)
                if (mActorModels.insert(mOut[i].value()).second)
                    mOut[last++] = mOut[i];
            mOut.erase(mOut.begin() + last, mOut.end());

            return true;
        }

        void addEquipment(const MWWorld::ConstPtr& ptr)
        {
            constexpr int wares = ESM::NPC::Weapon | ESM::NPC::Armor | ESM::NPC::Clothing;
            if (ptr.getClass().getServices(ptr) & wares)
                return;
            const ESM::NPC& npc = *ptr.get<ESM::NPC>()->mBase;
            for (const ESM::ContItem& item : npc.mInventory.mList)
                addRecord(item.mItem, (npc.mFlags & ESM::NPC::Female) != 0);
        }

        void addRecord(const ESM::RefId& id, bool female)
        {
            if (!mSeen.emplace(id, female).second)
                return;

            switch (mStore.find(id))
            {
                case ESM::REC_LEVC:
                    addCandidates(*mStore.get<ESM::CreatureLevList>().find(id), ESM::CreatureLevList::AllLevels, female);
                    break;
                case ESM::REC_LEVI:
                    addCandidates(*mStore.get<ESM::ItemLevList>().find(id), ESM::ItemLevList::AllLevels, female);
                    break;
                case ESM::REC_NPC_:
                case ESM::REC_CREA:
                    addActor(id);
                    break;
                case ESM::REC_ARMO:
                    addParts(mStore.get<ESM::Armor>().find(id)->mParts.mParts, female);
                    break;
                case ESM::REC_CLOT:
                    addParts(mStore.get<ESM::Clothing>().find(id)->mParts.mParts, female);
                    break;
                case ESM::REC_WEAP:
                    if (const ESM::Weapon* weapon = mStore.get<ESM::Weapon>().find(id); !weapon->mModel.empty())
                        mOut.push_back(weapon->mModel.getNormalized());
                    break;
                default:
                    break;
            }
        }

        // The same candidates as in MWMechanics::getLevelledItem.
        void addCandidates(const ESM::LevelledListBase& list, int allLevelsFlag, bool female)
        {
            if (!mPlayerLevel)
            {
                const Ptr player = MWMechanics::getPlayer();
                mPlayerLevel = player.getClass().getCreatureStats(player).getLevel();
            }

            int highestLevel = 0;
            for (const auto& item : list.mList)
                if (item.mLevel <= *mPlayerLevel)
                    highestLevel = std::max<int>(highestLevel, item.mLevel);

            std::set<ESM::RefId> candidates;
            for (const auto& item : list.mList)
                if (item.mLevel <= *mPlayerLevel && ((list.mFlags & allLevelsFlag) || item.mLevel == highestLevel))
                    candidates.insert(item.mId);

            if (candidates.size() > mCandidatesLeft)
                return;
            mCandidatesLeft -= candidates.size();
            for (const ESM::RefId& id : candidates)
                addRecord(id, female);
        }

        void addActor(const ESM::RefId& id)
        {
            const ManualRef ref(mStore, id);
            const ConstPtr ptr = ref.getPtr();
            ptr.getClass().getModelsToPreload(ptr, mOut);
            if (ptr.getType() == ESM::NPC::sRecordId)
                addEquipment(ptr);
        }

        void addParts(const std::vector<ESM::PartReference>& parts, bool female)
        {
            for (const ESM::PartReference& ref : parts)
            {
                const ESM::RefId& name
                    = (female && !ref.mFemale.empty()) || (!female && ref.mMale.empty()) ? ref.mFemale : ref.mMale;
                const ESM::BodyPart* part = mStore.get<ESM::BodyPart>().search(name);
                if (part && !part->mModel.empty())
                    mOut.push_back(part->mModel.getNormalized());
            }
        }

        std::vector<VFS::Path::NormalizedView>& mOut;
        const ESMStore& mStore = *MWBase::Environment::get().getESMStore();
        std::set<std::pair<ESM::RefId, bool>> mSeen;
        std::set<std::string_view> mActorModels;
        std::optional<int> mPlayerLevel;
        std::size_t mCandidatesLeft = getMaxLevelledCandidates();
"""),
]

path = Path(sys.argv[1]) / NAME
if not path.is_file():
    raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
raw = path.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if MARKER in text:
    print("Actor preloading is already applied.")
    raise SystemExit(0)
for old, new in EDITS:
    if text.count(old) != 1:
        raise SystemExit(f"{NAME}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
    text = text.replace(old, new, 1)
path.write_bytes((text.replace("\n", "\r\n") if "\r\n" in raw else text).encode("utf-8"))
print("Applied actor preloading.")
