#!/usr/bin/env python3
"""Test the D-pad repetition and the remembered gamepad cursor on a patched source tree."""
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
    source = Path(__file__).resolve().with_name("controller_menu_test.cpp")
    with tempfile.TemporaryDirectory(prefix="openmw-controller-menu-") as tmp:
        exe = Path(tmp) / ("controller_menu_test.exe" if os.name == "nt" else "controller_menu_test")
        subprocess.run([args.cxx, "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror", "-I", str(root),
                        str(source), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)

if __name__ == "__main__":
    main()
