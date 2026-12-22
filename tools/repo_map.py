"""Writes the map of files in docs/ARCHITECTURE.md, and checks the size limit of the code.

    python tools/repo_map.py            write the map
    python tools/repo_map.py --check    fail when the map is out of date or a file is too long

The map takes the description of each file from its first comment, so a file says once, at its
top, what it is for.
"""
import argparse
import re
import sys
from pathlib import Path

LIMIT = 600
# Long on purpose; docs/ARCHITECTURE.md says why.
WHOLE = {"compiler/check_cases.lych", "compiler/crypto_code.lych"}
DIRS = ["compiler", "std"]


def describe(text):
    """The first sentence of the comment at the top of a file."""
    lines = []
    for line in text.split("\n"):
        if not line.startswith("//") or (lines and line.strip() == "//"):
            break
        lines.append(line[2:].strip())
    text = " ".join(lines)
    text = re.sub(r'(?<=\.) import "std/\w+"', "", text)
    m = re.match(r"(.*?[^.]\.)(?= [A-Z`])", text)
    text = (m.group(1) if m else text).rstrip(".")
    return text[:157].rsplit(" ", 1)[0] + " ..." if len(text) > 160 else text


def tables(root):
    out = []
    for d in DIRS:
        rows = ["| `%s/` | Lines | What it is |" % d, "|---|---|---|"]
        for p in sorted((root / d).glob("*.lych")):
            text = p.read_text(encoding="utf-8")
            # Tens, so that a small edit does not change the map.
            rows.append("| %s | %d | %s |" % (p.stem, round(text.count("\n"), -1), describe(text).replace("|", "\\|")))
        out.append("\n".join(rows))
    return "\n\n".join(out)


def page(root):
    text = (root / "docs/ARCHITECTURE.md").read_text(encoding="utf-8")
    begin, end = "<!-- map: written by tools/repo_map.py -->\n", "<!-- end of map -->"
    i, j = text.index(begin) + len(begin), text.index(end)
    return text, text[:i] + "\n" + tables(root) + "\n\n" + text[j:]


def write(root):
    old, new = page(root)
    if old != new:
        (root / "docs/ARCHITECTURE.md").write_text(new, encoding="utf-8", newline="\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    root = Path(__file__).resolve().parent.parent
    if not a.check:
        write(root)
        return 0
    failed = 0
    names = lambda t: re.findall(r"^\| (\w+) \| \d+ \| (.*) \|$", t, re.M)
    old, new = page(root)
    if names(old) != names(new):
        print("docs/ARCHITECTURE.md is out of date: run python tools/repo_map.py")
        failed = 1
    for d in DIRS:
        for p in sorted((root / d).glob("*.lych")):
            n = p.read_text(encoding="utf-8").count("\n")
            if n > LIMIT and p.relative_to(root).as_posix() not in WHOLE:
                print("%s has %d lines, over the limit of %d: split it by responsibility (docs/ARCHITECTURE.md)" % (p.relative_to(root).as_posix(), n, LIMIT))
                failed = 1
    return failed


if __name__ == "__main__":
    sys.exit(main())
