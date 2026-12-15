#!/usr/bin/env python3
"""OpenMW-Android 0.51.0-23: linear gl4es shader preprocessor.

gl4es runs its own GLSL preprocessor (src/gl/preproc.c) on every shader, once in
glShaderSource and again in redoShader at link time. It built the output with
strcat(ncode, tok.str) for every token, and strcat rescans the whole output to
find its end, so the cost grew with the square of the shader length. With
OpenMW's long object/terrain/water shaders this took 0.2-0.5 s per shader on an
Adreno 650 (the driver's own compile was only 10-15 ms), which caused the
freezes on first rain/snow, first spell effects and new objects, and most of the
multi-second freeze after loading a save.

The patch appends at the known end of the buffer instead (the output is
byte-identical: sz - 1 is always strlen(ncode)) and grows the buffer by doubling,
which also removes the old overflow when a single token exceeded 2000 bytes.
A log line in gl4es' start-up banner marks the patched library.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-linear-preproc.py <gl4es-source-dir>")

root = Path(sys.argv[1])
MARKER = "OPENMW_ANDROID_GL4ES_LINEAR_PREPROC"
BANNER = "OpenMW-Android: linear shader preprocessor"


def load(path: Path) -> str:
    if not path.is_file():
        raise SystemExit(f"missing expected gl4es source file: {path}")
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def replace_once(text: str, anchor: str, replacement: str, what: str) -> str:
    count = text.count(anchor)
    if count != 1:
        raise SystemExit(f"{what}: expected exactly one match, found {count}")
    return text.replace(anchor, replacement, 1)


preproc = root / "src" / "gl" / "preproc.c"
text = load(preproc)
if MARKER not in text:
    anchor = '''                    int l = strlen(tok.str);
                    if(sz+l>=cap) {
                        cap+=2000;
                        ncode = (char*)realloc(ncode, cap);
                    }
                    strcat(ncode, tok.str);
                    sz+=l;
'''
    replacement = '''                    int l = strlen(tok.str);
                    // OPENMW_ANDROID_GL4ES_LINEAR_PREPROC
                    // Append at the known end (sz - 1 == strlen(ncode)) instead of
                    // strcat(), which rescanned the whole output for every token.
                    if(sz+l>=cap) {
                        while(sz+l>=cap) cap*=2;
                        ncode = (char*)realloc(ncode, cap);
                    }
                    memcpy(ncode+sz-1, tok.str, l+1);
                    sz+=l;
'''
    text = replace_once(text, anchor, replacement, "preproc.c/token append")
    preproc.write_bytes(text.encode("utf-8"))
    print("Applied gl4es linear shader preprocessor.")
else:
    print("gl4es linear shader preprocessor is already applied.")

init = root / "src" / "gl" / "init.c"
text = load(init)
if BANNER not in text:
    anchor = '''		SHUT_LOGD("Initialising gl4es\\n");
'''
    replacement = '''		SHUT_LOGD("Initialising gl4es\\n");
		SHUT_LOGD("''' + BANNER + '''\\n"); // ''' + MARKER + '''
'''
    text = replace_once(text, anchor, replacement, "init.c/start-up banner")
    init.write_bytes(text.encode("utf-8"))
    print("Added gl4es start-up banner line for the linear preprocessor.")
else:
    print("gl4es start-up banner line is already present.")

verify_pre = load(preproc)
verify_init = load(init)
if (MARKER not in verify_pre or "strcat(ncode, tok.str);" in verify_pre
        or "memcpy(ncode+sz-1, tok.str, l+1);" not in verify_pre or BANNER not in verify_init):
    raise SystemExit("gl4es linear shader preprocessor verification failed")
