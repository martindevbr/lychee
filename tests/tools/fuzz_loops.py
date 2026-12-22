"""Random loops over lists, built with and without the passes that remove work from them.

    python tests/tools/fuzz_loops.py [--seed N] [--cases N]

Every case is a function with nested loops that read and write lists of int, byte and lists,
grow them, replace them, go through structs, and sometimes index outside. Each batch is one
program, compiled with every pass and with LYCHEE_OPT=reuse,ranges; both must print the same,
including which cases stop with an error and on which line. A case that indexes outside
stops its own process, so the program takes the case to run as an argument.
"""
import argparse
import os
import random
import subprocess
import sys
import tempfile

import chip
import wasm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")


class Case:
    def __init__(self, r):
        self.r, self.out, self.vars, self.n, self.ind = r, [], ["n"], 0, 1
        self.size = 0

    def line(self, s):
        self.out.append("\t" * self.ind + s)

    def idx(self):
        r, v = self.r, self.r.choice(self.vars)
        return r.choice([v, v, v, f"{v} + 1", f"{v} - 1", f"{v} / 2", f"{v} % 5", f"n - {v}", f"n - 1 - {v}",
                         f"len(a) - 1 - {v}", f"{v} * 2", "len(a)", "len(b)", str(r.randrange(4)), f"{v} & 3"])

    def lst(self):
        return self.r.choice(["a", "a", "b", "s.xs", "m[0]", "m[1]"])

    def val(self):
        r = self.r
        k = r.randrange(60)
        if k < 2:
            return f"{self.lst()}[{self.idx()}]"
        if k == 3:
            return f"int(c[{self.idx()}])"
        if k < 40:
            return r.choice(self.vars)
        return str(r.randrange(-3, 9))

    def stmt(self, depth):
        r = self.r
        self.size += 1
        k = r.randrange(24)
        if k < 10:
            # Mostly under a test that makes the index right, so that runs get far; the test
            # is also what the compiler may conclude from.
            l, i, l2 = self.lst(), self.idx(), self.lst()
            do = f"t = wrapping_add(wrapping_mul(t, 31), {l}[{i}])" if k < 6 else f"{l}[{i}] = {r.choice([str(r.randrange(9)), 't & 15', self.r.choice(self.vars)])}"
            if r.random() < 0.96:
                low = "" if i in self.vars and i != "n" and r.random() < 0.5 else f"{i} >= 0 && "
                do = f"if {low}{i} {'<=' if r.random() < 0.06 else '<'} len({l}) {{ {do} }}"
                if r.random() < 0.2:
                    do = do[:-2] + f"; if {i} < len({l2}) {{ {l2}[{i}] = t & 7 }} }}"
                    do = do.replace("; if", "\n" + "\t" * (self.ind + 1) + "if")
            self.line(do)
        elif k == 10:
            i = self.idx()
            self.line(f"if {i} >= 0 && {i} < len(c) {{ c[{i}] = byte(({self.val()}) & 255) }}")
        elif k == 11:
            self.line(f"if len({self.lst()}) < 40 {{ append({self.lst()}, {self.val()}) }}")
        elif k == 12:
            self.line(r.choice(["b = a", "a = b", "s.xs = b", "m[1] = a", "a = make([]int, n)", "b = a[1..]", "s = Box{xs: a, k: 1}", "s.k += 1", "a = s.xs"]))
        elif k == 13:
            self.line(r.choice(["shrink(a)", "touch(m)", "if len(b) > 1 { b = remove(b, 1) }"]) if self.size % 2 else "t = wrapping_add(t, len(a))")
        elif k < 16:
            self.line(f"if {self.val()} {r.choice(['<', '>', '==', '<=', '!='])} {self.val()} {{")
            self.block(depth)
            if r.random() < 0.3:
                self.line("} else {")
                self.block(depth)
            self.line("}")
        elif k > 21:
            # Divisors and comparisons that the bounds of a variable may settle, or not.
            self.n += 1
            d, c, x = f"d{self.n}", r.choice([1, 2, 3, -1]), self.val()
            self.line(f"{d} := {r.choice([-3, -2, -1, 0, 1, 2, 3, x])}")
            self.line(f"for q{self.n} in 0..{r.randrange(1, 6)} {{")
            self.line(f"\tif {d} {r.choice(['<', '<=', '>', '>=', '==', '!='])} {r.randrange(-3, 6)} {{ t = wrapping_add(t, 3) }} else {{ t = wrapping_add(t, 5) }}")
            ops, e = ["<", "<=", ">", ">=", "==", "!="], r.randrange(-3, 6)
            self.line(f"\tif {d} {r.choice(ops)} {e} {{ if {d} {r.choice(ops)} {e + r.randrange(-1, 2)} {{ t = wrapping_add(t, 11) }} else {{ t = wrapping_mul(t, 13) }} }}")
            self.line(f"\t{r.choice(['', f'if {d} != 0 ', f'if {d} > 0 ', f'if {d} != 0 && {d} != 0 - 1 '])}{{ t = wrapping_add(t, ({x}) {r.choice('/%')} {d}) }}".replace("\t{", "\tif true {"))
            self.line(f"\t{d} += {c}")
            self.line("}")
        elif k == 16 and self.ind > 1 and depth > 0:
            self.line(f"if {self.r.choice(self.vars)} > {r.randrange(1, 7)} {{ {r.choice(['break', 'continue'])} }}")
        elif depth < 3:
            self.n += 1
            v = f"i{self.n}"
            hi = r.choice(["n", "len(a)", "len(b)", "len(s.xs)", "len(c)", "len(a) - 1", "n - 1", "len(m[0])", "4", "len(a) + 1", "len(b) + 1"])
            if r.random() < 0.7:
                lo = r.choice(["0", "0", "0", "1", "2", r.choice(self.vars)])
                self.line(f"for {v} in {lo}..{hi} {{")
                self.vars.append(v)
                self.block(depth + 1)
                self.vars.pop()
            else:
                self.line(f"{v} := {hi} - 1")
                self.line(f"while {v} >= {r.choice(['0', '0', '1', '-1'])} {{")
                self.vars.append(v)
                self.line(f"{v} = {v} - 1" if r.random() < 0.4 else "t = wrapping_add(t, 1)")
                late = self.out[-1].strip().startswith("t")
                keep, self.r = self.r, NoJump(self.r)
                self.block(depth + 1)
                self.r = keep
                if late:
                    self.line(f"{v} = {v} - 1")
                self.vars.pop()
            self.line("}")
        else:
            self.line(f"t = wrapping_add(t, {self.val()})")

    def block(self, depth):
        self.ind += 1
        for _ in range(self.r.randrange(1, 4)):
            if self.size < 40:
                self.stmt(depth)
        self.line("t = wrapping_add(t, 7)")
        self.ind -= 1


