"""Requests per second and the slowest 1% of a site of std/web, on one thread and on many.

    python docs/bench/http/sites.py [--rounds 3] [--secs 4] [--connections 32] [--kinds read,write,mix,think]
                                    [--cpus N]

Builds sites.lych, starts the site in both forms in turns, and prints the median of each. The load runs on
the same machine and takes a good part of it. --cpus: the site may use so many processors (Linux, and
Windows by its affinity). Needs target/release/lychee.
"""
import argparse
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
EXE = ".exe" if os.name == "nt" else ""


def pin(p, n):
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetProcessAffinityMask(int(p._handle), (1 << n) - 1)
    else:
        os.sched_setaffinity(p.pid, range(n))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--secs", type=int, default=4)
    ap.add_argument("--connections", type=int, default=32)
    ap.add_argument("--kinds", default="read,write,mix,think")
    ap.add_argument("--cpus", type=int, default=0)
    ap.add_argument("--port", type=int, default=18190)
    ap.add_argument("--with", dest="other", help="another program built from sites.lych, as a third form")
    a = ap.parse_args()
    env = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        exe = os.path.join(tmp, "sites" + EXE)
        one = os.path.join(tmp, "one" + EXE)
        source = open(os.path.join(HERE, "sites.lych"), encoding="utf-8").read()
        assert source.count("	// app.calls") == 1
        with open(os.path.join(tmp, "one.lych"), "w", encoding="utf-8", newline="\n") as f:
            f.write(source.replace("	// app.calls", "	app.calls"))
        for path, to in ((os.path.join(HERE, "sites.lych"), exe), (os.path.join(tmp, "one.lych"), one)):
            subprocess.run([os.path.join(ROOT, "target", "release", "lychee" + EXE), "build", path, "-o", to], check=True, stdout=subprocess.DEVNULL)
        forms = {"one": one, "many": exe}
        if a.other:
            forms["other"] = os.path.abspath(a.other)
        for kind in a.kinds.split(","):
            got = {f: [] for f in forms}
            for _ in range(a.rounds):
                for form, prog in forms.items():
                    with open(os.path.join(tmp, "log.txt"), "w") as log:
                        s = subprocess.Popen([prog, "serve", str(a.port)], cwd=tmp, env=env, stdout=log, stderr=log)
                    try:
                        if a.cpus:
                            pin(s, a.cpus)
                        time.sleep(1)
                        r = subprocess.run([exe, "load", str(a.port), str(a.connections), str(a.secs), kind], env=env, capture_output=True, text=True, timeout=a.secs + 60)
                        nums = [int(x) for x in re.findall(r"-?\d+", r.stdout)]
                        if len(nums) != 4:
                            sys.exit("%s %s: %s %s" % (kind, form, r.stdout, r.stderr))
                        if nums[3]:
                            # Windows gives connections up in bad phases of its loopback (docs/TESTING.md).
                            print("%s %s: %d answers missing, not counted" % (kind, form, nums[3]), flush=True)
                        else:
                            got[form].append(nums)
                    finally:
                        s.kill()
                        s.wait()
            for form, xs in got.items():
                if not xs:
                    continue
                print("%-6s %-5s %7d requests/s, median %3d ms, slowest 1%% from %3d ms" % (kind, form, statistics.median(x[0] for x in xs), statistics.median(x[1] for x in xs), statistics.median(x[2] for x in xs)), flush=True)


if __name__ == "__main__":
    main()
