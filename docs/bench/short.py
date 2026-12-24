"""Runs builds of short.lych in turn and prints the median of their nanoseconds for one call.

    LYCHEE_OPT=bytes lychee build docs/bench/short.lych -o off.exe
    lychee build docs/bench/short.lych -o on.exe
    python docs/bench/short.py off=off.exe on=on.exe [--rounds 9]

On one processor at high priority. A `!` marks where the last program is slower than the first by
more than 3% and more than 1 ns, with fewer than 64 turns.
"""
import ctypes
import os
import statistics
import subprocess
import sys

rounds = 9
progs = []
args = sys.argv[1:]
while args:
    a = args.pop(0)
    if a == "--rounds":
        rounds = int(args.pop(0))
    else:
        progs.append(a.split("=", 1))
if not progs:
    sys.exit(__doc__)
if os.name == "nt":
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetProcessAffinityMask(ctypes.c_void_p(k.GetCurrentProcess()), 4)
    k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x80)
else:
    os.sched_setaffinity(0, {max(os.sched_getaffinity(0))})
took = {}
for i in range(rounds):
    for name, exe in progs if i % 2 else progs[::-1]:
        for line in subprocess.run([os.path.abspath(exe)], capture_output=True, text=True, check=True).stdout.splitlines():
            kind, n, ns = line.split()
            took.setdefault((kind, int(n)), {}).setdefault(name, []).append(float(ns))
kinds = list(dict.fromkeys(k for k, _ in took))
sizes = sorted({n for _, n in took})
print("| Turns: %s | %s |" % ("/".join(n for n, _ in progs), " | ".join(str(n) for n in sizes)))
print("|---|" + "---:|" * len(sizes))
for kind in kinds:
    row = []
    for n in sizes:
        m = [statistics.median(took[kind, n][name]) for name, _ in progs]
        slow = n < 64 and m[-1] > m[0] * 1.03 and m[-1] > m[0] + 1
        row.append("/".join("%.1f" % x for x in m) + "!" * slow)
    print("| %s | %s |" % (kind, " | ".join(row)))
