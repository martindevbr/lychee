"""Times the benchmark executables pinned to one core, to keep machine noise out.

Usage (Windows): build the programs first, then
    python measure.py name=path.exe name=path.exe ...
Prints the median and the best of 15 runs for each, in milliseconds.
"""
import ctypes
import os
import statistics
import subprocess
import sys
import time

kernel32 = ctypes.windll.kernel32


def run(path, runs=15):
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        p = subprocess.Popen([os.path.abspath(path)], stdout=subprocess.DEVNULL)
        kernel32.SetProcessAffinityMask(int(p._handle), 4)
        kernel32.SetPriorityClass(int(p._handle), 0x80)
        p.wait()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times), min(times)


for arg in sys.argv[1:]:
    name, path = arg.split("=", 1)
    median, best = run(path)
    print(f"{name:14} median {median:6.0f} ms   best {best:6.0f} ms")
