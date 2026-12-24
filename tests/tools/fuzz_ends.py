"""Random loops whose starts, ends and steps lie at the limits of int: what a pass for loops counts
before the loop (end - i, i + step, the number of turns) must not wrap around.

    python tests/tools/fuzz_ends.py [--seed N] [--cases N] [--ways LIST]

Every case walks lists of ints, floats, bytes and bools up or down, by one or more, from and to
numbers near 0, near the length and near both ends of int, with the end tested in several ways. A
loop that would make very many turns stops at an index outside of the list or by itself after some.
All ways print the same as the program without any pass, or stop with the same message.
"""
import argparse
import os
import random
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
# The first ones have loops with vectors over words and, with +bytes, over bytes. `sums` turns off both,
# which is why it is named last.
OFF = ["+bytes", "avx,+bytes", "vectors,+bytes", "", "guards,+bytes", "guards,ranges,+bytes", "strides,unroll,+bytes", "states,+bytes", "sums", "sums,vectors,states,strides"]

HEAD = '''struct Call {
	which int
	from int
	to int
	step int
	xs []int
	ys []int
	fs []float
	bs []byte
	ps []bool
	out []int
}

fn count(n int) []int {
	out := make([]int, n)
	for i in 0..n { out[i] = i * 7 % 11 }
	return out
}

fn show(c Call, failed str) {
	t := 0
	for v in c.out { t = wrapping_add(wrapping_mul(t, 31), v) }
	for v in c.xs { t = wrapping_add(wrapping_mul(t, 31), v) }
	for v in c.ys { t = wrapping_add(wrapping_mul(t, 31), v) }
	for v in c.fs { t = wrapping_add(wrapping_mul(t, 31), int(v)) }
	for v in c.bs { t = wrapping_add(wrapping_mul(t, 31), int(v)) }
	for v in c.ps {
		t = wrapping_mul(t, 31)
		if v { t = wrapping_add(t, 1) }
	}
	println(c.which, c.from, c.to, c.step, t, lines(failed + "-")[0])
}
'''


def function(r, k):
    # The shape that every pass takes: one step, one index, all checks settled by the first line.
    easy = r.random() < 0.5
    index = r.choice(["i", "i", "i", "i", "i + %d" % r.choice([1, 2, 8]), "i - %d" % r.choice([1, 2, 8]), "i * 2", "step + i", "wrapping_add(i, %d)" % r.choice([1, 9223372036854775807, -9223372036854775807])])
    if easy:
        index = "i"
    body = []
    for _ in range(r.choice([1, 1, 2, 2, 3])):
        x = index if r.random() < 0.8 else "i"
        body.append(r.choice([
            "t += xs[%s]", "t += xs[%s]", "fs[%s] = 1.0", "xs[%s] = 3", "xs[%s] = i & 7", "if xs[%s] > 4 { n += 1 }", "bs[%s] = 7", "if bs[%s] == 3 { n += 1 }",
            "ps[%s] = true", "t += int(bs[%s])", "if ps[%s] { break }", "if bs[%s] > 200 { return i }", "if xs[%s] < lo { lo = xs[i] }",
            "if bs[%s] == 3 { on = false } else if !on { on = true n += 1 }".replace(" n +=", "\n\t\t\tn +="), "ys[%s] = xs[i] + 1", "fs[%s] = fs[i] * 0.5"]) % x)
    guard = r.choice(["", "", "\tif to > len(xs) { return -7 }\n", "\tif to > len(xs) || from < 0 { return -7 }\n", "\tif from >= len(xs) { return -7 }\n", "\tif from < 0 { return -7 }\n"])
    if easy:
        guard = r.choice(["\tif to > len(xs) || from < 0 { return -7 }\n", "\tif to > len(xs) || from <= 0 { return -7 }\n"])
    # The turns of a loop without a use of its index are counted, so that it ends.
    body.insert(r.randint(0, len(body)), r.choice(["turns += 1\n\t\tif turns > 3000 { break }", "if i > 5000 || i < -5000 { t += xs[i] }"]) if r.random() < 0.4 and not easy else "t += xs[i] & 3")
    if easy and r.random() < 0.6:
        body = body[:1]
    up = r.random() < 0.7 or easy
    end = r.choice(["to", "to", "to", "min(to, len(xs))", "len(xs)", "to - 1", "to + 1"]) if up else r.choice(["to", "0", "max(to, 0)", "to + 1"])
    step = r.choice(["1", "1", "1", "2", "3", "step", "64", "4611686018427387904"])
    kind = r.randint(0, 3)
    if easy:
        end, step, kind = r.choice(["to", "to", "to", "min(to, len(xs))"]), r.choice(["1", "1", "1", "2"]), r.choice([0, 1, 2, 2])
    s = "fn f%d(xs []int, ys []int, fs []float, bs []byte, ps []bool, from int, to int, step int, out []int) int {\n%s" % (k, guard)
    s += "\tt := 0\n\tn := 0\n\tlo := 1000\n\ton := false\n\tturns := 0\n"
    inner = "".join("\t\t%s\n" % b for b in body)
    if up and kind == 0:
        s += "\tfor i in from..%s {\n%s\t}\n" % (end, inner)
    elif kind == 1:
        s += "\ti := from\n\twhile true {\n%s\t\ti %s= %s\n\t\tif i %s %s { break }\n\t}\n" % (inner, "+" if up else "-", step, r.choice([">=", ">", "=="]) if up else r.choice(["<", "<="]), end)
    else:
        s += "\ti := from\n\twhile i %s %s {\n%s\t\ti %s= %s\n\t}\n" % (r.choice(["<", "<", "<", "<=", "!="]) if up else r.choice([">", ">=", ">="]), end, inner, "+" if up else "-", step)
        s += "\tappend(out, i)\n"
    return s + "\tfor v in [t, n, lo, turns] { append(out, v) }\n\tif on { append(out, 1) }\n\treturn t\n}"


