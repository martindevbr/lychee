"""Compares two builds of the website: the one of site/build.py and that of site/build.lych.

    python tests/tools/compare_site.py OLD NEW

Prints for each file whether it is the same byte for byte, or the same after each of the
allowed changes below, by name; anything else is a difference and the end is 1. Only for the
time of the change: it goes with site/build.py."""
import base64, collections, difflib, json, re, sys, zlib
from pathlib import Path


def quote(s):
    """The sign ' is &#x27; for Python's html.escape and &#39; for std/template."""
    return s.replace("&#x27;", "&#39;")


def packed(s):
    """The program in an address of the playground: two packers, the same text."""
    def text(m):
        d = m[1] + "=" * (-len(m[1]) % 4)
        return "#code=[" + zlib.decompress(base64.urlsafe_b64decode(d), -15).decode() + "]"
    return re.sub(r"#code=z([\w-]+)", text, s)


def examples(s):
    """The JSON of the examples: other spaces, and signs beyond ASCII written as they are."""
    return re.sub(r'(<script type="application/json" id="examples">)(.*?)(</script>)', lambda m: m[1] + json.dumps(json.loads(m[2])) + m[3], s, flags=re.S)


def tabs(s):
    """markdown.py writes the tabs of code as spaces; CommonMark keeps them, so that a program
    copied from the page is the one of the document."""
    def lead(m):
        return m[1].replace("\t", "    ")
    s = re.sub(r"(?<=<pre>).*?(?=</pre>)", lambda m: re.sub(r"(?m)^((?:<code>)?[\t ]*\t[\t ]*)", lead, m[0]), s, flags=re.S)
    return re.sub(r"(?<=#code=\[).*?(?=\]\">)", lambda m: re.sub(r"(?m)^([\t ]*\t[\t ]*)", lead, m[0]), s, flags=re.S)


def bars(s):
    """In a table \\| is a | in the cell, also in code; markdown.py shows the backslash there."""
    return re.sub(r"<t[dh][ >].*?</t[dh]>", lambda m: m[0].replace("\\|", "|"), s)


def edges(s):
    """CommonMark keeps a space at one end of a piece of code; markdown.py drops it."""
    return re.sub(r"(<code>) ?([^<\n]*?) ?(</code>)", r"\1\2\3", s)


def blanks(s):
    """Spaces that show nothing: markdown.py leaves an empty line after a comment, and a space at
    the end of a paragraph."""
    return re.sub(r" (?=</p>)", "", re.sub(r"(?<=-->)\n+", "\n", s))


def loose(s):
    """The items of a list with an empty line in it are paragraphs, all of them; markdown.py makes
    paragraphs only of those beside the line."""
    s = re.sub(r"<li>\n<p>", "<li>", s)
    return re.sub(r"</p>(?=\n</li>|\n<pre|\n<div class=\"program|\n<[uo]l>)", "", s).replace("\n</li>", "</li>")


def size(s):
    """The size of the compiler as the server sends it, by the gzip of Python and that of Lychee."""
    return re.sub(r"about 1\d\d0&nbsp;KB", "about N&nbsp;KB", s)


def main():
    old, new = map(Path, sys.argv[1:3])
    files = [{p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()} for d in (old, new)]
    bad = 0
    for name in sorted(files[0] ^ files[1]):
        print("only in one:", name)
        bad += 1
    count = collections.Counter()
    for name in sorted(files[0] & files[1]):
        a, b = (old / name).read_bytes(), (new / name).read_bytes()
        used = []
        if a != b:
            try:
                a, b = a.decode(), b.decode()
            except UnicodeDecodeError:
                print("differs:", name, len(a), len(b))
                bad += 1
                continue
            for change in (quote, packed, examples, tabs, bars, edges, blanks, loose, size):
                x, y = change(a), change(b)
                if (x, y) != (a, b):
                    used.append(change.__name__)
                a, b = x, y
        if a != b:
            bad += 1
            print("differs:", name)
            for line in list(difflib.unified_diff(a.split("\n"), b.split("\n"), lineterm="", n=0))[2:40]:
                print("   ", line[:160])
        else:
            count[" + ".join(used) or "byte for byte"] += 1
    for k, n in count.items():
        print(n, "files:", k)
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
