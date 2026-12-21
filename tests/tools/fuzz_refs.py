"""Random programs over lists of objects, with and without borrowed references.

    python tests/tools/fuzz_refs.py [--seed N] [--programs N]

A loop variable and `b := xs[i]` use the reference of the list when nothing can take the
element out of it meanwhile. The programs here do take elements out, replace them, share
lists and hand elements around, directly and through calls. They run as tests, where freed
memory is overwritten and lost objects are counted, and must print the same as a build with
LYCHEE_OPT=borrow, in which every local has its own reference.
"""
import argparse
import os
import random
import subprocess
import sys
import tempfile

import wasm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")

HEAD = """struct N {
	v int
	name str
	kids []N
}
struct H {
	xs []N
	last ?N
}
fn node(v int) N { return N{v: v, name: "n${v}", kids: []} }
fn nodes(n int, k int) []N {
	xs := make([]N, 0)
	for i in 0..n { append(xs, node(i * k + 1)) }
	return xs
}
fn show(xs []N) str {
	t := ""
	for x in xs { t = t + "${x.v}${x.name}/${len(x.kids)} " }
	return t
}
fn cut(xs []N) { if len(xs) > 1 { remove(xs, 0) } }
fn put(xs []N, v int) { if len(xs) > 0 { xs[v % len(xs)] = node(v) } }
fn grow(xs []N, x N) { if len(xs) < 12 { append(xs, x) } }
fn first(xs []N) N { return xs[0] }
fn pick(xs []N, i int) N {
	a := xs[i % len(xs)]
	b := xs[(i + 1) % len(xs)]
	if a.v > b.v { return a }
	return b
}
fn total(xs []N) int {
	t := 0
	for x in xs {
		t += x.v + len(x.name)
		for k in x.kids { t += k.v }
	}
	return t
}
fn each(xs []N, f fn(N) int) int {
	t := 0
	for x in xs { t += f(x) }
	return t
}
fn keep(xs []N) []N { return filter(xs, x => x.v % 2 == 1) }
"""


class Gen:
    def __init__(self, r):
        self.r, self.k = r, 0

    def lst(self):
        return self.r.choice(["a", "a", "b", "h.xs"])

    def new(self, p):
        self.k += 1
        return f"{p}{self.k}"

    def stmts(self, ns, ss, ind, out):
        r, t = self.r, "\t" * ind
        ns, ss = list(ns), list(ss)
        for _ in range(r.randrange(2, 6)):
            k, l, n = r.randrange(24), self.lst(), r.choice(ns)
            if k == 0:
                out.append(f"{t}cut({l})")
            elif k == 1:
                out.append(f"{t}put({l}, {r.randrange(9)})")
            elif k == 2:
                out.append(f"{t}if len({l}) > 0 {{ {l}[{r.randrange(4)} % len({l})] = {n} }}")
            elif k == 3:
                out.append(f"{t}grow({l}, {n})")
            elif k == 4:
                out.append(f"{t}{r.choice(['a = b', 'b = a', 'h.xs = a', 'a = h.xs', 'a = keep(b)', 'b = nodes(4, 3)', f'a = a[..]', 'h = H{xs: b, last: none}', 'sort_by(a, x => 0 - x.v)'])}")
            elif k == 5:
                v = self.new("n")
                out.append(f"{t}{v} := {r.choice([f'node({r.randrange(50)})', n, f'pick(nodes(3, 2), {r.randrange(5)})'])}")
                ns.append(v)
            elif k < 9:
                v = self.new("n")
                out.append(f"{t}if len({l}) == 0 {{ append({l}, node(7)) }}")
                out.append(f"{t}{v} := {r.choice([f'{l}[{r.randrange(6)} % len({l})]', f'{l}[len({l}) - 1]', f'first({l})', f'pick({l}, {r.randrange(6)})'])}")
                ns.append(v)
            elif k < 12 and ind < 4:
                v = self.new("x")
                out.append(f"{t}for {v} in {r.choice([l, l, l, f'keep({l})', f'{n}.kids', f'{l}[..]'])} {{")
                out.append(f"{t}\tcount += 1\n{t}\tif count > 400 {{ return }}")
                self.stmts(ns + [v], ss, ind + 1, out)
                if r.random() < 0.3:
                    out.append(f"{t}\tif {v}.v % 3 == 1 {{ {r.choice(['break', 'continue', 'return'])} }}")
                out.append(f"{t}}}")
            elif k == 12:
                out.append(f"{t}h.last = {n}")
            elif k == 13:
                out.append(f"{t}if z := h.last {{ println(z.name, z.v) }}")
            elif k == 14:
                out.append(f"{t}{n}.v += {r.randrange(1, 4)}")
            elif k == 15:
                out.append(f"{t}if len({n}.kids) < 3 {{ append({n}.kids, node({r.randrange(9)})) }}")
            elif k == 16:
                v = self.new("s")
                out.append(f"{t}{v} := {n}.name")
                ss.append(v)
            elif k == 17:
                out.append(f"{t}{n}.name = {n}.name + \"!\"")
            elif k == 18:
                out.append(f"{t}println(each({l}, x => x.v + {n}.v), total({l}))")
            elif k == 19:
                v = self.new("w")
                out.append(f"{t}for {v} in split({n}.name + \",x\", \",\") {{ println({v}, len({v})) }}")
            elif k == 20:
                out.append(f"{t}if len({l}) > 2 {{ {l} = remove({l}, {r.randrange(3)}) }}")
            elif ss and k == 21:
                out.append(f"{t}println({r.choice(ss)})")
            else:
                out.append(f"{t}println({n}.name, {n}.v, len({n}.kids))")


