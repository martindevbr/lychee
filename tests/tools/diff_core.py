"""Differential test of the core library against Python: sorting, maps and text search.

    python tests/tools/diff_core.py                  60,000 cases
    python tests/tools/diff_core.py --cases 300000 --seed 5

Random inputs go through one Lychee program, line by line, and through Python's sorted,
dict and str methods. Covered: sort_ints, sort_strs, sort (with a comparison, stable),
sort_by (int and str keys, stable), maps with int and str keys under many inserts,
overwrites and deletes (length, lookups and key order), find_from, split, replace,
starts_with, ends_with, contains, trim, upper, lower, repeat and slices.
Exit status 1 on any difference.
"""
import argparse
import os
import random
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WORK = os.path.join(ROOT, "target", "difftest")

PROGRAM = r'''import "std/fs"

struct P {
	k int
	s str
	i int
}

fn ints(words []str) []int {
	out := make([]int, 0)
	for w in words { append(out, parse_int(w) or 0) }
	return out
}

fn pairs(words []str) []P {
	out := make([]P, 0)
	for i, w in words { append(out, P{k: parse_int(w) or 0, s: w, i: i}) }
	return out
}

fn order(ps []P) str {
	out := make([]str, 0)
	for p in ps { append(out, str(p.i)) }
	return join(out, " ")
}

fn show_ints(xs []int) str {
	out := make([]str, 0)
	for x in xs { append(out, str(x)) }
	return join(out, " ")
}

fn map_int(ops []str) str {
	m := make(map[int]int)
	out := make([]str, 0)
	for op in ops {
		c := op[0]
		eq := find(op, "=")
		if c == 's' {
			sk := parse_int(op[1..eq]) or 0
			m[sk] = parse_int(op[eq + 1..]) or 0
			continue
		}
		k := parse_int(op[1..]) or 0
		if c == 'd' { delete(m, k) }
		if c == 'g' { append(out, str(m[k] or -1)) }
		if c == 'h' { append(out, str(has(m, k))) }
		if c == 'l' { append(out, str(len(m))) }
		if c == 'k' { append(out, show_ints(keys(m))) }
	}
	for k, v in m { append(out, "${k}:${v}") }
	return join(out, " ")
}

fn map_str(ops []str) str {
	m := make(map[str]str)
	out := make([]str, 0)
	for op in ops {
		c := op[0]
		eq := find(op, "=")
		if c == 's' {
			m[op[1..eq]] = op[eq + 1..]
			continue
		}
		k := op[1..]
		if c == 'd' { delete(m, k) }
		if c == 'g' { append(out, m[k] or "-") }
		if c == 'h' { append(out, str(has(m, k))) }
		if c == 'l' { append(out, str(len(m))) }
		if c == 'k' { append(out, join(keys(m), ",")) }
	}
	for k, v in m { append(out, "${k}:${v}") }
	return join(out, " ")
}

fn one(line str) str {
	sp := find(line, " ")
	kind := line[..sp]
	rest := line[sp + 1..]
	words := split(rest, " ")
	if len(rest) == 0 { words = [] }
	if kind == "si" {
		xs := ints(words)
		sort_ints(xs)
		return show_ints(xs)
	}
	if kind == "ss" {
		sort_strs(words)
		return join(words, " ")
	}
	if kind == "sb" {
		ps := pairs(words)
		sort_by(ps, p => p.k)
		return order(ps)
	}
	if kind == "st" {
		ps := pairs(words)
		sort_by(ps, p => p.s)
		return order(ps)
	}
	if kind == "sc" {
		ps := pairs(words)
		sort(ps, (a, b) => a.k < b.k)
		return order(ps)
	}
	if kind == "sd" {
		ps := pairs(words)
		sort(ps, (a, b) => a.k > b.k)
		return order(ps)
	}
	if kind == "sk" {
		xs := ints(words)
		sort_by(xs, x => 0 - x)
		return show_ints(xs)
	}
	if kind == "mi" { return map_int(words) }
	if kind == "ms" { return map_str(words) }
	f := split(rest, "|")
	if kind == "fi" { return str(find_from(f[0], f[1], parse_int(f[2]) or 0)) }
	if kind == "sp" {
		parts := split(f[0], f[1])
		return "${len(parts)}:${join(parts, ",")}"
	}
	if kind == "rp" { return replace(f[0], f[1], f[2]) }
	if kind == "sw" { return "${starts_with(f[0], f[1])} ${ends_with(f[0], f[1])} ${contains(f[0], f[1])} ${find(f[0], f[1])}" }
	if kind == "tr" { return "[${trim(rest)}]" }
	if kind == "ul" { return "${upper(rest)}|${lower(rest)}" }
	if kind == "rj" { return repeat(f[0], parse_int(f[1]) or 0) }
	if kind == "sl" {
		a := parse_int(f[1]) or 0
		b := parse_int(f[2]) or 0
		return "${f[0][a..b]}|${f[0][a..]}|${f[0][..b]}"
	}
	return "?"
}

fn main() {
	a := args()
	data := read_file(a[len(a) - 1]) or ""
	for line in split(data, "\n") {
		if len(line) > 0 { println(one(line)) }
	}
}
'''


