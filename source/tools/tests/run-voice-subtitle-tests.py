#!/usr/bin/env python3
"""Test the actual voice subtitle helper and dialogue parser on a patched source tree."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import os

SOURCES = ['apps/openmw/mwdialogue/keywordsearch.cpp', 'components/translation/translation.cpp', 'components/toutf8/toutf8.cpp', 'components/debug/debuglog.cpp', 'components/files/conversion.cpp', 'components/files/collections.cpp', 'components/files/multidircollection.cpp']

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("--cxx", default="g++")
    args = parser.parse_args()
    root = args.engine.resolve()
    source = Path(__file__).resolve().with_name("voice_subtitle_test.cpp")
    with tempfile.TemporaryDirectory(prefix="openmw-voice-subtitles-") as tmp:
        exe = Path(tmp) / ("voice_subtitle_test.exe" if os.name == "nt" else "voice_subtitle_test")
        subprocess.run([args.cxx, "-std=c++20", "-O2", "-Wall", "-Wextra", "-I", str(root),
                        str(source), *[str(root / path) for path in SOURCES], "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)

if __name__ == "__main__":
    main()
