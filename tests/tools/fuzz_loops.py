"""Random loops over lists, built with and without the passes that remove work from them.

    python tests/tools/fuzz_loops.py [--seed N] [--cases N] [--check | --wasm | --chip | --arm]

Every case is a function with nested loops that read and write lists of int, byte and lists,
grow them, replace them, go through structs, and sometimes index outside. Each batch is one
program, compiled with every pass and with those of PASSES off; both must print the same,
including which cases stop with an error and on which line. A case that indexes outside
stops its own process, so the program takes the case to run as an argument.
"""
import argparse
import os
import random
import subprocess
import sys
import tempfile

import arm
import chip
import wasm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")


PASSES = "reuse,ranges,guards,select,states,strides,unroll"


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

    def place(self, x):
        """An element reached from the counter x of the loop around it, mostly inside."""
        r, v = self.r, self.r.choice(self.vars)
        near = r.choice([x, x, x, f"{x} + 1", f"{x} - 1", f"{x} + 2", f"1 + {x}"])
        k = r.randrange(20)
        if k < 6:
            return f"g[{r.choice([v, f'{v} + 1', f'{v} - 1', '1', 's.k'])}][{near}]"
        if k < 10:
            return f"{r.choice(['f', 'f', 's.f'])}[{r.choice([f'{v} * w + {near}', f'{near} + {v} * s.w', f'{x} * w + {v}', f'({v} - 1) * w + {x}', f'{x} * 2 + 1', f'{x} * {v}', f'{v} + {x}', f'w * {x} + {v} + 1', f'{x} * w - {v}', f'{x} - {v}'])}]"
        if k < 11:
            # Right up to the last element, or one more.
            return r.choice([f"z[{x} * w + {v}]", f"z[{v} * w + {x}]", f"z[{x} * 3 + 2]", f"z[{near}]"])
        if k < 12:
            return f"f[{r.choice([f'{x} * big', f'{x} + big', f'big * {v} + {x}', f'{x} * {v} - big'])}]"
        if k < 14:
            return f"g[{x}][{r.choice([v, x, '1'])}]"
        if k < 15:
            return f"int(c[{near}])"
        return f"{r.choice(['a', 'b', 's.xs', 'a', 'b'])}[{near}]"

    def turn(self, x):
        """One line of a loop that calls nothing."""
        r, p = self.r, self.place(x)
        k = r.randrange(36)
        if k > 30:
            return self.asked(x)
        if k > 27:
            # A list of bool has one byte for each element.
            q = f"{r.choice(['o', 'o', 's.o'])}[{r.choice([x, x, f'{x} + 1', f'{x} - 1', f'{r.choice(self.vars)} * w + {x}'])}]"
            return r.choice([f"{q} = {p} > {r.choice(self.vars + ['3'])}", f"{q} = !{q}", f"if {q} {{ u += 1 }}", f"if {q} {{ t = wrapping_add(t, {x}) }} else {{ {q} = true }}", f"if len(o) < 60 {{ append(o, {x} > 2) }}", f"o = s.o"])
        if k < 7:
            return f"t = wrapping_add(wrapping_mul(t, 31), {p})"
        if k < 11 and not p.startswith("int("):
            return f"{p} = {r.choice([x, 't & 15', self.place(x), self.place(x) + ' + 1'])}"
        if k < 13:
            return f"u += {p} * {r.choice([x, '3', 'w'])}"
        if k < 16:
            q = r.choice([p, x, "t & 63"])
            return r.choice([f"if {q} < low {{ low = {q} }}", f"if high <= {q} {{ high = {q} }}", f"low = min({q}, low)", f"high = max(high, {q})", f"if {q} >= low {{ low = {q} }}", f"if low > {q} {{ high = {q} }}", f"if !({q} < low) {{ low = {q} }}", f"if {q} > high {{ }} else {{ high = {q} }}"])
        if k < 19:
            return f"if {r.choice(['', '!'])}({r.choice([p, x])} {r.choice(['<', '>', '==', '!=', '<=', '>='])} {r.choice(self.vars + ['3', '5'])}) {{ {r.choice(['u += 1', 'u -= 1', 'low += 1', 'near += 1'])} }}"
        if k < 21:
            return f"if {r.choice([p, x])} > {r.choice(self.vars + ['3'])} {{ t = wrapping_add(t, {self.place(x)}) }}"
        if k == 21:
            return f"if {r.choice([p, x])} > {r.randrange(2, 9)} {{ {r.choice(['break', 'return t'])} }}"
        if k == 22:
            return r.choice([f"if len(a) < 40 {{ append(a, {x}) }}", "shrink(b)", f"g[{x}] = a", f"s.xs = g[{x}]", f"s.xs = b", f"s.k = {x} & 1", "s.w = w"])
        if k == 23:
            return f"t = wrapping_add(t, 100 / ({p} + 1))"
        if k == 24:
            return f"near = {p} + near"
        return r.choice([f"t = wrapping_add(wrapping_mul(t, 3), s.k * {x})", f"s.k = ({x} + s.k + 1) & 3", f"s.k = {x} & 1"])

    def test(self, x, inside=False):
        """Whether a byte or some bits of a number are zero: values from 0 to 255, not 0 or 1."""
        r, mask = self.r, self.r.choice([1, 2, 3, 6, 8, 12, 255, 256])
        c = f"c[{x if inside else r.choice([x, x, x, f'{x} + 1', f'{x} - 1'])}]"
        q = r.choice([c, c, f"int({c})", f"int({c}) & {mask}", f"{x} & {mask}", f"{x} & {mask}", f"{f'a[{x}]' if inside else self.place(x)} & {mask}", f"{r.choice(self.vars)} & {mask}", "u & 6"])
        return f"{q} {r.choice(['!=', '!=', '!=', '=='])} 0"

    def asked(self, x, inside=False):
        """Such a test as a condition, as a count, and as a value that is kept or compared."""
        r, t = self.r, self.test(x, inside)
        return r.choice([
            f"if {t} {{ {r.choice(['u', 'u', 'low', 'near', 's.k'])} {r.choice(['+=', '-='])} 1 }}",
            f"if {t} {{ u += 1 }}",
            f"if !({t}) {{ u += 1 }}",
            f"yes = {t}",
            f"s.b = {t}",
            f"{r.choice(['o', 's.o'])}[{x}] = {t}",
            f"if len(o) < 60 {{ append(o, {t}) }}",
            f"if ({t}) == {r.choice(['yes', 's.b', '(' + self.test(x, inside) + ')'])} {{ t = wrapping_add(t, 3) }}",
            f"t = wrapping_add(t, weigh({t}, yes))",
            f"if {t} && {self.test(x, inside)} {{ u += 1 }}",
        ])

    def first(self):
        """A loop of such tests that never stops the program, and what it made: most cases stop later."""
        self.line("for y in 0..n {")
        for _ in range(self.r.randrange(1, 4)):
            self.line("\t" + self.asked("y", True))
        self.line("}")
        self.line('println("${t} ${u} ${low} ${near} ${s.k} ${yes} ${s.b} ${bits(o, n >= 0)} ${bits(s.o, n >= 0)}")')

    def counted(self):
        """A loop that counts up and uses its elements without a test."""
        r = self.r
        self.n += 1
        x = f"x{self.n}"
        lo = r.choice(["0", "0", "0", "1", "1", "2", "-1", "n - 2", *self.vars])
        hi = r.choice(["n", "n", "w", "n - 1", "n + 1", "len(a)", "len(b) - 1", "len(g)", "len(g[0])", "min(len(a), len(b))", "s.w", "9", "2"])
        w = r.random()
        if w < 0.6:
            self.line(f"for {x} in {lo}..{hi} {{")
        elif w < 0.7:
            l = r.choice(["a", "b", "g[1]"])
            self.line(f"for {x}, e{x} in {l} {{")
        else:
            by = r.choice(["1", "1", "2", "3", "st", f"({lo} & 3) + 1"])
            self.line(f"{x} := {lo}")
            self.line(f"while {x} {r.choice(['<', '<='])} {hi} {{")
        for _ in range(r.randrange(1, 5)):
            self.line("\t" + self.turn(x))
        if w >= 0.7:
            self.line(f"\t{x} += {by}")
            if r.random() < 0.2:
                self.line("\t" + self.turn(x))
        self.line("}")
        if r.random() < 0.3:
            self.line("t = wrapping_add(wrapping_mul(t, 7), low ^ high ^ u ^ near)")

    def stmt(self, depth):
        r = self.r
        self.size += 1
        if r.random() < (0.5 if depth else 0.3):
            return self.counted()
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
            self.line(r.choice(["b = a", "a = b", "s.xs = b", "m[1] = a", "a = make([]int, n)", "b = a[1..]", "s = Box{xs: a, k: 1, w: w, f: f, o: o}", "s.k += 1", "a = s.xs"]))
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
	w int
	f []int
	o []bool
	b bool
}
fn shrink(a []int) { if len(a) > 2 { remove(a, 0) } }
fn touch(m [][]int) { if len(m[0]) < 30 { append(m[0], len(m)) } }
fn ints(n int, k int) []int {
	xs := make([]int, n)
	for i in 0..n { xs[i] = (i * k + 3) % 11 }
	return xs
}
// yes is true: a bool that is neither 0 nor 1 is another one.
fn bits(xs []bool, yes bool) int {
	t := 7
	for x in xs { if x == yes { t = wrapping_mul(t, 31) } else { t = wrapping_add(t, 5) } }
	return t
}
fn weigh(a bool, b bool) int {
	if a == b { return 2 }
	if a { return 5 }
	return 9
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
        c.first()
        for _ in range(r.randrange(2, 5)):
            c.stmt(0)
        src.append(f"fn case{k}(n int) int {{\n\ta := ints(n, 5)\n\tb := ints(n + 2, 7)\n\tc := make([]byte, n + 1)\n\tfor i in 0..n + 1 {{ c[i] = byte(i * 37 & 254) }}\n\tyes := n > 1\n\tw := n + 2\n\tf := ints(w * w + 3, 5)\n\ts := Box{{xs: ints(n + 1, 3), k: 0, w: w, f: f, o: make([]bool, w)}}\n\to := make([]bool, w * n + 1, n > 2)\n\tz := ints(w * n, 3)\n\tg := make([][]int, 0)\n\tfor i in 0..n + 1 {{ append(g, ints(n + 2, i)) }}\n\tbig := 3074457345618258602\n\tst := n % 3 + 1\n\tu := 0\n\tlow := 99\n\thigh := 0\n\tnear := 9223372036854775000\n\tm := [ints(n, 2), ints(n, 9)]\n\tt := 1\n"
                   + "\n".join(c.out) + "\n\treturn wrapping_add(t, sum(a) ^ sum(b) ^ sum(s.xs) ^ sum(m[0]) ^ sum(m[1]) ^ len(c) ^ sum(f) ^ sum(z) ^ bits(o, n >= 0) ^ bits(s.o, n >= 0) ^ weigh(yes, n >= 0) ^ weigh(s.b, n < 0) * 16 ^ u ^ low ^ high ^ near ^ sum(g[0]) ^ sum(g[len(g) - 1]))\n}\n")
    src.append("fn main() {\n\tk := parse_int(args()[0]) or 0\n\tn := parse_int(args()[1]) or 0\n" +
               "".join(f"\tif k == {k} {{ println(case{k}(n)) }}\n" for k in range(n)) + "}\n")
    return "".join(src)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    ap.add_argument("--cases", type=int, default=400)
    ap.add_argument("--wasm", action="store_true", help="native against WebAssembly in node")
    ap.add_argument("--chip", action="store_true", help="native against a chip in the simulator: CHIP_TARGET, else the ESP32-C3")
    ap.add_argument("--board", action="store_true", help="native against a real ESP32-S3 (board.py), for few cases")
    ap.add_argument("--arm", action="store_true", help="native against Linux on ARM64, on the processor or in the simulator")
    ap.add_argument("--check", action="store_true", help="every pass, native against the checking interpreter, which "
                    "stops at a read outside an object even when its value is not used")
    a = ap.parse_args()
    if a.board:
        a.chip = True
        chip.on_board()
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
            for tag, opt in (("full", ""), ("arm" if a.arm else "chip" if a.chip else "wasm" if a.wasm else "check" if a.check else "plain", PASSES)):
                if tag == "check":
                    exes.append([LYCHEE, "run", path])
                    os.environ["LYCHEE_INTERP"] = "check"
                    continue
                if tag == "arm":
                    exe = os.path.join(d, f"arm{done}")
                    err = arm.build(path, exe, "linux-arm64")
                    if err:
                        sys.exit(err[:1500])
                    exes.append([*arm.simulator(), exe])
                    continue
                if tag == "chip":
                    exes.append([wasm.lyc(), "run", "--target", chip.TARGET, path])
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
                            if a.board and exe is exes[-1]:
                                p = chip.result(path, args=[str(k), str(size)], timeout=20)
                                got.append((p.returncode, p.stdout + p.stderr, ""))
                                continue
                            p = subprocess.run([*exe, str(k), str(size)], capture_output=True, text=True, timeout=20 if a.check else 4)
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
                        print(f"DIFFERENT: case {k}, n = {size}, program in {keep}\n  {'native' if a.wasm or a.chip or a.arm else 'all passes'}: {got[0]}\n  {'arm64' if a.arm else 'chip' if a.chip else 'wasm' if a.wasm else 'checking' if a.check else 'without'}: {got[1]}")
                        sys.exit(1)
            done += n
    print(f"{done} functions, 4 sizes each: the same {'native and as WebAssembly' if a.wasm else 'native and on ARM64' if a.arm else 'native and on the chip' if a.chip else 'native and under the checking mode' if a.check else 'with and without the passes'}; {stopped} runs stopped with an error, {skipped} left out for time")


main()
