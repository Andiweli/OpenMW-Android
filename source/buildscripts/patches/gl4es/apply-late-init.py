#!/usr/bin/env python3
"""OpenMW-Android: start gl4es after libGL.so is loaded, not while it is being loaded.

gl4es started the EGL driver from a constructor of the library. A constructor
runs under the lock of the dynamic linker. The driver takes its own lock, and a
thread of the app that starts the driver at the same moment holds that lock and
waits for the linker: the game then stays on a black screen for ever.

JNI_OnLoad runs right after the library is loaded, without the linker lock and
still before the engine uses it.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-late-init.py <gl4es-source-dir>")

root = Path(sys.argv[1])
MARKER = "OPENMW_ANDROID_GL4ES_LATE_INIT"
EDITS = {
    "src/gl/init.c": ("void initialize_gl4es() {\n", f"""void initialize_gl4es();

#ifdef __ANDROID__
#include <jni.h>
// {MARKER}: a constructor holds the linker lock while it waits for the driver's lock.
__attribute__((visibility("default"))) jint JNI_OnLoad(JavaVM *vm, void *reserved) {{
    (void)vm; (void)reserved;
    initialize_gl4es();
    return JNI_VERSION_1_6;
}}
#endif

void initialize_gl4es() {{
"""),
    "Android.mk": ("#LOCAL_CFLAGS += -DNO_INIT_CONSTRUCTOR\n",
                   f"# {MARKER}\nLOCAL_CFLAGS += -DNO_INIT_CONSTRUCTOR\n"),
}

results = {}
applied = 0
for name, (old, new) in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected gl4es source file: {path}")
    raw = path.read_bytes().decode("utf-8", "surrogateescape")
    text = raw.replace("\r\n", "\n")
    if MARKER in text:
        applied += 1
        continue
    if text.count(old) != 1:
        raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
    text = text.replace(old, new, 1)
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text
if applied and results:
    raise SystemExit("the late gl4es start is only partly applied; restore the gl4es source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8", "surrogateescape"))
print("Applied the late gl4es start." if results else "The late gl4es start is already applied.")
