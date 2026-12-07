#!/usr/bin/env python3
"""Lets the controller's B button close the level-up window, like Escape.

OpenMW 0.51's LevelupDialog handles every controller button itself (A picks
an attribute, X confirms) and so swallows B, the usual Back button. With a
keyboard, Escape closes the window and the level-up waits for the next rest;
a controller player had no way out. B now does the same as Escape.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-levelup-cancel.py <openmw-source-dir>")

root = Path(sys.argv[1])
dialog = root / "apps" / "openmw" / "mwgui" / "levelupdialog.cpp"

MARKER = "OPENMW_ANDROID_051_LEVELUP_CONTROLLER_CANCEL"

if not dialog.is_file():
    raise SystemExit(f"missing expected OpenMW 0.51 source file: {dialog}")

text = dialog.read_text(encoding="utf-8").replace("\r\n", "\n")

if MARKER in text:
    print("Level-up controller cancel is already applied.")
    sys.exit(0)

anchor = '''    bool LevelupDialog::onControllerButtonEvent(const SDL_ControllerButtonEvent& arg)
    {
        if (arg.button == SDL_CONTROLLER_BUTTON_A)
'''
replacement = '''    bool LevelupDialog::onControllerButtonEvent(const SDL_ControllerButtonEvent& arg)
    {
#ifdef ANDROID
        // OPENMW_ANDROID_051_LEVELUP_CONTROLLER_CANCEL
        // B closes the window like Escape on a keyboard; the level-up waits for
        // the next rest, so the player can raise more skills first.
        if (arg.button == SDL_CONTROLLER_BUTTON_B)
        {
            MWBase::Environment::get().getWindowManager()->exitCurrentGuiMode();
            return true;
        }
#endif
        if (arg.button == SDL_CONTROLLER_BUTTON_A)
'''

count = text.count(anchor)
if count != 1:
    raise SystemExit(f"levelupdialog.cpp/onControllerButtonEvent anchor: expected exactly one match, found {count}")
text = text.replace(anchor, replacement, 1)

dialog.write_text(text, encoding="utf-8")
print("Applied level-up controller cancel (B = Escape).")
