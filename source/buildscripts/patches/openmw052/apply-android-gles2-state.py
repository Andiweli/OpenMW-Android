#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: GL state and formats that gl4es/GLES2 does not have.

1. The water reflection asks for a GL_DEPTH32F_STENCIL8 render target since
   OpenMW 0.52. GLES2 rejects it ("FBO setup failed, FBO status= 0x8cd6") and
   the reflection stays empty. Android uses GL_DEPTH24_STENCIL8 like 0.51.
2. The terrain enables blending for the normals buffer with glEnablei in every
   pass. Without a normals buffer there is nothing to blend, and without
   glEnablei OSG writes a warning to openmw.log for every terrain draw call
   (several thousand lines per second, which halves the frame rate).
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-gles2-state.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_GLES2_STATE"
EDITS = {
    "apps/openmw/mwrender/water.cpp": [("""            setDepthBufferInternalFormat(GL_DEPTH32F_STENCIL8);
""", f"""#ifdef ANDROID
            // {MARKER}: GLES2 cannot render to a floating point depth buffer.
            setDepthBufferInternalFormat(GL_DEPTH24_STENCIL8);
#else
            setDepthBufferInternalFormat(GL_DEPTH32F_STENCIL8);
#endif
""")],
    "components/terrain/material.cpp": [("""                // This pass needs normals-buffer blending.
                stateset->setAttribute(new osg::Enablei(GL_BLEND, 1));
""", f"""                // This pass needs normals-buffer blending.
                // {MARKER}: only with a normals buffer, glEnablei is missing in GLES2.
                if (sceneManager->getSupportsNormalsRT())
                    stateset->setAttribute(new osg::Enablei(GL_BLEND, 1));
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
print("Applied the GLES2 state fixes." if results else "GLES2 state fixes are already applied.")
