"""Random `match` on numbers, bytes and texts, against the chain of `if` that says the same.

    python tests/tools/fuzz_match.py [--seed N] [--programs N]

Both functions of a pair run in one program over the values of the arms, values beside them and
others; the arms change locals, return, break and go on with the loop.
"""
import argparse
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")
TEXTS = ["", "a", "b", "ab", "abc", "abcdefg", "abcdefgh", "abcdefgi", "abcdefghi", "é", "longer than sixteen bytes", "longer than sixteen byteS", "tab\\t", "q\\\""]


def pair(r, n):
    kind = r.choice(["int", "byte", "str"])
    if kind == "str":
        values = ['"%s"' % t for t in r.sample(TEXTS, r.randint(1, 9))]
        probes = ['"%s"' % t for t in TEXTS] + ['"ab" + lower("CDEFGH")']
    else:
        low = 0 if kind == "byte" else -300
        top = 255 if kind == "byte" else 1 << r.choice([5, 9, 40])
        values = sorted({r.randint(low, top) for _ in range(r.randint(1, 12))})
        probes = [str(p) for v in values for p in (v - 1, v, v + 1) if low <= p <= max(top, 255) and (kind == "int" or p < 256)] + ["7"]
        r.shuffle(values)
        values = [str(v) for v in values]
    arms = []
    while values:
        k = min(len(values), r.choice([1, 1, 1, 2, 3]))
        arms.append(values[:k])
        values = values[k:]
    subject = r.choice(["x", "x", "same(x)", "b.v", "b.l[0]"])
    bodies = [r.choice(["{ n += %d }", "{ return n * %d }", "{\n\t\t\tn += %d\n\t\t\tcontinue\n\t\t}", "{\n\t\t\tn -= %d\n\t\t\tbreak\n\t\t}", "{ b.v = x\n\t\t\tn += %d }"]) % r.randint(1, 99) for _ in range(len(arms) + 1)]
    bodies = [b.replace("{ b.v = x\n\t\t\t", "{\n\t\t\tb.v = b.l[0]\n\t\t\t").replace(" }", "\n\t\t}") if "b.v = x" in b else b for b in bodies]
    head = "(xs []%s) int {\n\tn := 0\n\tfor x in xs {\n\t\tb := Box{v: x, l: [x]}\n\t\t" % kind
    tail = "\n\t\tn = n * 3 % 1000003 + len(b.l)\n\t}\n\treturn n\n}\n"
    m = "match %s {\n" % subject + "".join("\t\t%s %s\n" % (" | ".join(a), b) for a, b in zip(arms, bodies)) + "\t\telse %s\n\t\t}" % bodies[-1]
    c = "s := %s\n\t\t" % subject + " else ".join("if %s %s" % (" || ".join("s == " + v for v in a), b) for a, b in zip(arms, bodies)) + " else " + bodies[-1]
    out = "fn m%d%s%s%s" % (n, head, m, tail) + "fn c%d%s%s%s" % (n, head, c, tail)
    out = out.replace("Box{", "Box[%s]{" % kind)
    runs = "\tfor k in 0..len(p%d) {\n\t\tassert m%d(p%d[k..]) == c%d(p%d[k..])\n\t\tassert m%d([p%d[k]]) == c%d([p%d[k]])\n\t}\n" % ((n,) * 9)
    return out, "\tp%d := []%s{%s}\n" % (n, kind, ", ".join(probes)) + runs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    ap.add_argument("--programs", type=int, default=20)
    a = ap.parse_args()
    print("seed", a.seed, flush=True)
    r = random.Random(a.seed)
    failed = 0
    with tempfile.TemporaryDirectory() as d:
        for k in range(a.programs):
            pairs = [pair(r, n) for n in range(25)]
            f = os.path.join(d, "m%d.lych" % k)
            with open(f, "w", encoding="utf-8", newline="") as out:
                out.write("struct Box[T] {\n\tv T\n\tl []T\n}\nfn same[T](x T) T { return x }\n" + "".join(p[0] for p in pairs) + "test \"pairs\" {\n\tbefore := live_objects()\n\truns()\n\tassert live_objects() == before\n}\nfn runs() {\n" + "".join(p[1] for p in pairs) + "}\n")
            got = subprocess.run([LYCHEE, "test", f], capture_output=True, encoding="utf-8", errors="replace")
            if got.returncode:
                failed += 1
                print("program %d: %s" % (k, (got.stdout + got.stderr)[-600:]))
                with open(os.path.join(ROOT, "target", "match_%d.lych" % k), "w", encoding="utf-8", newline="") as out:
                    out.write(open(f, encoding="utf-8").read())
    print("%d programs of 25 pairs, %d failed" % (a.programs, failed))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
