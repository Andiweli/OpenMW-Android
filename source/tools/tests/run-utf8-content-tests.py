#!/usr/bin/env python3
"""Run host regression tests against a patched, pinned OpenMW 0.51 source tree.

The optional ESMReader integration test needs configured OpenSceneGraph
headers. No Android SDK, game data or proprietary assets are used.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path, help="disposable OpenMW 0.51 source directory")
    parser.add_argument("--cxx", default="g++", help="C++20 compiler (GCC/Clang)")
    parser.add_argument("--osg-include", type=Path, help="configured OpenSceneGraph include directory")
    args = parser.parse_args()
    root = args.engine.resolve()
    here = Path(__file__).resolve().parent
    patch = here.parent.parent / "buildscripts/patches/openmw051-final/apply-android-utf8-content.py"
    changed = [root / "components/esm3" / name for name in
               ("esmreader.cpp", "esmreader.hpp", "androidcontentencoding.hpp")]

    def apply():
        subprocess.run([sys.executable, str(patch), str(root)], check=True)

    def hashes():
        return [hashlib.sha256(path.read_bytes()).hexdigest() for path in changed]

    apply()
    before = hashes()
    apply()
    if hashes() != before:
        raise SystemExit("Patch is not idempotent")
    print("Patch idempotence PASS", flush=True)

    common = ["components/toutf8/toutf8.cpp", "components/debug/debuglog.cpp",
              "components/files/conversion.cpp"]
    exe_suffix = ".exe" if os.name == "nt" else ""
    with tempfile.TemporaryDirectory(prefix="openmw-utf8-regression-") as tmp:
        work = Path(tmp)
        def build(name, sources, includes):
            exe = work / (name + exe_suffix)
            command = [args.cxx, "-std=c++20", "-O2", "-Wall", "-Wextra", "-I", str(root)]
            for include in includes:
                command += ["-I", str(include)]
            command += [str(here / (name + ".cpp"))]
            command += [str(root / src) for src in sources]
            command += ["-o", str(exe)]
            subprocess.run(command, check=True)
            return exe

        helper = build("utf8_content_test", common, [root / "components/esm3"])
        subprocess.run([str(helper)], check=True)
        if args.osg_include:
            sources = common + [
                "components/esm3/esmreader.cpp", "components/esm3/loadtes3.cpp",
                "components/esm3/esmwriter.cpp", "components/esm3/cellid.cpp",
                "components/esm3/readerscache.cpp", "components/files/openfile.cpp",
                "components/esm/refid.cpp", "components/esm/stringrefid.cpp",
                "components/esm/formid.cpp", "components/esm/generatedrefid.cpp",
                "components/esm/indexrefid.cpp", "components/esm/esm3exteriorcellrefid.cpp",
            ]
            for filename in ("lower.cpp", "algorithm.cpp"):
                path = root / "components/misc/strings" / filename
                if path.is_file():
                    sources.append(path.relative_to(root).as_posix())
            reader = build("utf8_reader_test", sources, [args.osg_include.resolve()])
            env = os.environ.copy()
            env["OPENMW_UTF8_CONTENT_FILES"] = "Korean Translation.esp\nSecond Translation.omwaddon\ninvalid.esp"
            subprocess.run([str(reader), str(work)], check=True, env=env)
        else:
            print("ESMReader integration test skipped: --osg-include not supplied.")


if __name__ == "__main__":
    main()
