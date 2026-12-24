"""The random graphs of fuzz_cycle_graphs.py, with runtime errors that are caught in the middle of anything.

    python tests/tools/fuzz_cycle_errors.py [--programs N] [--seed N] [--iters N] [--every N] [--deep]
                                            [--check] [--steps small|whole|own] [--jobs N] [--lychee PATH] [--keep DIR]

Wherever such a program makes garbage it may also fail: with an index, a division, an overflow, a
missing key, a slice, a pop from an empty list, a negative length, a place that is not there to remove and,
with --deep, by using up the stack. --every N: once in so many times. The functions that build and change
graphs run under a recover point, as the handler of a server does, one inside the other. What an operation
was changing when it broke off is something the model says nothing about from then on; all other objects must be
as the model has them, however many searches follow. What the failed code held may stay behind, so
nothing is counted in the end. A run in which no error was caught is a fault too, since it shows nothing.
"""
import argparse
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import tempfile

import children
import fuzz_cycle_graphs as graphs

FAILS = """fn boom(w W) {
	if w.tries == 0 || rnd(w, EVERY) != 0 { return }
	k := rnd(w, KINDS)
	l := [1, 2, 3]
	n := len(l) - 3
	m := make(map[str]int)
	if k == 0 { w.sum += l[w.next + 5] }
	if k == 1 { w.sum += 7 / n }
	if k == 2 { w.sum += 0x7fffffffffffffff - n + len(l) }
	if k == 3 { w.sum += m["no${w.next}"] }
	if k == 4 { w.sum += len(l[2..1 + n]) }
	if k == 5 {
		e := make([]str, 0)
		w.sum += len(pop(e))
	}
	if k == 6 { w.sum += len(make([]int, n - 5)) }
	if k == 7 { remove(l, 9) }
	if k == 8 { w.sum += down(w, 1) }
}
fn down(w W, n int) int {
	if n % 64 == 0 { dull(w) }
	return down(w, n + 1) + n
}
fn dirty(w W, id int) bool { return has(w.dirt, id) }
fn caught(w W) {
	for id in w.cur { w.dirt[id] = true }
	w.cur = []
}
"""

# body N under a recover point; the caller gets an error as from any function that fails.
SAFE = """struct Ask%(n)s { w W  d int  %(fields)s  out ?%(result)s }
fn run%(n)s(q Ask%(n)s) int {
	x := body%(n)s(q.w, q.d, %(given)s) catch e { return 1 }
	q.out = x
	return 0
}
fn safe%(n)s(w W, d int, %(params)s) !%(result)s {
	q := Ask%(n)s{w: w, d: d, %(literal)s}
	w.tries += 1
	l := w.tries
	e := try_run(run%(n)s, q)
	w.tries = l - 1
	if e != "" {
		w.caught += 1
		caught(w)
		fail e
	}
	if w.tries == 0 { w.cur = [] }
	return q.out or fail "stop"
}
"""


def swap(t, a, b):
    if a not in t:
        sys.exit(f"fuzz_cycle_graphs.py writes no program with: {a}")
    return t.replace(a, b)


def program(seed, iters, every, deep):
    # The generator turns the parts of a program around for odd seeds, and this looks for them in order.
    t = graphs.program(seed * 2, iters=iters)
    types = range(len(re.findall(r"^struct T\d+ ", t, re.M)))
    t = swap(t, "struct W { next int", "struct W { next int  tries int  caught int  cur []int  dirt map[int]bool")
    t = swap(t, "fn junk(w W) {\n", "fn junk(w W) {\n\tboom(w)\n")
    # The object that an operation changes, and what looks at the model of one.
    t = re.sub(r"(fn ch\d+_\d+\(w W, a T\d+, b T\d+\) \{\n)", r"\1\tif dirty(w, a.id) { return }\n\tappend(w.cur, a.id)\n", t)
    t = swap(t, "fn same(w W, t str, id int, f int, got []int) {\n", "fn same(w W, t str, id int, f int, got []int) {\n\tif dirty(w, id) { return }\n")
    t = re.sub(r"(\tm\d+ := sh\(w, o\.id, \d+\)\[\.\.\]\n\tsort_ints\(m\d+\)\n\tif )", r"\1!dirty(w, o.id) && ", t)
    parts = []
    for part in re.split(r"(?=\n\t\tif z == \d+ \{\n)", t):
        m = re.match(r"(\n\t\tif z == \d+ \{\n)(.*?)(\n\t\t\})", part, re.S)
        ids = sorted({x for pair in re.findall(r"\bsh\(w, (m\w+)|put\(w, (m\w+)", m.group(2)) for x in pair if x}) if m else []
        if ids:
            guard = " || ".join(f"dirty(w, {x})" for x in ids)
            note = "".join(f"append(w.cur, {x})\n" for x in ids)
            part = f"{m.group(1)}if !({guard}) {{\n{note}{m.group(2)}\n}}" + part[m.end(2):]
        parts.append(part)
    t = "".join(parts)
    results = dict(re.findall(r"fn body(\d)\(w W, d int, .*?\) !(T\d+) \{", t))
    extra = FAILS.replace("EVERY", str(every)).replace("KINDS", "9" if deep else "8")
    params = ", ".join(f"v{i} T{i}" for i in types)
    for n, result in results.items():
        extra += SAFE % {"n": n, "result": result, "params": params, "fields": params.replace(",", " "),
                         "given": ", ".join(f"q.v{i}" for i in types), "literal": ", ".join(f"v{i}: v{i}" for i in types)}
    t = re.sub(r":= body(\d)\(", r":= safe\1(", t)
    t = swap(t, "struct Pair", extra + "struct Pair")
    t = swap(t, '\tif after > before + 1 { bad("left", before, after) }\n', "")
    return swap(t, "\treturn w.next\n}\nfn thread", '\teprintln("caught ${w.caught}")\n\treturn w.next\n}\nfn thread')


