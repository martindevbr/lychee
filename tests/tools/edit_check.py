"""Tries `lychee edit` with random requests and compares each result with one made here.

    python tests/tools/edit_check.py [path of lychee] [--rounds 300] [--seed 1] [--kills 20]

1. Changes with a known result: whole definitions, lines with - and +, deletions and new ones, over
   files of std/ and compiler/ as they are and with other line ends, trailing comments, no line
   end at the end, letters beyond ASCII. The files must be, byte for byte, what they should be.
2. Damaged requests: the files stay as they were, or every definition that the request does not
   name is still there with its comments. The command ends with 0 or 1.
3. The command killed at a random moment: each file is the old one or the new one.
"""
import argparse
import glob
import os
import random
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HEAD = re.compile(r'(fn|struct|enum|test|const) ("(?:[^"\\]|\\.)*"|\w+)')


def defs(text):
    """[name, first line of the comments above, its line, line after it] of each definition."""
    lines, out, k = text.split("\n"), [], 0
    while k < len(lines):
        m = HEAD.match(lines[k])
        if not m:
            k += 1
            continue
        a, b = k, k + 1
        while a > 0 and lines[a - 1].startswith("//"):
            a -= 1
        if re.sub(r"\s*//.*", "", lines[k]).endswith("{"):
            while not lines[b].startswith("}"):
                b += 1
            b += 1
        out.append((m[2], a, k, b))
        k = b
    return out


