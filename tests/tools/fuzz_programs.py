"""Whole random programs (programs_gen.py), each run in every way there is: all must print the same.

    python tests/tools/fuzz_programs.py                    100 programs
    python tests/tools/fuzz_programs.py --seconds 120      as many as fit
    python tests/tools/fuzz_programs.py --seed 7 --programs 1 --keep    that one again, and its files stay
    python tests/tools/fuzz_programs.py --plant [TEXT]     breaks a copy of the compiler or the library
                                                           in one way after another, and says how
                                                           many programs it takes to notice

A program is native code first. Then the same with every pass of the optimizer off, with one of them
off, built as `lychee run` builds it, for WebAssembly in node, and on Linux in the checking
interpreter and for ARM64 in the simulator. Programs without threads, every second one, run on both
chips in the simulator too. --ways names some of them. The seed of a program is a number that is
printed when it fails, and each program follows from its seed alone.

A program that fails is made small before it is reported: parts go away, or a plain value takes their
place, as long as it still fails in the same way. The small one is in target/fuzz_programs/SEED/.
"""
import argparse
import hashlib
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

import chip
import programs_gen as gen
import wasm
from wasm import LYCHEE, ROOT

PASSES = "consts copies dce rc inline strength addr peep early ranges reuse guards select thread sums vectors floats borrow parts fields".split()
LINUX = sys.platform.startswith("linux")
WAYS = ["off", "pass", "run", "wasm", "esp32c3", "esp32s3"] + (["interp", "arm"] if LINUX else [])
# Seconds: a simulator takes long for what is quick on the processor.
# Seconds for each program and one try only: where many of them have no end.
HASTE = 0
# Of all that native programs printed: the same on Windows and on Linux.
DIGEST = hashlib.sha256()
LIMIT = {"native": 20, "off": 30, "pass": 20, "run": 20}


class Program:
    def __init__(self, seed):
        self.seed, self.threads = seed, seed % 2 == 0
        self.gen = gen.Gen(random.Random(seed), self.threads)
        self.gen.program()
        self.one = random.Random(seed).choice(PASSES)

    def write(self, d):
        for name, text in gen.sources(self.gen).items():
            path = os.path.join(d, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)

    def ways(self, wanted):
        return [w for w in wanted if not (self.threads and w.startswith("esp32"))]


def start(cmd, d, env, limit):
    """Exit code and output, both streams as one text. A time that ran out twice, the second time
    a longer one because the machine may have been busy, is the code "time"."""
    for seconds in [HASTE] if HASTE else [limit, 3 * limit]:
        try:
            r = subprocess.run(cmd, cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, timeout=seconds)
            break
        except subprocess.TimeoutExpired:
            pass
    else:
        return "time", ""
    return r.returncode, r.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def go(way, lychee, d, one):
    env = {**(chip.ENV if way.startswith("esp32") else wasm.ENV), "LYCHEE_OPT": {"off": "0", "pass": one}.get(way, "")}
    limit = LIMIT.get(way, 60)
    if way in ("wasm", "arm"):
        out = os.path.join(d, "p.wasm" if way == "wasm" else "p.out")
        code, text = start([lychee, "test", "--target", "wasm" if way == "wasm" else "linux-arm64", "main.lych"], d, {**env, "LYCHEE_EXE": out}, limit)
        if code:
            return code, text
        if way == "arm":
            os.chmod(out, 0o755)
            import arm
            return start([*arm.simulator(), out], d, env, limit)
        return start(wasm.command(out), d, env, limit)
    if way == "interp":
        env["LYCHEE_INTERP"] = "check"
    if way == "run":
        return start([lychee, "run", "main.lych"], d, env, limit)
    return start([lychee, "test"] + (["--target", way] if way.startswith("esp32") else []) + ["main.lych"], d, env, limit)


def fault(way, got, want):
    """What is wrong with what a way printed, or "". Two programs with the same fault say the same."""
    code, text = got
    if code == "time":
        return f"{way}: does not end"
    m = re.search(r"^\S*:\d+:\d+ (E\d+ .*)", text, re.M)
    if code and m:
        return f"{way}: does not compile: " + re.sub(r"'[^']*'|\d+", "_", m.group(1))[:60]
    m = re.search(r"^trap: ([^\n]*)", text, re.M)
    if code and m:
        return f"{way}: trap: " + re.sub(r"'[^']*'|\d+| in \S+", "_", m.group(1))[:60]
    if code:
        return f"{way}: exit code {code}"
    if re.search(r"^WRONG", text, re.M):
        return f"{way}: is wrong by its own account"
    if re.search(r"leaked", text):
        return f"{way}: leaks"
    return "" if want is None or body(got) == body(want) else f"{way}: prints something else"


