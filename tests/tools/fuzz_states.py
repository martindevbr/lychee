"""Random scanners: loops that carry flags and small states from turn to turn, with and without the
pass that makes a copy of a loop for each state (compiler/opt/states.lych).

    python tests/tools/fuzz_states.py [--seed N] [--cases N] [--ways LIST] [--grids]

Every case walks a text or a list with some flags, writes constants, comparisons and other flags to
them, tests them alone and together, leaves turns early, has loops inside, reads outside of the list
at times and adds up numbers near the end of the range. Each run prints what the case gives, or stops
with a message and its place. All ways must agree:

    off     without the pass         none    without any pass       alone   no other pass for loops
    check   the interpreter that checks memory   wasm   WebAssembly in node   arm   Linux on ARM64

It also counts the functions that the pass changed, and fails when they are few: then the programs
no longer show anything about it.
"""
import argparse
import os
import random
import re
import subprocess
import sys
import tempfile

import wasm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.environ.get("LYCHEE") or os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")
OFF = {"off": "states", "none": "0", "alone": "reuse,ranges,guards,select,strides,unroll,thread,sums,vectors,floats"}
TEXTS = 7


class Case:
    def __init__(self, r):
        self.r, self.out, self.ind = r, [], 1
        self.flags = ["f%d" % k for k in range(r.randint(1, 3))]
        self.nums = ["s%d" % k for k in range(r.randint(0, 2))]
        self.loops = 0
        self.vars = []

    def line(self, s):
        self.out.append("\t" * self.ind + s)

    def char(self):
        i = self.vars[-1]
        return self.r.choice(["c", "c", "c", "s[%s]" % i]) + self.r.choice([" == 'a'", " == ' '", " != 'b'", " == '\"'", " < 'b'"])

    def flag(self):
        r = self.r
        if self.nums and r.random() < 0.45:
            return "%s %s %d" % (r.choice(self.nums), r.choice(["==", "==", "==", "!=", "<", ">="]), r.randint(0, 4))
        return r.choice(["", "!"]) + r.choice(self.flags)

    def cond(self):
        r = self.r
        k = r.randint(0, 11)
        if k < 5:
            return self.flag()
        if k < 7:
            return self.char()
        if k < 8:
            return "%s %s %d" % (self.vars[-1], r.choice(["<", ">", "=="]), r.randint(0, 5))
        return "%s %s %s" % (self.flag(), r.choice(["&&", "||"]), r.choice([self.flag, self.char])())

    def turn(self, depth):
        r = self.r
        k = r.randint(0, 25)
        if k > 21:
            f = r.choice(self.flags + self.nums)
            if k == 22 or f in self.nums:
                # A value for each side of a test, which `select` may turn into one instruction.
                self.line("if %s { n += 1 }" % self.flag())
            elif k == 23:
                self.line("%s = %s" % (f, r.choice(["c == 'a'", "c != ' '", "xs[%s] > %d" % (self.vars[-1], r.randint(3, 6)), "n > 9"])))
            else:
                self.line("%s = !%s" % (f, f))
        elif k < 4:
            self.line("%s = %s" % (r.choice(self.flags), r.choice(["true", "false"])))
        elif k < 7 and self.nums:
            self.line("%s = %d" % (r.choice(self.nums), r.randint(0, 5)))
        elif k < 8:
            f = r.choice(self.flags)
            self.line("%s = %s" % (f, r.choice(["!" + f, "!" + f, r.choice(self.flags), self.char(), self.cond()])))
        elif k < 9 and self.nums:
            self.line("%s %s" % (r.choice(self.nums), r.choice(["+= 1", "= 3 - " + r.choice(self.nums), "= n & 3"])))
        elif k < 12:
            self.line("n += %s" % r.choice(["1", "2", "int(c)", self.vars[0], "near"]))
        elif k < 13:
            self.line("n = n ^ xs[%s%s]" % (self.vars[-1], r.choice(["", "", "", " + 1", " - 1"])))
        elif k < 14:
            self.line("ys[%s%s] = n" % (self.vars[-1], r.choice(["", "", " + 1"])))
        elif k < 15 and depth > 0:
            self.line("if %s { %s }" % (self.cond(), r.choice(["break", "continue", "return n * 3"])))
        elif k < 16 and self.loops < 3:
            self.loop(r.randint(1, 3))
        elif depth < 4:
            self.line("if %s {" % self.cond())
            self.block(depth + 1)
            while r.random() < 0.3:
                self.line("} else if %s {" % self.cond())
                self.block(depth + 1)
            if r.random() < 0.6:
                self.line("} else {")
                self.block(depth + 1)
            self.line("}")
        else:
            self.line("n = n * 3")

    def block(self, depth):
        self.ind += 1
        for _ in range(self.r.randint(1, 3 if depth < 3 else 2)):
            self.turn(depth)
        self.ind -= 1

    def loop(self, turns):
        r = self.r
        i = "i%d" % self.loops
        self.loops += 1
        k = r.randint(0, 3)
        if k == 3 and not self.vars:
            k = 0
        if k == 2:
            self.line("%s := 0" % i)
            self.vars.append(i)
            self.line("while %s < len(s)%s {" % (i, " && " + self.flag() if r.random() < 0.5 else ""))
            # Ahead of the rest, so that no `continue` passes it.
            self.line("\tc := s[%s]" % i)
            self.line("\t%s += %d" % (i, r.randint(1, 2)))
        elif k == 3:
            self.line("for %s in 0..%d {" % (i, r.randint(1, 4)))
            self.vars.append(i)
            self.line("\tc := s[%s %% len(s)]" % self.vars[0])
        else:
            self.line("for %s in 0..len(s) {" % i)
            self.vars.append(i)
            self.line("\tc := s[%s]" % i)
        self.ind += 1
        # `s[i]` behind the step above may be past the end: that stops, and so it should.
        for _ in range(turns):
            self.turn(1)
        self.ind -= 1
        self.line("}")
        self.vars.pop()