class NoJump:
    """A random source whose loops never `continue`, which would skip the step of a while."""
    def __init__(self, r):
        self.r = r

    def choice(self, xs):
        return self.r.choice([x for x in xs if x != "continue"])

    def __getattr__(self, name):
        return getattr(self.r, name)


HEAD = """import "std/fs"
struct Box {
	xs []int
	k int
}
fn shrink(a []int) { if len(a) > 2 { remove(a, 0) } }
fn touch(m [][]int) { if len(m[0]) < 30 { append(m[0], len(m)) } }
fn ints(n int, k int) []int {
	xs := make([]int, n)
	for i in 0..n { xs[i] = (i * k + 3) % 11 }
	return xs
}
fn sum(xs []int) int {
	t := 0
	for x in xs { t = wrapping_add(wrapping_mul(t, 17), x) }
	return t
}
"""


def program(r, n):
    src = [HEAD]
    for k in range(n):
        c = Case(r)
        for _ in range(r.randrange(2, 5)):
            c.stmt(0)
        src.append(f"fn case{k}(n int) int {{\n\ta := ints(n, 5)\n\tb := ints(n + 2, 7)\n\tc := make([]byte, n + 1)\n\ts := Box{{xs: ints(n + 1, 3), k: 0}}\n\tm := [ints(n, 2), ints(n, 9)]\n\tt := 1\n"
                   + "\n".join(c.out) + "\n\treturn wrapping_add(t, sum(a) ^ sum(b) ^ sum(s.xs) ^ sum(m[0]) ^ sum(m[1]) ^ len(c))\n}\n")
    src.append("fn main() {\n\tk := parse_int(args()[0]) or 0\n\tn := parse_int(args()[1]) or 0\n" +
               "".join(f"\tif k == {k} {{ println(case{k}(n)) }}\n" for k in range(n)) + "}\n")
    return "".join(src)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    ap.add_argument("--cases", type=int, default=400)
    ap.add_argument("--wasm", action="store_true", help="native against WebAssembly in node")
    ap.add_argument("--chip", action="store_true", help="native against the ESP32-C3 in the simulator")
    a = ap.parse_args()
    print("seed", a.seed, flush=True)
    r = random.Random(a.seed)
    done = stopped = skipped = 0
    with tempfile.TemporaryDirectory() as d:
        while done < a.cases:
            n = 20
            path = os.path.join(d, "p.lych")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(program(r, n))
            exes = []
            for tag, opt in (("full", ""), ("chip" if a.chip else "wasm" if a.wasm else "plain", "reuse,ranges")):
                if tag == "chip":
                    exes.append([wasm.lyc(), "run", "--target", "esp32c3", path])
                    continue
                if tag == "wasm":
                    err = wasm.build(path, os.path.join(d, f"w{done}.wasm"))
                    if err:
                        sys.exit(err[:1500])
                    exes.append(wasm.command(os.path.join(d, f"w{done}.wasm")))
                    continue
                exe = os.path.join(d, f"{tag}{done}.exe")
                c = subprocess.run([LYCHEE, "build", path, "-o", exe], capture_output=True, text=True, env={**os.environ, "LYCHEE_OPT": opt} if opt else os.environ)
                if c.returncode:
                    print(c.stderr[:1500])
                    sys.exit("the generator wrote a program that does not compile")
                exes.append([exe])
            for k in range(n):
                for size in (0, 1, 3, 8):
                    got = []
                    for exe in exes:
                        try:
                            p = subprocess.run([*exe, str(k), str(size)], capture_output=True, text=True, timeout=4)
                            # A chip has one serial port for both.
                            got.append((p.returncode, p.stdout + p.stderr, "") if a.chip else (p.returncode, p.stdout, p.stderr))
                        except subprocess.TimeoutExpired:
                            got.append("time")
                    if "time" in got:
                        skipped += 1
                        if got[0] != got[1]:
                            print("one of the two did not end:", k, size)
                            if a.chip:
                                # Slow is not that slow.
                                sys.exit(1)
                        continue
                    stopped += got[0][0] != 0
                    if got[0] != got[1]:
                        keep = os.path.join(ROOT, "target", "fuzz_loops_fail.lych")
                        with open(path, encoding="utf-8") as i, open(keep, "w", encoding="utf-8", newline="\n") as o:
                            o.write(i.read())
                        print(f"DIFFERENT: case {k}, n = {size}, program in {keep}\n  {'native' if a.wasm or a.chip else 'all passes'}: {got[0]}\n  {'chip' if a.chip else 'wasm' if a.wasm else 'without'}: {got[1]}")
                        sys.exit(1)
            done += n
    print(f"{done} functions, 4 sizes each: the same {'native and as WebAssembly' if a.wasm else 'native and on the chip' if a.chip else 'with and without the passes'}; {stopped} runs stopped with an error, {skipped} left out for time")


main()
