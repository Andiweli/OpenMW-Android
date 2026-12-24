#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: build with the bundled SDL.

OpenMW 0.52 asks for SDL 2.26. The Android app keeps its own SDL 2.0.22 (the
Java side, the Surface lifecycle and the touch bridge belong to exactly that
version). Only two newer SDL features are used by the engine: the mouse
position inside wheel events and a macOS-only hint.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-build-052.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SDL_VERSION"
EDITS = {
    "CMakeLists.txt": [("find_package(SDL2 2.26 REQUIRED)\n", f"""# {MARKER}
if (ANDROID)
    find_package(SDL2 2.0.22 REQUIRED)
else()
    find_package(SDL2 2.26 REQUIRED)
endif()
""")],
    "apps/openmw/engine.cpp": [("""    SDL_SetHint(SDL_HINT_MAC_OPENGL_ASYNC_DISPATCH, "1");
""", f"""#ifdef SDL_HINT_MAC_OPENGL_ASYNC_DISPATCH // {MARKER}
    SDL_SetHint(SDL_HINT_MAC_OPENGL_ASYNC_DISPATCH, "1");
#endif
""")],
    "components/sdlutil/sdlinputwrapper.cpp": [("""            packEvt.x = evt.wheel.mouseX * mScaleX;
            packEvt.y = evt.wheel.mouseY * mScaleY;
""", f"""#if SDL_VERSION_ATLEAST(2, 26, 0)
            packEvt.x = evt.wheel.mouseX * mScaleX;
            packEvt.y = evt.wheel.mouseY * mScaleY;
#else
            // {MARKER}
            int mouseX = 0;
            int mouseY = 0;
            SDL_GetMouseState(&mouseX, &mouseY);
            packEvt.x = mouseX * mScaleX;
            packEvt.y = mouseY * mScaleY;
#endif
""")],
}

root = Path(sys.argv[1])
results = {}
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if MARKER in text:
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
        text = text.replace(old, new, 1)
    results[path] = text

for path, text in results.items():
    path.write_text(text, encoding="utf-8", newline="\n")
print("Applied the Android SDL compatibility." if results else "Android SDL compatibility is already applied.")
