"""Whether loops keep the vectors that the passes give them: the check of loops in the compiler (compiler/proof)
leaves a loop as written when no made-up input comes to its vectors, which costs speed and shows nowhere else.

    python tests/tools/keeps_vectors.py [LYCHEE] [--loops N] [--seed N]
    python tests/tools/keeps_vectors.py [LYCHEE] --all      every loop of the grid, some minutes

Two parts. Loops with a fixed start and a fixed end, over bytes, ints and floats: starts from 0 to 5,000, ends 16
to 1,000,000 behind them, alone and inside of another loop, and loops of which only one of the two is a number.
Each one that has vectors without the check, and turns
enough to come to them, must have them with it. And the programs of docs/bench must have as many loops with vectors
as FILES says; a number may grow, and becomes less only when somebody changes it here.
"""
import argparse
import os
import random
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FILES = {
    "docs/bench/bytes.lych": 24,
    "docs/bench/loops.lych": 12,
    "docs/bench/linalg.lych": 65,
    "docs/bench/solve.lych": 47,
    "docs/bench/fourier.lych": 7,
    "docs/bench/sparse.lych": 19,
    "docs/bench/stats.lych": 8,
    "docs/bench/micro.lych": 4,
    "docs/bench/words.lych": 1,
    "docs/bench/short.lych": 13,
    "docs/bench/csv.lych": 4,
}
STARTS = [0, 1, 2, 3, 5, 7, 8, 15, 16, 17, 31, 32, 33, 48, 63, 64, 65, 97, 100, 127, 128, 129, 200, 255, 256, 257, 300, 400, 499, 500,
          509, 511, 512, 513, 521, 600, 768, 997, 1000, 1023, 1024, 1025, 1500, 1999, 2000, 2047, 2048, 2049, 3000, 3001, 4095, 4096,
          4097, 4999, 5000]
TURNS = [16, 17, 24, 32, 33, 48, 50, 64, 65, 100, 127, 128, 200, 255, 256, 257, 300, 500, 511, 512, 513, 900, 1000, 1024, 1536, 2000,
         3000, 4096, 4900, 5000, 8192, 10000, 50000, 65536, 100000, 1000000]
FLOATS, INTS, BYTES = "w []float, v []float", "x []int, y []int", "a []byte, c []byte"
BODIES = [
    (FLOATS, "w[@] = w[@] * 0.5"), (FLOATS, "w[@] = v[@] + 2.0"), (FLOATS, "g = max(g, w[@])"),
    (INTS, "x[@] = x[@] + 3"), (INTS, "x[@] = y[@] ^ 7"), (INTS, "n = max(n, x[@])"), (INTS, "if x[@] > 3000 { n += 1 }"),
    (BYTES, "if a[@] == 7 { n += 1 }"), (BYTES, "a[@] = c[@]"), (BYTES, "n += int(a[@])"), (BYTES, "if a[@] != c[@] { return @ }"),
    (BYTES, "if a[@] >= 97 && a[@] <= 122 { a[@] = byte(a[@] - 32) }"), (BYTES, "if a[@] == 10 { return @ }"), (BYTES, "a[@] = 0"),
    (BYTES, "if a[@] == 32 { f = false } else if !f {\n f = true\n n += 1\n }"),
]
SHAPES = [
    "for i in %d..%d { %s }", "i := %d\n while i < %d {\n %s\n i += 1\n }", "for k in 0..k0 { for i in %d..%d { %s } }",
    "for k in 0..k0 { for i in k + %d..%d { %s } }", "i := %d\n while i < %d {\n %s\n i += 2\n }",
]
# With one number only: L is the list, and the number of turns is not known.
OPEN = [
    "for i in %d..len(L) { @ }", "for i in %d..k0 { @ }", "for k in 0..k0 { for i in %d..k + 9 { @ } }", "for i in %d..min(len(L), k0) { @ }",
    "for i in k0..%d { @ }", "for k in 0..9 { for i in k0 + k..%d { @ } }", "for i in max(k0, 0)..%d { @ }",
    "if len(L) < %d { return 0 }\n for i in 0..len(L) { @ }", "for i in 0..len(L) - %d { @ }",
]
# More turns than any pass asks for before its vectors, with those that a start behind k takes away.
ENOUGH = 60