class Grid(Case):
    """Loops whose indexes are sums of something from outside and something that changes."""

    def __init__(self, r):
        super().__init__(r)
        self.regs = ["p0", "p1"]

    def index(self):
        r = self.r
        k = self.vars[-1]
        o = r.choice(self.vars + ["d", "2", "0"])
        return r.choice(["%s * w + %s" % (o, k), "%s * w + %s" % (k, o), "%s + %s" % (k, o), "%s + d * %s" % (o, k), k,
                         "%s + %s * 2" % (o, k), "%s - %s + w" % (k, o), "%s + %s + %s" % (o, k, o), r.choice(self.regs)])

    def place(self):
        r = self.r
        return "%s[%s]" % (r.choice(["xs", "xs", "ys", "zs", "rows[%s]" % self.vars[0]]), self.index())

    def turn(self, depth):
        r = self.r
        k = r.randint(0, 11)
        if k < 5:
            self.line("n += %s%s" % (self.place(), r.choice(["", " * " + self.place(), " + int(s[%s])" % self.vars[-1], " * near"])))
        elif k < 7:
            self.line("%s = %s" % (self.place(), r.choice(["n", self.place(), self.vars[-1]])))
        elif k < 8:
            self.line("fs[%s] = fs[%s] + 0.5" % (self.index(), self.index()))
        elif k < 9:
            self.line("%s += %s" % (r.choice(self.regs), r.choice(["1", "w", "d", "2", self.vars[0]])))
        elif k < 10 and depth < 3:
            self.line("if %s {" % r.choice(["n & 1 == 0", "%s > 2" % self.vars[-1], self.place() + " > 4"]))
            self.block(depth + 1)
            self.line("}")
        elif k < 11 and depth < 3:
            self.line("if %s > 3 { %s }" % (self.vars[-1], r.choice(["break", "continue"])))
        else:
            self.line("n = n ^ (n >> 3)")

    def nest(self, depth):
        r = self.r
        k = "k%d" % depth
        self.vars.append(k)
        top = r.choice(["w", "w", "w", "len(s)", "w - 1", "w + 1", "d + 2"])
        if r.random() < 0.7:
            self.line("for %s in %s..%s {" % (k, r.choice(["0", "0", "1"]), top))
            self.turns(depth)
        else:
            self.line("%s := 0" % k)
            self.line("while %s < %s {" % (k, top))
            self.turns(depth)
            # A `continue` above would never end.
            self.out = [x.replace("continue", "break") for x in self.out]
            self.line("\t%s += %d" % (k, r.randint(1, 2)))
        self.line("}")
        self.vars.pop()

    def turns(self, depth):
        self.ind += 1
        for _ in range(self.r.randint(0, 1)):
            self.turn(2)
        if depth < 2 and self.r.random() < 0.8:
            self.nest(depth + 1)
        else:
            for _ in range(self.r.choice([1, 1, 2, 3])):
                self.turn(2)
        self.ind -= 1


