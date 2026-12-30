#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: copy the opaque scene once per frame for the water.

apply-android-opaque-depth.py copies colour and depth of the opaque scene in
render bin 9 when the water is in view. The bin of the transparent objects then
copies both again if it drew something on the far side of the water, because the
refraction has to show that as well. Every copy is two fullscreen draws.

Now bin 9 only copies for soft particles and distortion, which read the copy
before the water is drawn. The copy for the water is made right before the water,
after the far side, so it is the last one of the two and the only one. The simple
water does not read the copy, so it no longer causes one.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit('usage: apply-android-single-opaque-copy.py <openmw-source-dir>')

root = Path(sys.argv[1])
MARKER = 'OPENMW_ANDROID_052_SINGLE_OPAQUE_COPY'
RENDER = 'apps/openmw/mwrender/'

EDITS = {
    RENDER + 'opaqueblit.hpp': [
        ('''        void setWater(const Water* water) { mWater = water; }
''', '''        void setWater(const Water* water) { mWater = water; }

        // OPENMW_ANDROID_052_SINGLE_OPAQUE_COPY
        // Asked right before the water is drawn.
        bool isCopyNeededAtWater(bool farSideDrawn) const
        {
            return mReader == Reader::Water || (mReader == Reader::Other && farSideDrawn);
        }
'''),
        ('''        bool isCopyNeeded(osgUtil::RenderBin* bin) const;
''', '''        // Who reads the copy in this frame. Other: soft particles and distortion, which need it before the water.
        enum class Reader
        {
            None,
            Water,
            Other,
        };

        Reader findReader(osgUtil::RenderBin* bin) const;
'''),
        ('''        const Water* mWater = nullptr;
''', '''        const Water* mWater = nullptr;
        Reader mReader = Reader::None;
'''),
    ],
    RENDER + 'opaqueblit.cpp': [
        ('''    bool OpaqueColorBinCallback::isCopyNeeded(osgUtil::RenderBin* bin) const
    {
        if (Settings::shaders().mSoftParticles)
            return true;
''', '''    // OPENMW_ANDROID_052_SINGLE_OPAQUE_COPY
    OpaqueColorBinCallback::Reader OpaqueColorBinCallback::findReader(osgUtil::RenderBin* bin) const
    {
        if (Settings::shaders().mSoftParticles)
            return Reader::Other;
'''),
        ('''!distortion->second->getStateGraphList().empty()))
            return true;

        if (!mWater || !Settings::water().mShader)
            return false;
''', '''!distortion->second->getStateGraphList().empty()))
            return Reader::Other;

        if (!mWater || !Settings::water().mShader)
            return Reader::None;
'''),
        ('''        if (depthSorted == bins.end())
            return false;
''', '''        if (depthSorted == bins.end())
            return Reader::None;
'''),
        ('''        return std::any_of(leaves.begin(), leaves.end(),
            [&](const osgUtil::RenderLeaf* leaf) { return leaf && leaf->_drawable.get() == water; });
''', '''        const bool found = std::any_of(leaves.begin(), leaves.end(),
            [&](const osgUtil::RenderLeaf* leaf) { return leaf && leaf->_drawable.get() == water; });
        return found ? Reader::Water : Reader::None;
'''),
        ('''        if (isCopyNeeded(bin))
''', '''        mReader = findReader(bin);
        if (mReader == Reader::Other)
'''),
    ],
    RENDER + 'waterawaretransparentbin.cpp': [
        ('''        if (!farSideLeaves.empty() || !mStraddlingLeaves.empty())
            mOpaqueColorResolve->resolve(this, renderInfo);
''', '''        const bool farSideDrawn = !farSideLeaves.empty() || !mStraddlingLeaves.empty();
#ifdef ANDROID
        // OPENMW_ANDROID_052_SINGLE_OPAQUE_COPY
        const bool resolve = mOpaqueColorResolve->isCopyNeededAtWater(farSideDrawn);
#else
        const bool resolve = farSideDrawn;
#endif
        if (resolve)
            mOpaqueColorResolve->resolve(this, renderInfo);
'''),
    ],
}

results = {}
applied = 0
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f'missing expected OpenMW 0.52 source: {path}')
    raw = path.read_bytes().decode('utf-8')
    text = raw.replace('\r\n', '\n')
    if MARKER in text:
        applied += 1
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f'{name}: expected exactly one anchor, found {text.count(old)}: {old[:70]!r}')
        text = text.replace(old, new, 1)
    if MARKER not in text:
        raise SystemExit(f'{name}: marker missing after the edit')
    results[path] = text.replace('\n', '\r\n') if '\r\n' in raw else text

if applied and results:
    raise SystemExit('the single opaque copy is only partly applied; restore the OpenMW 0.52 source first')

for path, text in results.items():
    path.write_bytes(text.encode('utf-8'))
    print(f'{path.relative_to(root)}: patched')

print('OpenMW 0.52 Android single opaque copy: READY')
