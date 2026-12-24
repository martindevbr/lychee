"""Random graphs of objects, built and cut, beside a model: nothing in use is freed, no cycle is left.

    python tests/tools/fuzz_cycles.py [--runs N] [--seed N] [--steps N] [--planted] [--lychee PATH]
                                      [--check] [--option=...]

tests/cycles_random.lych does one graph after the other and knows which objects must be in use
(std/prelude_cycles*.lych frees the others). As it is, a search begins when the heap has grown by
some MB. Here it is built with copies of std/ in which one follows the other, with steps of one or a
few references, and in which the program stops for them at many more places: wherever it makes an
object, a list, a map, a channel or a text, or appends one. Beside the graph it makes and drops values
of types that are in no cycle, in blocks of all sizes: they get blocks whose addresses the search
has. So the graph changes between any two steps. It runs as a test: freed memory is overwritten, and
lost objects are counted. tests/cycles.lych runs as well, with its larger structures. --std tests
another library, for example one from before a repair.

--errors lets steps end with a runtime error somewhere in the middle, caught as in a server: what the
step had made may stay, and the searches after it have to find the rest. Not in step 5, which frees: no
error can come there but a fault. There is an error
for each 1500 operations or so, and less than a quarter may be lost. Without __cyc_caught it crashes.

--faults breaks off ordinary freeing, as a stack overflow does: each time that the last reference to
something goes away, __free runs under a recover point, and once in each graph, at one of the calls that
it makes, it ends with a fault. The graphs run on threads of their own, each with its heap. What was
being freed stays behind, broken, and no search may ever look at it, although each graph goes on for
thousands of steps with a search due at each. To see that the test would notice, --planted --faults runs it
with a library that searches on.

--check runs it in the checking mode of the interpreter (LYCHEE_INTERP=check, on Linux), where each
access to a freed block stops the program. A search is done in one go there, since it looks at blocks
that may be free by now, which that mode does not allow. --planted puts errors into the library, one
at a time, and wants each to be found.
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
LIBRARY = os.path.join(ROOT, "std")
PLAIN = os.path.join(ROOT, "tests", "cycles.lych")
LARGE = os.path.join(ROOT, "tests", "large.lych")
SEARCH = "prelude_cycles_search.lych"
GROUPS = "prelude_cycles_groups.lych"
OBJECTS = "prelude_cycles_objects.lych"
FIRST = "prelude_cycles.lych"

# References in a step; whether the cheap test may end a search early; whether there are searches, or
# only a few objects are looked at each time (__cyc_try).
PACES = [(1, False, True), (3, False, True), (7, True, True), (40, False, True), (200, True, True), (1000, False, True), (1 << 40, False, True), (1 << 40, False, False)]

FINAL = "& __CY_COUNT != __ld(p - 8) & 4294967295 { return (to - from) * 2 }"
PLANTED = [
    ("the last count is not looked at", SEARCH, FINAL, "& __CY_COUNT == 4294967295 { return 1 }"),
    ("one reference too few is enough", SEARCH, FINAL, "& __CY_COUNT < (__ld(p - 8) & 4294967295) - 1 { return 1 }"),
    ("only the first object is looked at", SEARCH, "\tfor k in from..to {\n\t\tp := __ld(list + k * 8)\n\t\tif __ld(__cyc_entry", "\tfor k in from..from + 1 {\n\t\tp := __ld(list + k * 8)\n\t\tif __ld(__cyc_entry"),
    ("references inside are let go when it is freed", SEARCH, "\t\tif __cyc_group(s, q) == c { return }\n", ""),
    ("an object that leads to itself is no cycle", SEARCH, "if w & __CW_SELF == 0 && !__cyc_part_of(s, m) {", "if !__cyc_part_of(s, m) {"),
    ("the elements of maps are not seen", FIRST, "if t == 2 && __ld(p + 56) != 0 { return __ld(p + 64) }", "if t == 9 { return 0 }"),
    ("lists are not gone through", SEARCH, "if (g >> 32) & 16777215 < 4 { __cyc_push(s + __CS_LISTS, q) }", ""),
    ("everything counts as in use", SEARCH, "\tif w & __CY_USED != 0 || (w != 0 && w & __CY_COUNT == __ld(p - 8) & 4294967295) { return }\n", "\tif w & __CY_USED != 0 { return }\n"),
    ("what is freed keeps what it had", SEARCH, "\t\t\t\tif mask & 1 == 1 { __cyc_drop(s, __ld(g), c) }\n", ""),
    ("a few objects: one more reference is overlooked", SEARCH, "if c < 0 || c == __ld(x - 8) & 4294967295 { continue }", "if c < 0 || c >= (__ld(x - 8) & 4294967295) - 1 { continue }"),
    ("a type that is in no cycle is not told apart", FIRST, "\tif d == 0 { return 0 }\n\tif __ld(at) == 3 {", "\tif __ld(at) == 3 {"),
    ("a free block counts as an object", FIRST, "\tif h & 4294967295 == 0 { return 0 }\n\tt := (h >> 32) & 16777215\n\tif t < 4 {", "\tt := (h >> 32) & 16777215\n\tif t < 4 {"),
    ("the keys of a map are left behind", GROUPS, "\t\tif __ld(p + 48) == 1 { __free_items(__ld(p + 8), __ld(p + 64)) }\n", ""),
    ("the keys of a map are let go twice", GROUPS, "\t\tif __ld(p + 48) == 1 { __free_items(__ld(p + 8), __ld(p + 64)) }\n", "\t\tif __ld(p + 48) == 1 { __free_items(__ld(p + 8), __ld(p + 64)) }\n" * 2),
    ("large blocks go back while a search lasts", "prelude_large.lych", " || __cyc_lasts() {", " {"),
    ("pages are cut anew while a search lasts", "prelude_heap.lych", " && !__cyc_lasts() {", " {"),
]


ERRORS = False
FAULTS = False
FAILS = '''
fn __fuzz_work(n int) int {
	__cyc_work(__cyc_state(), n)
	return 0
}

fn __fuzz_due(n int) int {
	__cyc_due(__cyc_state())
	return 0
}

// 1 while a page goes on its list. A search would find old entries for one that is not there; and no error
// but a fault can come between the two.
global __fuzz_off int

fn __fuzz_error() {
	if __fuzz_off == 0 && __grec != 0 && __ld(__cyc_state() + __CS_STEP) != 5 && __cyc_random(__cyc_state(), 1500) == 0 { __trap("planted", "") }
}
'''
FAULT = '''
global __fuzz_in int
global __fuzz_left int
// 1 where the fault may come while a search frees something, in one graph of four.
global __fuzz_steps_too int
// Whether the object that __free_parts takes apart has a count, as all have after the first: afterwards
// it looks like a live one, so most faults come there.
global __fuzz_looks bool

// The outermost of the calls that free something.
fn __free(p int) {
	if __fuzz_in != 0 || __ld(__cyc_start() + __CS_BUSY) == 1 {
		__fuzz_free(p)
		return
	}
	if __fuzz_left == 0 {
		__fuzz_left = 1 + __cyc_random(__cyc_start(), 30000)
		__fuzz_steps_too = int(__cyc_random(__cyc_start(), 4) == 0)
	}
	__fuzz_in = 1
	__try(__fuzz_freed, p)
	__fuzz_in = 0
}

// A step of a search, which frees as well.
fn __fuzz_step(units int) int {
	__cyc_work(__cyc_state(), units)
	return 0
}

fn __fuzz_steps(units int) {
	__fuzz_in = __fuzz_steps_too
	__try(__fuzz_step, units)
	__fuzz_in = 0
}

fn __fuzz_freed(p int) int {
	__fuzz_free(p)
	return 0
}

fn __fuzz_fault() {
	if __fuzz_in == 0 || __grec == 0 || __fuzz_left <= 0 { return }
	__fuzz_left -= 1
	if __fuzz_looks { __fuzz_left = max(__fuzz_left - 200, 0) }
	if __fuzz_left == 0 {
		__fuzz_left = -1
		__fault("planted fault", __sp(), __pc())
	}
}
'''
FREEING = [("prelude.lych", "__free_more(p int, t int)"), ("prelude.lych", "__free_held(p int, t int)"), ("prelude.lych", "__free_holder(p int, t int)"), ("prelude.lych", "__free_items(buf int, n int)"),
           ("prelude.lych", "__free_parts(p int, t int)"), ("prelude_heap.lych", "__page_give(b int, c int)"), ("prelude_heap.lych", "__many_end()"), ("prelude_heap.lych", "__release(p int)"), ("prelude_heap.lych", "__rawfree(p int)")]
BLOCK = '''
// Not an error that a recover point could catch.
fn __fuzz_stop(what str) {
	__eprint("trap: ${what}\\n")
	__os_exit(9)
}

// What a live object refers to is a live object.
fn __fuzz_whole(q int) int {
	if q != 0 && __ldb(q - 1) != 0 && __ld(q - 8) & 4294967295 == 0 { __fuzz_stop("a live object refers to a free block") }
	return q
}

fn __fuzz_block(p int) {
	page := p & -__PAGE
	list := __ld(__cyc_start() + __CS_PAGES)
	known := p & 7 == 0 && any_page(list, __ld(__cyc_start() + __CS_PAGES + 8), page)
	if !known { return }
	b := page + 128
	while b < __cyc_page_end(page) {
		if b == p - 8 { return }
		b += __class_size((__ld(b) >> 56) & 255)
	}
	__fuzz_stop("a search has an address inside of a block")
}

fn __fuzz_entry(e int) int {
	b := __ld(__cyc_start() + __CS_ROOM)
	while b != 0 {
		if e >= b + 8 && e < b + 8 + __cyc_parts() { return e }
		b = __ld(b)
	}
	__fuzz_stop("a search takes something else for an entry")
	return 0
}

fn any_page(list int, n int, page int) bool {
	for k in 0..n {
		if __ld(list + k * 8) == page { return true }
	}
	return false
}
'''.replace("any_page", "__fuzz_page")


def variant(base, name, pace, plant=None):
    std = os.path.join(base, name)
    shutil.copytree(LIBRARY, std)

    def edit(file, old, new, places=1):
        path = os.path.join(std, file)
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
        other = {SEARCH: GROUPS, FIRST: OBJECTS}.get(file)
        if other and old not in text:
            return edit(other, old, new, places)
        if text.count(old) != places:
            sys.exit(f"{file} has {text.count(old)} places with: {old}")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text.replace(old, new))

    step, early, whole = pace
    edit(FIRST, "\t\tunits := max(given - __ld(s + __CS_SEEN), 1024) >> (1 - __ld(s + __CS_SIGN))\n", f"\t\tunits := {step}\n")
    # With small steps object by object, and what is not one takes no time: the heap is mostly the model.
    if step < 100:
        edit(SEARCH, "if __heap_object(at) == -2 && at <", "if __heap_object(at) == -3 && at <", 2)
        edit(SEARCH, "\t\tn -= 4\n\t\tif p == -1 { continue }\n", "\t\tif p == -1 { continue }\n\t\tn -= 1\n")
        edit(SEARCH, "\t\tn -= 4\n\t\tif p != -1 { __cyc_look(s, p) }\n", "\t\tif p != -1 {\n\t\t\tn -= 1\n\t\t\t__cyc_look(s, p)\n\t\t}\n")
        edit(SEARCH, "\t\t\t\tn -= 15\n", "\t\t\t\tn += 1\n")
    # An address that a search kept from one turn to the next must be that of a block.
    edit(SEARCH, "\ttop := __ld(way + 8)\n", "\ttop := __ld(way + 8)\n\t__fuzz_block(__ld(__ld(way) + top * 8 - 8))\n")
    edit(SEARCH, "\t\t\tp = __ld(__ld(s + __CS_LISTS) + k * 8)\n", "\t\t\tp = __ld(__ld(s + __CS_LISTS) + k * 8)\n\t\t\t__fuzz_block(p)\n")
    # The rule above __cyc_live.
    edit(SEARCH, "\tif q == 0 || __ldb(q - 1) == 0 { return }\n\te := __cyc_make", "\tif __fuzz_whole(q) == 0 || __ldb(q - 1) == 0 { return }\n\te := __cyc_make")
    edit(GROUPS, "\tif q == 0 || __ldb(q - 1) == 0 { return 0 }\n", "\tif __fuzz_whole(q) == 0 || __ldb(q - 1) == 0 { return 0 }\n")
    edit(GROUPS, "if q == 0 || __ldb(q - 1) == 0 { continue }", "if __fuzz_whole(q) == 0 || __ldb(q - 1) == 0 { continue }", 2)
    # Nobody looks into a free block.
    edit(OBJECTS, "fn __cyc_many(p int, d int) int {\n", "fn __cyc_many(p int, d int) int {\n\tif d != 0 && __ld(p - 8) & 4294967295 == 0 { __fuzz_stop(\"a search looks into a free block\") }\n")
    # Whatever is written to as an entry must lie among those of this search.
    edit(OBJECTS, "\t\treturn part + ((p & (__PAGE - 1)) >> 5) * 8\n", "\t\treturn __fuzz_entry(part + ((p & (__PAGE - 1)) >> 5) * 8)\n")
    edit(SEARCH, "\treturn part + ((w >> 33) & 511) * 8\n", "\treturn __fuzz_entry(part + ((w >> 33) & 511) * 8)\n")
    with open(os.path.join(std, FIRST), "a", encoding="utf-8", newline="") as f:
        f.write(BLOCK)
    # The next one is due at once.
    full = "taken" if whole else "1 << 50"
    edit(FIRST, "\trare := __ld(s + __CS_RARE)\n", f"\t__st(s + __CS_SOON, 1 << 60)\n\t__st(s + __CS_DUE, 0)\n\t__st(s + __CS_FULL, {full})\n\tif taken >= 0 {{ return }}\n\trare := __ld(s + __CS_RARE)\n")
    edit(FIRST, "fn __cyc_little() int {\n\treturn 4194304\n", "fn __cyc_little() int {\n\treturn 0\n")
    edit(FIRST, "fn __cyc_much() int {\n\treturn 67108864\n", f"fn __cyc_much() int {{\n\treturn {0 if whole else '1 << 50'}\n")
    if not whole:
        edit(FIRST, "\t\tif some < 4 {\n", "\t\tif some < 40 {\n")
        edit(FIRST, "min(taken + max(__cyc_little(), taken >> 1), __ld(s + __CS_FULL))", "0")
    if not early:
        edit(SEARCH, "\treturn unknown <= 2\n", "\treturn unknown < 0\n")
    for file, head in [("prelude_maps.lych", "fn __map_new(kind int, valref int) int {\n"), ("prelude_lists.lych", "fn __cat3(ints int, a int, b int, c int) str {\n"), ("prelude_lists.lych", "fn __putr(xs int, v int) {\n"), ("prelude_channels.lych", "fn __chan_new(cap int) int {\n"),
                       ("prelude_heap.lych", "fn __new32(head int) int {\n"), ("prelude_heap.lych", "fn __new48(head int) int {\n"), ("prelude_lists.lych", "fn __mk(n int, es int, where str, tid int) int {\n"), ("prelude_heap.lych", "fn __text_any(n int) int {\n")]:
        edit(file, head, head + "\tif __cyclic() { __cyc_start() }\n\t__cyc_point(0)\n")
    if ERRORS:
        # Each step runs under a recover point, as the handler of a server does, and now and then it ends with
        # a runtime error at any of these places.
        edit(FIRST, "\t\t__cyc_work(s, units)\n", "\t\t__try(__fuzz_work, units)\n")
        edit(FIRST, "\t\t__cyc_due(s)\n", "\t\t__try(__fuzz_due, 0)\n")
        with open(os.path.join(std, FIRST), "a", encoding="utf-8", newline="") as f:
            f.write(FAILS)
        edit(FIRST, "\t__cyc_push(s + list, b)\n", "\t__fuzz_off = 1\n\t__cyc_push(s + list, b)\n\t__fuzz_off = 0\n")
        for file, head in [(SEARCH, "fn __cyc_meet(s int, p int, q int) {\n"), (SEARCH, "fn __cyc_look(s int, p int) {\n"), (GROUPS, "fn __cyc_step(s int, p int, e int) {\n"),
                           (GROUPS, "fn __cyc_group(s int, q int) int {\n"), (OBJECTS, "fn __cyc_push(a int, v int) {\n"), (OBJECTS, "fn __cyc_part(s int, n int) int {\n"), (GROUPS, "fn __cyc_join(s int, p int, c int) {\n")]:
            edit(file, head, head + "\t__fuzz_error()\n")
    if FAULTS:
        edit(FIRST, "\t\t__cyc_work(s, units)\n\t\t__st(s + __CS_BUSY, 0)\n", "\t\t__fuzz_steps(units)\n\t\tif __ld(s + __CS_BUSY) == 1 { __st(s + __CS_BUSY, 0) }\n")
        edit("prelude.lych", "\t\tturns += 1\n", "\t\tturns += 1\n\t\t__fuzz_looks = __cyc_can(__ld(p - 8))\n")
        edit("prelude.lych", "fn __free(p int) {\n", "fn __fuzz_free(p int) {\n\t__fuzz_fault()\n")
        for file, head in FREEING:
            edit(file, f"fn {head} {{\n", f"fn {head} {{\n\t__fuzz_fault()\n")
        with open(os.path.join(std, FIRST), "a", encoding="utf-8", newline="") as f:
            f.write(FAULT)
    if plant:
        edit(*plant)
    return std


def large(pace):
    return "_large" if 100 < pace[0] < 500 else ""


def run(a, std, seed, runs, steps):
    out = once(a, std, seed, runs, steps, TEST)
    # The larger structures would take hours in the interpreter, with a whole search at every stop, or
    # with a stop at every reference.
    if out or a.check or ERRORS or FAULTS or "large" not in std:
        return out
    return once(a, std, seed, runs, steps, PLAIN) or once(a, std, seed, runs, steps, LARGE)


def once(a, std, seed, runs, steps, test):
    env = dict(os.environ, LYCHEE_STD=std, CYCLES_SEED=str(seed), CYCLES_RUNS=str(runs), CYCLES_STEPS=str(steps), LYCHEE_HOST="127.0.0.1")
    if a.check:
        env["LYCHEE_INTERP"] = "check"
    try:
        r = subprocess.run([a.lychee, "test", *a.option, test], capture_output=True, text=True, env=env, timeout=a.timeout)
    except subprocess.TimeoutExpired:
        return "takes too long"
    if ERRORS and r.returncode == 0 and " 0 failed" in r.stdout:
        lost = [l.split() for l in r.stdout.splitlines() if l.endswith("lost by errors")]
        gone, made = sum(int(l[0]) for l in lost), sum(int(l[2]) for l in lost)
        print(f"  {gone} of {made} objects lost by errors", flush=True)
        return "" if made and gone * 4 < made else f"too many: {gone} of {made}"
    # A heap that no search goes through any more keeps its cycles.
    if FAULTS and "tests: 2 passed, 0 failed" in r.stdout and "trap:" not in r.stdout + r.stderr:
        return ""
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
    p.add_argument("--errors", action="store_true", help="runtime errors in the middle of steps")
    p.add_argument("--faults", action="store_true", help="faults in the middle of ordinary freeing")
    p.add_argument("--std", help="another library than std/ here")
    a = p.parse_args()
    global LIBRARY, ERRORS, FAULTS, PLANTED
    ERRORS = a.errors
    FAULTS = a.faults
    if FAULTS:
        os.environ["CYCLES_FAULTS"] = "1"
        PLANTED = [("searches go on after a fault", FIRST, "\tif __cyclic() && real && rec != 0 { __cyc_never() }\n", "")]
    if ERRORS:
        os.environ["CYCLES_ERRORS"] = "1"
    LIBRARY = os.path.abspath(a.std or LIBRARY)
    a.lychee = os.path.abspath(a.lychee)
    bad = 0
    with tempfile.TemporaryDirectory() as base:
        if a.planted:
            # Without an error nothing may be found, or finding one says nothing.
            for n, pace in enumerate(PACES):
                out = run(a, variant(base, f"c{n}{large(pace)}", pace), a.seed, a.runs, a.steps)
                if out:
                    sys.exit(f"without an error, steps of {pace[0]}: {out}")
            print("without an error: nothing", flush=True)
            for k, (what, *plant) in enumerate(PLANTED):
                found = ""
                for n, pace in enumerate(([PACES[7], PACES[6]] if 'a few' in what else [PACES[1], PACES[3], PACES[4], PACES[5], PACES[6]])):
                    std = variant(base, f"p{k}_{n}{large(pace)}", pace, plant)
                    found = run(a, std, a.seed, a.runs, a.steps)
                    if found:
                        break
                print(f"{what}: {'found, ' + min(found.splitlines(), key=lambda l: 'trap' not in l)[:100] if found else 'NOT FOUND'}", flush=True)
                bad += not found
        else:
            for n, pace in enumerate(PACES[6:7] if a.check else PACES):
                out = run(a, variant(base, f"s{n}{large(pace)}", pace), a.seed, a.runs, a.steps)
                print(f"{f'steps of {pace[0]}' if pace[2] else 'a few objects'}{', early end' if pace[1] else ''}: {out or f'{a.runs} graphs of {a.steps} steps'}", flush=True)
                bad += bool(out)
    print("faults:", bad)
    sys.exit(1 if bad else 0)


main()
