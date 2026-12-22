"""Broken programs for the compiler: it must answer with diagnostics, never crash or hang.

    python tests/tools/fuzz_check.py [--seed N] [--files N] [--lyc PATH]

Takes the Lychee programs of the repository and damages them: tokens deleted, doubled,
swapped, replaced by tokens of other files, lines moved, brackets nested deeply, bytes
changed, files cut; and, in every second file, only names, types, values and operators
swapped, so that the checker and the code generator see it. `lychee check` must end by itself with exit code 0 or 1 and, when it
finds errors, say so in the form `file:line:col CODE message`. What it accepts must also get
through the code generator. With --lyc, a compiler built from compiler/lyc.lych must give the
same diagnostics.
"""
import argparse
import glob
import os
import random
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# Servers of the programs run here listen on this machine only: the firewall never asks.
os.environ.setdefault("LYCHEE_HOST", "127.0.0.1")
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")
TOKEN = re.compile(r'"(?:[^"\\\n]|\\.)*"|//[^\n]*|\w+|[^\w\s]|\n|[ \t]+')
EXTRA = ["fn", "struct", "enum", "if", "else", "match", "for", "in", "while", "return", "break", "continue", "none", "true", "or", "catch", "?", "!", "(", ")", "[", "]", "{", "}",
         ":=", "=", "==", "=>", "..", "...", ",", ".", ":", "&", "|", "-", "9223372036854775807", "9223372036854775808", "0x", "1e999", "1.", "''", "'", '"', '"${', '"${x', '"${"${1}"}"', "\\", "\0",
         "é", "日本", "🍒", "[]", "[]int", "map[str]int", "?int", "chan", "import", "test", "const", "var", "extern", "global", "__ld", "self", "T", "[T]", "0", "1", "\t", "\r", "\n", "\n\n", ";", "//", "/*", "@", "#", "$", "~", "**", "++"]
DIAG = re.compile(r"^.+?:\d+:\d+ E\d{3} .+")


def damage(r, text, pool):
    toks = TOKEN.findall(text)
    if not toks:
        return text
    for _ in range(r.choice([1, 1, 2, 3, 6, 15])):
        k, i = r.randrange(13), r.randrange(len(toks))
        if k < 2:
            del toks[i]
        elif k == 2:
            toks.insert(i, toks[i])
        elif k == 3:
            j = r.randrange(len(toks))
            toks[i], toks[j] = toks[j], toks[i]
        elif k < 6:
            toks[i] = r.choice(EXTRA)
        elif k == 6:
            toks.insert(i, r.choice(EXTRA))
        elif k < 9:
            toks[i] = r.choice(pool)
        elif k == 9:
            j = min(len(toks), i + r.randrange(1, 30))
            part = toks[i:j]
            del toks[i:j]
            at = r.randrange(len(toks) + 1)
            toks[at:at] = part
        elif k == 10:
            n = r.choice([5, 60, 400, 3000, 40000])
            toks.insert(i, r.choice(["(", "[", "{", "-", "!", "?", "[]", "f(", "x.", "if x {", "a + ", "\"${", "(x) => ", "?[]", "fn("]) * n)
        elif k == 11:
            toks = toks[:i + 1]
        else:
            toks[i] = r.choice(["a", "x", "main", "str", "int", "len", "T"])
        if not toks:
            break
    return "".join(toks)


KEYWORDS = set("fn struct enum match extern import const global test if else while for in return fail break continue assert var true false none catch or".split())
SAME = [["int", "float", "str", "bool", "byte", "[]int", "[]str", "?int", "?str", "map[str]int", "[]byte"], ["+", "-", "*", "/", "%"], ["<", ">", "&"],
        ["==", "!=", "<=", ">=", "&&", "||"], ["break", "continue", "return"], ["true", "false", "none", "0", "1", '""', "[]", "0.5"]]


def damage_types(r, text):
    """Swaps names, types, literals and operators for others: the syntax mostly stays right."""
    toks = re.findall(r'"(?:[^"\\\n]|\\.)*"|//[^\n]*|\w+|[=!<>]=|&&|\|\||:=|\.\.|=>|[^\w\s]|\s+', text)
    names = [t for t in toks if re.match(r"[A-Za-z_]", t) and t not in KEYWORDS]
    if not names:
        return text
    for _ in range(r.choice([1, 1, 1, 2, 3, 5])):
        i = r.randrange(len(toks))
        for _ in range(60):
            t = toks[i]
            group = next((g for g in SAME if t in g), None)
            if group or t in names or t.isdigit() or t.startswith('"'):
                break
            i = r.randrange(len(toks))
        if group and r.random() < 0.8:
            toks[i] = r.choice(group)
        elif t in names:
            toks[i] = r.choice(names)
        elif t.isdigit():
            toks[i] = r.choice(["0", "1", "-1", "255", "256", "9223372036854775807", "1.5", '"a"', "none", r.choice(names)])
        else:
            toks[i] = r.choice(["1", "none", "[1, 2]", r.choice(names)])
    return "".join(toks)


