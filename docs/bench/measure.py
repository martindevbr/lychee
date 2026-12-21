"""Times the benchmark executables pinned to one core, to keep machine noise out.

Usage (Windows): build the programs first, then
    python measure.py name=path.exe name=path.exe ...
    python measure.py --runs 31 old=a.exe new=b.exe
Prints the median and the best of the runs (15 by default) for each, in milliseconds.
The programs take turns, run by run, so that a change in the machine's load or clock
speed during the measurement hits all of them alike.
"""
import ctypes
import os
import statistics
import subprocess
import sys
import time

kernel32 = ctypes.windll.kernel32


def once(path):
    start = time.perf_counter()
    p = subprocess.Popen([os.path.abspath(path)], stdout=subprocess.DEVNULL)
    kernel32.SetProcessAffinityMask(int(p._handle), 4)
    kernel32.SetPriorityClass(int(p._handle), 0x80)
    p.wait()
    return (time.perf_counter() - start) * 1000


def main():
    args = sys.argv[1:]
    runs = 15
    if args and args[0] == "--runs":
        runs = int(args[1])
        args = args[2:]
    progs = [a.split("=", 1) for a in args]
    times = {name: [] for name, _ in progs}
    for _ in range(runs):
        for name, path in progs:
            times[name].append(once(path))
    for name, _ in progs:
        t = times[name]
        print(f"{name:14} median {statistics.median(t):6.1f} ms   best {min(t):6.1f} ms")


if __name__ == "__main__":
    main()
