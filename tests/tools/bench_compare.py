"""Runs tests/tools/bench_modules.lych with two compilers, turn about, and compares.

    python tests/tools/bench_compare.py OLD_LYCHEE NEW_LYCHEE [filter] [--runs N]

The standard library is inside the compiler, so two builds of the compiler are
two versions of the library. Each run is pinned to one processor core (on
Windows) and the two take turns, so that a busy moment of the machine falls on
both. For every line of the benchmark it prints the median and the best time
of each side and the ratio of the medians. Differences under 5% are noise.
"""
import argparse
import os
import statistics
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BENCH = os.path.join(ROOT, "tests", "tools", "bench_modules.lych")


def run(lychee, pattern):
    cmd = [os.path.abspath(lychee), "run", BENCH] + ([pattern] if pattern else [])
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, cwd=ROOT)
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetProcessAffinityMask(int(p._handle), 4)
    out = p.communicate()[0].decode("latin-1")
    res = {}
    for line in out.splitlines():
        if " ms " in line:
            name, rest = line.rsplit(" ms ", 1)[0].rsplit(None, 1)
            res[name.strip()] = int(rest)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("filter", nargs="?", default="")
    ap.add_argument("--runs", type=int, default=5)
    args = ap.parse_args()
    old, new = {}, {}
    for _ in range(args.runs):
        for side, exe in ((old, args.old), (new, args.new)):
            for name, ms in run(exe, args.filter).items():
                side.setdefault(name, []).append(ms)
    print("%-34s %18s %18s   %s" % ("", "old median/best", "new median/best", "new/old"))
    for name in old:
        if name not in new:
            continue
        a, b = statistics.median(old[name]), statistics.median(new[name])
        print("%-34s %9.0f /%5d ms %9.0f /%5d ms   %5.2f" % (name, a, min(old[name]), b, min(new[name]), b / a if a else 0))


if __name__ == "__main__":
    main()