def program(r, n):
    src = [HEAD]
    for i in range(n):
        g, out = Gen(r), []
        g.stmts(["seed"], [], 1, out)
        g.stmts(["seed"], [], 1, out)
        src.append(f"fn case{i}(a0 []N, b0 []N) {{\n\ta := a0\n\tb := b0\n\th := H{{xs: nodes(3, 5), last: none}}\n\tseed := node(100)\n\tcount := 0\n" + "\n".join(out) +
                   "\n\tprintln(show(a), show(b), show(h.xs), count)\n}\n")
        src.append(f'test "case {i}" {{\n\tprintln("case {i}")\n\txs := nodes({r.randrange(1, 6)}, 2)\n\tcase{i}(xs, nodes(3, 1))\n\tprintln(show(xs))\n\tcase{i}(xs, xs)\n\tprintln(show(xs))\n}}\n')
    return "\n".join(src)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    ap.add_argument("--programs", type=int, default=100)
    ap.add_argument("--wasm", action="store_true", help="native against WebAssembly in node")
    a = ap.parse_args()
    print("seed", a.seed, flush=True)
    r = random.Random(a.seed)
    lines = 0
    with tempfile.TemporaryDirectory() as d:
        for _ in range(a.programs):
            src = program(r, 12)
            path = os.path.join(d, "p.lych")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(src)
            got = [subprocess.run([LYCHEE, "test", path], capture_output=True, text=True, errors="replace", timeout=60, env={**os.environ, "LYCHEE_OPT": o}) for o in ([""] if a.wasm else ["", "borrow"])]
            if a.wasm:
                got.append(wasm.result(path, os.path.join(d, "p.wasm"), test=True))
            if " E0" in got[1].stderr:
                print(got[1].stderr[:1200])
                sys.exit("the generator wrote a program that does not compile")
            same = (got[0].returncode, got[0].stdout, got[0].stderr) == (got[1].returncode, got[1].stdout, got[1].stderr)
            if not same or got[1].returncode or "leaked" in got[0].stdout:
                keep = os.path.join(ROOT, "target", "fuzz_refs_fail.lych")
                with open(keep, "w", encoding="utf-8", newline="\n") as f:
                    f.write(src)
                for x, y in zip(got[0].stdout.splitlines(), got[1].stdout.splitlines()):
                    if x != y:
                        print("native:  " if a.wasm else "borrowed:", ascii(x[:300]), "\nwasm:     " if a.wasm else "\nowned:   ", ascii(y[:300]))
                        break
                print(got[0].stdout[-200:], got[0].stderr[-300:])
                sys.exit(f"{'DIFFERENT' if not same else 'BOTH FAIL'}, exit codes {got[0].returncode} and {got[1].returncode}, program in {keep}")
            lines += got[0].stdout.count("\n")
    print(f"{a.programs} programs, {lines} lines: the same {'native and as WebAssembly' if a.wasm else 'with and without borrowing'}, nothing lost or used after it was freed")


main()