def loops(lychee, path, way):
    """For each function of a program how many programs for vectors it has, and what the check says of it."""
    r = subprocess.run([lychee, "opt", path], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
                       env={**os.environ, "LYCHEE_OPT": way}, timeout=300)
    if r.returncode:
        sys.exit(r.stderr[:2000])
    some, name = {}, ""
    for line in r.stdout.splitlines():
        if line.startswith("fn "):
            name = line[3:].split("(")[0]
        elif re.match(r" +vectors \d+:", line):
            some[name] = some.get(name, 0) + 1
    return some, dict(re.findall(r"^proof: \w+, (\w+), (.*)$", r.stderr, re.M))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lychee", nargs="?", default=os.path.join(ROOT, "target", "release", "lychee" + (".exe" if os.name == "nt" else "")))
    ap.add_argument("--loops", type=int, default=6000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    lychee = os.path.abspath(a.lychee)
    work = os.path.join(ROOT, "target", "keeps_vectors")
    os.makedirs(work, exist_ok=True)
    grid = [(s, t, b, h) for s in STARTS for t in TURNS for b in BODIES for h in SHAPES]
    random.Random(a.seed).shuffle(grid)
    if not a.all:
        # The three that were lost before a release, and some of the others.
        grid = [(512, 1536, BODIES[0], SHAPES[0]), (512, 512, BODIES[0], SHAPES[0]), (100, 4900, BODIES[3], SHAPES[0])] + grid[: a.loops]

    cases = [(shape % (s, s + t, body.replace("@", "i")), lists, t) for s, t, (lists, body), shape in grid]
    for shape in OPEN:
        for s in STARTS + [7000, 100000]:
            for lists, body in BODIES:
                # A fixed end needs as many turns before it; behind a fixed start there may be any number.
                turns = s if "..%d" in shape else ENOUGH
                cases.append(((shape % s).replace("@", body.replace("@", "i")).replace("L", lists[0]), lists, turns))
    if not a.all:
        random.Random(a.seed).shuffle(cases)

    def part(k):
        some = cases[k : k + 60]
        text = []
        for n, (loop, lists, _) in enumerate(some):
            text.append("fn f%d(%s, k0 int) int {\n n := 0\n g := 0.5\n f := false\n %s\n if f || g > 9.0 { n += 1 }\n return n\n}\n"
                        % (n, lists, loop))
        text.append("fn main() {\n w := make([]float, 9, 2.0)\n x := make([]int, 9)\n a := make([]byte, 9)\n k := len(args())\n")
        for n, (_, lists, _) in enumerate(some):
            v = lists[0]
            text.append(" println(f%d(%s, %s[..], k))\n" % (n, v, v))
        path = os.path.join(work, "g%d.lych" % k)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join(text) + "}\n")
        have, _ = loops(lychee, path, "proof")
        keep, why = loops(lychee, path, "+proof")
        lost = []
        for n, (loop, _, turns) in enumerate(some):
            f = "f%d" % n
            if turns >= ENOUGH and keep.get(f, 0) < have.get(f, 0):
                lost.append("%s: %s" % (loop, why.get(f, "?")))
        return len([f for f in have if f != "main"]), lost

    bad = 0
    with ThreadPoolExecutor(os.cpu_count() or 2) as ex:
        res = list(ex.map(part, range(0, len(cases), 60)))
    for _, lost in res:
        for line in lost:
            bad += 1
            if bad <= 20:
                print("lost: " + line[:400])
    print("%d loops with numbers for ends, %d with vectors, %d of them lost by the check" % (len(cases), sum(r[0] for r in res), bad))
    for path, least in FILES.items():
        n = sum(loops(lychee, path, "")[0].values())
        if n < least:
            bad += 1
            print("%s: %d programs for vectors, and it had %d" % (path, n, least))
        elif n > least:
            print("%s: %d programs for vectors now, not %d: the number in this file may grow" % (path, n, least))
    print("vectors lost" if bad else "no vectors lost")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