def rand_ints(rng):
    n = rng.choice([0, 1, 2, 3, 5, 15, 16, 17, 31, 32, 33, 64, 100, 257, rng.randint(0, 600)])
    shape = rng.random()
    if shape < 0.3:
        xs = [rng.randint(-5, 5) for _ in range(n)]
    elif shape < 0.5:
        xs = [rng.randint(-2**63, 2**63 - 1) for _ in range(n)]
    elif shape < 0.6:
        xs = sorted(rng.randint(-1000, 1000) for _ in range(n))
    elif shape < 0.7:
        xs = sorted((rng.randint(-1000, 1000) for _ in range(n)), reverse=True)
    elif shape < 0.8:
        xs = [i % max(1, rng.randint(1, 9)) for i in range(n)]
    else:
        xs = [rng.randint(-1000, 1000) for _ in range(n)]
    return xs


def rand_text(rng, alphabet, lo, hi):
    return "".join(rng.choice(alphabet) for _ in range(rng.randint(lo, hi)))


def rand_word(rng):
    return rand_text(rng, "abAB01z_", 1, rng.choice([1, 2, 3, 8]))


def case(rng):
    """One input line and the line Python expects."""
    r = rng.random()
    if r < 0.3:
        xs = rand_ints(rng)
        kind = rng.choice(["si", "sb", "sc", "sd", "sk"])
        line = kind + " " + " ".join(map(str, xs))
        idx = list(range(len(xs)))
        if kind == "si":
            want = " ".join(map(str, sorted(xs)))
        elif kind == "sk":
            want = " ".join(map(str, sorted(xs, key=lambda x: -x)))
        elif kind == "sd":
            want = " ".join(map(str, sorted(idx, key=lambda i: -xs[i])))
        else:
            want = " ".join(map(str, sorted(idx, key=lambda i: xs[i])))
        return line, want
    if r < 0.4:
        ws = [rand_word(rng) for _ in range(rng.choice([0, 1, 2, 7, 16, 17, 40, 200]))]
        kind = rng.choice(["ss", "st"])
        line = kind + " " + " ".join(ws)
        key = lambda w: w.encode()
        if kind == "ss":
            return line, " ".join(sorted(ws, key=key))
        return line, " ".join(map(str, sorted(range(len(ws)), key=lambda i: key(ws[i]))))
    if r < 0.6:
        strs = rng.random() < 0.5
        nkeys = rng.choice([2, 5, 20, 200, 5000])
        nops = rng.choice([5, 30, 200, 1500])
        m = {}
        ops, out = [], []
        for _ in range(nops):
            k = rng.randint(-nkeys, nkeys) if not strs else "k%d" % rng.randint(0, nkeys)
            if not strs and rng.random() < 0.05:
                k = rng.choice([0, -1, 2**63 - 1, -2**63, 2**32, 1 << rng.randint(0, 62)])
            t = rng.random()
            if t < 0.45:
                v = rng.randint(0, 99) if not strs else "v%d" % rng.randint(0, 99)
                m[k] = v
                ops.append("s%s=%s" % (k, v))
            elif t < 0.7:
                m.pop(k, None)
                ops.append("d%s" % k)
            elif t < 0.85:
                out.append(str(m.get(k, -1 if not strs else "-")))
                ops.append("g%s" % k)
            elif t < 0.95:
                out.append("true" if k in m else "false")
                ops.append("h%s" % k)
            elif t < 0.98:
                out.append(str(len(m)))
                ops.append("l0")
            else:
                out.append((" " if not strs else ",").join(map(str, m)))
                ops.append("k0")
        out.extend("%s:%s" % kv for kv in m.items())
        return ("ms " if strs else "mi ") + " ".join(ops), " ".join(out)
    alpha = rng.choice(["ab", "ab", "abc", "a", "ab ", "aAbB z"])
    s = rand_text(rng, alpha, 0, rng.choice([0, 1, 3, 10, 40, 300]))
    sub = rand_text(rng, alpha, 0, rng.choice([0, 1, 1, 2, 3, 5, 12]))
    if rng.random() < 0.3 and len(s) > 2:
        a = rng.randint(0, len(s) - 1)
        sub = s[a:a + rng.randint(1, 20)]
    t = rng.random()
    if t < 0.25:
        start = rng.randint(-3, len(s) + 3)
        want = s.find(sub, max(start, 0))
        return "fi %s|%s|%d" % (s, sub, start), str(want)
    if t < 0.45:
        parts = s.split(sub) if sub else [s]
        return "sp %s|%s" % (s, sub), "%d:%s" % (len(parts), ",".join(parts))
    if t < 0.6:
        new = rand_text(rng, alpha + "X", 0, 4)
        return "rp %s|%s|%s" % (s, sub, new), s.replace(sub, new) if sub else s
    if t < 0.75:
        b = lambda v: "true" if v else "false"
        return "sw %s|%s" % (s, sub), "%s %s %s %d" % (b(s.startswith(sub)), b(s.endswith(sub)), b(sub in s), s.find(sub))
    if t < 0.83:
        s = rand_text(rng, "ab \t", 0, 12)
        return "tr " + s, "[%s]" % s.strip(" \t\r\n")
    if t < 0.9:
        s = rand_text(rng, "abzAZ09_ @[`{", 0, 20)
        return "ul " + s, s.upper() + "|" + s.lower()
    if t < 0.95:
        n = rng.randint(-2, 40)
        return "rj %s|%d" % (sub, n), sub * max(n, 0)
    a = rng.randint(0, len(s))
    b = rng.randint(a, len(s))
    return "sl %s|%d|%d" % (s, a, b), "%s|%s|%s" % (s[a:b], s[a:], s[:b])


