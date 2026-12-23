"""Random programs that wait for another thread at random places, native against WebAssembly.

    python tests/tools/fuzz_waits.py [--seed N] [--programs N]

A WebAssembly program leaves all its functions when it waits, and comes back into them
(compiler/wasm/waits.lych). Here functions with loops, branches, recursion, function values and
values of every kind ask a second thread for an answer in the middle of expressions. Each
program runs with the threads in turns, where every question waits, and in workers. All the
random choices come from the seed; a program that differs is kept in target/fuzz_waits_fail.lych.
"""
import argparse
import os
import random
import subprocess
import sys
import tempfile
import time

import wasm
from wasm import LYCHEE, ROOT

HEAD = """struct Ask {
	ints chan int
	back chan int
	texts chan str
	echo chan str
	floats chan float
	half chan float
}

struct Bag {
	name str
	n int
	xs []int
}

fn answer(q Ask) {
	while true {
		k := select(q.ints, q.texts, q.floats)
		if k == 0 { send(q.back, wrapping_mul(recv(q.ints) or 0, 3) + 1) }
		if k == 1 { send(q.echo, upper(recv(q.texts) or "")) }
		if k == 2 { send(q.half, (recv(q.floats) or 0.0) / 2.0) }
	}
}

fn ask(q Ask, n int) int {
	send(q.ints, n % 1000)
	return recv(q.back) or -1
}

fn ask_text(q Ask, s str) str {
	send(q.texts, s[..min(len(s), 12)])
	return recv(q.echo) or "?"
}

fn ask_half(q Ask, x float) float {
	send(q.floats, x)
	return recv(q.half) or 0.0
}

fn ask_or_fail(q Ask, n int) !int {
	r := ask(q, n)
	if r % 4 == 0 { fail "four ${r}" }
	return r
}
"""


