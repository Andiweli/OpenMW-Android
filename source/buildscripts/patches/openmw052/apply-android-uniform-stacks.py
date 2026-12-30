#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: leave the uniform stacks of osg::State in place.

Belongs to patches/osg/android-uniforms-by-id.patch. With it osg::State finds the
stack of a uniform by the number of its name and keeps a pointer to the entry in
its uniform map. The post-processing canvas moves entries without a value out of
that map and back in every frame, because the original OSG visits every entry on
each state change. The patched OSG does not visit them, and the pointers would
end up in a map that OSG does not know, so with the patched OSG the entries stay.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-uniform-stacks.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_UNIFORM_STACKS"
OLD = """    static void cacheEmptyUniformStacks(osg::State::UniformMap& uniformMap, osg::State::UniformMap& cache)
    {
        for (auto it = uniformMap.begin(); it != uniformMap.end();)
        {
            if (!it->second.uniformVec.empty())
            {
                ++it;
                continue;
            }

            cache.insert(uniformMap.extract(it++));
        }
    }
"""
NEW = f"""    static void cacheEmptyUniformStacks(osg::State::UniformMap& uniformMap, osg::State::UniformMap& cache)
    {{
        // {MARKER}: the patched osg::State keeps pointers to the entries of its map.
#ifndef OSG_STATE_UNIFORMS_BY_ID
        for (auto it = uniformMap.begin(); it != uniformMap.end();)
        {{
            if (!it->second.uniformVec.empty())
            {{
                ++it;
                continue;
            }}

            cache.insert(uniformMap.extract(it++));
        }}
#endif
    }}
"""

path = Path(sys.argv[1]) / "apps/openmw/mwrender/pingpongcanvas.cpp"
if not path.is_file():
    raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
raw = path.read_bytes().decode("utf-8")
text = raw.replace("\r\n", "\n")
if MARKER in text:
    print("Uniform stacks patch is already applied.")
    raise SystemExit(0)
if text.count(OLD) != 1:
    raise SystemExit(f"{path.name}: expected exactly one anchor, found {text.count(OLD)}")
text = text.replace(OLD, NEW, 1)
path.write_bytes((text.replace("\n", "\r\n") if "\r\n" in raw else text).encode("utf-8"))
print("Applied the uniform stacks patch.")