def grid(r):
    c = Grid(r)
    c.nest(0)
    return ("fn case%d(s str, start bool) int {\n\tn := 1\n\tw := len(s) % 11\n\td := " + r.choice(["2", "w / 2", "-1", "3"])
            + "\n\tnear := " + r.choice(["3", "1537228672809129301", "-1"]) + "\n\txs := make([]int, w * w + w + 4, 3)\n\tys := "
            + r.choice(["xs", "make([]int, w * w * 2 + 9)", "make([]int, w * w + 1, 2)"]) + "\n\tzs := make([]int, w * w + 40, 1)\n\tfs := make([]float, w * w + w * 4 + 9, 1.0)\n"
            "\trows := make([][]int, 0)\n\tfor i in 0..w + 2 { append(rows, make([]int, w * w + 2 * w + 3, i)) }\n\tfor i in 0..len(xs) { xs[i] = i * 7 % 19 }\n"
            "\tp0 := 0\n\tp1 := d + 1\n" + "\n".join(c.out)
            + "\n\tfor y in ys { n = n ^ wrapping_mul(y, 31) }\n\tfor z in zs { n = wrapping_mul(n, 3) ^ z }\n\tfor f in fs { n = wrapping_mul(n, 5) ^ int(f * 2.0) }\n"
            "\tfor row in rows { for z in row { n = wrapping_mul(n, 3) ^ z } }\n\treturn n ^ p0 ^ p1\n}\n")


def program(r, n, grids):
    src = []
    if grids:
        src = [grid(r).replace("case%d", "case%d" % k, 1) for k in range(n)]
        n, count = 0, n
    else:
        count = n
    for k in range(n):
        c = Case(r)
        for f in c.flags:
            c.line("%s := %s" % (f, r.choice(["false", "false", "true", "len(s) > 3", "start"])))
        for s in c.nums:
            c.line("%s := %s" % (s, r.choice(["0", "0", "1", "3", "len(s) & 3"])))
        # What is written last before a loop counts.
        for _ in range(r.randint(0, 2)):
            f = r.choice(c.flags)
            c.line(r.choice(["%s = start" % f, "%s = len(s) > 2" % f, "if start { %s = %s }" % (f, r.choice(["true", "false"])), "%s = !%s" % (f, f)]))
        c.loop(r.randint(2, 4))
        for f in c.flags:
            if r.random() < 0.6:
                c.line("if %s { n = n ^ %d }" % (f, r.randint(1, 99)))
        for s in c.nums:
            if r.random() < 0.6:
                c.line("n = n ^ %s" % s)
        src.append("fn case%d(s str, start bool) int {\n\tn := 0\n\tnear := 4611686018427387000\n\txs := make([]int, len(s) + %d, 5)\n\tys := make([]int, len(s) + 1)\n%s\n\tfor y in ys { n = n ^ y }\n\treturn n\n}\n"
                   % (k, r.randint(0, 1), "\n".join(c.out)))
    src.append('fn main() {\n\tk := parse_int(args()[0]) or 0\n\tt := parse_int(args()[1]) or 0\n'
               '\ttexts := ["", "a", " ", "ab a", "\\"a b\\" b  aa", "a \\"\\" ab b\\"  a", "b" + repeat("ab \\" a", 9)]\n'
               "\ts := texts[t % 7]\n")
    src += ["\tif k == %d { println(case%d(s, t > 6)) }\n" % (k, k) for k in range(count)]
    src.append("}\n")
    return "".join(src)


