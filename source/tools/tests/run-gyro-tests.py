#!/usr/bin/env python3
"""Test the gyro axes and the pause behaviour on a patched engine tree.

osg is the OpenSceneGraph source tree, include the include folder of buildscripts/prefix/arm64 (OSG, SDL2).
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

STUBS = {
    "components/settings/values.hpp": """#pragma once
namespace Settings
{
    struct Input { bool mEnableGyroscope = false; };
    struct Video { int mScreen = 0; };
    inline Input& input() { static Input value; return value; }
    inline Video& video() { static Video value; return value; }
}
""",
    "components/settings/settings.hpp": """#pragma once
#include <set>
#include <string>
#include <utility>
namespace Settings { using CategorySettingVector = std::set<std::pair<std::string, std::string>>; }
""",
    "components/debug/debuglog.hpp": """#pragma once
#include <iostream>
namespace Debug { enum Level { Error, Info }; }
struct Log
{
    explicit Log(Debug::Level) {}
    ~Log() { std::cerr << '\\n'; }
    template <class T> Log& operator<<(const T& value) { std::cerr << value; return *this; }
};
""",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("osg", type=Path)
    parser.add_argument("include", type=Path)
    parser.add_argument("--cxx", default="g++")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="openmw-gyro-") as tmp:
        work = Path(tmp)
        for name, text in STUBS.items():
            path = work / "stubs" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        exe = work / "gyro_test"
        command = [args.cxx, "-std=c++20", "-O1", "-w", "-I", str(work / "stubs"), "-I", str(args.engine),
                   "-I", str(args.include), "-I", str(args.include / "SDL2"),
                   str(Path(__file__).resolve().with_name("gyro_test.cpp")),
                   str(args.engine / "apps/openmw/mwinput/sensormanager.cpp"),
                   *(str(args.osg / "src/osg" / name) for name in ("Matrixf.cpp", "Matrixd.cpp", "Quat.cpp")),
                   "-o", str(exe)]
        subprocess.run(command, check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    main()
