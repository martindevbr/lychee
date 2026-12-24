"""How long the compiler takes for small programs, a site and a program full of loops, on Windows and Linux.

    python docs/bench/build_time.py [--runs N] name=path/to/lychee [name=path ...]

For each compiler and program: the whole process of `lychee check`, `build` and `run`, as a shell
sees it, and the time that `build` says it spent inside (LYCHEE_TIME). `start` is `lychee
version`, the start of the executable of the compiler alone. `run, same` runs a program that was
run before; `run, new` one that no one has seen, whose start on Windows includes the look that
the virus scanner takes at every new executable: that share is `scan`, the first start of a new
executable less a later one. The compilers take turns, run by run. Medians, with the best in brackets.
"""
import os
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
PROGRAMS = ["examples/hello.lych", "docs/bench/numbers.lych", "docs/bench/words.lych", "templates/site/main.lych", "docs/bench/linalg.lych"]


def timed(cmd, env=None):
    start = time.perf_counter()
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=env)
    spent = (time.perf_counter() - start) * 1000
    if r.returncode:
        sys.exit("%s: exit code %d\n%s" % (cmd, r.returncode, r.stderr.decode("utf-8", "replace")[:800]))
    return spent, r


def main():
    args = sys.argv[1:]
    runs = 21
    if args and args[0] == "--runs":
        runs, args = int(args[1]), args[2:]
    compilers = [a.split("=", 1) for a in args]
    compilers = [(n, os.path.abspath(p)) for n, p in compilers]
    seen = {}

    def note(name, program, what, ms):
        seen.setdefault((name, program, what), []).append(ms)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for k in range(runs):
            for name, lychee in compilers:
                note(name, "", "start", timed([lychee, "version"])[0])
                for path in PROGRAMS:
                    note(name, path, "check", timed([lychee, "check", path])[0])
                    out = os.path.join(d, "p" + EXE)
                    note(name, path, "build", timed([lychee, "build", path, "-o", out])[0])
                    said = timed([lychee, "build", path, "-o", out], dict(os.environ, LYCHEE_TIME="1"))[1].stderr.decode()
                    note(name, path, "inside", sum(int(x) for x in re.findall(r" (\d+) ms", said)))
                # The first program only: the others run for a tenth of a second themselves.
                path = PROGRAMS[0]
                timed([lychee, "run", path])
                note(name, path, "run, same", timed([lychee, "run", path])[0])
                new = os.path.join(d, "n%d.lych" % random.randrange(10 ** 9))
                with open(new, "w", encoding="utf-8", newline="\n") as f:
                    f.write('fn main() { println("hello %d") }\n' % random.randrange(10 ** 9))
                exe = new[:-5] + EXE
                timed([lychee, "build", new, "-o", exe])
                first = timed([exe])[0]
                again = timed([exe])[0]
                note(name, path, "scan", first - again)
                note(name, path, "the program", again)
                with open(new, "a", encoding="utf-8", newline="\n") as f:
                    f.write("// %d\nfn other() int { return %d }\n" % (k, k))
                with open(new, encoding="utf-8") as f:
                    text = f.read().replace("hello ", "hello again ")
                with open(new, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
                note(name, path, "run, new", timed([lychee, "run", new])[0])
    for (name, program, what), t in seen.items():
        print("%-10s %-24s %-12s %7.1f ms  (%.1f)" % (name, os.path.basename(program), what, statistics.median(t), min(t)))


main()