def functions(path, opt):
    r = subprocess.run([LYCHEE, "opt", path], capture_output=True, text=True, env={**os.environ, "LYCHEE_OPT": opt})
    return dict(re.findall(r"^fn (case\d+)\(.*?\{\n(.*?)^\}", r.stdout, re.M | re.S))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    ap.add_argument("--cases", type=int, default=200)
    ap.add_argument("--ways", default="off,none,alone")
    ap.add_argument("--grids", action="store_true", help="loops with sums as indexes, for the passes that step addresses and take several turns at a time (opt/strides.lych, opt/unroll.lych)")
    a = ap.parse_args()
    if a.grids:
        OFF.update(off="strides,unroll", alone="states,select,thread,sums,vectors,floats,reuse")
    ways = ["all"] + a.ways.split(",")
    print("seed", a.seed, flush=True)
    done = runs = stopped = 0
    split = {}
    with tempfile.TemporaryDirectory() as d:
        while done < a.cases:
            n = 20
            path = os.path.join(d, "p.lych")
            with open(path, "w", newline="\n") as f:
                f.write(program(random.Random("%d %d" % (a.seed, done)), n, a.grids))
            exes = []
            for way in ways:
                exe = os.path.join(d, "%s%d%s" % (way, done, ".wasm" if way == "wasm" else ".exe"))
                env = {**os.environ, "LYCHEE_OPT": OFF.get(way, "")}
                if way == "check":
                    exes.append(([LYCHEE, "run", path], {**os.environ, "LYCHEE_INTERP": "check"}))
                    continue
                if way == "wasm":
                    err = wasm.build(path, exe)
                    exes.append((wasm.command(exe), os.environ))
                elif way == "arm":
                    import arm
                    err = arm.build(path, exe, "linux-arm64")
                    exes.append(([*arm.simulator(), exe], os.environ))
                else:
                    c = subprocess.run([LYCHEE, "build", path, "-o", exe], capture_output=True, text=True, env=env)
                    err = c.stderr if c.returncode else ""
                    exes.append(([exe], os.environ))
                if err:
                    sys.exit("the program does not compile (%s): %s" % (way, err[:1500]))
            for way in ways:
                # The interpreter, WebAssembly and ARM64 are other generators; what the pass did there is
                # what it did for "all", or for the interpreter nothing.
                if way in ("all", "alone"):
                    base = OFF.get(way, "")
                    with_pass, without = functions(path, base), functions(path, ",".join(x for x in (base, OFF["off"]) if x))
                    split[way] = split.get(way, 0) + sum(with_pass[k] != without[k] for k in with_pass)
            for k in range(n):
                for t in range(TEXTS + 2):
                    got = []
                    for cmd, env in exes:
                        p = subprocess.run([*cmd, str(k), str(t + (t >= TEXTS) * 2)], capture_output=True, text=True, timeout=60, env=env)
                        got.append((p.returncode, p.stdout, p.stderr))
                    runs += 1
                    stopped += got[0][0] != 0
                    for way, g in zip(ways, got):
                        if g != got[0]:
                            keep = os.path.join(ROOT, "target", "fuzz_states_fail.lych")
                            with open(path) as i, open(keep, "w", newline="\n") as o:
                                o.write(i.read())
                            sys.exit("DIFFERENT: case %d, text %d, program in %s\n  all: %s\n  %s: %s" % (k, t + (t >= TEXTS) * 2, keep, got[0], way, g))
            done += n
    print("%d functions, %d runs: the same (%s); functions that differ by the pass: %s, %d runs stopped with an error" % (done, runs, " ".join(ways), ", ".join("%d %s" % (n, w) for w, n in split.items()), stopped))
    for way, n in split.items():
        if n * (8 if a.grids else 3) < done:
            sys.exit("FAIL: the pass changed only %d of %d functions (%s)" % (n, done, way))


if __name__ == "__main__":
    main()
