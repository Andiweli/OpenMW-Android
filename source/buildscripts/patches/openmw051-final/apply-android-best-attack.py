#!/usr/bin/env python3
"""Lets the Android launcher choose what "Always use best attack" compares.

OpenMW picks the attack (slash, chop, thrust) with the highest sum of minimum
and maximum damage, i.e. the best average. Original Morrowind compares the
minimum damage. The launcher sets OPENMW_BEST_ATTACK to "average" (OpenMW,
the default), "max" (highest maximum damage) or "min" (highest minimum
damage). Only the player's best attack changes; NPC choices stay as they are.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-best-attack.py <openmw-source-dir>")

root = Path(sys.argv[1])
character = root / "apps" / "openmw" / "mwmechanics" / "character.cpp"

MARKER = "OPENMW_ANDROID_051_BEST_ATTACK_MODE"

if not character.is_file():
    raise SystemExit(f"missing expected OpenMW 0.51 source file: {character}")

text = character.read_text(encoding="utf-8").replace("\r\n", "\n")

if MARKER in text:
    print("Best attack mode is already applied.")
    sys.exit(0)

anchor = '''    std::string_view getBestAttack(const ESM::Weapon* weapon)
    {
        int slash = weapon->mData.mSlash[0] + weapon->mData.mSlash[1];
        int chop = weapon->mData.mChop[0] + weapon->mData.mChop[1];
        int thrust = weapon->mData.mThrust[0] + weapon->mData.mThrust[1];
'''
replacement = '''    std::string_view getBestAttack(const ESM::Weapon* weapon)
    {
        int slash = weapon->mData.mSlash[0] + weapon->mData.mSlash[1];
        int chop = weapon->mData.mChop[0] + weapon->mData.mChop[1];
        int thrust = weapon->mData.mThrust[0] + weapon->mData.mThrust[1];
#ifdef ANDROID
        // OPENMW_ANDROID_051_BEST_ATTACK_MODE
        // The Android launcher chooses what the best attack compares: the
        // average (OpenMW, above), the maximum or the minimum damage (original
        // Morrowind).
        if (const char* mode = std::getenv("OPENMW_BEST_ATTACK"))
        {
            const std::string_view bestAttackMode(mode);
            if (bestAttackMode == "max")
            {
                slash = weapon->mData.mSlash[1];
                chop = weapon->mData.mChop[1];
                thrust = weapon->mData.mThrust[1];
            }
            else if (bestAttackMode == "min")
            {
                slash = weapon->mData.mSlash[0];
                chop = weapon->mData.mChop[0];
                thrust = weapon->mData.mThrust[0];
            }
        }
#endif
'''

count = text.count(anchor)
if count != 1:
    raise SystemExit(f"character.cpp/getBestAttack anchor: expected exactly one match, found {count}")
text = text.replace(anchor, replacement, 1)

# std::getenv needs <cstdlib>; add it once after the first include.
if "#include <cstdlib>" not in text:
    first_include = text.find("#include ")
    if first_include < 0:
        raise SystemExit("character.cpp: no #include found for <cstdlib>")
    line_end = text.index("\n", first_include) + 1
    text = text[:line_end] + "#include <cstdlib>\n" + text[line_end:]

character.write_text(text, encoding="utf-8")
print("Applied best attack mode (OPENMW_BEST_ATTACK).")
