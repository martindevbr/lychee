"""Random graphs of objects, built and cut, beside a model: nothing in use is freed, no cycle is left.

    python tests/tools/fuzz_cycles.py [--runs N] [--seed N] [--steps N] [--planted] [--lychee PATH]
                                      [--check] [--option=...]

tests/cycles_random.lych does one graph after the other and knows which objects must be in use
(std/prelude_cycles*.lych frees the others). As it is, a search begins after some thousand suspects
and takes a few turns. Here it is built with copies of std/ in which searches begin after one or a
few of them and take steps of one or a few references, so that the program changes the graph
between any two steps. It runs as a test: freed memory is overwritten, and lost objects are counted.

--check runs it in the checking mode of the interpreter (LYCHEE_INTERP=check, on Linux), where each
access to a freed block stops the program. --planted puts errors into the library, one at a time,
and wants each to be found.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")
TEST = os.path.join(ROOT, "tests", "cycles_random.lych")
SEARCH = "prelude_cycles_search.lych"
FIRST = "prelude_cycles.lych"

# Suspects for a search, references in a turn, suspects between two turns.
PACES = [(1, 1, 1), (2, 3, 1), (5, 7, 2), (16, 40, 3), (3, 200, 1), (64, 1000, 5), (4096, 4096, 64)]

PLANTED = [
    ("the last count is not looked at", SEARCH, "& 4294967295 != __ld(p - 8) & __COUNT { return to - from }", "& 4294967295 == 4294967295 { return to - from }"),
    ("one reference too few is enough", SEARCH, "& 4294967295 != __ld(p - 8) & __COUNT { return to - from }", "& 4294967295 < (__ld(p - 8) & __COUNT) - 1 { return to - from }"),
    ("only the first object is looked at", SEARCH, "	for k in from..to {\n		p := __ld(list + k * 8)\n		if __ld(__cyc_entry", "	for k in from..from + 1 {\n		p := __ld(list + k * 8)\n		if __ld(__cyc_entry"),
    ("the way is not written down between turns", SEARCH, "> __ld(s + __CS_NOTED) { __cyc_note(s) }", "< 0 { __cyc_note(s) }"),
    ("references inside are let go when it is freed", SEARCH, "__cyc_empty(s, p, c)", "__cyc_empty(s, p, 0)"),
    ("a block on a list is given back", SEARCH, "		if __ld(__cyc_entry(s, p)) & __CY_LISTED == 0 { __cyc_forget(p) }\n", "		__cyc_forget(p)\n"),
    ("a lost reference during a search is forgotten", FIRST, "	if w & (__CY_DONE | __CY_LISTED) == 0 {\n		__cyc_push(s + __CS_LIST, p)", "	if w & (__CY_DONE | __CY_LISTED) == 0 {\n		__cyc_push(s + __CS_LIST, p)\n		__st(s + __CS_LIST + 8, __ld(s + __CS_LIST + 8) - 1)"),
    ("a suspect met on the way is dropped", SEARCH, "if w & __CY_TOUCHED != 0 && !__cyc_dead(p) {", "if w & __CY_TOUCHED != 0 && __cyc_dead(p) {"),
    ("an object that leads to itself is no cycle", SEARCH, "if w & __CW_SELF != 0 || __cyc_part", "if __cyc_part"),
    ("the elements of maps are not seen", FIRST, "if t == 2 && __ld(p + 56) != 0 { return __ld(p + 64) }", "if t == 9 { return 0 }"),
    ("dead objects keep what they had", FIRST, "				if mask & 1 == 1 { __cyc_drop(s, __ld(g), c) }\n", ""),
]


def variant(base, name, pace, plant=None):
    std = os.path.join(base, name)
    shutil.copytree(os.path.join(ROOT, "std"), std)

    def edit(file, old, new, places=1):
        path = os.path.join(std, file)
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
        if text.count(old) != places:
            sys.exit(f"{file} has {text.count(old)} places with: {old}")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text.replace(old, new))

    suspects, step, between = pace
    edit(FIRST, "fn __cyc_suspects() int {\n\treturn 4096\n", f"fn __cyc_suspects() int {{\n\treturn {suspects}\n")
    edit(SEARCH, "const __STEP = 4096\n", f"const __STEP = {step}\n")
    edit(SEARCH, "__ld(s + __CS_LIST + 8) + 64)", f"__ld(s + __CS_LIST + 8) + {between})", 2)
    # Searches that found little wait no longer here.
    edit(SEARCH, "rare = min(__ld(s + __CS_RARE) * 2, 16)", "rare = 1")
    edit(SEARCH, "max(__cyc_suspects(), seen) * rare", "__cyc_suspects()")
    if plant:
        edit(*plant)
    return std


def run(a, std, seed, runs, steps):
    env = dict(os.environ, LYCHEE_STD=std, CYCLES_SEED=str(seed), CYCLES_RUNS=str(runs), CYCLES_STEPS=str(steps), LYCHEE_HOST="127.0.0.1")
    if a.check:
        env["LYCHEE_INTERP"] = "check"
    try:
        r = subprocess.run([a.lychee, "test", *a.option, TEST], capture_output=True, text=True, env=env, timeout=a.timeout)
    except subprocess.TimeoutExpired:
        return "takes too long"
    if r.returncode == 0 and "leaked" not in r.stdout and " 0 failed" in r.stdout:
        return ""
    return (r.stdout + r.stderr).strip() or f"exit code {r.returncode}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=int, default=30, help="graphs for each pace")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--steps", type=int, default=4000)
    p.add_argument("--planted", action="store_true")
    p.add_argument("--check", action="store_true")
    p.add_argument("--timeout", type=int, default=400)
    p.add_argument("--option", action="append", default=[])
    p.add_argument("--lychee", default=LYCHEE)
    a = p.parse_args()
    a.lychee = os.path.abspath(a.lychee)
    bad = 0
    with tempfile.TemporaryDirectory() as base:
        if a.planted:
            for k, (what, *plant) in enumerate(PLANTED):
                found = ""
                for n, pace in enumerate(PACES[:4]):
                    std = variant(base, f"p{k}_{n}", pace, plant)
                    found = run(a, std, a.seed, a.runs, a.steps)
                    if found:
                        break
                print(f"{what}: {'found, ' + found.splitlines()[0][:100] if found else 'NOT FOUND'}", flush=True)
                bad += not found
        else:
            for n, pace in enumerate(PACES):
                out = run(a, variant(base, f"s{n}", pace), a.seed, a.runs, a.steps)
                print(f"suspects {pace[0]}, step {pace[1]}, between {pace[2]}: {out or f'{a.runs} graphs of {a.steps} steps'}", flush=True)
                bad += bool(out)
    print("faults:", bad)
    sys.exit(1 if bad else 0)


main()
