#!/usr/bin/env python3
"""Test the {male|female} rank names on a patched source tree."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import os

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("--cxx", default="g++")
    args = parser.parse_args()
    root = args.engine.resolve()
    source = Path(__file__).resolve().with_name("gender_markers_test.cpp")
    with tempfile.TemporaryDirectory(prefix="openmw-gender-markers-") as tmp:
        exe = Path(tmp) / ("gender_markers_test.exe" if os.name == "nt" else "gender_markers_test")
        subprocess.run([args.cxx, "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror", "-I", str(root),
                        str(source), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)

if __name__ == "__main__":
    main()
