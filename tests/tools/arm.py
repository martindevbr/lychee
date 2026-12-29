"""Programs for Linux on ARM64 against native ones, on Linux.

    python3 tests/tools/arm.py                    the test suites, the examples of the site, the
                                                  integer edges and hello: same output, same exit code
    python3 tests/tools/arm.py tests/core.lych    these files only
    python3 tests/tools/arm.py --weak             memory as unordered as the processor may have it
    python3 tests/tools/arm.py --llvm             reads generated code with llvm-objdump as well and
                                                  compares it with what the simulator reads
    python3 tests/tools/arm.py --record F             on x86-64: writes what programs print to F; on ARM64
    python3 tests/tools/arm.py --expect F             compares with that
    python3 tests/tools/arm.py --speed            ciphers and matrices here, with the instructions of the
                                                  processor for them and without
    python3 tests/tools/arm.py --plant [TEXT]     breaks the generator and the library in several
                                                  ways, one at a time: the tests must notice

On a computer with ARM64 the programs run as they are. Anywhere else they run in the simulator
(compiler/arm_run.lych), which this builds. The random programs of fuzz_loops.lych, fuzz_floats.lych
and fuzz_refs.lych run against it with --against arm. LYCHEE names the compiler (target/release/lychee).
"""
import argparse
import glob
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile

import wasm
from wasm import ROOT

LYCHEE = os.environ.get("LYCHEE") or os.path.join(ROOT, "target", "release", "lychee")
HERE = platform.machine() == "aarch64"
ENV = {**os.environ, "LYCHEE_HOST": "127.0.0.1"}
SIM = os.path.join(tempfile.gettempdir(), f"lychee-arm-run-{os.getuid() if hasattr(os, 'getuid') else 0}")
# Thousands of millions of instructions, or limits of time that a simulator does not keep: only
# when named, or on the processor itself.
SLOW = {"acme", "acme_renew", "proc_module", "password", "linalg", "solve", "db", "tls_server"}
# Its tests build programs for other systems, or start the compiler.
SKIP = {"loops"} if not HERE else set()
TRACES = [os.path.join(ROOT, "tests", "tools", "arm_traces.lych")]
EDGES = [os.path.join(ROOT, "tests", "tools", f) for f in ("int_edges.lych", "chip_edges.lych", "crypto_edges.lych")]


def text(data):
    return data.decode("utf-8", "replace")


def simulator():
    """The simulator, built again when its source is newer."""
    if HERE:
        return []
    sources = glob.glob(os.path.join(ROOT, "compiler", "arm64_sim", "*.lych")) + [LYCHEE]
    if not os.path.exists(SIM) or any(os.path.getmtime(f) > os.path.getmtime(SIM) for f in sources):
        r = subprocess.run([LYCHEE, "build", "--target", "linux", "compiler/arm_run.lych", "-o", SIM + ".new"], cwd=ROOT, capture_output=True)
        if r.returncode:
            sys.exit("the simulator does not build:\n" + text(r.stderr)[:2000])
        # Another run may be using the old one.
        os.replace(SIM + ".new", SIM)
    return [SIM]


def build(path, out, target, test=False, opt="", compiler=None):
    env = {**ENV, "LYCHEE_OPT": opt}
    # ARM_LYCHEE: a compiler for the ARM64 side alone (--plant).
    compiler = compiler or (os.environ.get("ARM_LYCHEE") if target == "linux-arm64" else None) or LYCHEE
    cmd = [compiler, "build", "--target", target, path, "-o", out]
    if test:
        env["LYCHEE_EXE"] = out
        cmd = [compiler, "test", "--target", target, path]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=env)
    if r.returncode == 0:
        os.chmod(out, 0o755)
    return "" if r.returncode == 0 else text(r.stderr) or f"exit code {r.returncode}"


def run(cmd, mode="", stdin=b"", timeout=900, cwd=ROOT):
    # With --plant some programs do not end.
    limit = os.environ.get("ARM_LIMIT")
    if limit:
        mode, timeout = f"{mode} {limit}", 60
    env = {**ENV, "LYCHEE_SIM": mode}
    try:
        r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, input=stdin, timeout=timeout, env=env)
        return r.returncode, text(r.stdout)
    except subprocess.TimeoutExpired:
        return -99, "it does not end"


def result(path, test=False, args=(), stdin=b"", mode="", opt="", compiler=None):
    """Compiles path for ARM64 and runs it, as CompletedProcess with both outputs as one text."""
    with tempfile.TemporaryDirectory() as d:
        exe = os.path.join(d, "a.out")
        err = build(path, exe, "linux-arm64", test, opt, compiler)
        if err:
            return subprocess.CompletedProcess([], 1, "", err)
        code, out = run([*simulator(), exe, *args], mode, stdin)
        return subprocess.CompletedProcess([], code, out, "")


