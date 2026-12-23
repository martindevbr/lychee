"""Writes the list of files in docs/FILES.md and the list of open items in TODO.md, and
checks the size limit of the code.

    python tools/repo_map.py            write the map
    python tools/repo_map.py --check    fail when the map is out of date or a file is too long

The items of TODO.md are the headings of docs/todo/. The map takes the description of each file from its first comment, so a file says once, at its
top, what it is for.
"""
import argparse
import re
import sys
from pathlib import Path

LIMIT = 600
# Long on purpose; docs/ARCHITECTURE.md says why.
WHOLE = {"compiler/check_cases.lych", "compiler/x64/crypto_code.lych"}
DIRS = ["compiler", "std", "site"]
# Programs that the site shows, which are not a part of it.
SHOWN = ("site/home/", "site/examples/")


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


def files(root, d):
    return [p for p in sorted((root / d).rglob("*.lych")) if not p.relative_to(root).as_posix().startswith(SHOWN)]


def tables(root):
    out = []
    for d in DIRS:
        rows = ["| `%s/` | Lines | What it is |" % d, "|---|---|---|"]
        for p in files(root, d):
            text = p.read_text(encoding="utf-8")
            # Tens, so that a small edit does not change the map.
            rows.append("| %s | %d | %s |" % (p.relative_to(root / d).with_suffix("").as_posix(), round(text.count("\n"), -1), describe(text).replace("|", "\\|")))
        out.append("\n".join(rows))
    return "\n\n".join(out)


def items(root):
    out = []
    for p in sorted((root / "docs/todo").glob("[0-9]*.md")):
        heads = re.findall(r"^(##?) (.*)$", p.read_text(encoding="utf-8"), re.M)
        out.append("### [%s](docs/todo/%s)\n" % (heads[0][1], p.name))
        out += ["- %s" % h for level, h in heads if level == "##"]
        out.append("")
    return "\n".join(out).rstrip()


def between(root, path, name, body):
    """A document as it is, and with the part between two marks written again."""
    text = (root / path).read_text(encoding="utf-8")
    begin, end = "<!-- %s: written by tools/repo_map.py -->\n" % name, "<!-- end of %s -->" % name
    if begin not in text:
        return text, text
    i, j = text.index(begin) + len(begin), text.index(end)
    return text, text[:i] + "\n" + body(root) + "\n\n" + text[j:]


def page(root):
    return between(root, "docs/FILES.md", "map", tables)


def write(root):
    for path, name, body in [("docs/FILES.md", "map", tables), ("TODO.md", "items", items)]:
        old, new = between(root, path, name, body)
        if old != new:
            (root / path).write_text(new, encoding="utf-8", newline="\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    root = Path(__file__).resolve().parent.parent
    if not a.check:
        write(root)
        return 0
    failed = 0
    names = lambda t: re.findall(r"^\| ([\w/]+) \| \d+ \| (.*) \|$", t, re.M)
    old, new = page(root)
    if names(old) != names(new):
        print("docs/FILES.md is out of date: run python tools/repo_map.py")
        failed = 1
    old, new = between(root, "TODO.md", "items", items)
    if old != new:
        print("the list of items in TODO.md is out of date: run python tools/repo_map.py")
        failed = 1
    for d in DIRS:
        for p in files(root, d):
            n = p.read_text(encoding="utf-8").count("\n")
            if n > LIMIT and p.relative_to(root).as_posix() not in WHOLE:
                print("%s has %d lines, over the limit of %d: split it by responsibility (docs/ARCHITECTURE.md)" % (p.relative_to(root).as_posix(), n, LIMIT))
                failed = 1
    return failed


if __name__ == "__main__":
    sys.exit(main())
