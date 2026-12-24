#!/usr/bin/env python3
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-graphics-followup3.py <openmw-source-dir>")

root = Path(sys.argv[1])
settingswindow = root / "apps" / "openmw" / "mwgui" / "settingswindow.cpp"

RES_MARKER = "OPENMW_ANDROID_052_ACTIVE_RENDER_RESOLUTION_ONLY"

for path in (settingswindow,):
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")

def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {count}")
    return text.replace(old, new, 1)

text = settingswindow.read_text(encoding="utf-8").replace("\r\n", "\n")

if RES_MARKER not in text:
    old = '''        const int screen = Settings::video().mScreen;
        int numDisplayModes = SDL_GetNumDisplayModes(screen);
        std::vector<std::pair<int, int>> resolutions;
#ifdef ANDROID
        // OPENMW_ANDROID_052_LOGICAL_RENDER_RESOLUTION
        // Launcher render sizes are logical sizes and need not be physical SDL
        // display modes. Put the configured size into the list explicitly.
        const int configuredWidth = Settings::video().mResolutionX;
        const int configuredHeight = Settings::video().mResolutionY;
        if (configuredWidth > 0 && configuredHeight > 0)
            resolutions.emplace_back(configuredWidth, configuredHeight);
#endif
        for (int i = 0; i < numDisplayModes; i++)
        {
            SDL_DisplayMode mode;
            SDL_GetDisplayMode(screen, i, &mode);
            resolutions.emplace_back(mode.w, mode.h);
        }
'''
    new = '''        std::vector<std::pair<int, int>> resolutions;
#ifdef ANDROID
        // OPENMW_ANDROID_052_ACTIVE_RENDER_RESOLUTION_ONLY
        // Android's physical panel mode is not OpenMW's logical render size.
        // Expose only the actual launcher-selected render resolution.
        const int configuredWidth = Settings::video().mResolutionX;
        const int configuredHeight = Settings::video().mResolutionY;
        if (configuredWidth > 0 && configuredHeight > 0)
            resolutions.emplace_back(configuredWidth, configuredHeight);
#else
        const int screen = Settings::video().mScreen;
        int numDisplayModes = SDL_GetNumDisplayModes(screen);
        for (int i = 0; i < numDisplayModes; i++)
        {
            SDL_DisplayMode mode;
            SDL_GetDisplayMode(screen, i, &mode);
            resolutions.emplace_back(mode.w, mode.h);
        }
#endif
'''
    text = replace_once(text, old, new, "settingswindow.cpp/active Android render resolution only")
    settingswindow.write_text(text, encoding="utf-8", newline="\n")
    print("Android in-game resolution list now exposes only the active render resolution.")
else:
    print("Android active-render-resolution-only list is already applied.")

for path, marker in ((settingswindow, RES_MARKER),):
    if marker not in path.read_text(encoding="utf-8"):
        raise SystemExit(f"{path}: expected marker {marker} is missing")

print("OpenMW 0.52 Android Patch 44 source update: READY")