def compare(path, mode, compiler=None):
    path = os.path.relpath(path, ROOT)
    with open(os.path.join(ROOT, path), encoding="utf-8", newline="") as f:
        # Some suites have programs with a `main` in their texts.
        test = os.path.dirname(path) == "tests" or path.endswith("tests.lych") or re.search(r"^fn main\(", f.read(), re.M) is None
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "x"), os.path.join(d, "arm")
        err = build(path, a, "linux" if not HERE else "linux-arm64", test) or build(path, b, "linux-arm64", test, compiler=compiler)
        if err:
            return err[:1500], ""
        # Programs write files where they are; the tests read those of the repository.
        places = [ROOT, ROOT] if test else [tempfile.mkdtemp(dir=d) for _ in "12"]
        want = run([a], cwd=places[0])
        got = run([*simulator(), b], mode, cwd=places[1])
    note = " " + want[1].strip().split("\n")[-1] if test else ""
    if HERE:
        # Nothing to compare with: the tests themselves have to pass.
        return ("" if got[0] == 0 or not test else got[1][-1500:]), note
    if test:
        # What suites print besides may have random numbers and ports in it.
        want, got = [(c, "\n".join(l for l in out.split("\n") if l.startswith(("FAIL", "tests: ")))) for c, out in (want, got)]
    if want != got or got[0] == -99:
        x, y = want[1].split("\n"), got[1].split("\n")
        k = next((k for k, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
        return f"exit codes {want[0]} and {got[0]}, line {k + 1}\n  native: {' | '.join(x[k:k + 4])[:700]}\n  arm64:  {' | '.join(y[k:k + 4])[:700]}", note
    return "", note


def suites():
    all_ = sorted(glob.glob(os.path.join(ROOT, "tests", "*.lych")))
    skip = SKIP if HERE else SKIP | SLOW
    return [f for f in all_ if os.path.basename(f)[:-5] not in skip]


def programs():
    site = [f for f in sorted(glob.glob(os.path.join(ROOT, "site", "examples", "*.lych"))) if "mistakes" not in f]
    return EDGES + TRACES + site + [os.path.join(ROOT, "docs", "bench", "hello.lych")]


def check_all(files, mode, quiet=False, compiler=None):
    bad = 0
    for f in files:
        err, note = compare(f, mode, compiler)
        if err and quiet:
            return err
        bad += bool(err)
        if not quiet:
            print(f"{'DIFFERENT' if err else 'same'}  {os.path.relpath(f, ROOT)}{note}{chr(10) + err if err else ''}", flush=True)
    return "" if quiet else bad


# ---- results of one processor for another ----

def sources():
    """Programs whose output is the same everywhere, by name: the text, and whether they are tests."""
    def of(path):
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()

    out = {os.path.relpath(f, ROOT): (of(f), False) for f in EDGES + TRACES}
    for n in ("floats", "words", "numbers", "trees", "pipeline", "parallel"):
        out[f"docs/bench/{n}.lych"] = (of(os.path.join(ROOT, "docs", "bench", n + ".lych")), False)
    for kind, size, count in (("floats", 10, 60), ("refs", 12, 40)):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([LYCHEE, "run", "tests/tools/random_programs.lych", kind, "--size", str(size), "--count", str(count), "--seed", "12", "--to", d], cwd=ROOT, check=True)
            for k in range(count):
                out[f"{kind} {k}"] = (of(os.path.join(d, f"{k}.lych")), kind == "refs")
    return out


def outcomes(target):
    out = {}
    with tempfile.TemporaryDirectory() as d:
        path, exe = os.path.join(d, "p.lych"), os.path.join(d, "p")
        for name, (src, test) in sources().items():
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(src)
            err = build(path, exe, target, test)
            if err:
                sys.exit(f"{name}: {err[:1000]}")
            code, got = run([*(simulator() if target == "linux-arm64" else []), exe], cwd=d)
            # Times, and the directory that the program was in.
            got = re.sub(r"[\d.]+ ms|" + re.escape(d), "#", got)
            out[name] = [code, got]
    return out


def record(path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(outcomes("linux"), f)
    print(f"written {path}")


def expect(path):
    with open(path, encoding="utf-8") as f:
        want = json.load(f)
    got = outcomes("linux-arm64")
    bad = [k for k in want if got.get(k) != want[k]]
    for k in bad[:5]:
        x, y = want[k][1].split("\n"), got[k][1].split("\n")
        n = next((n for n, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
        print(f"DIFFERENT  {k}: exit codes {want[k][0]} and {got[k][0]}, line {n + 1}\n  x86-64: {x[n:n + 2]}\n  arm64:  {y[n:n + 2]}")
    print(f"{len(want)} programs give what they give on x86-64" if not bad else f"{len(bad)} of {len(want)} programs differ")
    return len(bad)


# ---- speed ----

def speed():
    """The same program with the library as it is, and with one that finds nothing in the processor."""
    path = os.path.join(ROOT, "tests", "tools", "crypto_speed.lych")
    with tempfile.TemporaryDirectory() as d:
        std = os.path.join(d, "std")
        shutil.copytree(os.path.join(ROOT, "std"), std)
        file = os.path.join(std, "prelude_threads.lych")
        with open(file, encoding="utf-8") as f:
            src = f.read()
        assert src.count("__cpu_crypto() | 16") == 1
        with open(file, "w", encoding="utf-8", newline="\n") as f:
            f.write(src.replace("__cpu_crypto() | 16", "16"))
        for what, env in (("with what the processor has", {}), ("the code in Lychee alone", {"LYCHEE_STD": std})):
            exe = os.path.join(d, "p")
            r = subprocess.run([LYCHEE, "build", path, "-o", exe], cwd=ROOT, capture_output=True, env={**ENV, **env})
            if r.returncode:
                sys.exit(text(r.stderr)[:1000])
            os.chmod(exe, 0o755)
            print(f"{what}:\n{run([exe])[1]}", flush=True)


# ---- planted errors ----

# What, the file, the text and what takes its place.
PLANTS = [
    ("nothing", "SPEC.md", "", ""),
    ("the high half of a checked product is not looked at", "compiler/arm64/inst.lych", "overflow(e, 1, place)", "overflow(e, AC_VS, place)"),
    ("a remainder is taken with the operands turned around", "compiler/arm64/inst.lych", "msub(a, rd, AR_LR, m, n)", "msub(a, rd, AR_LR, n, n)"),
    ("less than, for numbers without sign, is less or equal", "compiler/arm64/asm.lych", "\\x0A\\x03\\x09", "\\x0A\\x09\\x09"),
    ("a rotation goes the other way", "compiler/arm64/inst.lych", "by := (32 - (i.b & 31)) & 31", "by := i.b & 31"),
    ("an int made of a float is cut off at the ends", "compiler/arm64/inst.lych", "csel(a, rd, rd, AR_S1, AC_MI)", "csel(a, rd, rd, rd, AC_MI)"),
    ("a comparison of floats is true for NaN", "compiler/arm64/inst.lych", "\\x00\\x01\\x04\\x09", "\\x00\\x01\\x0B\\x09"),
    ("a value over a call is in a register that calls change", "compiler/arm64/asm.lych", "if i.op == ir.IR_CALL { return AR_CALLER_SAVED }", "if i.op == ir.IR_CALL { return 255 }"),
    ("a copy changes a register that nobody knows of", "compiler/arm64/asm.lych", "{ return 127 }", "{ return 31 }"),
    ("moves in a circle lose a value", "compiler/arm64/emit.lych", "{ e.from_val[j] = AR_S1 }", "{ e.from_val[j] = AR_S0 }"),
    ("the ninth argument is read one word away", "compiler/arm64/func.lych", "from := e.frame + 8 * (k - 8)", "from := e.frame + 8 * (k - 7)"),
    ("freeing an object forgets the registers from the tenth on", "compiler/arm64/func.lych", "for r in 0..17 {", "for r in 0..9 {"),
    ("a trap that copies share is reached by a call", "compiler/arm64/func.lych", "0x14000000, 4)", "0x94000000, 4)"),
    ("the return address is looked for one word off", "compiler/arm64/arm64.lych", "depth := e.frame - 8", "depth := e.frame"),
    ("the overflow of the stack is reported from a wrong place", "std/os_linux_arm64.lych", "__arm_link = __ld(uc + 424)", "__arm_link = __ld(uc + 416)"),
    ("poll waits seconds for milliseconds", "std/os_linux_arm64.lych", "__st(at, ms / 1000)", "__st(at, ms)"),
    ("the mode of a file is where x86-64 has it", "std/os_linux_arm64.lych", "return __ld(st + 16)", "return __ld(st + 24)"),
    ("GHASH forgets what is above x^192", "compiler/arm64/crypto.lych", "\taq_v(a, AQ_PMULL2, 22, 21, 7)\n\taq_v(a, AQ_EXT8, 5, 6, 22)\n", "\taq_v(a, AQ_PMULL2, 22, 21, 7)\n\taq_v(a, AQ_EXT8, 5, 6, 6)\n"),
    ("the blocks of the counter go up by two at the end of eight", "compiler/arm64/crypto.lych", "\t_counters(a, 8)\n", "\t_counters(a, 8)\n\taq_v(a, AQ_ADD, 31, 31, 30)\n"),
    ("the middle of a group of an AES-256 key is left out", "compiler/arm64/crypto.lych", "rri(a, AO_SUBS, 31, 9, 4)", "rri(a, AO_SUBS, 31, 9, 5)"),
    ("SHA-256 mixes in a wrong word", "compiler/arm64/crypto.lych", "AQ_SHA256SU1, w, 4 + (k + 2) % 4, 4 + (k + 3) % 4", "AQ_SHA256SU1, w, 4 + (k + 1) % 4, 4 + (k + 3) % 4"),
    ("a processor without AES is taken for one with it", "std/os_linux_arm64.lych", "if has & 24 == 24 { out = out | 1 }", "out = out | 1"),
    ("a product modulo the prime of P-256 loses the last carry of a row", "compiler/arm64/numbers.lych", "au_op(a, AU_ADC, t[5], t[5], AR_ZR)", "au_op(a, AO_ADD, t[5], t[5], AR_ZR)"),
    ("X25519 loses the second borrow of a difference", "compiler/arm64/x25519.lych", "csel(a, 7, 26, AR_ZR, over)\n\tau_op(a, last", "csel(a, 7, AR_ZR, AR_ZR, over)\n\tau_op(a, last"),
    ("X25519 leaves a result between p and 2^255", "compiler/arm64/x25519.lych", "mov_i(a, 11, 19)", "mov_i(a, 11, 18)"),
    ("vectors: a zero as the smallest float is not given up", "compiler/arm64/vec.lych", "bcond(a, 1, false, same)", "b(a, same)"),
    ("vectors: an overflow in the second lane is not seen", "compiler/arm64/vec.lych", "\t_lane(a, AR_S1, x, 1)\n", "\t_lane(a, AR_S1, x, 0)\n"),
    ("bytes: only the first 16 of 32 lanes are asked whether they end the loop", "compiler/arm64/vec_bytes.lych", "aq_v(a, AQ_ORR, 0, x, r.twins[o.a]) }", "aq_v(a, AQ_ORR, 0, x, x) }"),
    ("bytes: a group begins with fewer than 32 turns left", "compiler/arm64/vec_bytes.lych", "\t\trri(a, AO_SUB, _END, _END, 32)\n", "\t\trri(a, AO_SUB, _END, _END, 31)\n"),
    ("bytes: the last whole group is left out", "compiler/arm64/vec_bytes.lych", "bcond(a, am_cc(ir.CC_ULE), far, again)", "bcond(a, am_cc(ir.CC_ULT), far, again)"),
    ("bytes: the lane that ends a loop is counted in twos", "compiler/arm64/vec_bytes.lych", "_BASE, _BASE, AR_S0, 2)", "_BASE, _BASE, AR_S0, 3)"),
    ("bytes: at most is taken for at least", "compiler/arm64/vec_bytes.lych", "op: ir.VP_ATLEAST8, a: c, b: x}", "op: ir.VP_ATLEAST8, a: x, b: c}"),
    ("bytes: the second 16 lanes are not in a sum", "compiler/arm64/vec_bytes.lych", "signs, 0, r.twins[k]) }", "signs, 0, x) }"),
    ("bytes: a choice has its sides turned around", "compiler/arm64/vec_bytes.lych", "aq_v(a, AB_BSL, d, y, z)", "aq_v(a, AB_BSL, d, z, y)"),
    ("bytes: the smallest byte is the largest", "compiler/arm64/vec_bytes.lych", "cc = ir.CC_LT", "cc = ir.CC_GT"),
    ("the exclusive store has no barrier after it", "compiler/arm64/stubs.lych", "\tam_if(a, 0x35000004, 1 << 24, false, again)\n\tw(a, DMB_ISH)\n\tmov(a, 0, 3)", "\tam_if(a, 0x35000004, 1 << 24, false, again)\n\tmov(a, 0, 3)"),
    ("a lock is given back before what it protects is written", "std/os_linux.lych", "if __xadd(p, -1) != 1 {", "was := __ld(p)\n\t__st(p, was - 1)\n\tif was != 1 {"),
]


def plant(parts):
    """Breaks a copy of the tree in one way after another and runs tests with its compiler."""
    base = os.path.join(ROOT, "target", "plant-arm")
    missed = 0
    os.environ["ARM_LIMIT"] = "1500000000"
    for what, file, old, new in PLANTS:
        if what != "nothing" and parts and not any(p in what for p in parts):
            continue
        shutil.rmtree(base, ignore_errors=True)
        for d in ("compiler", "std", "templates", "docs"):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(base, d))
        for f in ("SPEC.md", "VERSION"):
            if os.path.exists(os.path.join(ROOT, f)):
                shutil.copy(os.path.join(ROOT, f), os.path.join(base, f))
        path = os.path.join(base, file)
        with open(path, encoding="utf-8") as f:
            src = f.read()
        if old and src.count(old) != 1:
            sys.exit(f"--plant: {file} does not have this text once: {old}")
        if old:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(src.replace(old, new))
        broken = os.path.join(base, "lychee")
        r = subprocess.run([LYCHEE, "build", "target/plant-arm/compiler/lyc.lych", "-o", broken], cwd=ROOT, capture_output=True)
        if r.returncode:
            sys.exit(text(r.stderr)[:1500])
        found = []
        for name in ("arm_tests", "arm_crypto_tests", "arm_numbers_tests", "arm_vec_tests"):
            if subprocess.run([LYCHEE, "test", f"target/plant-arm/compiler/{name}.lych"], cwd=ROOT, capture_output=True).returncode:
                found.append(name)
        env = {**ENV, "ARM_LYCHEE": broken, "ARM_LIMIT": os.environ["ARM_LIMIT"], "LYCHEE_SIM": os.environ["ARM_LIMIT"]}
        for name, args in (("loops", ["--cases", "30"]), ("floats", ["--programs", "15"]), ("refs", ["--programs", "8"])):
            if subprocess.run([LYCHEE, "run", f"tests/tools/fuzz_{name}.lych", "--against", "arm", "--seed", "12", *args], cwd=ROOT, capture_output=True, env=env).returncode:
                found.append(name)
        if subprocess.run([LYCHEE, "run", "tests/tools/fuzz_bytes.lych", "--ways", "arm", "--seed", "12", "--cases", "120"], cwd=ROOT, capture_output=True, env=env).returncode:
            found.append("bytes")
        some = [os.path.join(ROOT, "tests", f) for f in ("core.lych", "numbers.lych", "functions.lych", "hash.lych", "library.lych", "proc.lych", "process.lych", "modules.lych", "errors.lych")]
        if check_all(EDGES + TRACES + some, "", True, broken) or check_all(EDGES[2:], "plain", True, broken) or check_all([os.path.join(ROOT, "tests", "threads.lych")], "weak", True, broken):
            found.append("suites")
        if what == "nothing":
            if found:
                sys.exit(f"without any error, these differ: {', '.join(found)}")
            continue
        missed += not found
        print(f"{'found' if found else 'MISSED'}  {what}: {', '.join(found)}", flush=True)
    shutil.rmtree(base, ignore_errors=True)
    return missed


# ---- against the disassembler of LLVM ----

COND = "eq ne hs lo mi pl vs vc hi ls ge lt gt le al nv".split()


def names():
    """The kinds of instructions of compiler/arm64_sim/decode.lych and vector.lych by number."""
    text = ""
    for part in ("decode.lych", "vector.lych"):
        with open(os.path.join(ROOT, "compiler", "arm64_sim", part), encoding="utf-8") as f:
            text += f.read()
    return {int(n): k.lower() for k, n in re.findall(r"^const AD_(\w+) = (\d+)", text, re.M)}


def reading(op, i, at):
    """An instruction as llvm-objdump writes it without aliases, from what the simulator reads."""
    rd, rn, rm, ra, imm, size, mode, shift = i
    w = size == 4
    r = lambda n, small=w: "sp" if n == 32 and not small else "wsp" if n == 32 else ("w" if small else "x") + ("zr" if n == 31 else str(n))
    h = lambda v: ("-" if v < 0 else "") + hex(abs(v))
    kinds = ["lsl", "lsr", "asr", "ror"]
    if op in ("add", "sub", "adds", "subs", "and", "orr", "eor", "ands", "bic", "orn"):
        tail = f", {kinds[shift >> 6]} #{shift & 63}" if shift else ""
        if mode == 1:
            # The form that can take the stack pointer.
            tail = ", uxtx" + (f" #{shift}" if shift else "")
        return f"{op} {r(rd)}, {r(rn)}, {r(rm)}{tail}"
    if op in ("addi", "subi", "addsi", "subsi"):
        v = f"#{h(imm)}" if imm < 4096 else f"#{h(imm >> 12)}, lsl #12"
        return f"{op[:-1]} {r(rd)}, {r(rn)}, {v}"
    if op == "orri" and rn == 31:
        return f"mov {r(rd)} {imm & (0xffffffff if w else 0xffffffffffffffff)}"
    if op in ("andi", "orri", "eori", "andsi"):
        return f"{op[:-1]} {r(rd)}, {r(rn)}, #{h(imm & (0xffffffff if w else 0xffffffffffffffff))}"
    if op == "mov":
        # movz or movn: the value is the same.
        return f"mov {r(rd)} {imm & 0xffffffffffffffff}"
    if op == "movk":
        return f"movk {r(rd)}, #{h((imm >> shift) & 0xffff)}" + (f", lsl #{shift}" if shift else "")
    if op == "adr":
        return f"adrp {r(rd)}, {h(((at & -4096) + imm) & 0xffffffffffffffff)}" if mode else f"adr {r(rd)}, {h(at + imm)}"
    if op in ("madd", "msub"):
        return f"{op} {r(rd)}, {r(rn)}, {r(rm)}, {r(ra)}"
    if op in ("smulh", "umulh", "sdiv", "udiv", "lslv", "lsrv", "asrv", "rorv"):
        return f"{op.removesuffix('v') if op.endswith('v') and 'div' not in op else op} {r(rd)}, {r(rn)}, {r(rm)}"
    if op in ("sbfm", "ubfm"):
        # Some versions write the plain shifts by their names all the same.
        top = 31 if w else 63
        if ra == top:
            return f"{'asr' if op == 'sbfm' else 'lsr'} {r(rd)}, {r(rn)}, #{imm}"
        if op == "ubfm" and imm == ra + 1:
            return f"lsl {r(rd)}, {r(rn)}, #{top - ra}"
        return f"{op} {r(rd)}, {r(rn)}, #{h(imm)}, #{h(ra)}"
    if op == "extr":
        return f"extr {r(rd)}, {r(rn)}, {r(rm)}, #{h(imm)}"
    if op == "adc":
        return f"{['adc', 'adcs', 'sbc', 'sbcs'][imm]} {r(rd)}, {r(rn)}, {r(rm)}"
    if op in ("csel", "csinc", "csinv", "csneg"):
        return f"{op} {r(rd)}, {r(rn)}, {r(rm)}, {COND[imm]}"
    if op in ("ldr", "ldrs", "str", "ldrd", "strd"):
        if op == "ldrs":
            name, reg = {4: "ldrsw", 2: "ldrsh", 1: "ldrsb"}[size], r(rd, False)
        elif op in ("ldrd", "strd"):
            name, reg = op[:3], f"d{rd}"
        else:
            name, reg = op + {8: "", 4: "", 2: "h", 1: "b"}[size], r(rd, size < 8)
        if mode == 3:
            return f"{name} {reg}, [{r(rn, False)}, {r(rm, False)}" + (f", lsl #{shift}]" if shift else "]")
        if mode == 1:
            return f"{name} {reg}, [{r(rn, False)}, #{h(imm)}]!"
        if mode == 2:
            return f"{name} {reg}, [{r(rn, False)}], #{h(imm)}"
        if imm < 0 or imm % size:
            name = name[:2] + "u" + name[2:] if name[:2] == "ld" else "stu" + name[2:]
        return f"{name} {reg}, [{r(rn, False)}, #{h(imm)}]"
    if op in ("ldrq", "strq") and mode == 3:
        return f"{op[:3]} q{rd}, [{r(rn)}, {r(rm)}" + (f", lsl #{shift}]" if shift else "]")
    if op == "fcsel":
        return f"fcsel d{rd}, d{rn}, d{rm}, {COND[imm]}"
    if op == "fmadd":
        return f"fmadd d{rd}, d{rn}, d{rm}, d{ra}"
    if op in ("dshl", "dushr"):
        return f"{op[1:]} v{rd}.2d, v{rn}.2d, #{h(imm)}"
    if op in ("vnot", "vbit", "vbif"):
        return f"{op[1:]} v{rd}.16b, v{rn}.16b" + (f", v{rm}.16b" if op != "vnot" else "")
    if op in ("dfsqrt", "dscvtf"):
        return f"{op[1:]} v{rd}.2d, v{rn}.2d"
    if op in ("dadd", "dsub", "dcmgt", "dcmeq", "dfadd", "dfsub", "dfmul", "dfdiv", "dfmla", "dfcmgt", "dfcmeq", "dsqadd", "dsqsub"):
        return f"{op[1:]} v{rd}.2d, v{rn}.2d, v{rm}.2d"
    if op in ("ldrq", "strq"):
        name = op[:3] if imm % 16 == 0 and (imm >= 0 or mode) else op[:2].replace("st", "stu").replace("ld", "ldu") + "r"
        return f"{name} q{rd}, " + [f"[{r(rn)}, #{h(imm)}]", f"[{r(rn)}, #{h(imm)}]!", f"[{r(rn)}], #{h(imm)}"][mode]
    if op in ("badd", "bsub", "bcmeq", "bcmhs", "bumin", "bumax", "vbic", "vbsl"):
        return f"{op[1:]} v{rd}.16b, v{rn}.16b, v{rm}.16b"
    if op in ("bcmge0", "bcmlt0"):
        return f"{op[1:5]} v{rd}.16b, v{rn}.16b, #0"
    if op == "bmovi":
        return f"movi v{rd}.16b, #{h(imm)}"
    if op in ("saddlp", "uaddlp", "sadalp", "uadalp"):
        lanes = ["16b", "8h", "4s", "2d"]
        k = {1: 0, 2: 1, 4: 2}[size]
        return f"{op} v{rd}.{lanes[k + 1]}, v{rn}.{lanes[k]}"
    if op == "umaxp":
        return f"umaxp v{rd}.4s, v{rn}.4s, v{rm}.4s"
    if op == "umaxv":
        return f"umaxv b{rd}, v{rn}.16b"
    if op == "addp":
        return f"addp d{rd}, v{rn}.2d"
    if op == "shrn":
        return f"shrn v{rd}.8b, v{rn}.8h, #{h(imm)}"
    if op in ("rbit", "clz"):
        return f"{op} {r(rd)}, {r(rn)}"
    if op in ("veor", "vorr", "vand", "aese", "aesmc", "vrbit", "vrev32"):
        three = f", v{rm}.16b" if op in ("veor", "vorr", "vand") else ""
        return f"{op.removeprefix('v')} v{rd}.16b, v{rn}.16b{three}"
    if op in ("vadd", "sha256su1"):
        return f"{op.removeprefix('v')} v{rd}.4s, v{rn}.4s, v{rm}.4s"
    if op in ("sha256h", "sha256h2"):
        return f"{op} q{rd}, q{rn}, v{rm}.4s"
    if op == "sha256su0":
        return f"{op} v{rd}.4s, v{rn}.4s"
    if op in ("pmull", "pmull2"):
        part = "1d" if op == "pmull" else "2d"
        return f"{op} v{rd}.1q, v{rn}.{part}, v{rm}.{part}"
    if op == "ld1r":
        return f"ld1r {{ v{rd}.4s }}, [{r(rn)}]"
    if op in ("vshl", "vsri"):
        return f"{op[1:]} v{rd}.4s, v{rn}.4s, #{h(imm)}"
    if op == "vrev16":
        return f"rev32 v{rd}.8h, v{rn}.8h"
    if op == "vtbl":
        return f"tbl v{rd}.16b, {{ v{rn}.16b }}, v{rm}.16b"
    if op in ("vtrn1", "vtrn2"):
        part = "4s" if w else "2d"
        return f"{op[1:]} v{rd}.{part}, v{rn}.{part}, v{rm}.{part}"
    if op == "vext":
        return f"ext v{rd}.16b, v{rn}.16b, v{rm}.16b, #{h(imm)}"
    if op == "vzero":
        return f"movi v{rd}.2d, #0000000000000000"
    if op == "vdup":
        return f"dup v{rd}.{'4s' if w else '2d'}, {r(rn)}"
    if op == "vumov":
        return f"umov {r(rd)}, v{rn}.{'s' if w else 'd'}[{imm}]"
    if op == "vins":
        return f"ins v{rd}.{'s' if w else 'd'}[{imm}], {r(rn)}"
    if op in ("ldp", "stp", "ldpd", "stpd", "ldpq", "stpq"):
        a, b = (f"{op[3]}{rd}", f"{op[3]}{ra}") if len(op) == 4 else (r(rd), r(ra))
        place = [f"[{r(rn)}, #{h(imm)}]", f"[{r(rn)}, #{h(imm)}]!", f"[{r(rn)}], #{h(imm)}"][mode]
        return f"{op[:3]} {a}, {b}, {place}"
    if op in ("ldaxr", "ldar", "stlr"):
        return f"{op} {r(rd, size < 8)}, [{r(rn, False)}]"
    if op == "stlxr":
        return f"stlxr {r(ra, True)}, {r(rd, size < 8)}, [{r(rn, False)}]"
    if op in ("b", "bl"):
        return f"{op} {h(at + imm)}"
    if op == "bcond":
        return f"b.{COND[ra]} {h(at + imm)}"
    if op in ("cbz", "cbnz"):
        return f"{op} {r(rn)}, {h(at + imm)}"
    if op in ("tbz", "tbnz"):
        return f"{op} {r(rn, ra < 32)}, #{h(ra)}, {h(at + imm)}"
    if op in ("br", "blr", "ret"):
        return f"{op} {r(rn)}"
    if op in ("fadd", "fsub", "fmul", "fdiv"):
        return f"{op} d{rd}, d{rn}, d{rm}"
    if op == "fcmp":
        return f"fcmp d{rn}, d{rm}"
    if op in ("fmov", "fneg", "fabs", "fsqrt"):
        return f"{op} d{rd}, d{rn}"
    if op == "fmovdx" or op == "scvtf":
        return f"{op[:4] if op[0] == 'f' else op} d{rd}, {r(rn)}"
    if op == "fmovxd" or op == "fcvtzs":
        return f"{'fmov' if op == 'fmovxd' else op} {r(rd)}, d{rn}"
    return {"svc": "svc #0", "brk": "brk #0", "nop": "hint", "dmb": "dmb ish", "clrex": "clrex"}.get(op, "?")


def plain(line):
    """A line of llvm-objdump in the same form."""
    line = " ".join(re.sub(r"<.*?>|//.*", "", line).split())
    m = re.match(r"([su])bfm ([wx]\w+), (\w+), #(\w+), #(\w+)$", line)
    if m:
        top, a, b = 31 if m[2][0] == "w" else 63, int(m[4], 16), int(m[5], 16)
        if b == top:
            return f"{'asr' if m[1] == 's' else 'lsr'} {m[2]}, {m[3]}, #{a}"
        if m[1] == "u" and a == b + 1:
            return f"lsl {m[2]}, {m[3]}, #{top - b}"
    m = re.match(r"(?:mov|orr) (\w+), (?:[wx]zr, )?#(-?\w+)$", line)
    if m:
        return f"mov {m[1]} {int(m[2], 16) & (0xffffffff if m[1][0] == 'w' else 0xffffffffffffffff)}"
    m = re.match(r"mov([zn]) (\w+), #(\w+)(?:, lsl #(\d+))?$", line)
    if m:
        v = int(m[3], 16) << int(m[4] or 0)
        v = v if m[1] == "z" else ~v
        return f"mov {m[2]} {v & (0xffffffff if m[2][0] == 'w' else 0xffffffffffffffff)}"
    line = re.sub(r"^(lsl|lsr|asr|ror)v ", r"\1 ", line)
    return "hint" if line.startswith("hint") else line


def llvm(files):
    found = shutil.which("llvm-objdump") or next(iter(sorted(glob.glob("/usr/lib/llvm*/bin/llvm-objdump"), reverse=True)), None)
    if not found:
        print("no llvm-objdump here: nothing compared")
        return 0
    kind = names()
    total = bad = 0
    with tempfile.TemporaryDirectory() as d:
        for path in files:
            exe, raw, obj = (os.path.join(d, n) for n in ("a", "a.bin", "a.o"))
            err = build(path, exe, "linux-arm64")
            if err:
                sys.exit(err[:1000])
            with open(exe, "rb") as f:
                data = f.read()
            # The code: from its place in the file to the instructions that relocate the data, and them.
            start = int.from_bytes(data[24:32], "little")
            head = 64 + 56 * int.from_bytes(data[56:58], "little")
            with open(raw, "wb") as f:
                f.write(data[head:start + 48])
            subprocess.run([found.replace("objdump", "objcopy"), "-I", "binary", "-O", "elf64-littleaarch64", "--rename-section=.data=.text,code", raw, obj], check=True)
            r = subprocess.run([found, "-d", "-M", "no-aliases", "--no-show-raw-insn", obj], capture_output=True, text=True, check=True)
            theirs = [(int(m[1], 16), plain(m[2])) for m in re.finditer(r"^\s*([0-9a-f]+):\s+(.*)$", r.stdout, re.M)]
            mine = subprocess.run([*simulator(), "decode", raw], capture_output=True, text=True, check=True).stdout.split("\n")
            # By address: llvm leaves out words that are 0, as those before the first function.
            for at, want in theirs:
                op, *rest = (int(x) for x in mine[at // 4].split())
                got = reading(kind[op], rest, at)
                total += 1
                # Without aliases LLVM writes the shift of an index even when its bit is 0.
                if data[head + at + 1] & 0x10 == 0:
                    want = re.sub(r", lsl #\d\]", "]", want)
                if got != want:
                    bad += 1
                    if bad < 20:
                        print(f"{os.path.relpath(path, ROOT)} {at:#x}: llvm reads `{want}`, the simulator `{got}`")
    print(f"{total} instructions of {len(files)} programs read by llvm-objdump and by the simulator: {bad} different")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--weak", action="store_true")
    ap.add_argument("--llvm", action="store_true")
    ap.add_argument("--record", metavar="FILE")
    ap.add_argument("--speed", action="store_true")
    ap.add_argument("--expect", metavar="FILE")
    ap.add_argument("--plant", nargs="*", metavar="TEXT")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    if a.record:
        return record(a.record)
    if a.expect:
        sys.exit(1 if expect(a.expect) else 0)
    if a.speed:
        return speed()
    if a.plant is not None:
        sys.exit(1 if plant(a.plant) else 0)
    if a.llvm:
        sys.exit(1 if llvm([os.path.abspath(f) for f in a.files] or [os.path.join(ROOT, "compiler", "lyc.lych"), os.path.join(ROOT, "docs", "bench", "floats.lych"), os.path.join(ROOT, "docs", "bench", "bytes.lych"), EDGES[2]]) else 0)
    mode = f"seed={a.seed}" + (" weak" if a.weak else "")
    bad = check_all([os.path.abspath(f) for f in a.files] or programs() + suites(), mode)
    if not a.files and not HERE:
        # On a processor without instructions for ciphers.
        bad += check_all(EDGES[2:], mode + " plain")
    print(f"{bad} different" if bad else "all the same")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
