"""`lychee fmt` must not change what a program means.

    python tests/tools/fmt_check.py [--seed N] [--rounds N] [--lychee PATH]

Copies the repository, spoils the layout of every Lychee file in ways that keep its tokens
(spaces, line breaks, comments, blank lines, spellings from other languages), formats the
spoiled copy, and compares:

- every program and every test program compiles to the same bytes before and after, with
  positions counted in nodes instead of lines (fmt_bytes.lych), since lines appear in traces;
- the comments are the same ones;
- formatting again changes nothing.

Round 0 formats the files as they are. Then it cuts and damages files: those that no longer
parse must be reported and left alone, byte for byte, and the formatter must not fail.
"""
import argparse
import collections
import concurrent.futures
import hashlib
import os
import random
import re
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
JOBS = min(4, os.cpu_count() or 1)
WORK = os.path.join(ROOT, "target", "fmt")
# The compiler carries the text of these files, so a new layout of theirs is another compiler.
EMBEDDED = ("std/", "templates/", "tests/embed", "compiler/commands/cover_report.lych")
WORD = re.compile(r"\w+")
SYMBOLS = ["=>", "->", ":=", "==", "!=", "<=", ">=", "&&", "||", "<<", ">>", "..", "+=", "-=", "*=", "/=", "%=", "++", "--"]


def string_end(s, i):
    """The end of the string literal that starts at i, with the ones inside its `${ }`."""
    i += 1
    while s[i] != '"':
        if s[i] == "\\":
            i += 2
        elif s.startswith("${", i):
            depth, i = 1, i + 2
            while depth:
                if s[i] == '"':
                    i = string_end(s, i)
                    continue
                if s[i] == "'":
                    i = char_end(s, i)
                    continue
                depth += {"{": 1, "}": -1}.get(s[i], 0)
                i += 1
        else:
            i += 1
    return i + 1


def char_end(s, i):
    return i + (4 if s[i + 1] == "\\" and s[i + 2] != "x" else 6 if s[i + 1] == "\\" else 3)


def tokens(s):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == '"':
            j = string_end(s, i)
        elif c == "'":
            j = char_end(s, i)
        elif s.startswith("//", i):
            j = s.find("\n", i)
            j = len(s) if j < 0 else j
        elif c == "\n":
            j = i + 1
        elif c.isspace():
            i += 1
            continue
        elif WORD.match(s, i):
            j = WORD.match(s, i).end()
            # 1.5, 1e-9 but not 1..5
            if c.isdigit():
                m = re.compile(r"0[xX][0-9a-fA-F_]+|[0-9][0-9_]*(\.[0-9][0-9_]*)?([eE][+-]?[0-9]+)?").match(s, i)
                j = m.end()
        else:
            j = i + (2 if s[i:i + 2] in SYMBOLS else 1)
        out.append(s[i:j])
        i = j
    return out


def named(ts, k):
    """Whether the comma at k stands between two names of a parameter list that share a type."""
    if k < 2 or ts[k - 2] not in ("(", ",", "\n"):
        return False
    n = k + 1
    while n + 2 < len(ts) and ts[n + 1] == "," and WORD.match(ts[n][0]):
        n += 2
    return ts[n + 1] not in (",", ")", "\n") and bool(WORD.match(ts[n + 1][0]) or ts[n + 1][0] in "[?")


def spoil(s, r):
    """Another layout of the same tokens."""
    ts = tokens(s)
    out, stack = [], []
    noisy = r.random() < 0.7
    swap = r.random() < 0.5
    for k, t in enumerate(ts):
        after = ts[k + 1] if k + 1 < len(ts) else ""
        before = ts[k - 1] if k else ""
        if t == "\n":
            # A line break ends a statement; between brackets it is only a break.
            if noisy and before != "\n" and not before.startswith("//") and r.random() < 0.03:
                out.append(r.choice(["  // é note", "//x", " // `a` ${b}"]))
            out.append("\n" * r.choice([1, 1, 1, 1, 2, 4]) if noisy else "\n")
            out.append(r.choice(["", "", "\t", "    ", "\t\t "]))
            if noisy and r.random() < 0.02:
                out.append("// a line of its own\n")
            continue
        if t in "([{" and len(t) == 1:
            stack.append(t)
        elif t in ")]}" and len(t) == 1 and stack:
            stack.pop()
        if swap and r.random() < 0.3:
            t = {"&&": "and", "none": "nil"}.get(t, t)
        out.append(t)
        if t.startswith("//") or after in ("", "\n"):
            continue
        tight = not (WORD.match(t[-1]) and WORD.match(after[0])) and (t[-1] in "()[]{},\"" or after[0] in "()[]{},\"")
        # `1 .. 5`, `a - -b`, `x ? y`: only brackets, commas and texts may lose their space.
        out.append(r.choice(["", " ", "  "] if tight else [" ", " ", "   ", "\t"]))
        # The names of `a, b int` stay on one line.
        shares = t == "," and WORD.match(before[-1:]) and k + 2 < len(ts) and WORD.match(after[0]) and named(ts, k)
        if noisy and stack and not shares and t in ("(", "[", ",") and stack[-1] in "([" and r.random() < 0.08:
            out.append(r.choice(["\n", "\n\n", " // why\n", "\n// above\n"]))
    return "".join(out)


