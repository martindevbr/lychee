"""Times the CPU-parallel benchmark with 1, 2, 4, 8 and 12 threads, median of 5 runs each.

    python par_time.py name=program.exe ...

Windows only. Each run gets high priority, and up to 8 threads run on the 8 logical
processors of the performance cores (0-7); 12 threads run on all 12, including the four
efficiency cores. Without this, Windows may put a lone thread on an efficiency core.
"""
import ctypes, os, statistics, subprocess, sys, time

k = ctypes.windll.kernel32
for arg in sys.argv[1:]:
    name, path = arg.split("=", 1)
    row = []
    for t in [1, 2, 4, 8, 12]:
        times = []
        for _ in range(5):
            s = time.perf_counter()
            p = subprocess.Popen([os.path.abspath(path), str(t)], stdout=subprocess.PIPE, text=True)
            k.SetProcessAffinityMask(int(p._handle), 0xFF if t <= 8 else 0xFFF)
            k.SetPriorityClass(int(p._handle), 0x80)
            out = p.communicate()[0].strip()
            times.append(time.perf_counter() - s)
        row.append(f"{t:2} threads {statistics.median(times):6.3f} s")
    print(f"{name:8} result {out}: " + ", ".join(row), flush=True)
