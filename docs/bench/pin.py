"""Runs a program confined to one performance core at high priority and shows its output.

    python docs/bench/pin.py program.exe [arguments]

For programs that time themselves, such as micro.lych and math_bench.lych: on a processor
with fast and slow cores an unpinned run may land on a slow one and take twice as long.
Windows only; elsewhere use `taskset -c 2 program`.
"""
import ctypes
import os
import subprocess
import sys

p = subprocess.Popen([os.path.abspath(sys.argv[1])] + sys.argv[2:])
ctypes.windll.kernel32.SetProcessAffinityMask(int(p._handle), 4)
ctypes.windll.kernel32.SetPriorityClass(int(p._handle), 0x80)
sys.exit(p.wait())
