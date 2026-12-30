#!/usr/bin/env python3
"""Test the dialogue topic options (issues #39, #40, #42, #43) on a patched engine tree.

With --before <tree> (an engine tree without apply-android-dialogue-keywords.py) it also compares the matches of
the old and the new code: without options they must be the same for texts without accented capitals, and nothing
that was found before may get lost in the others.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import random
import subprocess
import tempfile

SOURCES = [
    "apps/openmw/mwdialogue/keywordsearch.cpp",
    "components/translation/translation.cpp",
    "components/toutf8/toutf8.cpp",
    "components/debug/debuglog.cpp",
    "components/files/conversion.cpp",
    "components/files/collections.cpp",
    "components/files/multidircollection.cpp",
]


def build(cxx, root, test, exe, *flags):
    subprocess.run([cxx, "-std=c++20", "-O1", "-Wall", "-Wextra", *flags, "-I", str(root), str(test),
                    *(str(root / source) for source in SOURCES), "-o", str(exe)], check=True)
    return exe


def letter_pairs():
    """Lower case according to Python, where both letters use two bytes in UTF-8, in the supported alphabets."""
    pairs = []
    for c in [*range(0xC0, 0x180), *range(0x218, 0x21C), *range(0x370, 0x530)]:
        lower = chr(c).lower()
        # Python knows the letters of all Unicode versions; these are not Greek letters used in texts.
        if c in (0x370, 0x372, 0x376, 0x37F, 0x3CF) or 0x3D0 <= c <= 0x3FF:
            continue
        if c == 0x3C2:
            lower = "\u03c3"
        if len(lower) != 1 or not 0x80 <= ord(lower) <= 0x7FF:
            lower = chr(c)
        pairs.append(f"{c:x} {ord(lower):x}")
    return "\n".join(pairs) + "\n"


def corpus(rng, words, separators, change_case, sets=250, texts=40):
    lines = []
    for _ in range(sets):
        vocabulary = rng.sample(words, 12)
        topics = {" ".join(rng.choices(vocabulary, k=rng.choice((1, 1, 1, 2, 2, 3)))) for _ in range(14)}
        # Topics that are the beginning of others make the search tree branch.
        topics |= {topic[:rng.randint(1, len(topic))] for topic in rng.sample(sorted(topics), 4)}
        topics = [topic for topic in sorted(topics) if topic.strip()]
        rng.shuffle(topics)
        lines.append("N")
        lines += ["K\t" + change_case(rng, topic) for topic in topics]
        for _ in range(texts):
            text = ""
            for _ in range(rng.randint(3, 14)):
                part = rng.choice(topics) if rng.random() < 0.45 else rng.choice(vocabulary)
                if rng.random() < 0.2:
                    part += rng.choice(words)[:3]
                if rng.random() < 0.06:
                    part = "@" + part + "#"
                text += part + rng.choice(separators)
            lines.append("T\t" + change_case(rng, text))
    return lines


def ascii_case(rng, text):
    return "".join(c.upper() if c.isascii() and rng.random() < 0.3 else c for c in text)


def any_case(rng, text):
    return "".join(c.upper() if len(c.upper()) == 1 and rng.random() < 0.3 else c for c in text)


def make_words(rng, syllables, count=120):
    return sorted({"".join(rng.choices(syllables, k=rng.randint(1, 3))) for _ in range(count)})


def compare(before, after, work):
    rng = random.Random(39404243)
    spaces = [" ", " ", " ", ", ", ". ", "-", "\n", " \"", "\" ", "(", ") ", "'", "? "]
    latin = make_words(rng, ["ka", "kar", "ra", "a", "gu", "guar", "da", "nor", "d", "este", "s", "1"])
    accents = make_words(rng, ["ção", "ã", "gu", "ar", "é", "ba", "ß", "ü", "łó", "da", "ñ"])
    cyrillic = make_words(rng, ["бал", "мо", "ра", "ё", "ы", "дом", "ой", "a"])
    korean = make_words(rng, ["발", "모라", "길드", "에서", "도", "들", "전사", "말", "은", "일", "x"])

    def run(exe, name, lines):
        path = work / name
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        return subprocess.run([str(exe), str(path)], check=True, capture_output=True).stdout

    failures = 0
    for name, words in (("ascii", latin), ("accents", accents), ("cyrillic", cyrillic), ("korean", korean)):
        lines = corpus(rng, words, spaces, ascii_case)
        old, new = run(before, name, lines), run(after, name, lines)
        same = old == new and len(old) > 0
        failures += not same
        print(f"{name}: {old.count(10)} matches before and after: {'the same' if same else 'DIFFERENT'}")

    # Accented capitals: one topic per set, once alone and once with a second topic that differs only in case.
    for name, words in (("accents", accents), ("cyrillic", cyrillic)):
        lines = []
        for _ in range(1500):
            topic = any_case(rng, " ".join(rng.sample(words, rng.choice((1, 1, 2)))))
            lines += ["N", "K\t" + topic]
            if rng.random() < 0.5:
                lines.append("K\t" + any_case(rng, topic.lower()))
            for _ in range(6):
                parts = [any_case(rng, rng.choice((topic, rng.choice(words)))) for _ in range(6)]
                lines.append("T\t" + "".join(part + rng.choice(spaces) for part in parts))
        old = set(run(before, name + "-case", lines).splitlines())
        new = set(run(after, name + "-case", lines).splitlines())
        lost = old - new
        failures += bool(lost) or len(new) <= len(old)
        print(f"{name}, accented capitals: {len(old)} matches before, {len(new)} now, {len(lost)} lost")
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("engine", type=Path)
    parser.add_argument("--before", type=Path)
    parser.add_argument("--cxx", default="g++")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    suffix = ".exe" if os.name == "nt" else ""
    with tempfile.TemporaryDirectory(prefix="openmw-dialogue-keywords-") as tmp, ThreadPoolExecutor(3) as pool:
        work = Path(tmp)
        test = pool.submit(build, args.cxx, args.engine.resolve(), here / "dialogue_keywords_test.cpp",
                           work / ("test" + suffix), "-Wno-missing-field-initializers", "-fsanitize=address,undefined")
        dumps = []
        if args.before:
            dumps = [pool.submit(build, args.cxx, root.resolve(), here / "dialogue_keywords_dump.cpp",
                                 work / (name + suffix))
                     for name, root in (("before", args.before), ("after", args.engine))]
        failures = subprocess.run([str(test.result())], input=letter_pairs(), text=True).returncode != 0
        if dumps:
            failures += compare(dumps[0].result(), dumps[1].result(), work)
    print("FAILED" if failures else "OK")
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