class Gen:
    def __init__(self, r):
        self.r = r
        self.n = 0

    def var(self):
        self.n += 1
        return f"v{self.n}"

    def int(self, s, d=0):
        r = self.r
        k = r.randrange(12)
        if d > 3 or k < 3:
            return r.choice(s["int"] + [str(r.randrange(100))])
        if k < 5:
            return f"ask(q, {self.int(s, d + 1)})"
        if k < 7:
            return f"({self.int(s, d + 1)} {r.choice(['^', '&', '|'])} {self.int(s, d + 1)})"
        if k == 7:
            return f"wrapping_add({self.int(s, d + 1)}, {self.int(s, d + 1)})"
        if k == 8:
            return f"len({self.text(s, d + 1)})"
        if k == 9:
            return f"(ask_or_fail(q, {self.int(s, d + 1)}) or {self.int(s, d + 1)})"
        if k == 10:
            return f"int({self.float(s, d + 1)})"
        xs = r.choice(s["list"])
        return f"(sum({xs}) + {xs}[ask(q, {self.int(s, d + 1)}) % len({xs})])"

    def text(self, s, d=0):
        r = self.r
        k = r.randrange(6)
        if d > 3 or k < 2:
            return r.choice(s["str"] + ['"ab"', '"q"'])
        if k < 4:
            return f"ask_text(q, {self.text(s, d + 1)})"
        return f'join([{self.text(s, d + 1)}, str({self.int(s, d + 1)})], "-")'

    def float(self, s, d=0):
        r = self.r
        k = r.randrange(6)
        if d > 3 or k < 2:
            return r.choice(s["float"] + ["1.5", "0.25"])
        if k < 4:
            return f"ask_half(q, {self.float(s, d + 1)})"
        return f"(float({self.int(s, d + 1)} % 1000) {r.choice(['+', '*', '-'])} {self.float(s, d + 1)} / 8.0)"

    def cond(self, s):
        return self.r.choice([
            lambda: f"{self.int(s, 1)} % 3 == {self.r.randrange(3)}",
            lambda: f"{self.float(s, 2)} < {self.float(s, 2)}",
            lambda: f"ask(q, {self.int(s, 2)}) > {self.int(s, 2)} && ask(q, {self.int(s, 3)}) % 2 == 0",
            lambda: f"{self.text(s, 1)} != {self.text(s, 1)}",
        ])()

    def block(self, s, ind, depth, loop):
        out = []
        s = {k: v[:] for k, v in s.items()}
        put = lambda t: out.append("\t" * ind + t)
        for _ in range(self.r.randrange(2, 5)):
            k = self.r.randrange(13)
            if k < 2:
                v = self.var()
                put(f"{v} := {self.int(s)}")
                s["int"].append(v)
            elif k == 2:
                v = self.var()
                put(f"{v} := {self.text(s)}")
                s["str"].append(v)
            elif k == 3:
                v = self.var()
                put(f"{v} := {self.float(s)}")
                s["float"].append(v)
            elif k == 4:
                put(f"t = wrapping_add(wrapping_mul(t, 31), {self.int(s)})")
            elif k == 5:
                put(f"x = {self.float(s)}")
            elif k == 6:
                put(f"u = {self.text(s)}")
            elif k == 7:
                put(f"b.xs[ask(q, {self.int(s)}) % 3] = {self.int(s)}")
                put(f"b = Bag{{name: {self.text(s)}, n: b.n + ask(q, b.n), xs: b.xs[..]}}")
            elif k == 8 and depth < 3:
                put(f"if {self.cond(s)} {{")
                out += self.block(s, ind + 1, depth + 1, loop)
                put("} else {")
                out += self.block(s, ind + 1, depth + 1, loop)
                put("}")
            elif k == 9 and depth < 3:
                v = self.var()
                put(f"for {v} in 0..{self.r.choice(['3', '2 + ask(q, t) % 2'])} {{")
                inner = {**s, "int": s["int"] + [v]}
                out += self.block(inner, ind + 1, depth + 1, True)
                put("}")
            elif k == 10 and depth < 3:
                v, w = self.var(), self.var()
                put(f"{w} := 0")
                put(f"while {w} < 2 && {self.cond(s)} {{")
                put(f"\t{w} += 1")
                out += self.block(s, ind + 1, depth + 1, True)
                put("}")
            elif k == 11:
                xs = self.r.choice(s["list"])
                v = self.var()
                put(self.r.choice([
                    f"{v} := map({xs}, e => ask(q, e) + n % 7)",
                    f"{v} := append(filter({xs}, e => ask(q, e) % 2 == 0), 4)",
                    f"{v} := {xs}[..]\n" + "\t" * ind + f"sort_by({v}, e => ask(q, e) % 17)",
                ]))
                s["list"].append(v)
            elif loop and self.r.randrange(4) == 0:
                put(f"if {self.cond(s)} {{ {self.r.choice(['break', 'continue'])} }}")
            else:
                put(f"t = wrapping_add(t, next(q, d - 1, {self.int(s)}, {self.text(s)}, {self.float(s)}))")
        return out

    def program(self, n):
        out = [HEAD]
        for k in range(n):
            s = {"int": ["t", "n", "d", "b.n"], "str": ["u", "b.name"], "float": ["x"], "list": ["b.xs"]}
            body = "\n".join(self.block(s, 1, 0, False)).replace("next(", f"work{(k + 1) % n}(")
            out.append(f"""fn work{k}(q Ask, d int, n int, u0 str, x0 float) int {{
	if d <= 0 {{ return ask(q, n) }}
	t := n
	u := u0
	x := x0
	b := Bag{{name: u0, n: n % 50, xs: [n % 10, 2, 3]}}
{body}
	println({k}, d, t, u, x, b)
	return t + len(u) + int(x) % 100
}}
""")
        calls = "\n".join(f'\tprintln(work{k}(q, 2, {k + 1}, "s{k}", {k}.5))' for k in range(n))
        out.append(f"fn main() {{\n\tq := Ask{{ints: make(chan int), back: make(chan int), texts: make(chan str), echo: make(chan str), floats: make(chan float), half: make(chan float)}}\n\tspawn(answer, q)\n{calls}\n\tprintln(live_objects())\n}}\n")
        return "\n".join(out)


