#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: each object tests only the lights near it.

For the list of its lights every object was compared with every light of the
loaded cells, in towns more than a hundred thousand tests per frame. The lights
of a view are now sorted into 16 slabs along two axes, and an object asks only
those of the slabs it touches. They go through the same test as before and in
the same order, so every object gets the same lights. Below 16 lights nothing
changes.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-light-slabs.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_LIGHT_SLABS"
NEW_FILE = "components/sceneutil/lightslabs.hpp"
EDITS = {
    "components/sceneutil/lightmanager.hpp": [
        ("""#include <components/sceneutil/clusteredlighting.hpp>
""", """#include <components/sceneutil/clusteredlighting.hpp>
#include <components/sceneutil/lightslabs.hpp>
"""),
        ("""        osg::ref_ptr<osg::StateSet> getLightListStateSet(
""", """        /// OPENMW_ANDROID_052_LIGHT_SLABS
        /// @param lights the last result of getLightsInViewSpace
        const LightSlabs& getLightSlabs(const std::vector<LightSourceViewBound>& lights);

        osg::ref_ptr<osg::StateSet> getLightListStateSet(
"""),
        ("""        std::map<osg::observer_ptr<osg::Camera>, LightSourceViewBoundCollection> mLightsInViewSpace;
""", """        std::map<osg::observer_ptr<osg::Camera>, LightSourceViewBoundCollection> mLightsInViewSpace;

        LightSlabs mLightSlabs;
        const LightSourceViewBoundCollection* mLightSlabsSource = nullptr;
"""),
    ],
    "components/sceneutil/lightmanager.cpp": [
        ("""        mLightsInViewSpace.clear();
""", """        mLightsInViewSpace.clear();
        mLightSlabsSource = nullptr;
"""),
        ("""    osg::ref_ptr<osg::Uniform> LightManager::generateLightBufferUniform()
""", """    // OPENMW_ANDROID_052_LIGHT_SLABS
    const LightSlabs& LightManager::getLightSlabs(const std::vector<LightSourceViewBound>& lights)
    {
        if (mLightSlabsSource != &lights)
        {
            mLightSlabs.build(
                lights.size(), [&](std::size_t i) -> const osg::BoundingSphere& { return lights[i].mViewBound; });
            mLightSlabsSource = &lights;
        }
        return mLightSlabs;
    }

    osg::ref_ptr<osg::Uniform> LightManager::generateLightBufferUniform()
"""),
        ("""            for (const LightManager::LightSourceViewBound& light : lights)
            {
                if (mIgnoredLightSources.contains(light.mLightSource))
                    continue;

                if (light.mViewBound.intersects(nodeBound))
                    mLightList.push_back(&light);
            }
""", """            const auto addIfNear = [&](const LightManager::LightSourceViewBound& light) {
                if (light.mViewBound.intersects(nodeBound) && !mIgnoredLightSources.contains(light.mLightSource))
                    mLightList.push_back(&light);
            };
            if (lights.size() >= 16)
                mLightManager->getLightSlabs(lights).visit(nodeBound, [&](std::size_t i) { addIfNear(lights[i]); });
            else
                for (const LightManager::LightSourceViewBound& light : lights)
                    addIfNear(light);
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
    raise SystemExit("Light slabs: only partly applied, restore the OpenMW 0.52 source first")
if results:
    source = Path(__file__).with_name(Path(NEW_FILE).name)
    results[root / NEW_FILE] = source.read_text(encoding="utf-8")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Light slabs: " + ("applied" if results else "already applied"))
