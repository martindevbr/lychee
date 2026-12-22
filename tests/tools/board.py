"""Programs for the ESP32-S3 on a real board, against native ones.

    python tests/tools/board.py                     the suites and examples that chip.py runs
    python tests/tools/board.py tests/core.lych     these files only
    python tests/tools/board.py --run file.lych [arguments]    prints what the board says
    python tests/tools/board.py --bench             cycles of small programs

Every program goes into RAM over the serial port (rom_serial.py): the flash memory of the board
is not written. LYCHEE_BOARD names the port and the MAC address of the only board that is used.
Test blocks that need more RAM than the chip has are left out on both sides, and counted.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import time

import chip
import rom_serial
from wasm import ROOT, lyc

SPEED = 2000000
# Test suites go deeper than a firmware does.
STACK = 48 << 10
# Seconds that a program may run.
LIMIT = 120


class Runs:
    """Runs programs one after the other on the board."""

    def __init__(self):
        self.board = rom_serial.Board()
        self.count = 0

    def close(self):
        self.board.close()

    def image(self, data, stdin=b"", limit=None):
        """Output and exit code of an image for RAM; the code is None when it did not end."""
        b = self.board
        for turn in range(3):
            try:
                b.connect()
                b.speed(SPEED)
                b.load(data)
                break
            except RuntimeError as e:
                if turn == 2:
                    raise
                print(f"board: {e}; again", file=sys.stderr)
        self.count += 1
        if stdin is not None:
            # The end of the input is the byte 4.
            time.sleep(0.05)
            for k in range(0, len(stdin), 64):
                b.p.write(stdin[k:k + 64])
                time.sleep(0.01)
            b.p.write(b"\x04")
        out = b""
        end = time.time() + (limit or LIMIT)
        while time.time() < end:
            d = b.read()
            out += d
            if len(out) > 1 and out[-2] == 4:
                time.sleep(0.03)
                if not b.p.in_waiting:
                    return out[:-2], out[-1]
        return out, None


RUNS = None


def runs():
    global RUNS
    RUNS = RUNS or Runs()
    return RUNS


def build(path, test=False, args=(), opt="", env=None):
    """The image for RAM of a program, or the message of the compiler."""
    with tempfile.TemporaryDirectory() as d:
        ram = os.path.join(d, "a.ram")
        env = {**chip.wasm.ENV, "LYCHEE_STACK": str(STACK), "LYCHEE_OPT": opt, "LYCHEE_EXE": ram, **(env or {})}
        r = subprocess.run([lyc(), "test" if test else "run", "--target", "esp32s3", path, *args], cwd=ROOT, capture_output=True, env=env)
        if r.returncode:
            return None, chip.text(r.stderr)
        with open(ram, "rb") as f:
            return f.read(), ""


def result(path, test=False, args=(), stdin=b"", timeout=None, opt=""):
    """Compiles path and runs it on the board, as chip.result does in the simulator."""
    data, err = build(path, test, args, opt)
    if data is None:
        return subprocess.CompletedProcess([], 1, "", err)
    out, code = runs().image(data, stdin or None, timeout)
    out = chip.text(out)
    if code is None:
        return subprocess.CompletedProcess([], 1, out, f"it did not end\n{out[-600:]}")
    if "trap: out of memory" in out:
        return subprocess.CompletedProcess([], code, out, chip.TIGHT + " " + out[out.index("trap: out"):][:200])
    return subprocess.CompletedProcess([], code, out, "")


def bench(a):
    """Cycles at 160 MHz of the pieces of chip_bench.lych, measured on the chip by its timer."""
    import flash_run
    with open(os.path.join(ROOT, "tests/tools/chip_bench.lych"), encoding="utf-8", newline="") as f:
        src = f.read().replace("\r\n", "\n")
    work = src[:src.index("fn main()")]
    calls = dict(re.findall(r'what == "(\w+)" \{ println\((.*)\) \}', src))
    body = "".join(f'\tt{k} := time_us()\n\tr{k} := {c}\n\tprintln("{n}", time_us() - t{k}, r{k})\n' for k, (n, c) in enumerate(calls.items()))
    use = "tests/tools/chip_bench_part.lych"
    with open(os.path.join(ROOT, use), "w", encoding="utf-8", newline="\n") as f:
        f.write('import "std/chip"\n' + work + "fn main() {\n" + body + "}\n")
    try:
        if a.flash:
            out = chip.text(flash_run.run(use))
        else:
            out = result(use).stdout
    finally:
        os.remove(os.path.join(ROOT, use))
    for line in out.split("\n"):
        p = line.split()
        if len(p) == 3 and p[0] in calls:
            print(f"| {p[0]} | {int(p[1]) * 160:,} | {p[2]}")
    if "trap" in out:
        print(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--test", action="store_true", help="with --run: the test blocks of the file")
    ap.add_argument("--bench", action="store_true")
    ap.add_argument("--flash", action="store_true", help="with --bench: from the flash memory, which is written")
    ap.add_argument("--limit", type=float, help="seconds that a program may run")
    a, rest = ap.parse_known_args()
    global LIMIT
    LIMIT = a.limit or LIMIT
    try:
        if a.bench:
            return bench(a)
        if a.run:
            t = time.time()
            r = result(a.files[0], a.test, a.files[1:] + rest)
            print(r.stdout, end="")
            if r.stderr and not r.stdout.endswith(r.stderr):
                print(r.stderr)
            print(f"[exit code {r.returncode}, {time.time() - t:.1f} s]")
            return
        chip.result = result
        bad = chip.check_all([os.path.abspath(f) for f in a.files] or chip.suites() + chip.programs())
        print(f"{bad} different" if bad else "all the same")
        sys.exit(1 if bad else 0)
    finally:
        if RUNS:
            RUNS.close()


if __name__ == "__main__":
    main()
