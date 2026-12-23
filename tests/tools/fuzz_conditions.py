"""Random conditions, with and without the pass that leads ways past tests (compiler/opt/thread.lych).

    python tests/tools/fuzz_conditions.py [--seed N] [--programs N] [--wasm]

Small functions that return `a || b && !c` are copied into conditions, loops and values of each
other, so that chains of tests come out, some of them with a result that is used again later. Each
program runs as it is, without the pass and without any pass, and prints a digest of what every
function gives for many arguments.
"""
import argparse
import os
import random
import subprocess
import sys

import wasm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")


def program(r):
    small = []
    out = []

    def leaf(names):
        k = r.randint(0, 9)
        a = r.choice(names)
        if k < 5 or not small:
            return "%s %s %s" % (a, r.choice(["==", "!=", "<", ">", "<=", ">="]), r.choice(names + ["0", "1", "2", "3", "9"]))
        if k < 6:
            return "%s & %d != 0" % (a, r.choice([1, 2, 4]))
        return "%s(%s, %s)" % (r.choice(small), r.choice(names), r.choice(names))

    def cond(names, d):
        if d == 0:
            return leaf(names)
        k = r.randint(0, 5)
        if k == 0:
            return "!(%s)" % cond(names, d - 1)
        return "(%s %s %s)" % (cond(names, d - 1), r.choice(["||", "||", "&&"]), cond(names, r.randint(0, d - 1)))

    def block(names, flags, d, ind):
        t = "\t" * ind
        lines = []
        for _ in range(r.randint(1, 3)):
            k = r.randint(0, 9)
            c = cond(names, r.randint(1, 3))
            if flags and r.random() < 0.4:
                c = r.choice(["%s && %s", "%s || %s", "%s == (%s)"]) % (r.choice(flags), c)
            if k < 3 or d == 0:
                lines.append("%sif %s { t = t * 3 + %d } else { t = t ^ %d }" % (t, c, r.randint(1, 9), r.randint(1, 9)))
            elif k < 5:
                name = "f%d" % r.randint(100, 9999)
                if name in flags:
                    continue
                lines.append("%s%s := %s" % (t, name, c))
                flags = flags + [name]
            elif k < 7:
                lines.append("%sif %s {" % (t, c))
                lines += block(names, flags, d - 1, ind + 1)
                lines.append("%s}" % t)
            elif k < 9:
                i = "i%d" % r.randint(100, 9999)
                lines.append("%s%s := 0" % (t, i))
                lines.append("%swhile %s < 5 && %s {" % (t, i, cond(names + [i], 1)))
                lines += block(names + [i], flags, d - 1, ind + 1)
                if r.random() < 0.4:
                    lines.append("%s\tif %s { break }" % (t, cond(names + [i], 1)))
                lines.append("%s\t%s += 1" % (t, i))
                lines.append("%s}" % t)
            else:
                lines.append("%sif %s { return t * 7 + 1 }" % (t, c))
        if flags:
            lines.append("%sif %s { t += 5 }" % (t, r.choice(flags)))
        return lines

    for k in range(r.randint(3, 6)):
        out.append("fn s%d(a int, b int) bool { return %s }" % (k, cond(["a", "b"], r.randint(1, 2))))
        small.append("s%d" % k)
    big = r.randint(3, 6)
    for k in range(big):
        out.append("fn g%d(a int, b int, c int) int {" % k)
        out.append("\tt := 1")
        out += block(["a", "b", "c"], [], 3, 1)
        out.append("\treturn t & 1048575\n}")
    out.append("fn main() {\n\tfor a in -2..5 {\n\t\tfor b in -1..4 {")
    out.append("\t\t\tfor c in 0..4 { println(%s) }" % ", ".join("g%d(a, b, c)" % k for k in range(big)))
    out.append("\t\t}\n\t}\n}")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--programs", type=int, default=100)
    ap.add_argument("--wasm", action="store_true")
    a = ap.parse_args()
    where = os.path.join(ROOT, "target", "fuzz_conditions")
    os.makedirs(where, exist_ok=True)
    lines = 0
    for n in range(a.programs):
        path = os.path.join(where, "c%d_%d.lych" % (a.seed, n))
        with open(path, "w", newline="\n") as f:
            f.write(program(random.Random("%d %d" % (a.seed, n))))
        outs = []
        for opt in ["", "thread", "0"]:
            r = subprocess.run([LYCHEE, "run", path], capture_output=True, text=True, env=dict(os.environ, LYCHEE_OPT=opt), timeout=60)
            outs.append((r.returncode, r.stdout, r.stderr))
        if a.wasm:
            r = wasm.result(path, path[:-5] + ".wasm")
            outs.append((r.returncode, r.stdout, r.stderr))
        if outs[0][0] == 1 and "E0" in outs[0][2]:
            sys.exit("%s does not compile:\n%s" % (path, outs[0][2][:600]))
        if any(o != outs[0] for o in outs):
            sys.exit("DIFFERENT: %s" % path)
        lines += outs[0][1].count("\n")
        os.remove(path)
    print("seed %d: %d programs, %d lines: the same with the pass, without it and without any" % (a.seed, a.programs, lines))


if __name__ == "__main__":
    main()