def main():
    ap = argparse.ArgumentParser(description="Differential test of sorting, maps and text search against Python.")
    ap.add_argument("--cases", type=int, default=60000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee"))
    a = ap.parse_args()
    rng = random.Random(a.seed)
    cases = [case(rng) for _ in range(a.cases)]
    os.makedirs(WORK, exist_ok=True)
    prog = os.path.join(WORK, "diff_core.lych")
    data = os.path.join(WORK, "diff_core.in")
    with open(prog, "w", newline="\n") as f:
        f.write(PROGRAM)
    with open(data, "w", newline="\n") as f:
        f.write("\n".join(c[0] for c in cases) + "\n")
    r = subprocess.run([a.lychee, "run", prog, data], capture_output=True, timeout=3600)
    got = r.stdout.decode("latin-1").replace("\r\n", "\n").split("\n")
    if got and got[-1] == "":
        got.pop()
    if r.returncode != 0:
        print("the Lychee program stopped with status %d after %d lines:\n%s" % (r.returncode, len(got), r.stderr.decode("latin-1")[-800:]))
        if len(got) < len(cases):
            print("next input: " + cases[len(got)][0][:300])
        sys.exit(1)
    bad = 0
    kinds = {}
    for (line, want), g in zip(cases, got):
        kinds[line[:2]] = kinds.get(line[:2], 0) + 1
        if g != want:
            bad += 1
            if bad <= 8:
                print("MISMATCH %s\n   lychee: %s\n   python: %s" % (line[:400], g[:400], want[:400]))
    if len(got) != len(cases):
        print("%d result lines for %d cases" % (len(got), len(cases)))
        bad += 1
    print("%d cases (%s), %d mismatches" % (len(cases), ", ".join("%s %d" % kv for kv in sorted(kinds.items())), bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
