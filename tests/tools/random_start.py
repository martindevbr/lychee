"""Programs that start at the same instant get different random numbers, and so do their threads.

    python tests/tools/random_start.py [--programs 200] [target/release/lychee]

Each prints the first number of random() in the main thread and in three others.
All have to differ. With random_seed they have to be the same.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
PROGRAM = r'''
import "std/time"

fn first(out chan int) { send(out, random(9000000000000000000)) }

fn main() {
	// Until the moment that all were told, or with a seed.
	if args()[0] == "at" {
		at := parse_int(args()[1]) or 0
		while unix_ms() < at { }
	} else {
		random_seed(parse_int(args()[1]) or 0)
	}
	out := make(chan int)
	println(random(9000000000000000000))
	for _ in 0..3 { spawn(first, out) }
	for _ in 0..3 { println(recv(out) or 0) }
}
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--programs", type=int, default=200)
    ap.add_argument("lychee", nargs="?", default=os.path.join(ROOT, "target", "release", "lychee" + EXE))
    a = ap.parse_args()
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "main.lych"), "w", encoding="utf-8", newline="\n") as f:
            f.write(PROGRAM)
        exe = os.path.join(d, "main" + EXE)
        subprocess.run([os.path.abspath(a.lychee), "build", "main.lych", "-o", exe], cwd=d, check=True, stdout=subprocess.DEVNULL)
        at = str(int(time.time() * 1000) + 1500 + 15 * a.programs)
        ps = [subprocess.Popen([exe, "at", at], stdout=subprocess.PIPE, text=True) for _ in range(a.programs)]
        got = [p.communicate(timeout=120)[0].split() for p in ps]
        numbers = [int(n) for g in got for n in g]
        if len(numbers) != 4 * a.programs or len(set(numbers)) != len(numbers):
            bad += 1
            print(f"FAIL: {len(numbers)} numbers, {len(set(numbers))} different")
        # Each bit is set about as often as not: five times the usual deviation is too much.
        for bit in range(60):
            n = sum(x >> bit & 1 for x in numbers)
            if abs(n - len(numbers) / 2) > 2.5 * len(numbers) ** 0.5 and bit < 58:
                bad += 1
                print(f"FAIL: bit {bit} is set in {n} of {len(numbers)}")
        same = {subprocess.run([exe, "seed", "7"], capture_output=True, text=True).stdout.split()[0] for _ in range(5)}
        if len(same) != 1:
            bad += 1
            print("FAIL: random_seed(7) gives different numbers")
    print(f"random start: {a.programs} programs at once, {bad} failed")
    return bad != 0


if __name__ == "__main__":
    sys.exit(main())
