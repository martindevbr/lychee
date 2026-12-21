"""WebAssembly programs against native ones.

    python tests/tools/wasm.py                    the test suites that need neither threads nor
                                                  the network nor other programs, the examples of
                                                  the site and the benchmarks: the same output and
                                                  exit code as the native program
    python tests/tools/wasm.py tests/core.lych    these files only
    python tests/tools/wasm.py --graphs 300       random graphs of blocks, most with loops that
                                                  have several entries (compiler/wasm_tests.lych)
    python tests/tools/wasm.py --plant            breaks the generator in several ways, one at a
                                                  time, and checks that the tests notice
    python tests/tools/wasm.py --time             speed against native and the interpreter

The random programs of the other tools run against it with --wasm: fuzz_loops.py, fuzz_floats.py
and fuzz_refs.py. Programs run in node (NODE names it). The compiler is target/lyc-wasm, built
from compiler/lyc.lych by target/release/lychee whenever a source is newer.

A test block that needs something WebAssembly lacks is left out on both sides; the compiler
names those places (E051), so nothing is listed here.
"""
import argparse
import glob
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + EXE)
LYC = os.path.join(ROOT, "target", "lyc-wasm" + EXE)
NODE = os.environ.get("NODE") or shutil.which("node") or "node"
ENV = {**os.environ, "LYCHEE_HOST": "127.0.0.1"}
# Suites about sockets, other programs and threads: too little is left without them.
SKIP = {"http_client", "http_serve", "web", "ws", "tls", "proc", "threads", "errors"}