def edit(lychee, cwd, request):
    p = subprocess.run([lychee, "edit"], cwd=cwd, input=request.encode(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def load(cwd):
    out = {}
    for n in sorted(os.listdir(cwd)):
        with open(os.path.join(cwd, n), "rb") as f:
            out[n] = f.read()
    return out


def place(files, cwd):
    for n in os.listdir(cwd):
        os.remove(os.path.join(cwd, n))
    for n, t in files.items():
        with open(os.path.join(cwd, n), "wb") as f:
            f.write(t.encode())


def unique(rows, group):
    return sum(rows[k:k + len(group)] == group for k in range(len(rows) - len(group) + 1)) == 1


def change(rng, body, name):
    """Some lines of a definition changed inside: the new ones, and the request with - and +."""
    rows, out, request, k = body, [], [f"@{name}"], 1
    spots = sorted(rng.sample(range(1, len(rows) - 1), min(rng.randint(1, 3), len(rows) - 2)))
    out, last = list(rows), None
    for s in reversed(spots):
        if last is not None and s >= last - 3:
            continue
        line = out[s]
        if line.strip() == "" or '"""' in line:
            continue
        a = s
        while a > 1 and not unique(rows, rows[a:s + 1]):
            a -= 1
        if not unique(rows, rows[a:s + 1]):
            continue
        last = a
        kind = rng.choice(["comment", "twice", "note"])
        new = {"comment": [line, "\t// é " + str(rng.random())], "twice": ["\t// before", line], "note": [line + "  // " + "ação"]}[kind]
        if kind == "note" and ("//" in line or '"' in line and line.count('"') % 2):
            continue
        if kind == "twice" and out[s - 1].rstrip().endswith((",", "(", "[")):
            continue
        out[s:s + 1] = new
        request[1:1] = [" " + x for x in rows[a:s]] + ["-" + line] + ["+" + x for x in new]
    return out, request


def known(rng, lychee, cwd, pool):
    files, want, request, new = {}, {}, [], []
    for n in rng.sample(sorted(pool), rng.randint(1, 4)):
        text = pool[n]
        rows, ds = text.split("\n"), defs(text)
        if len(ds) < 3 or len({d[0] for d in ds}) != len(ds):
            continue
        request.append(f"@file {n}")
        out = list(rows)
        for name, a, k, b in sorted(rng.sample(ds, min(len(ds), rng.randint(1, 4))), key=lambda d: -d[1]):
            what = rng.choice(["lines", "lines", "whole", "delete"])
            if what == "lines" and b - k > 4:
                part, r = change(rng, rows[k:b], name)
                if len(r) > 1:
                    # The comments above belong to the place where lines are looked for.
                    old = [x[1:] for x in r[1:] if x[0] in " -"]
                    if not any(x in rows[a:k] for x in old):
                        out[k:b] = part
                        request += r
            elif what == "whole" and b - k > 2:
                part = rows[k:k + 1] + ["\t// new"] + rows[k + 1:b]
                if rng.random() < 0.5:
                    part = ["// Another comment."] + part
                    out[a:b] = part
                else:
                    out[k:b] = part
                request += part + [""]
            elif what == "delete" and b < len(rows) - 1 and b == k + 1 + rows[k + 1:].index("}") if "}" in rows[k + 1:] else False:
                e = b
                while e < len(out) and rows[e] == "" and e < len(rows) - 1:
                    e += 1
                if e == b or e >= len(rows) - 1:
                    continue
                del out[a:e]
                request.append(f"@delete {name}")
        end = rng.choice(["\n", "\n", "\r\n"])
        old, now = "\n".join(rows), "\n".join(out)
        if rng.random() < 0.2:
            old, now = old.rstrip("\n"), now.rstrip("\n")
        files[n], want[n] = old.replace("\n", end), now.replace("\n", end)
    if not files or files == want:
        return None
    place(files, cwd)
    text = "\n".join(request) + "\n"
    if rng.random() < 0.2:
        text = text.replace("\n", "\r\n")
    code, said = edit(lychee, cwd, text)
    got = load(cwd)
    if got != {n: t.encode() for n, t in want.items()}:
        return f"not as it should be, exit {code}: {said[:600]}\n--- request\n{text[:3000]}"
    if code not in (0, 1) or said.startswith("nothing written"):
        return f"exit {code}: {said[:600]}\n--- request\n{text[:3000]}"
    return ""


def damaged(rng, lychee, cwd, pool):
    n = rng.choice(sorted(pool))
    text = pool[n]
    ds, rows = defs(text), text.split("\n")
    if len(ds) < 3 or len({d[0] for d in ds}) != len(ds):
        return None
    some = rng.sample(ds, 2)
    request = f"@file {n}\n"
    for name, a, k, b in some:
        request += "\n".join(rng.choice([rows[a:b], [f"@{name}"] + [rng.choice(" -+") + x for x in rows[k:b]], [f"@delete {name}"], [f"@rename {name} other"]])) + "\n"
    chars = list(request)
    for _ in range(rng.randint(1, 6)):
        at = rng.randrange(len(chars))
        what = rng.random()
        if what < 0.4:
            del chars[at:at + rng.choice([1, 1, 5, 40])]
        elif what < 0.8:
            chars[at:at] = rng.choice(['"', "{", "}", "\n", "@", "+", "-", "//", "é", "\0", "fn ", "${", "\\", "\r", "@file x.lych\n", "\ntest \"t\" {\n}\n"])
        else:
            chars[at:at] = chars[rng.randrange(len(chars)):][:60]
        chars = chars or ["x"]
    request = "".join(chars)
    place({n: text}, cwd)
    code, said = edit(lychee, cwd, request)
    got = load(cwd)
    if code not in (0, 1):
        return f"exit {code}: {said[:600]}\n--- request\n{request[:3000]}"
    now = got.get(n, b"").decode("utf-8", "replace")
    if said.startswith("nothing") and (now != text or len(got) > 1):
        return f"it says {said[:80]}, but something was written\n--- request\n{request[:3000]}"
    if "@rename" in request:
        return ""
    # What the request does not name anywhere is still there with its comments.
    for name, a, k, b in ds:
        if name.strip('"') not in request and "\n".join(rows[k:b]) not in now:
            return f"{name} is gone: {said[:300]}\n--- request\n{request[:3000]}"
        if name.strip('"') not in request and not all(x in now for x in rows[a:k]):
            return f"the comment of {name} is gone: {said[:300]}\n--- request\n{request[:3000]}"
    return ""


def killed(rng, lychee, cwd):
    """Many files change at once, and the process ends in the middle."""
    files = {f"f{k}.lych": f"// File {k}.\n\nfn f{k}() int {{\n\treturn {k}\n}}\n" + "// text\n" * 3000 for k in range(40)}
    new = {n: t.replace("\treturn", "\t// changed\n\treturn") for n, t in files.items()}
    place(files, cwd)
    request = "".join(f"@f{k}\n+\t// changed\n".replace("+\t// changed", f"-\treturn {k}\n+\t// changed\n+\treturn {k}") for k in range(40))
    p = subprocess.Popen([lychee, "edit"], cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p.stdin.write(request.encode())
    p.stdin.close()
    # From the first file written on.
    end = time.time() + 20
    while time.time() < end and p.poll() is None and not any(n.endswith(".new") for n in os.listdir(cwd)):
        pass
    time.sleep(rng.random() * rng.choice([0, 0.01, 0.15]))
    p.kill()
    p.wait()
    got, count = load(cwd), 0
    for n in files:
        t = got.get(n, b"").decode()
        if t not in (files[n], new[n]):
            return f"{n} is neither the old nor the new one", 0
        count += t == new[n]
    return "", count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lychee", nargs="?", default=os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee"))
    ap.add_argument("--rounds", type=int, default=300)
    ap.add_argument("--kills", type=int, default=20)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    lychee = os.path.abspath(a.lychee)
    pool = {}
    for f in glob.glob(os.path.join(ROOT, "std", "*.lych")) + glob.glob(os.path.join(ROOT, "compiler", "*", "*.lych")):
        with open(f, encoding="utf-8", newline="") as g:
            t = g.read().replace("\r\n", "\n")
        if len(t) < 40000:
            pool[os.path.basename(f)] = t
    bad = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as cwd:
        for what, one in (("known", known), ("damaged", damaged)):
            done = 0
            for k in range(a.rounds):
                rng = random.Random(f"{what} {a.seed} {k}")
                r = one(rng, lychee, cwd, pool)
                done += r is not None
                if r:
                    bad += 1
                    print(f"{what} {k}: {r}\n")
                    if bad > 5:
                        sys.exit(1)
            print(f"{what}: {done} requests", flush=True)
        parts = []
        for k in range(a.kills):
            r, n = killed(random.Random(k + a.seed), lychee, cwd)
            parts.append(n)
            if r:
                bad += 1
                print(f"killed {k}: {r}")
        print(f"killed: {a.kills} times, with {min(parts or [0])} to {max(parts or [0])} of 40 files written")
    if bad:
        sys.exit(1)
    print("edit: all passed")


if __name__ == "__main__":
    main()