def library(base, steps):
    """A copy of std/ in which programs can use a recover point themselves."""
    if steps == "own":
        shutil.copytree(os.path.join(graphs.ROOT, "std"), os.path.join(base, "std"))
    else:
        graphs.library(base, steps)
    path = os.path.join(base, "std", "prelude_trace.lych")
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(swap(text, "fn __try[T]", "fn try_run[T](f fn(T) int, a T) str { return __try(f, a) }\n\nfn __try[T]"))
    return os.path.join(base, "std")


def one(a, base, seed, env):
    """What is wrong with the program of a seed or "", and how many errors it caught."""
    path = os.path.join(base, f"errors{seed}.lych")
    exe = os.path.join(base, f"errors{seed}.exe")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(program(seed, a.iters, a.every, a.deep))
    steps = [[a.lychee, "run", path, "2", "threads"]] if a.check else [[a.lychee, "build", path, "-o", exe], [exe, "2", "threads"]]
    fault, caught = "", 0
    for words in steps:
        try:
            r = subprocess.run(words, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=a.timeout, preexec_fn=children.WITH_ME)
        except subprocess.TimeoutExpired:
            fault = "takes too long"
            break
        caught = sum(int(n) for n in re.findall(r"^caught (\d+)", r.stderr, re.M))
        if r.returncode != 0 or (words is steps[-1] and not r.stdout.startswith("ok")):
            fault = f"exit code {r.returncode}: {(r.stdout + r.stderr).strip()[:600]}"
            break
    if fault and a.keep:
        os.makedirs(a.keep, exist_ok=True)
        shutil.copy(path, a.keep)
    for p in (path, exe):
        if os.path.exists(p):
            os.remove(p)
    return fault, caught


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--programs", type=int, default=40)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--iters", type=int, default=0, help="turns of the loop of each function; 120, with --check 12")
    p.add_argument("--every", type=int, default=300)
    p.add_argument("--deep", action="store_true", help="stack overflows too")
    p.add_argument("--steps", choices=["small", "whole", "own"], default=None)
    p.add_argument("--check", action="store_true")
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--timeout", type=int, default=240)
    p.add_argument("--keep", help="a directory for programs that show a fault")
    p.add_argument("--lychee", default=os.path.join(graphs.ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee"))
    a = p.parse_args()
    children.end_with_me()
    a.lychee = os.path.abspath(a.lychee)
    a.iters = a.iters or (12 if a.check else 120)
    a.steps = a.steps or ("whole" if a.check else "small")
    if a.check and a.steps == "small":
        sys.exit("--check needs --steps whole: small steps look at blocks that may be free by now")
    env = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    if a.check:
        env["LYCHEE_INTERP"] = "check"
    bad = total = 0
    with tempfile.TemporaryDirectory() as base:
        env["LYCHEE_STD"] = library(base, a.steps)
        with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
            seeds = range(a.seed, a.seed + a.programs)
            for seed, (fault, caught) in zip(seeds, pool.map(lambda s: one(a, base, s, env), seeds)):
                total += caught
                if fault:
                    print(f"seed {seed}: {fault}", flush=True)
                    bad += 1
    if total == 0:
        print("no error was caught")
        bad += 1
    print(f"{a.programs} programs, {total} errors caught, faults: {bad}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