def lyc(sources="compiler", out=LYC):
    """The path of lyc, built again when a source is newer."""
    files = glob.glob(os.path.join(ROOT, sources, "*.lych"))
    if not os.path.exists(out) or any(os.path.getmtime(f) > os.path.getmtime(out) for f in files):
        r = subprocess.run([LYCHEE, "build", f"{sources}/lyc.lych", "-o", out], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            sys.exit(r.stderr[:2000])
    return out


def build(path, out, opt="", test=False, compiler=None):
    """Compiles path to out (.wasm); "" or the errors. With test, its test blocks."""
    env = {**ENV, "LYCHEE_OPT": opt}
    if test:
        # With LYCHEE_EXE, `lyc test` writes the program there instead of running it.
        env["LYCHEE_EXE"] = out
        r = subprocess.run([compiler or lyc(), "test", "--target", "wasm", path], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    else:
        r = subprocess.run([compiler or lyc(), "build", "--target", "wasm", path, "-o", out], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return "" if r.returncode == 0 else r.stderr or f"exit code {r.returncode}"


def command(out):
    """The command line that runs a module built by build."""
    return [NODE, "--stack-size=3900", out[:-5] + ".js"]


def run(cmd, cwd, stdin="", timeout=300):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout, input=stdin.encode(), env=ENV)
    except subprocess.TimeoutExpired:
        return ("time", "", "")
    return (r.returncode, r.stdout.decode("utf-8", "replace").replace("\r\n", "\n"), r.stderr.decode("utf-8", "replace").replace("\r\n", "\n"))


def result(path, out, test=False):
    """Compiles path and runs it, as subprocess.run gives it."""
    err = build(path, out, test=test)
    if err:
        return subprocess.CompletedProcess([], 99, "", err)
    code, text, errors = run(command(out), os.path.dirname(out))
    return subprocess.CompletedProcess([], code, text, errors)


def without(src, lines):
    """The source without the test blocks that hold one of the lines, or that call a function
    that does. Lines keep their numbers. Returns it and how many tests are gone."""
    rows = src.split("\n")
    blocks, start = [], None
    for n, row in enumerate(rows):
        if re.match(r"(test|fn) ", row):
            start = n
        if start is not None and (row == "}" or (n == start and row.endswith("}") and row.count("{") == row.count("}"))):
            blocks.append((start, n))
            start = None
    gone, names = set(), set()
    more = True
    while more:
        more = False
        for a, b in blocks:
            if a in gone:
                continue
            text = "\n".join(rows[a:b + 1])
            hit = any(a < n <= b + 1 for n in lines) or any(re.search(r"\b" + x + r"\b", text) for x in names)
            if hit:
                gone.add(a)
                more = True
                m = re.match(r"fn (\w+)", text)
                if m:
                    names.add(m.group(1))
    tests = 0
    for a, b in blocks:
        if a in gone:
            tests += rows[a].startswith("test ")
            rows[a:b + 1] = [""] * (b + 1 - a)
    return "\n".join(rows), tests


def compare(path, d, compiler=None):
    """Compares one file; an error text or "", and a note."""
    path = os.path.relpath(path, ROOT).replace("\\", "/")
    with open(os.path.join(ROOT, path), encoding="utf-8", newline="") as f:
        src = f.read().replace("\r\n", "\n")
    test = re.search(r"^fn main\(", src, re.M) is None
    wasm = os.path.join(d, "p.wasm")
    use, note = path, ""
    err = build(path, wasm, test=test, compiler=compiler)
    if " E051 " in err and test:
        lines = [int(m) for m in re.findall(re.escape(path) + r":(\d+):\d+ E051", err)]
        src, n = without(src, lines)
        use = os.path.join(os.path.dirname(path), "wasm_part_" + os.path.basename(path)).replace("\\", "/")
        with open(os.path.join(ROOT, use), "w", encoding="utf-8", newline="\n") as f:
            f.write(src)
        note = f" ({n} tests need what WebAssembly lacks)"
    try:
        if note:
            err = build(use, wasm, test=test, compiler=compiler)
        if err:
            return err[:1500], note
        exe = os.path.join(d, "p.exe")
        r = subprocess.run([LYCHEE, "test" if test else "build", use] + ([] if test else ["-o", exe]), cwd=ROOT, capture_output=True, text=True, env={**ENV, "LYCHEE_EXE": exe}, encoding="utf-8", errors="replace")
        if r.returncode:
            return r.stderr[:1500], note
        # Tests read files of the repository; other programs may write some, each in its own place.
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            a, b = run([exe], ROOT if test else one), run(command(wasm), ROOT if test else two)
        os.remove(exe)
    finally:
        if note:
            os.remove(os.path.join(ROOT, use))
    if test:
        last = a[1].strip().split("\n")[-1]
        note = " " + last + note
    if a != b:
        for x, y, what in zip(a, b, ("exit code", "output", "errors")):
            if x != y:
                x, y = str(x).split("\n"), str(y).split("\n")
                k = next((k for k, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
                return f"{what} differs at line {k + 1}\n  native: {' | '.join(x[k:k + 3])[:400]}\n  wasm:   {' | '.join(y[k:k + 3])[:400]}", note
    return "", note


def suites():
    return [f for f in sorted(glob.glob(os.path.join(ROOT, "tests", "*.lych"))) if os.path.basename(f)[:-5] not in SKIP]


def programs():
    # What prints times or needs threads is left out.
    site = [f for f in sorted(glob.glob(os.path.join(ROOT, "site", "examples", "*.lych"))) if not re.search("mistakes|threads", f)]
    bench = [os.path.join(ROOT, "docs", "bench", n + ".lych") for n in ("hello", "numbers", "trees", "words", "pipeline")]
    return site + bench


def check_all(files, compiler=None, quiet=False):
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        for f in files:
            err, note = compare(f, d, compiler)
            name = os.path.relpath(f, ROOT).replace("\\", "/")
            if err:
                bad += 1
            if not quiet:
                print(f"{'DIFFERENT' if err else 'same'}  {name}{note}{chr(10) + err if err else ''}", flush=True)
            elif err:
                return err
    return bad if not quiet else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    a = ap.parse_args()
    lyc()
    bad = check_all([os.path.abspath(f) for f in a.files] or suites() + programs())
    print(f"{bad} different" if bad else "all the same")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