def body(got):
    return re.sub(r"^tests: .*\n?", "", got[1], flags=re.M)


def check(prog, lychee, d, ways):
    """The first fault of a program as (way, fault, output, native output), or None; and what it printed."""
    want = go("native", lychee, d, prog.one)
    f = fault("native", want, None)
    if f:
        return ("native", f, want, want), ""
    for w in ways:
        got = go(w, lychee, d, prog.one)
        f = fault(w, got, want)
        if f:
            return (w, f, got, want), ""
    return None, body(want)


# ---- making it small ----

def lists(sts):
    """Every list of statements, the outer ones first."""
    yield sts
    for s in sts:
        for _, inner in s.blocks or []:
            yield from lists(inner)


def heads(prog):
    """Every list of parts of a statement, the parts of values in it too."""
    def values(parts):
        yield parts
        for p in parts:
            if not isinstance(p, str):
                yield from values(p.parts)
    for l in every(prog):
        for s in l:
            for parts in [s.parts] if s.blocks is None else [h for h, _ in s.blocks]:
                yield from values(parts)


def every(prog):
    for sts in [prog.gen.cases] + [prog.gen.files[k] for k in ("main", "right", "left", "kit")]:
        yield from lists(sts)


def edits(prog):
    """Ways to make it smaller, as (do, undo). What was found stays valid as long as nothing changes."""
    def cut(l, a, b):
        old = l[a:b]
        return lambda: l.__delitem__(slice(a, b)), lambda: l.__setitem__(slice(a, a), old)

    def swap(l, i, new):
        old = l[i]
        return lambda: l.__setitem__(i, new), lambda: l.__setitem__(i, old)

    def spread(l, i, new):
        old = l[i]
        return lambda: l.__setitem__(slice(i, i + 1), new), lambda: l.__setitem__(slice(i, i + len(new)), [old])

    size = 64
    while size:
        for l in list(every(prog)):
            if size == 1 or len(l) >= size:
                for a in range(len(l) - 1 - (len(l) - 1) % size, -1, -size):
                    yield lambda l=l, a=a, size=size: cut(l, a, a + size) if a < len(l) else None
        size //= 2
    for l in list(every(prog)):
        for s in list(l):
            if s.blocks:
                for k in range(len(s.blocks) - 1, 0, -1):
                    yield lambda s=s, k=k: cut(s.blocks, k, k + 1) if k < len(s.blocks) else None
                yield lambda l=l, s=s: spread(l, l.index(s), list(s.blocks[0][1])) if s in l and s.blocks[0][1] else None
    for parts in list(heads(prog)):
        for i, p in enumerate(parts):
            if isinstance(p, str):
                continue
            if gen.text_of(p.parts) != p.zero:
                yield lambda parts=parts, i=i, p=p: swap(parts, i, gen.X(p.t, [p.zero], p.zero)) if parts[i] is p else None
            for q in p.parts:
                if not isinstance(q, str) and q.t == p.t:
                    yield lambda parts=parts, i=i, p=p, q=q: swap(parts, i, q) if parts[i] is p else None


def shrink(prog, lychee, d, way, what, seconds):
    """Makes a program small that fails with `what` when it runs in one way."""
    global HASTE
    HASTE = 5 if "not end" in what else 0
    end = time.time() + seconds
    ways = [] if way == "native" else [way]
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    smaller = True
    while smaller and time.time() < end:
        smaller = False
        for edit in edits(prog):
            if time.time() > end:
                break
            pair = edit()
            if not pair:
                continue
            pair[0]()
            prog.write(d)
            got, _ = check(prog, lychee, d, ways)
            if got and got[1] == what:
                smaller = True
            else:
                pair[1]()
    prog.write(d)
    small, _ = check(prog, lychee, d, ways)
    HASTE = 0
    return small