# More than a pipe holds, from the program and from a thread, without files and with them.
LONG = """IMPORTfn work(c chan str) {
	send(c, repeat("0123456789abcde\\n", 20000))
	println(repeat("thread\\n", 30000))
}
fn main() {
	c := make(chan str)
	t := spawn(work, c)
	println(recv(c) or "")
	wait(t)
	for i in 0..3 { println(repeat("x", 300000), FILES) }
}
"""


def slow_reader(d):
    """Nothing is lost when whoever reads the output comes late: the pipe is full until then."""
    for load, files in (("", "true"), ('import "std/fs"\n', 'file_exists("nothing")')):
        path = os.path.join(d, "long.lych")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(LONG.replace("IMPORT", load).replace("FILES", files))
        err = wasm.build(path, os.path.join(d, "long.wasm"))
        if err:
            sys.exit(err[:1500])
        p = subprocess.Popen(["node", os.path.join(d, "long.js")], stdout=subprocess.PIPE)
        time.sleep(1)
        out = p.stdout.read().replace(b"\r\n", b"\n")
        want = 320001 + 210001 + 3 * (300002 + len("true" if files == "true" else "false"))
        if p.wait() or len(out) != want:
            sys.exit(f"a slow reader gets {len(out)} bytes of {want}, exit code {p.returncode}" + (", in a program with files" if load else ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    ap.add_argument("--programs", type=int, default=30)
    a = ap.parse_args()
    print(f"seed {a.seed}", flush=True)
    r = random.Random(a.seed)
    lines = 0
    with tempfile.TemporaryDirectory() as d:
        for k in range(a.programs):
            path = os.path.join(d, "p.lych")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(Gen(r).program(3))
            exe = os.path.join(d, f"n{k}.exe")
            c = subprocess.run([LYCHEE, "build", path, "-o", exe], capture_output=True, text=True)
            if c.returncode:
                keep(path)
                sys.exit(c.stderr[:1500] + "the generator wrote a program that does not compile")
            err = wasm.build(path, os.path.join(d, "w.wasm"))
            if err:
                keep(path)
                sys.exit(err[:1500])
            js = os.path.join(d, "w.js")
            with open(js, encoding="utf-8") as f:
                loader = f.read()
            with open(os.path.join(d, "turns.js"), "w", encoding="utf-8", newline="\n") as f:
                f.write("globalThis.LYCHEE = { threads: 0 };\n" + loader)
            os.replace(os.path.join(d, "w.wasm"), os.path.join(d, "turns.wasm"))
            with open(os.path.join(d, "turns.wasm"), "rb") as f, open(os.path.join(d, "w.wasm"), "wb") as o:
                o.write(f.read())
            want = run([exe])
            for name, cmd in (("turns", ["node", os.path.join(d, "turns.js")]), ("workers", ["node", js])):
                # Workers cost much more time for each question: one program in five.
                if name == "workers" and k % 5:
                    continue
                got = run(cmd)
                if got != want:
                    keep(path)
                    x, y = want[1].split("\n"), got[1].split("\n")
                    at = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
                    sys.exit(f"DIFFERENT with the threads in {name}, exit codes {want[0]} and {got[0]}, line {at + 1}, program in target/fuzz_waits_fail.lych\n  native: {x[at:at + 2]}\n  wasm:   {y[at:at + 2]}\n{got[2][:500]}")
            lines += want[1].count("\n")
        slow_reader(d)
    print(f"{a.programs} programs, {lines} lines: the same native and as WebAssembly, and nothing lost to a slow reader")


def run(cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return -99, "it does not end", ""


def keep(path):
    with open(path, encoding="utf-8") as i, open(os.path.join(ROOT, "target", "fuzz_waits_fail.lych"), "w", encoding="utf-8", newline="\n") as o:
        o.write(i.read())


main()
