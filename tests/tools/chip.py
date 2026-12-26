"""Programs for the ESP32-C3 and, with --target esp32s3, the ESP32-S3, run in the simulator of lyc,
against native ones. tests/tools/board.py runs the same programs on a real ESP32-S3.

    python tests/tools/chip.py                    the test suites that need no threads, files or
                                                  network, the examples of the site, the integer
                                                  edges and hello: the same output and exit code
    python tests/tools/chip.py tests/core.lych    these files only
    python tests/tools/chip.py --plant [TEXT]     breaks the generator and the system layer in
                                                  several ways, one at a time, and checks that
                                                  the tests notice
    python tests/tools/chip.py --bench            flash, RAM and instructions of small programs

The random programs of the other tools run against it with --against chip: fuzz_loops.lych,
fuzz_floats.lych and fuzz_refs.lych; CHIP_TARGET=esp32s3 makes it that chip, --against board the real one (board.py). A chip has one serial port, so standard output and errors are compared as one
text. The memory is larger than that of the chip here (LYCHEE_RAM, LYCHEE_STACK): suites hold
more than a firmware does. As in wasm.py, test blocks that need what the chip lacks are left
out on both sides.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

import wasm
from wasm import LYCHEE, ROOT, lyc

# The most instructions a program may run, about two minutes: what goes on longer has no end.
# The slow suites below need up to 100 times 10 ** 9.
LIMIT = 10 ** 10

TARGET = os.environ.get("CHIP_TARGET", "esp32c3")

ENV = {**wasm.ENV, "LYCHEE_RAM": str(64 << 20), "LYCHEE_STACK": str(1 << 20), "LYCHEE_SIM": os.environ.get("LYCHEE_SIM") or str(LIMIT)}
# ui_cycles is about the heap of a page; the search that a chip has too is in cycles.
SKIP = wasm.SKIP | {"ui_cycles", "db", "library", "compress", "zip", "large", "huge_lists", "packages_threads"}
# Thousands of millions of instructions, for floats in software: only when named.
SLOW = {"linalg", "linalg_eig", "linalg_more", "solve", "special", "stats", "fourier"}

# How the error of a program begins that needs more memory than a board has (board.py).
TIGHT = "NEEDS MORE MEMORY"


def on_board():
    """From here on, result() is what a real board says."""
    global result
    import board
    result = board.result


EDGES = os.path.join(ROOT, "tests", "tools", "chip_edges.lych")


def text(data):
    return data.decode("utf-8", "replace").replace("\r\n", "\n")


def result(path, test=False, args=(), stdin=b"", timeout=3600, opt=""):
    """Compiles path and runs it in the simulator: exit code and output, as CompletedProcess."""
    r = subprocess.run([lyc(), "test" if test else "run", "--target", TARGET, path, *args], cwd=ROOT, capture_output=True, input=stdin, timeout=timeout, env={**ENV, "LYCHEE_OPT": opt})
    return subprocess.CompletedProcess([], r.returncode, text(r.stdout), text(r.stderr))


def native(path, d, test=False, args=(), stdin=b""):
    exe = os.path.join(d, "n.exe")
    r = subprocess.run([LYCHEE, "test" if test else "build", path] + ([] if test else ["-o", exe]), cwd=ROOT, capture_output=True, env={**wasm.ENV, "LYCHEE_EXE": exe})
    if r.returncode:
        sys.exit(text(r.stderr)[:2000])
    os.chmod(exe, 0o755)
    r = subprocess.run([exe, *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, input=stdin, timeout=300, env=wasm.ENV)
    return subprocess.CompletedProcess([], r.returncode, text(r.stdout), "")


def outer(out):
    """The output with the outermost function alone of each stack trace: the table of a chip
    does not name the functions that were copied into others, that of a native program does."""
    return re.sub(r"(?:  (?:at|\.\.\.) .*\n)*  at ([^ \n]+).*\n", r"  at \1\n", out)


def compare(path, d):
    path = os.path.relpath(path, ROOT).replace("\\", "/")
    with open(os.path.join(ROOT, path), encoding="utf-8", newline="") as f:
        src = f.read().replace("\r\n", "\n")
    test = re.search(r"^fn main\(", src, re.M) is None
    use, note = path, ""
    part = os.path.join(os.path.dirname(path), f"chip_part_{os.getpid()}_" + os.path.basename(path)).replace("\\", "/")
    if os.path.basename(path)[:-5] in SLOW:
        ENV["LYCHEE_SIM"] = str(20 * LIMIT)
    try:
        b = result(path, test)
        # Without the test blocks that need what the chip lacks, or (on a board) more memory
        # than it has, until the rest runs.
        left = src
        while test:
            lines = [int(m) for m in re.findall(re.escape(use) + r":(\d+):\d+ E051", b.stderr)]
            why = "what the chip lacks"
            if b.stderr.startswith(TIGHT):
                lines = [int(m) for m in re.findall(r"  at [^\n]*\(" + re.escape(use) + r":(\d+)\)", b.stdout)][-1:]
                why = "more memory"
                if not lines:
                    # In a library function that is part of the test: try them one by one.
                    lines = tight_tests(left, part)
            if not lines:
                break
            left, n = wasm.without(left, lines)
            use = part
            note += f" ({n} tests need {why})"
            with open(os.path.join(ROOT, use), "w", encoding="utf-8", newline="\n") as f:
                f.write(left)
            b = result(use, test)
        if b.stderr:
            return b.stderr[:1500], note
        a = native(use, d, test)
    except subprocess.TimeoutExpired:
        return "it does not end", note
    finally:
        if os.path.exists(os.path.join(ROOT, part)):
            os.remove(os.path.join(ROOT, part))
    if test:
        note = " " + a.stdout.strip().split("\n")[-1] + note
    if (a.returncode, outer(a.stdout)) != (b.returncode, outer(b.stdout)):
        x, y = outer(a.stdout).split("\n"), outer(b.stdout).split("\n")
        k = next((k for k, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
        return f"exit codes {a.returncode} and {b.returncode}, line {k + 1}\n  native: {' | '.join(x[k:k + 3])[:500]}\n  chip:   {' | '.join(y[k:k + 3])[:500]}", note
    return "", note


def tight_tests(src, part):
    """A line of each test block that needs too much memory even when it runs alone."""
    tests = [n + 2 for n, row in enumerate(src.split("\n")) if row.startswith("test ")]
    out = []
    for at in tests:
        with open(os.path.join(ROOT, part), "w", encoding="utf-8", newline="\n") as f:
            f.write(wasm.without(src, [n for n in tests if n != at])[0])
        if result(part, True).stderr.startswith(TIGHT):
            out.append(at)
    return out


def suites():
    return [f for f in wasm.suites(False) if os.path.basename(f)[:-5] not in SKIP | SLOW]


def programs():
    return [EDGES] + [f for f in wasm.programs() if not re.search(r"files|input|threads|bench.(numbers|trees|words|pipeline)", f)]


def check_all(files, quiet=False):
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        for f in files:
            err, note = compare(f, d)
            if err and quiet:
                return err
            bad += bool(err)
            if not quiet:
                name = os.path.relpath(f, ROOT).replace("\\", "/")
                print(f"{'DIFFERENT' if err else 'same'}  {name}{note}{chr(10) + err if err else ''}", flush=True)
    return "" if quiet else bad


def tests_fail():
    """rv_tests.lych or xt_tests.lych of the broken copy."""
    name = "xt_tests" if TARGET == "esp32s3" else "rv_tests"
    env = {k: v for k, v in ENV.items() if k not in ("LYCHEE_RAM", "LYCHEE_STACK")}
    return subprocess.run([LYCHEE, "test", f"target/plant/compiler/{name}.lych"], cwd=ROOT, capture_output=True, env=env).returncode


def bench():
    """Instructions and sizes of small programs; the native ones only as a check of the results."""
    src = "tests/tools/chip_bench.lych"
    env = {k: v for k, v in ENV.items() if k not in ("LYCHEE_RAM", "LYCHEE_STACK", "LYCHEE_SIM")}
    print("| Program | Flash | RAM, globals and heap | Stack | Instructions |\n|---|---|---|---|---|")
    with tempfile.TemporaryDirectory() as d:
        rows = [("examples/hello.lych", []), ("examples/chip/blink.lych", [])] + [(src, [n]) for n in "none fib sieve crc sort words texts trees floats".split()]
        for path, args in rows:
            r = subprocess.run([lyc(), "build", "--target", TARGET, path, "-o", os.path.join(d, "a.bin")], cwd=ROOT, capture_output=True, text=True, env=env)
            flash = int(re.search(r"\((\d+) bytes", r.stdout).group(1))
            # blink never ends: its limit.
            mode = "5000000 report" if "blink" in path else "report"
            r = subprocess.run([lyc(), "run", "--target", TARGET, path, *args], cwd=ROOT, capture_output=True, text=True, env={**env, "LYCHEE_SIM": mode})
            m = re.search(r"(\d+) instructions; RAM used: stack (\d+), globals and heap (\d+)", r.stderr)
            if args and r.stdout != native(src, d, args=args).stdout:
                sys.exit(f"{args[0]}: another result than native")
            n, stack, heap = m.groups()
            print(f"| {' '.join([os.path.basename(path)[:-5], *args])} | {flash:,} | {int(heap):,} | {stack} | {int(n):,}{'' if mode == 'report' else ', stopped'} |")


# Errors for --plant: what, the file, the text and what takes its place.
PLANTS = [
    ("short texts are stored as words that start anywhere", "std/os_chip_text.lych", "\t__move(end - n, __ld(x + 16), n)\n", "\t__st(end - 8, __tail_up(__ld(x + 16), n))\n"),
    ("texts get blocks with the headers of a computer", "std/os_chip_text.lych", "fn __chip_text(", "fn __chip_text_("),
    ("the carry of a sum is taken from the wrong operand", "compiler/riscv/arith.lych", "rs_op(s, SLTU, r.lo, bl)) }", "rs_op(s, SLTU, al, bl)) }"),
    ("the borrow of a difference is lost", "compiler/riscv/arith.lych", "borrow := rs_op(s, SLTU, al, bl)", "borrow := 0"),
    ("numbers up to 2^33 are compared by their lower half", "compiler/riscv/arith.lych", "x.hi <= 4294967295 && y.hi <= 4294967295", "x.hi <= 8589934591 && y.hi <= 8589934591"),
    ("a range that grows downwards is not widened there", "compiler/riscv/range.lych", "if lo >= r.lo && hi <= r.hi { return r }", "if hi <= r.hi { return r }"),
    ("the parameters of functions that are values count as known", "compiler/riscv/range.lych", "g.open = true", "g.open = false"),
    ("a checked sum that can only fall is not checked", "compiler/riscv/arith.lych", "rs_branch(s, BLT, ah, r.hi, stop)", "rs_branch(s, BLT, 0, 0, stop)"),
    ("a shift to the left by 32 or more keeps the lower half", "compiler/riscv/arith.lych", "rs_emit(s, Inst{op: MV, d: lo, a: 0})", "rs_emit(s, Inst{op: MV, d: lo, a: x.lo})"),
    ("a value that lives across a call gets a register that calls change", "compiler/riscv/alloc.lych", "permitted = callee_mask", "permitted = all"),
    ("a value read in a loop is not kept until its end", "compiler/riscv/alloc.lych", "touch(s, v, 2 * r.to - 1)", "touch(s, v, 2 * r.from)"),
    ("moves in a circle lose a value", "compiler/riscv/emit.lych", "rv_op(e, MV, T6, src[0], 0, 0)", ""),
    ("long branches are taken as short", "compiler/riscv/enc.lych", "if off >= -4096 && off <= 4094 { return 4 }", "if off >= -8192 && off <= 8190 { return 4 }"),
    ("copies are followed after the original changed", "compiler/riscv/flow.lych", "if from[m] == x { from[m] = -1 }", ""),
    ("release forgets a register", "compiler/riscv/stubs.lych", "regs := [1, 10, 11, 12, 13, 14, 15,", "regs := [1, 10, 11, 12, 13, 14, 14,"),
    ("a full stack is not watched on the C3", "compiler/riscv/stubs.lych", "ru_li(s, 10, 0xC2)", "ru_li(s, 10, 0xC1)"),
    ("a large frame passes the watched addresses of the C3", "compiler/riscv/emit.lych", "store_frame(e, 1, at)", ""),
    ("the last byte read over I2C is answered as if more came", "std/bus_chip.lych", "__i2c_take(b, k + 1 < n)", "__i2c_take(b, true)"),
    ("nobody at an I2C address counts as somebody", "std/bus_chip.lych", "took := !pin_get(b.sda)", "took := true"),
    ("SPI sends its first 64 bytes again", "std/bus_chip.lych", "p = (p + 64) & 0xFFFFFFFF", ""),
    ("what is left of a divided block is lost", "std/os_chip_heap.lych", "__heap_give((b + size) & 4294967295, (have - size) & 4294967295, false)", ""),
    ("a block that was taken stays in the list", "std/os_chip_heap.lych", "__st(prev, next)", ""),
    ("a half of rounding goes up instead of to even", "std/os_chip_float.lych", "if low == 0x200 { sig = sig & -2 }", ""),
    ("the lost bits of a shifted float are dropped", "std/os_chip_float.lych", "if r << n != a { r = r | 1 }", ""),
    ("the estimate of a long division is not corrected", "std/os_chip_math.lych", "if (n - q * d) ^ low >= d ^ low { q += 1 }", ""),
    ("a product of two halves loses its carry", "std/os_chip_math.lych", "u := al * bh + (t & 0xFFFFFFFF)", "u := al * bh"),
]


# More of them for --target esp32s3, whose code other files make.
PLANTS_S3 = [
    ("a branch to a constant takes the one after it", "compiler/xtensa/legal.lych", "xl_branch_const(s, riscv.XT_BGEC, b, c + 1, i.x)", "xl_branch_const(s, riscv.XT_BGEC, b, c, i.x)"),
    ("a comparison without sign with a constant takes one with a sign", "compiler/xtensa/legal.lych", "xl_branch_const(s, riscv.XT_BGEUC, b, u + 1, i.x)", "xl_branch_const(s, riscv.XT_BGEC, b, u + 1, i.x)"),
    ("what a comparison was made of may have changed since", "compiler/xtensa/legal.lych", "if riscv.reads_a(i.op) && contains(xs, i.a) { return none }", ""),
    ("a field of bits starts at the wrong bit", "compiler/xtensa/legal.lych", "from = j.imm", "from = j.imm - 1"),
    ("a carry is compared after its target was written", "compiler/xtensa/emit.lych", "if d != x && (konst || d != y) {", "if d != x {"),
    ("a flag overwrites what it compares", "compiler/xtensa/emit.lych", "if d != a && d != b {", "if d != a {"),
    ("moves in a circle lose a value there", "compiler/xtensa/emit.lych", "xt_mov(e, S1, src[0])", ""),
    ("a short branch reaches farther than it does", "compiler/xtensa/emit.lych", "if off >= -128 && off <= 127 { return 3 }", "if off >= -256 && off <= 255 { return 3 }"),
    ("a value in the return register does not mind a helper", "compiler/riscv/alloc.lych", "permitted = all ^ link", "permitted = all"),
    ("release forgets a register of the S3", "compiler/xtensa/stubs.lych", "regs := [2, 3, 4, 5, 6, 7, 10, 11]", "regs := [2, 3, 4, 5, 6, 7, 10, 10]"),
    ("a full stack is not watched", "compiler/xtensa/stubs.lych", "sr_set(s, XA_DBREAKC, 4)", ""),
    ("a large frame passes the watched addresses", "compiler/xtensa/emit.lych", "store_frame(e, A0, at)", ""),
    ("a shift of a pair takes the halves the wrong way round", "compiler/riscv/arith.lych", "XT_SRC, d: d, a: x.hi, b: x.lo, imm: n", "XT_SRC, d: d, a: x.lo, b: x.hi, imm: n"),
]


def main():
    global TARGET
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--target", default=TARGET, help="esp32c3 or esp32s3")
    ap.add_argument("--bench", action="store_true", help="flash, RAM and instructions of small programs")
    ap.add_argument("--plant", nargs="?", const="", metavar="TEXT", help="all the errors, or those with TEXT in their name")
    ap.add_argument("--cases", type=int, default=40, help="functions of fuzz_loops for each error of --plant")
    a = ap.parse_args()
    TARGET = os.environ["CHIP_TARGET"] = a.target
    if a.bench:
        return bench()
    if a.plant is not None:
        # A broken compiler can take memory without end; with a limit that is an error like others.
        if os.name != "nt":
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (4 << 30, 4 << 30))
        # A program that never ends stops here.
        os.environ["LYCHEE_SIM"] = ENV["LYCHEE_SIM"] = str(4 * 10 ** 9)
        # These take longer than that, or most of the time.
        quick = [f for f in suites() if os.path.basename(f) not in ("json.lych", "regex.lych", "password.lych", "x509.lych", "memory.lych")]
        # What is only in the code of the other chip is not noticed there.
        plants = PLANTS_S3 + [p for p in PLANTS if not re.search(r"riscv/(emit|enc|stubs)", p[1])] if TARGET == "esp32s3" else PLANTS
        wasm.plant(a.cases, a.plant, plants, "--chip", lambda: tests_fail() or check_all(programs()[:2] + quick, quiet=True), ENV)
    bad = check_all([os.path.abspath(f) for f in a.files] or suites() + programs())
    print(f"{bad} different" if bad else "all the same")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