def run(cmd, cwd, env=None):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=20, env=env)
        return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return "hang", ""


def judge(path, lyc):
    d, name = os.path.split(path)
    code, out = run([LYCHEE, "check", name], d)
    if code not in (0, 1):
        return f"exit code {code}\n{out[-600:]}", code
    lines = [l for l in out.splitlines() if l.strip()]
    if code == 1 and not any(DIAG.match(l) for l in lines):
        return f"no diagnostic:\n{out[-600:]}", code
    if code == 0:
        c2, o2 = run([LYCHEE, "build", name, "-o", name + ".out"], d)
        if c2 not in (0, 1) or (c2 == 1 and not any(DIAG.match(l) for l in o2.splitlines())):
            return f"accepted, but build gives {c2}\n{o2[-600:]}", code
        if os.path.exists(path + ".out"):
            os.remove(path + ".out")
    if lyc:
        c3, o3 = run([lyc, "check", name], d)
        if (c3, sorted(o3.split("\n"))) != (code, sorted(out.split("\n"))):
            return f"the compiler in Lychee differs ({c3}):\n--- rust\n{out[:700]}\n--- lychee\n{o3[:700]}", code
        # The same with the fixes as edits.
        if code == 1:
            _, j1 = run([LYCHEE, "check", "--json", name], d)
            _, j2 = run([lyc, "check", "--json", name], d)
            if sorted(j1.split("\n")) != sorted(j2.split("\n")):
                a, b = next(x for x in zip(sorted(j1.split("\n")) + [""], sorted(j2.split("\n")) + [""]) if x[0] != x[1])
                return f"the JSON of the compiler in Lychee differs:\n--- rust\n{a[:700]}\n--- lychee\n{b[:700]}", code
    return None, code


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    ap.add_argument("--files", type=int, default=2000)
    ap.add_argument("--lyc", help="also compare with this build of compiler/lyc.lych")
    ap.add_argument("--keep-going", action="store_true")
    a = ap.parse_args()
    if a.lyc:
        a.lyc = os.path.abspath(a.lyc)
    print("seed", a.seed, flush=True)
    r = random.Random(a.seed)
    texts = []
    for pat in ("tests/*.lych", "examples/*.lych", "docs/tokens/*.lych", "docs/trials/*/*.lych", "site/examples/*.lych", "tests/ir/*.lych", "docs/problems/*.lych"):
        for f in sorted(glob.glob(os.path.join(ROOT, pat))):
            t = open(f, encoding="utf-8", newline="").read()
            if 0 < len(t) < 20000:
                texts.append(t)
    pool = [t for x in texts for t in TOKEN.findall(x) if t.strip()]
    failed = accepted = 0
    kinds = {}
    keep = os.path.join(ROOT, "target", "fuzz_check")
    os.makedirs(keep, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, ThreadPoolExecutor(4) as ex:
        paths = []
        for k in range(a.files):
            p = os.path.join(d, f"f{k}.lych")
            t = r.choice(texts)
            if r.random() < 0.5:
                # One piece of a file: errors are then not hidden by the first ones.
                parts = re.split(r"\n(?=(?:fn|struct|enum|test|const) )", t)
                t = "\n".join(r.sample(parts, min(len(parts), r.randrange(1, 4))))
            with open(p, "wb") as f:
                f.write((damage_types(r, t) if k % 2 else damage(r, t, pool)).encode("utf-8", "surrogatepass"))
            paths.append(p)
        for p, (why, code) in zip(paths, ex.map(lambda p: judge(p, a.lyc), paths)):
            accepted += code == 0
            if why:
                failed += 1
                key = re.sub(r"\d+", "N", why.splitlines()[0] + " " + next((l for l in why.splitlines() if "panicked" in l or "overflow" in l), ""))
                kinds.setdefault(key, []).append(os.path.basename(p))
                if len(kinds[key]) <= 3:
                    with open(p, "rb") as i, open(os.path.join(keep, f"{a.seed}-{os.path.basename(p)}"), "wb") as o:
                        o.write(i.read())
                    print(f"--- {a.seed}-{os.path.basename(p)}: {why[:1500]}", flush=True)
                if failed and not a.keep_going and len(kinds) > 20:
                    break
    print(f"{a.files} broken programs, {accepted} still valid: {failed} wrong answers")
    for k, v in sorted(kinds.items(), key=lambda x: -len(x[1])):
        print(f"  {len(v):4} x {k[:200]}")
    print("saved in target/fuzz_check" if failed else "", end="\n" if failed else "")
    sys.exit(failed > 0)


main()