def difference(got, want):
    x, y = body(want).split("\n"), body(got).split("\n")
    k = next((k for k, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
    return f"line {k + 1}\n  native: {' | '.join(x[k:k + 2])[:300]}\n  here:   {' | '.join(y[k:k + 2])[:300]}"


def report(prog, lychee, bad, seconds):
    keep = os.path.join(ROOT, "target", "fuzz_programs", str(prog.seed))
    way, what, got, want = bad
    print(f"seed {prog.seed}  {what}" + (f" (without {prog.one})" if way == "pass" else ""), flush=True)
    small = shrink(prog, lychee, keep, way, what, seconds)
    if small:
        way, what, got, want = small
    lines = [l for t in gen.sources(prog.gen).values() for l in t.split("\n") if l.strip()]
    print(f"  {len(lines)} lines in {keep}")
    print("  " + (difference(got, want) if what.endswith("something else") else got[1].strip()[-700:]).replace("\n", "\n  "), flush=True)


def fuzz(a, lychee, seeds, ways, quiet=False):
    """Runs programs until one fails (or all, with --all). Returns how many ran and the seeds that failed."""
    end = time.time() + a.seconds if a.seconds else None
    ran, failed, per = 0, [], dict.fromkeys(ways, 0)
    for seed in seeds:
        if end and time.time() > end:
            break
        prog = Program(seed)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            prog.write(d)
            use = prog.ways(ways)
            bad, want = check(prog, lychee, d, use)
        ran += 1
        if not bad:
            DIGEST.update(want.encode())
        for w in use:
            per[w] += 1
        if ran % 1000 == 0 and not quiet:
            print(f"{ran} programs, {len(failed)} failed", flush=True)
        if bad:
            failed.append((seed, bad[1]))
            if not quiet:
                report(prog, lychee, bad, a.shrink)
            if not a.all:
                break
    return ran, failed, per


# ---- planted errors ----

# (what, file, old text, new text). The first five happened: two things met that no test had together.
PLANTS = [
    ("the words of the ESP32-C3 come from anywhere", "compiler/load/target.lych", "un8 words_anywhere xadd", "un8 xadd"),
    ("the threads of WebAssembly replace a function of the heap", "compiler/wasm/waits.lych", "load.names(load.TG_THREADS) {", 'load.names(load.TG_THREADS + " block") {'),
    ("Windows: what the processor has is read from the globals of the thread", "compiler/x64/arith.lych", "native.data_ref(a, rip(a, 0x8B, S1), native.ZEROS + 8 * cpu)", "tls(e, 0x8B, S1, cpu)"),
    ("variants that two packages share are written to JSON by their inner name", "compiler/check/json.lych", "\t\tfor k, u in variants {\n\t\t\tv := written(u)\n", "\t\tfor k, v in variants {\n"),
    ("a quote inside a text inside a text ends it", "compiler/syntax/lexer.lych", "if c == '\\\\' && lx.i < n {\n\t\t\t\tbump(lx)\n\t\t\t} else if c == '$'", "if c == '$'"),
    ("a further variant of an arm gives its values by their places", "compiler/lower/stmt.lych", "lw_values(l, tmp, x.binds, x.slots)", "lw_values(l, tmp, arm.binds, arm.slots)"),
    ("a further variant of an arm does not count its values", "compiler/lower/stmt.lych", "if lw_holds(l, slot) { retain(", "if lw_holds(l, slot) && binds == [name] { retain("),
    ("a retain and a release cancel out over a call", "compiler/opt/rc.lych", "op == ir.IR_RELEASE || op == ir.IR_CALL || op == ir.IR_STOREG", "op == ir.IR_RELEASE || op == ir.IR_STOREG"),
    ("what is known of a field outlives a write to it", "compiler/opt/reuse.lych", "\t\t\t\t\tunfield(known, i.y)\n", "\t\t\t\t\tif i.y < 0 { unfield(known, i.y) }\n"),
    ("what is known outlives a call", "compiler/opt/reuse.lych", "\t\t\t\tcut(known, 0)\n\t\t\t} else {\n\t\t\t\tstale", "\t\t\t\tpast_call(known)\n\t\t\t} else {\n\t\t\t\tstale"),
    ("the last use of a local counts as sure inside a loop", "compiler/lower/borrow.lych", "w.maybe == 0 && home + 1 == len(w.path)", "w.maybe == 0"),
    ("the last use of a local counts as sure after ||", "compiler/lower/borrow.lych", 'if op == "&&" || op == "||" { maybe(w, b) } else { bw_expr(w, b) }', "bw_expr(w, b)"),
    ("a value that the block of a catch assigns to is read after it", "compiler/lower/keep.lych", "return s >= 0 && l.assigned[s] && tree.changes(after, s)", "return false"),
    ("a way past a test takes the wrong side", "compiler/opt/thread.lych", "if (last.sub == ir.CC_NE) == (last.x == b) { return 1 }", "if last.x == b { return 1 }"),
    ("a list that grows by a reference does not count it", "std/prelude_lists.lych", "\t__inc(v)\n\t__st(__ld(xs + 16) + n * 8, v)", "\t__st(__ld(xs + 16) + n * 8, v)"),
    ("what a list lets go of when it removes stays counted", "std/prelude_lists.lych", "\t__st(xs, n - 1)\n\t__dec(old)\n", "\t__st(xs, n - 1)\n"),
    ("constants: a list that a function changes is the one of all uses", "compiler/lower/tables.lych", "\treturn r[k]\n", "\treturn true\n"),
    ("constants: the lists inside one are changed in a loop over it", "compiler/lower/tables.lych", "if _fixed(w.cx, w.slots[slots[1]]) || w.keep[slots[1]] { _read(w, list) }", "_read(w, list)"),
    ("a map that squeezes out its holes loses the last entry", "std/prelude_maps.lych", "if e != 0 { __st(to + (e & 4294967295) * 8 - 8, 1) }", "if e != 0 && (e & 4294967295 < used || used < 8) { __st(to + (e & 4294967295) * 8 - 8, 1) }"),
    ("a value taken out of a message is not let go", "std/prelude_copies.lych", "if vr == 1 { __dec(val) }", ""),
    ("a closed channel answers before it is empty", "std/prelude_channels.lych", "\twhile __ld(core + 24) == 0 {\n\t\tif __ld(core + 40) != 0 {\n\t\t\t__os_unlock(core)\n\t\t\tfail \"channel closed\"\n\t\t}\n\t\t__chan_wait(core, core + 8, core + 48, -1)", "\twhile __ld(core + 24) == 0 || __ld(core + 40) != 0 {\n\t\tif __ld(core + 40) != 0 {\n\t\t\t__os_unlock(core)\n\t\t\tfail \"channel closed\"\n\t\t}\n\t\t__chan_wait(core, core + 8, core + 48, -1)"),
    ("select does not see that a channel was closed", "std/prelude_channels.lych", "\t\t\tif __ld(core + 24) != 0 || __ld(core + 40) != 0 {\n\t\t\t\tgot = i", "\t\t\tif __ld(core + 24) != 0 {\n\t\t\t\tgot = i"),
    ("max of floats gives the other operand for nan and for two zeros", "compiler/opt/select.lych", "sub: ir.IB_FMAX, d: yi.d, a: q, b: p})", "sub: ir.IB_FMAX, d: yi.d, a: p, b: q})"),
    ("WebAssembly: a function that waits forgets one register in seven", "compiler/wasm/waits.lych", "& 1 == 1 { append(saved, v) }", "& 1 == 1 && v % 7 != 3 { append(saved, v) }"),
    ("WebAssembly: a load moves past a call or a release", "compiler/wasm/func.lych", "op == ir.IR_SYSCALL { return 7 }", "op == ir.IR_SYSCALL { return 0 }"),
    ("WebAssembly: a loop loses a value that it writes in some turns only", "compiler/wasm/loops.lych", "(read[v] || written[v])", "read[v]"),
    ("ESP32-C3: a value that lives across a call gets a register that calls change", "compiler/riscv/alloc.lych", "permitted = callee_mask", "permitted = all"),
    ("both chips: the estimate of a long division is not corrected", "std/os_chip_math.lych", "if (n - q * d) ^ low >= d ^ low { q += 1 }", ""),
    ("both chips: a half of rounding goes up instead of to even", "std/os_chip_float.lych", "if low == 0x200 { sig = sig & -2 }", ""),
    ("both chips: copies are followed after the original changed", "compiler/riscv/flow.lych", "if from[m] == x { from[m] = -1 }", ""),
    ("ESP32-S3: moves in a circle lose a value", "compiler/xtensa/emit.lych", "xt_mov(e, S1, src[0])", ""),
    ("ESP32-S3: a carry is compared after its target was written", "compiler/xtensa/emit.lych", "if d != x && (konst || d != y) {", "if d != x {"),
]
# These are seen on Linux only.
PLANTS_ARM = [
    ("if v := m[k]: the value is read when the map is gone", "compiler/lower/stmt.lych", "\t\t\t\t\tif lends(l, args) {", "\t\t\t\t\tif lends(l, []) {"),
    ("ARM64: the ninth argument is read one word away", "compiler/arm64/func.lych", "from := e.frame + 8 * (k - 8)", "from := e.frame + 8 * (k - 7)"),
    ("ARM64: a value over a call is in a register that calls change", "compiler/arm64/asm.lych", "if i.op == ir.IR_CALL { return AR_CALLER_SAVED }", "if i.op == ir.IR_CALL { return 255 }"),
    ("ARM64: moves in a circle lose a value", "compiler/arm64/emit.lych", "{ e.from_val[j] = AR_S1 }", "{ e.from_val[j] = AR_S0 }"),
    ("ARM64: a remainder is taken with the operands turned around", "compiler/arm64/inst.lych", "msub(a, rd, AR_LR, m, n)", "msub(a, rd, AR_LR, n, n)"),
]


def plant(a, ways):
    base = os.path.join(ROOT, "target", "plant-programs-" + sys.platform)
    global HASTE
    HASTE = 30
    missed = 0
    for what, file, old, new in [("nothing", "SPEC.md", "", "")] + PLANTS + (PLANTS_ARM if LINUX else []):
        # On Linux the threads of std/linalg have the globals of the one that started them.
        if file != "SPEC.md" and (a.plant not in what or (LINUX and what.startswith("Windows"))):
            continue
        shutil.rmtree(base, ignore_errors=True)
        for d in ("compiler", "std", "templates"):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(base, d))
        os.makedirs(os.path.join(base, "docs"))
        for f in ("VERSION", "SPEC.md", "docs/REFERENCE.md"):
            shutil.copy(os.path.join(ROOT, f), os.path.join(base, f))
        path = os.path.join(base, file)
        with open(path, encoding="utf-8") as f:
            src = f.read()
        if old and src.count(old) != 1:
            sys.exit(f"--plant: {file} does not have this text once: {old}")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(src.replace(old, new) if old else src)
        exe = wasm.lyc(f"target/plant-programs-{sys.platform}/compiler", os.path.join(base, "lyc" + wasm.EXE))
        ran, failed, _ = fuzz(a, exe, range(a.seed, a.seed + (a.programs if old else min(a.programs, 60))), ways, quiet=True)
        if file == "SPEC.md":
            if failed:
                sys.exit(f"without any error, this fails: {failed}")
            continue
        missed += not failed
        print(f"found after {ran:4}" if failed else f"MISSED in {ran:5}", f" {what}" + (f"  ({failed[0][1]})" if failed else ""), flush=True)
    shutil.rmtree(base, ignore_errors=True)
    sys.exit(1 if missed else 0)


def main():
    sys.stdout.reconfigure(errors="backslashreplace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30), help="of the first program; the others follow")
    ap.add_argument("--programs", type=int)
    ap.add_argument("--seconds", type=int, help="start no program after that many")
    ap.add_argument("--ways", default="", help="some of " + " ".join(WAYS))
    ap.add_argument("--all", action="store_true", help="go on after a program that fails")
    ap.add_argument("--shrink", type=int, default=120, metavar="SECONDS", help="how long to make a program small")
    ap.add_argument("--keep", action="store_true", help="leave the last program in target/fuzz_programs/last")
    ap.add_argument("--lychee", default=os.environ.get("LYC") or LYCHEE, help="path of the compiler")
    ap.add_argument("--plant", nargs="?", const="", metavar="TEXT")
    a = ap.parse_args()
    ways = a.ways.split() or WAYS
    if a.programs is None:
        a.programs = 10 ** 9 if a.seconds else 300 if a.plant is not None else 100
    if a.plant is not None:
        plant(a, ways)
    print("seed", a.seed, flush=True)
    ran, failed, per = fuzz(a, os.path.abspath(a.lychee), range(a.seed, a.seed + a.programs), ways)
    if a.keep:
        Program(a.seed + ran - 1).write(os.path.join(ROOT, "target", "fuzz_programs", "last"))
    if failed:
        sys.exit(f"{len(failed)} of {ran} programs fail: {', '.join(str(s) for s, _ in failed)}")
    print(f"{ran} programs print the same natively and otherwise ({', '.join(f'{w} {n}' for w, n in per.items())}), and nothing leaks; output {DIGEST.hexdigest()[:12]}")


if __name__ == "__main__":
    main()
