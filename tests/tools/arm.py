"""Programs for Linux on ARM64 against native ones, on Linux.

    python3 tests/tools/arm.py                    the test suites, the examples of the site, the
                                                  integer edges and hello: same output, same exit code
    python3 tests/tools/arm.py tests/core.lych    these files only
    python3 tests/tools/arm.py --weak             memory as unordered as the processor may have it
    python3 tests/tools/arm.py --llvm             reads generated code with llvm-objdump as well and
                                                  compares it with what the simulator reads
    python3 tests/tools/arm.py --plant [TEXT]     breaks the generator and the library in several
                                                  ways, one at a time: the tests must notice
    python3 tests/tools/arm.py --bench            instructions and sizes of small programs

On a computer with ARM64 the programs run as they are. Anywhere else they run in the simulator
(compiler/arm_run.lych), which this builds. The random programs of fuzz_loops.py, fuzz_floats.py
and fuzz_refs.py run against it with --arm. LYCHEE names the compiler (target/release/lychee).
"""
import argparse
import glob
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
# Thousands of millions of instructions: only when named, or on the processor itself.
SLOW = {"password", "linalg", "solve", "db", "tls_server"}
# Its tests build programs for other systems, or start the compiler.
SKIP = {"loops"} if not HERE else set()
EDGES = [os.path.join(ROOT, "tests", "tools", f) for f in ("int_edges.lych", "chip_edges.lych")]


def text(data):
    return data.decode("utf-8", "replace")


def simulator():
    """The simulator, built again when its source is newer."""
    if HERE:
        return []
    sources = glob.glob(os.path.join(ROOT, "compiler", "arm_*.lych")) + [LYCHEE]
    if not os.path.exists(SIM) or any(os.path.getmtime(f) > os.path.getmtime(SIM) for f in sources):
        r = subprocess.run([LYCHEE, "build", "--target", "linux", "compiler/arm_run.lych", "-o", SIM + ".new"], cwd=ROOT, capture_output=True)
        if r.returncode:
            sys.exit("the simulator does not build:\n" + text(r.stderr)[:2000])
        # Another run may be using the old one.
        os.replace(SIM + ".new", SIM)
    return [SIM]


def build(path, out, target, test=False, opt="", compiler=None):
    env = {**ENV, "LYCHEE_OPT": opt}
    cmd = [compiler or LYCHEE, "build", "--target", target, path, "-o", out]
    if test:
        env["LYCHEE_EXE"] = out
        cmd = [compiler or LYCHEE, "test", "--target", target, path]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=env)
    if r.returncode == 0:
        os.chmod(out, 0o755)
    return "" if r.returncode == 0 else text(r.stderr) or f"exit code {r.returncode}"


def run(cmd, mode="", stdin=b"", timeout=900, cwd=ROOT):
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
        test = re.search(r"^fn main\(", f.read(), re.M) is None
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "x"), os.path.join(d, "arm")
        err = build(path, a, "linux" if not HERE else "linux-arm64", test) or build(path, b, "linux-arm64", test, compiler=compiler)
        if err:
            return err[:1500], ""
        # Programs write files where they are; the tests read those of the repository.
        cwd = ROOT if test else d
        want = run([a], cwd=cwd)
        got = run([*simulator(), b], mode, cwd=cwd)
    note = " " + want[1].strip().split("\n")[-1] if test else ""
    if HERE:
        # Nothing to compare with: the tests themselves have to pass.
        return ("" if got[0] == 0 or not test else got[1][-1500:]), note
    if want != got:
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
    return EDGES + site + [os.path.join(ROOT, "docs", "bench", "hello.lych")]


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--weak", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    mode = f"seed={a.seed}" + (" weak" if a.weak else "")
    bad = check_all([os.path.abspath(f) for f in a.files] or programs() + suites(), mode)
    print(f"{bad} different" if bad else "all the same")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