def run(cmd, cwd, ok=(0,)):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True)
    if p.returncode not in ok:
        sys.exit("%s ended with %d\n%s" % (" ".join(cmd[:3]), p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")[-3000:]))
    return p.stdout.decode("utf-8").replace("\r\n", "\n"), p.stderr.decode("utf-8").replace("\r\n", "\n")


def read(p):
    with open(p, "rb") as f:
        return f.read()


# path: the lines of fmt_bytes about its programs, and the text of each file they consist of
KNOWN = {}


def hashes(tool, tree, files):
    """What fmt_bytes says about the files of a tree. A program whose files are all as they were
    is the same program and is not compiled again: formatting leaves most of them alone."""
    now = {}

    def text(f):
        if f not in now:
            p = os.path.join(tree, f)
            now[f] = hashlib.sha256(read(p)).digest() if os.path.isfile(p) else None
        return now[f]

    new = [f for f in files if f not in KNOWN or any(text(g) != t for g, t in KNOWN[f][1].items())]
    # Compiling takes nearly all the time. Small parts, since the compiler itself is one of the files.
    parts = [new[k:k + 10] for k in range(0, len(new), 10)]
    with concurrent.futures.ThreadPoolExecutor(JOBS) as pool:
        for part, out in zip(parts, pool.map(lambda p: run([tool, *p], tree)[0].splitlines(), parts)):
            # The files of a program end its lines, in the order asked for.
            for f in part:
                k = next(k for k, l in enumerate(out) if l.startswith("files "))
                used = set(out[k].split(" ")[2:]) | {f}
                KNOWN[f] = (out[:k], {g: text(g) for g in used if g})
                out = out[k + 1:]
    return [l for f in files for l in KNOWN[f][0]]


def comments(data):
    return collections.Counter(t.rstrip() for t in tokens(data.decode("utf-8").replace("\r\n", "\n")) if t.startswith("//"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee" + EXE))
    a = ap.parse_args()
    lychee = os.path.abspath(a.lychee)
    shutil.rmtree(WORK, ignore_errors=True)
    first = os.path.join(WORK, "original")
    tracked = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.splitlines()
    for f in tracked:
        if os.path.isfile(os.path.join(ROOT, f)):
            os.makedirs(os.path.dirname(os.path.join(first, f)), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, f), os.path.join(first, f))
    broken = "site/examples/10-mistakes.lych"
    files = [f for f in tracked if f.endswith(".lych") and f != broken and os.path.isfile(os.path.join(first, f))]
    tool = os.path.join(WORK, "fmt_bytes" + EXE)
    run([lychee, "build", "tests/tools/fmt_bytes.lych", "-o", tool], ROOT)
    want = hashes(tool, first, files)
    programs = [l for l in want if not re.search(r" error E\d+ ", l)]
    print("%d files, %d programs" % (len(files), len(programs)), flush=True)
    r = random.Random(a.seed)
    bad = 0
    for n in range(a.rounds + 1):
        tree = os.path.join(WORK, "round%d" % n)
        shutil.copytree(first, tree)
        texts = {}
        for f in files:
            if n and not f.startswith(EMBEDDED):
                texts[f] = spoil(read(os.path.join(first, f)).decode("utf-8").replace("\r\n", "\n"), r).encode("utf-8")
                if r.random() < 0.1:
                    texts[f] = texts[f].replace(b"\n", b"\r\n")
                with open(os.path.join(tree, f), "wb") as h:
                    h.write(texts[f])
            else:
                texts[f] = read(os.path.join(first, f))
        want = hashes(tool, tree, files)
        lost = len(programs) - len([l for l in want if not re.search(r" error E\d+ ", l)])
        changed, err = run([lychee, "fmt", "."], tree, (0, 1))
        err = [l for l in err.splitlines() if not l.startswith(broken) and not l.startswith("./" + broken)]
        for l in err:
            bad += 1
            print("round %d: %s" % (n, l))
        for f in files:
            if comments(read(os.path.join(tree, f))) != comments(texts[f]):
                bad += 1
                print("round %d: comments of %s differ" % (n, f))
        again, _ = run([lychee, "fmt", "."], tree, (0, 1))
        if again:
            bad += 1
            print("round %d: formatting again changed\n%s" % (n, again))
        for l in set(hashes(tool, tree, files)) ^ set(want):
            bad += 1
            print("round %d: %s" % (n, l))
        print("round %d: %d files changed by formatting; spoiling broke %d programs" % (n, len(changed.splitlines()), lost), flush=True)
        if not bad:
            shutil.rmtree(tree)
    # Damaged files.
    tree = os.path.join(WORK, "damaged")
    os.makedirs(tree)
    texts = {}
    for k in range(300 * max(a.rounds, 1)):
        s = read(os.path.join(first, r.choice(files)))[:20000]
        for _ in range(r.randint(1, 3)):
            i = r.randrange(len(s) + 1)
            j = min(len(s), i + r.choice([0, 1, 1, 2, 5, 40]))
            s = s[:i] + r.choice([b"", b"", b"{", b"}", b'"', b"${", b"(", b")", b"\n", b"\\", b"\xff", b"//", b",", b"'", b"\0", b"if", b"."]) + s[j:]
        if r.random() < 0.2:
            s = s[:r.randrange(len(s) + 1)]
        texts["d%d.lych" % k] = s
        with open(os.path.join(tree, "d%d.lych" % k), "wb") as h:
            h.write(s)
    out, err = run([lychee, "fmt", "."], tree, (0, 1))
    named = set(re.findall(r"(?m)^(?:\./)?(d\d+\.lych):\d+:\d+ E\d+ ", err))
    if "left as it is" in err:
        bad += 1
        print("\n".join(l for l in err.splitlines() if "left as it is" in l))
    for f, s in texts.items():
        now = read(os.path.join(tree, f))
        if f in named and now != s:
            bad += 1
            print("damaged %s was reported and changed" % f)
    print("%d damaged files: %d reported and left alone, %d still parse" % (len(texts), len(named), len(texts) - len(named)))
    if bad:
        sys.exit("%d wrong" % bad)
    shutil.rmtree(WORK, ignore_errors=True)
    print("all the same")


main()
