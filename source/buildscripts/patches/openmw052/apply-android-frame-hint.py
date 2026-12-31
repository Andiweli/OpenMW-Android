#!/usr/bin/env python3
"""OpenMW 0.52 Android: tell gl4es when a frame ends.

SDL swaps the buffers through the system's EGL library, so gl4es does not see
it. Its vertex pool (patches/gl4es/apply-vertex-pool.py) needs the frames to
limit the work of one frame and to know when the GPU is done with old data.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-frame-hint.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_FRAME_HINT"
path = Path(sys.argv[1]) / "components/sdlutil/sdlgraphicswindow.cpp"
if not path.is_file():
    raise SystemExit(f"missing expected source file: {path}")
raw = path.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if MARKER in text:
    print("The frame hint is already applied.")
    raise SystemExit(0)

EDITS = (
    ("#include <SDL_video.h>\n", "#include <SDL_video.h>\n\n#include <osg/GL>\n"),
    ("        SDL_GL_SwapWindow(mWindow);\n", f"""        SDL_GL_SwapWindow(mWindow);
#ifdef ANDROID
        // {MARKER}: GL_FRAME_HINT_GL4ES
        glHint(0xA130, 1);
#endif
"""),
)
for old, new in EDITS:
    if text.count(old) != 1:
        raise SystemExit(f"{path.name}: expected exactly one anchor, found {text.count(old)}: {old.strip()!r}")
    text = text.replace(old, new, 1)
path.write_bytes((text.replace("\n", "\r\n") if "\r\n" in raw else text).encode("utf-8"))
print("Applied the frame hint.")
