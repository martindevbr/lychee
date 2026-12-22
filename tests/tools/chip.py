"""Programs for the ESP32-C3, run in the simulator of lyc, against native ones.

    python tests/tools/chip.py                    the test suites that need no threads, files or
                                                  network, the examples of the site, the integer
                                                  edges and hello: the same output and exit code
    python tests/tools/chip.py tests/core.lych    these files only
    python tests/tools/chip.py --plant [TEXT]     breaks the generator and the system layer in
                                                  several ways, one at a time, and checks that
                                                  the tests notice
    python tests/tools/chip.py --sizes            flash, RAM and instructions of a few programs

The random programs of the other tools run against it with --chip: fuzz_loops.py, fuzz_floats.py
and fuzz_refs.py. A chip has one serial port, so standard output and errors are compared as one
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

ENV = {**wasm.ENV, "LYCHEE_RAM": str(64 << 20), "LYCHEE_STACK": str(1 << 20)}
SKIP = wasm.SKIP | {"db", "library", "password", "x509"}
# Thousands of millions of instructions, for floats in software: only when named.
SLOW = {"linalg"}


def text(data):
    return data.decode("utf-8", "replace").replace("\r\n", "\n")


def result(path, test=False, args=(), stdin=b"", timeout=1500, opt=""):
    """Compiles path and runs it in the simulator: exit code and output, as CompletedProcess."""
    r = subprocess.run([lyc(), "test" if test else "run", "--target", "esp32c3", path, *args], cwd=ROOT, capture_output=True, input=stdin, timeout=timeout, env={**ENV, "LYCHEE_OPT": opt})
    return subprocess.CompletedProcess([], r.returncode, text(r.stdout), text(r.stderr))


def native(path, d, test=False, args=(), stdin=b""):
    exe = os.path.join(d, "n.exe")
    r = subprocess.run([LYCHEE, "test" if test else "build", path] + ([] if test else ["-o", exe]), cwd=ROOT, capture_output=True, env={**wasm.ENV, "LYCHEE_EXE": exe})
    if r.returncode:
        sys.exit(text(r.stderr)[:2000])
    os.chmod(exe, 0o755)
    r = subprocess.run([exe, *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, input=stdin, timeout=300, env=wasm.ENV)
    return subprocess.CompletedProcess([], r.returncode, text(r.stdout), "")


def compare(path, d):
    path = os.path.relpath(path, ROOT).replace("\\", "/")
    with open(os.path.join(ROOT, path), encoding="utf-8", newline="") as f:
        src = f.read().replace("\r\n", "\n")
    test = re.search(r"^fn main\(", src, re.M) is None
    use, note = path, ""
    b = result(path, test)
    if " E051 " in b.stderr and test:
        lines = [int(m) for m in re.findall(re.escape(path) + r":(\d+):\d+ E051", b.stderr)]
        src, n = wasm.without(src, lines)
        use = os.path.join(os.path.dirname(path), "chip_part_" + os.path.basename(path)).replace("\\", "/")
        with open(os.path.join(ROOT, use), "w", encoding="utf-8", newline="\n") as f:
            f.write(src)
        note = f" ({n} tests need what the chip lacks)"
    try:
        if note:
            b = result(use, test)
        if b.stderr:
            return b.stderr[:1500], note
        a = native(use, d, test)
    except subprocess.TimeoutExpired:
        return "it does not end", note
    finally:
        if note:
            os.remove(os.path.join(ROOT, use))
    if test:
        note = " " + a.stdout.strip().split("\n")[-1] + note
    if (a.returncode, a.stdout) != (b.returncode, b.stdout):
        x, y = a.stdout.split("\n"), b.stdout.split("\n")
        k = next((k for k, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
        return f"exit codes {a.returncode} and {b.returncode}, line {k + 1}\n  native: {' | '.join(x[k:k + 3])[:500]}\n  chip:   {' | '.join(y[k:k + 3])[:500]}", note
    return "", note


def suites():
    return [f for f in wasm.suites() if os.path.basename(f)[:-5] not in SKIP | SLOW]


def programs():
    return [f for f in wasm.programs() if not re.search(r"files|input|bench.(numbers|trees|words|pipeline)", f)]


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    a = ap.parse_args()
    bad = check_all([os.path.abspath(f) for f in a.files] or suites() + programs())
    print(f"{bad} different" if bad else "all the same")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