def program(r, cases):
    calls = "\n".join("\tif c.which == %d { append(c.out, f%d(c.xs, c.ys, c.fs, c.bs, c.ps, c.from, c.to, c.step, c.out)) }" % (k, k) for k in range(cases))
    near = "[0, 1, 2, 5, -1, -2, 9, 40, 99, 100, 101, 1 << 31, -(1 << 31), 1 << 61, 1 << 62, (1 << 62) + 5, -(1 << 62), least, least + 1, least + 2, least + 40, most, most - 1, most - 2, most - 40]"
    return HEAD + "\n" + "\n\n".join(function(r, k) for k in range(cases)) + "\n\nfn one(c Call) int {\n" + calls + '''
	return 0
}

fn main() {
	most := 9223372036854775807
	least := -most - 1
	ends := %s
	s := %d
	for which in 0..%d {
		for turn in 0..160 {
			s = (s * 1103515245 + 12345) %% 2147483648
			from := ends[s / 64 %% len(ends)]
			to := ends[s / 4096 %% len(ends)]
			if turn %% 3 == 0 { from = turn %% 12 }
			if turn %% 5 == 0 { to = 100 - turn %% 12 }
			c := Call{which: which, from: from, to: to, step: [1, 2, 7, -1, 3, most, least, 1 << 61][s / 1024 %% 8], xs: count(100), ys: count(100), fs: map(count(100), x => float(x)), bs: map(count(100), x => byte(x)), ps: make([]bool, 100)}
			if turn %% 7 == 0 { c.ys = c.xs }
			show(c, __try(one, c))
		}
	}
}
''' % (near, r.randint(1, 99999), cases)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cases", type=int, default=400)
    ap.add_argument("--batch", type=int, default=40)
    ap.add_argument("--ways", type=int, default=len(OFF), help="how many of the sets of passes")
    ap.add_argument("--lychee", default=os.environ.get("LYC") or os.path.join(ROOT, "target", "release", "lychee" + EXE))
    a = ap.parse_args()
    work = os.path.join(ROOT, "target", "fuzz_ends")
    os.makedirs(work, exist_ok=True)
    bad = calls = stopped = 0
    took = {}
    for start in range(0, a.cases, a.batch):
        r = random.Random(a.seed * 1000003 + start)
        path = os.path.join(work, "e%d-%d.lych" % (a.seed, start))
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(program(r, min(a.batch, a.cases - start)))
        want, differs = None, False
        for off in OFF[: a.ways]:
            code = subprocess.run([os.path.abspath(a.lychee), "opt", path], capture_output=True, text=True, errors="replace", env={**os.environ, "LYCHEE_OPT": off}).stdout
            took[off] = took.get(off, 0) + sum("\n    vectors 0:" in x for x in re.findall(r"^fn f\d+\(.*?^}", code, re.M | re.S))
        for off in ["0"] + OFF[: a.ways]:
            try:
                p = subprocess.run([os.path.abspath(a.lychee), "run", path], capture_output=True, text=True, errors="replace", env={**os.environ, "LYCHEE_OPT": off}, timeout=60)
                out, code = p.stdout.splitlines(), p.returncode
                note = p.stderr[-600:]
            except subprocess.TimeoutExpired as e:
                out, code, note = (e.stdout or b"").decode("utf-8", "replace").splitlines(), -1, "no end after 60 s"
            if want is None:
                want = out
                calls += len(out)
                stopped += sum(not l.endswith(" -") for l in out)
                if code:
                    sys.exit("%s without passes: %d\n%s%s" % (path, code, "\n".join(out[-3:]), note))
            if out != want:
                differs = True
                bad += 1
                at = next((k for k, (x, y) in enumerate(zip(out, want)) if x != y), len(out))
                print("%s LYCHEE_OPT=%s ends with %d %s\n   without %s\n   with    %s" % (path, off, code, note, want[at] if at < len(want) else "", out[at] if at < len(out) else "nothing"))
        if not differs:
            os.remove(path)
    print("seed %d: %d loops, %d calls, %d of them stopped with an error: %s" % (a.seed, a.cases, calls, stopped, "all the same" if not bad else "%d differ" % bad))
    print("loops with vectors: " + ", ".join("%d %s" % (n, w or "usual") for w, n in took.items()))
    if a.cases >= 200 and any(not n for w, n in took.items() if "sums" not in w):
        sys.exit("a way without any")
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
