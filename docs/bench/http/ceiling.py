"""How many requests per second could any server answer on this machine, with this load program?

    python ceiling.py [server.exe] [--rounds 3] [--secs 3] [--port 18086]        (Windows)

Builds load.rs and bare.rs with rustc, and measures the bare servers of bare.rs, and the server
given, in turns: once with the server on processors 0 to 3 and the load on 4 to 11, as run.py
has them, and once with both on all. Prints the median of requests per second and how many
processors each side used, in the program and in the system. Every server is checked to be the
one that listens on the port.
"""
import argparse
import ctypes
import os
import re
import statistics
import subprocess
import tempfile
import time
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["LYCHEE_HOST"] = "127.0.0.1"
K = ctypes.windll.kernel32


def used(p):
    """Seconds of processor time of a process: in the system, in the program."""
    t = [wintypes.FILETIME() for _ in range(4)]
    K.GetProcessTimes(int(p._handle), *map(ctypes.byref, t))
    return [(x.dwHighDateTime << 32 | x.dwLowDateTime) / 1e7 for x in t[2:]]


def listens(pid, port):
    out = subprocess.run(["netstat", "-ano"], capture_output=True).stdout.decode("latin-1")
    return any(":%d " % port in x and "LISTENING" in x and x.split()[-1] == str(pid) for x in out.splitlines())


def measure(a, load, server, masks):
    s = subprocess.Popen(server + [str(a.port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        K.SetProcessAffinityMask(int(s._handle), masks[0])
        time.sleep(0.7)
        if not listens(s.pid, a.port):
            raise SystemExit("%s does not listen on port %d; does another program?" % (server[0], a.port))
        before = used(s)
        c = subprocess.Popen([load, "127.0.0.1:%d" % a.port, "64", str(a.secs)], stdout=subprocess.PIPE, text=True)
        K.SetProcessAffinityMask(int(c._handle), masks[1])
        out = c.communicate()[0]
        # The load program warms up for a second.
        t = a.secs + 1
        return [int(re.search(r"(\d+) requests/s", out).group(1))] + [(y - x) / t for x, y in zip(before, used(s))] + [x / t for x in used(c)]
    finally:
        s.kill()
        s.wait()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("server", nargs="?")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--secs", type=int, default=3)
    ap.add_argument("--port", type=int, default=18086)
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for name in ("load", "bare"):
            subprocess.run(["rustc", "-C", "opt-level=3", os.path.join(HERE, name + ".rs"), "-o", os.path.join(tmp, name + ".exe")], check=True)
        bare = os.path.join(tmp, "bare.exe")
        servers = {"threads": [bare, "threads"], "iocp, 4 threads": [bare, "iocp", "4"], "rio, 4 threads": [bare, "rio", "4"]}
        if a.server:
            servers = {os.path.basename(a.server): [os.path.abspath(a.server)], **servers}
        for title, masks in (("server on processors 0 to 3, load on 4 to 11", (0xF, 0xFF0)), ("both on all processors", ((1 << os.cpu_count()) - 1,) * 2)):
            got = {n: [] for n in servers}
            for _ in range(a.rounds):
                for n, cmd in servers.items():
                    got[n].append(measure(a, os.path.join(tmp, "load.exe"), cmd, masks))
            print(title)
            for n, runs in got.items():
                m = [statistics.median(r[i] for r in runs) for i in range(5)]
                print("  %-16s %7d requests/s; processors: server %.1f (system %.1f), load %.1f (system %.1f)" % (n, m[0], m[1] + m[2], m[1], m[3] + m[4], m[3]), flush=True)


if __name__ == "__main__":
    main()
