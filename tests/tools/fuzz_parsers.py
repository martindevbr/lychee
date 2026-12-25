"""Broken input for every parser of the standard library, with each access to memory checked.

    python3 tests/tools/fuzz_parsers.py [--seed N] [--cases N] [--jobs N] [--only a,b] [path to lychee]

Runs tests/fuzz/parsers.lych under LYCHEE_INTERP=check, on Linux only: that is where the
checking mode has sockets and files. --cases is multiplied by a weight per target, since a case
of a small parser takes far less time than one of the database. A target fails when a case stops
with a runtime error, touches memory that is not its own, takes too long, or gives a
result that cannot be right. The line to run one case again is printed.
"""

import argparse
import concurrent.futures
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROGRAM = os.path.join(ROOT, "tests", "fuzz", "parsers.lych")
CERTS = os.path.join(ROOT, "tests", "x509.lych")

TARGETS = {
    "json": 4, "rows": 4, "form": 4, "url": 4, "csv": 4, "encoding": 4, "numbers": 4, "template": 2, "regex": 1,
    "multipart": 4, "request": 4, "response": 4, "pieces": 4, "events": 4, "postgres": 6, "oauth": 2, "mail": 4, "ai": 6, "net": 1, "ws": 2, "wire": 4, "pem": 1, "x509": 0.3, "signature": 0.1,
    "hello": 4, "records": 1, "db": 0.5, "compress": 1, "zip": 1, "xlsx": 2,
    "zones": 1, "dates": 4, "exact": 2,
}


def run(lychee, target, seed, first, count, limit):
    with tempfile.TemporaryDirectory(prefix="lychee-fuzz-") as d:
        cmd = [lychee, "run", PROGRAM, target, str(seed), str(first), str(count), d, CERTS]
        env = dict(os.environ, LYCHEE_INTERP="check", LYCHEE_HOST="127.0.0.1")
        try:
            r = subprocess.run(cmd, cwd=d, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=limit)
            code, out, err = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired as e:
            code, out, err = "time limit", e.stdout or b"", e.stderr or b""
        lines = out.decode("utf-8", "replace").split()
        return code, lines[-1] if lines else "none", err.decode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--cases", type=int, default=200)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--limit", type=int, default=600, help="seconds for one target")
    ap.add_argument("--only", default="")
    ap.add_argument("lychee", nargs="?", default=os.path.join(ROOT, "target", "release", "lychee"))
    a = ap.parse_args()
    if not sys.platform.startswith("linux"):
        sys.exit("fuzz_parsers.py runs on Linux (or in WSL)")
    lychee = os.path.abspath(a.lychee)
    names = [n for n in a.only.split(",") if n] or list(TARGETS)
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        jobs = {}
        for n in names:
            count = max(1, int(a.cases * TARGETS[n]))
            jobs[n] = (count, pool.submit(run, lychee, n, a.seed, a.first, count, a.limit))
        for n, (count, job) in jobs.items():
            code, last, err = job.result()
            if code == 0:
                print("%-10s %6d cases, no failure" % (n, count), flush=True)
                continue
            failed += 1
            print("%-10s FAILED (%s), last case %s\n%s" % (n, code, last, err[-6000:]))
            print("  again: python3 tests/tools/fuzz_parsers.py --only %s --seed %d --first %s --cases 1" % (n, a.seed, last), flush=True)
    sys.exit(failed > 0)


if __name__ == "__main__":
    main()
