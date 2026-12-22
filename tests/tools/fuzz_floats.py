"""Random float programs, native against the interpreter (LYCHEE_INTERP=1).

    python tests/tools/fuzz_floats.py [--seed N] [--programs N] [--wasm]

The interpreter runs the same intermediate form without machine registers, so a wrong
register, a lost spill or a comparison with the operands exchanged shows as a difference.
The functions keep more floats alive than there are registers, call other functions in the
middle, mix ints in, and meet infinities and NaN.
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

HEAD = """struct P {
	x float
	y float
	n int
}
fn mix(a float, b float, n int) float {
	if n > 2 { return a * 0.5 + b }
	return b - a * float(n)
}
fn many(a float, b float, c float, d float, e float, f float) float { return a - b * c + d / (1.5 + e * e) - f }
fn deep(n int, a float) float {
	if n <= 0 { return a }
	b := a * 1.25 - 3.0
	c := deep(n - 1, b * 0.5)
	return c + b - a
}
fn may(a float) !float {
	if a > 50.0 { fail "big" }
	return a + 1.0
}
"""


def expr(r, fs, ns, d=0):
    k = r.randrange(16)
    if d > 3 or k < 4:
        return r.choice(fs)
    if k == 4:
        return r.choice(["0.0", "1.0", "-1.5", "0.1", "1e300", "3.25", "-0.0", "1e-300"])
    if k < 11:
        return f"({expr(r, fs, ns, d + 1)} {r.choice('+-*/+-*')} {expr(r, fs, ns, d + 1)})"
    if k == 11:
        return f"sqrt({expr(r, fs, ns, d + 1)})"
    if k == 12:
        return f"(-{r.choice(fs)})"
    if k == 13:
        return f"float({r.choice(ns)})"
    if k == 14:
        return r.choice([f"mix({expr(r, fs, ns, d + 1)}, {r.choice(fs)}, {r.choice(ns)})", f"p.{r.choice('xy')}", f"xs[{r.choice(ns)} & 7]",
                         f"deep({r.choice(ns)} & 3, {r.choice(fs)})", f"(may({r.choice(fs)}) or {r.choice(fs)})"])
    return "many(" + ", ".join(expr(r, fs, ns, d + 2) for _ in range(6)) + ")"


def stmts(r, fs, ns, ind, depth, out):
    t = "\t" * ind
    for _ in range(r.randrange(2, 6)):
        k = r.randrange(13)
        a = r.choice(fs)
        if k < 5:
            out.append(f"{t}{a} = {expr(r, fs, ns)}")
        elif k == 5:
            out.append(f"{t}{a} {r.choice(['+=', '-=', '*='])} {expr(r, fs, ns, 2)}")
        elif k == 6:
            out.append(f"{t}{r.choice(['p.x', 'p.y', f'xs[{r.choice(ns)} & 7]'])} = {expr(r, fs, ns, 1)}")
        elif k == 7:
            out.append(f"{t}if {a} > -1000000.0 && {a} < 1000000.0 {{ k = (k + int({a})) & 1023 }}")
        elif k < 10:
            out.append(f"{t}if {expr(r, fs, ns, 2)} {r.choice(['<', '<=', '>', '>=', '==', '!='])} {expr(r, fs, ns, 2)} {{")
            stmts(r, fs, ns, ind + 1, depth + 1, out) if depth < 3 else out.append(f"{t}\tk = k ^ 5")
            if r.random() < 0.5:
                out.append(f"{t}}} else {{")
                out.append(f"{t}\t{r.choice(fs)} = {r.choice(fs)}")
            out.append(t + "}")
        elif k == 10 and depth < 2:
            v = f"i{ind}"
            out.append(f"{t}for {v} in 0..{r.randrange(1, 6)} {{")
            stmts(r, fs, ns + [v], ind + 1, depth + 1, out)
            out.append(t + "}")
        elif k == 11:
            b = r.choice(fs)
            out.append(f"{t}{a} = {b}")
        else:
            out.append(f"{t}b{ind}{len(out)} := {a} {r.choice(['<', '>=', '=='])} {r.choice(fs)}\n{t}if b{ind}{len(out)} {{ k += 1 }}")


def program(r, n):
    src = [HEAD]
    for f in range(n):
        nf = r.choice([3, 6, 18, 24])
        fs = [f"f{i}" for i in range(nf)]
        out = []
        for i, v in enumerate(fs):
            out.append(f"\t{v} := {r.choice(['a', 'b', 'a * 0.5', 'b + 1.0', str(r.randrange(-40, 40) / 4), 'float(k)'])}")
        stmts(r, fs, ["k", "3"], 1, 0, out)
        stmts(r, fs, ["k", "1"], 1, 0, out)
        out.append("\tprintln(k, p.x, p.y, xs[0], xs[3])")
        out.append("\tprintln(" + ", ".join(fs) + ")")
        src.append(f"fn t{f}(a float, k0 int, b float) {{\n\tk := k0\n\tp := P{{x: a, y: b, n: 1}}\n\txs := make([]float, 8, a)\n" + "\n".join(out) + "\n}\n")
    src.append("fn main() {\n" + "".join(f"\tt{f}({a}, {k}, {b})\n" for f in range(n) for a, k, b in [("1.5", 3, "-2.25"), ("0.0", 0, "1e200"), ("100.0", 7, "0.3")]) + "}\n")
    return "".join(src)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    ap.add_argument("--programs", type=int, default=100)
    ap.add_argument("--wasm", action="store_true", help="native against WebAssembly in node")
    ap.add_argument("--chip", action="store_true", help="native against a chip in the simulator: CHIP_TARGET, else the ESP32-C3")
    ap.add_argument("--board", action="store_true", help="native against a real ESP32-S3 (board.py), for few cases")
    ap.add_argument("--arm", action="store_true", help="native against Linux on ARM64, on the processor or in the simulator")
    a = ap.parse_args()
    if a.board:
        a.chip = True
        chip.on_board()
    print("seed", a.seed, flush=True)
    r = random.Random(a.seed)
    lines = nans = 0
    with tempfile.TemporaryDirectory() as d:
        for k in range(a.programs):
            src = program(r, 10)
            path = os.path.join(d, "p.lych")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(src)
            got = [subprocess.run([LYCHEE, "run", path], capture_output=True, text=True, env={**os.environ, "LYCHEE_INTERP": m}) for m in ("0" if a.wasm or a.chip or a.arm else "01")]
            if a.arm:
                got.append(arm.result(path))
            if a.chip:
                got.append(chip.result(path))
            if a.wasm:
                got.append(wasm.result(path, os.path.join(d, "p.wasm")))
            if "E0" in got[0].stderr:
                print(got[0].stderr[:800])
                sys.exit("the generator wrote a program that does not compile")
            if (got[0].returncode, got[0].stdout, got[0].stderr) != (got[1].returncode, got[1].stdout, got[1].stderr):
                keep = os.path.join(ROOT, "target", "fuzz_floats_fail.lych")
                with open(keep, "w", encoding="utf-8", newline="\n") as f:
                    f.write(src)
                for x, y in zip(got[0].stdout.splitlines(), got[1].stdout.splitlines()):
                    if x != y:
                        print("native:      ", x[:300], "\nwasm:        " if a.wasm else "\ninterpreter: ", y[:300])
                        break
                sys.exit(f"DIFFERENT, exit codes {got[0].returncode} and {got[1].returncode}, program in {keep}")
            lines += got[0].stdout.count("\n")
            nans += got[0].stdout.lower().count("nan")
    print(f"{a.programs} programs, {lines} lines of floats ({nans} NaN): the same in both")


if __name__ == "__main__":
    main()
