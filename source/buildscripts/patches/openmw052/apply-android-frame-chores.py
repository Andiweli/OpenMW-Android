#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: three small jobs of every frame are done when they matter.

- The enchanted items of the actors and containers in the active cells recharge
  four times a second with the time that has passed. Those of the player still
  recharge in every frame.
- The HUD boxes are placed again only when the sneak icon appears or disappears.
- Attributes and skills are compared with the shown values in every 8th frame.
  With an open menu they are compared in every frame.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-frame-chores.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_FRAME_CHORES"
EDITS = {
    "apps/openmw/mwworld/worldimp.hpp": [
        ("""        float mSpellPreloadTimer;
""", """        float mSpellPreloadTimer;
        float mCellRechargeTime = 0.f; // OPENMW_ANDROID_052_FRAME_CHORES
"""),
    ],
    "apps/openmw/mwworld/worldimp.cpp": [
        ("""        mIdsRebuilt = false;

        fillGlobalVariables();
""", """        mIdsRebuilt = false;
        mCellRechargeTime = 0.f;

        fillGlobalVariables();
"""),
        ("""        if (activeOnly)
        {
            for (auto& cell : mWorldScene->getActiveCells())
            {
                cell->recharge(duration);
            }
        }
""", """        if (activeOnly)
        {
            // OPENMW_ANDROID_052_FRAME_CHORES
            mCellRechargeTime += duration;
            if (mCellRechargeTime < 0.25f)
                return;
            for (auto& cell : mWorldScene->getActiveCells())
            {
                cell->recharge(mCellRechargeTime);
            }
            mCellRechargeTime = 0.f;
        }
"""),
    ],
    "apps/openmw/mwgui/hud.hpp": [
        ("""        bool mMapVisible = true;
""", """        bool mMapVisible = true;
        bool mSneakPlaced = false; // OPENMW_ANDROID_052_FRAME_CHORES
"""),
    ],
    "apps/openmw/mwgui/hud.cpp": [
        ("""    void HUD::setSneakVisible(bool visible)
    {
""", """    void HUD::setSneakVisible(bool visible)
    {
        // OPENMW_ANDROID_052_FRAME_CHORES: this is called in every frame.
        if (mSneakPlaced && mSneakBox->getVisible() == visible)
            return;
        mSneakPlaced = true;

"""),
    ],
    "apps/openmw/mwgui/statswatcher.hpp": [
        ("""        bool mWatchedStatsEmpty;
""", """        bool mWatchedStatsEmpty;
        unsigned int mFrame = 0; // OPENMW_ANDROID_052_FRAME_CHORES
"""),
    ],
    "apps/openmw/mwgui/statswatcher.cpp": [
        ("""        for (const ESM::Attribute& attribute : store->get<ESM::Attribute>())
        {
            const auto& value = stats.getAttribute(attribute.mId);
            if (value != mWatchedAttributes[attribute.mId] || mWatchedStatsEmpty)
            {
                mWatchedAttributes[attribute.mId] = value;
                setAttribute(attribute.mId, value);
            }
        }
""", """        // OPENMW_ANDROID_052_FRAME_CHORES
        const bool compareAll = ++mFrame % 8 == 0 || mWatchedStatsEmpty || winMgr->isGuiMode();
        if (compareAll)
        {
            for (const ESM::Attribute& attribute : store->get<ESM::Attribute>())
            {
                const auto& value = stats.getAttribute(attribute.mId);
                if (value != mWatchedAttributes[attribute.mId] || mWatchedStatsEmpty)
                {
                    mWatchedAttributes[attribute.mId] = value;
                    setAttribute(attribute.mId, value);
                }
            }
        }
"""),
        ("""        for (const ESM::Skill& skill : store->get<ESM::Skill>())
        {
            const auto& value = stats.getSkill(skill.mId);
            if (value != mWatchedSkills[skill.mId] || mWatchedStatsEmpty)
            {
                mWatchedSkills[skill.mId] = value;
                setValue(skill.mId, value);
            }
        }
""", """        if (compareAll)
        {
            for (const ESM::Skill& skill : store->get<ESM::Skill>())
            {
                const auto& value = stats.getSkill(skill.mId);
                if (value != mWatchedSkills[skill.mId] || mWatchedStatsEmpty)
                {
                    mWatchedSkills[skill.mId] = value;
                    setValue(skill.mId, value);
                }
            }
        }
"""),
    ],
}

root = Path(sys.argv[1])
results = {}
applied = 0
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
    raw = path.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    if MARKER in text:
        applied += 1
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
        text = text.replace(old, new, 1)
    if MARKER not in text:
        raise SystemExit(f"{name}: marker missing after the edit")
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text

if applied and results:
    raise SystemExit("Frame chores: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Frame chores: " + ("applied" if results else "already applied"))
