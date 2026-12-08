#!/usr/bin/env python3
"""Compile and run Korean topic regressions on disposable pinned engine trees."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import os


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("patched", type=Path)
    parser.add_argument("--cxx", default="g++")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    sources = [
        "apps/openmw/mwdialogue/keywordsearch.cpp",
        "components/translation/translation.cpp",
        "components/toutf8/toutf8.cpp",
        "components/debug/debuglog.cpp",
        "components/files/conversion.cpp",
        "components/files/collections.cpp",
        "components/files/multidircollection.cpp",
    ]
    with tempfile.TemporaryDirectory(prefix="openmw-topic-regression-") as tmp:
        work = Path(tmp)
        for label, root in (("stock", args.stock.resolve()), ("patched", args.patched.resolve())):
            exe = work / (label + (".exe" if os.name == "nt" else ""))
            command = [args.cxx, "-std=c++20", "-O2", "-Wall", "-Wextra", "-I", str(root)]
            if label == "patched":
                command += ["-DKOREAN_PORT"]
            command += [str(here / "korean_topic_test.cpp")]
            command += [str(root / src) for src in sources]
            command += ["-o", str(exe)]
            print("Building " + label, flush=True)
            subprocess.run(command, check=True)
            subprocess.run([str(exe), str(work)], check=True)


if __name__ == "__main__":
    main()
