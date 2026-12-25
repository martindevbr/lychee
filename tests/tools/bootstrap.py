"""The bootstrap: the compiler written in Lychee builds itself, and then the test suite.

    lyc1 = compiler/lyc.lych built by target/release/lychee
    lyc2 = the same built by lyc1
    lyc3 = the same built by lyc2

The three files must be identical. Run from anywhere after `lychee run tools/build.lych`:

    python tests/tools/bootstrap.py                  build the three, for this system and, on
                                                     Windows, for Linux inside WSL as well
    python tests/tools/bootstrap.py --suite          then run every test file with lyc2, and
                                                     check that it reports errors as lychee does
    python tests/tools/bootstrap.py --time           then compare times and memory with lychee
    options: --no-wsl   leave Linux out on Windows
             --keep     leave the compilers in target/bootstrap
             --other PATH  start from this compiler instead of target/release/lychee, for example
                        the last release. It may write other code than lyc1 does, so then only
                        lyc2 and lyc3 must be identical, and of the programs of the repository
                        `check` compares only those that it accepts

WSL uses the distribution named by LYCHEE_WSL_DISTRO (default: parrot), as lychee does.
"""
import argparse
import glob
import hashlib
import os
import shutil
import statistics
import subprocess
import sys
import time

# Servers that a test starts listen on this machine only: on every interface, Windows asks
# its user for permission for each new program.
os.environ["LYCHEE_HOST"] = "127.0.0.1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# Servers of the programs run here listen on this machine only: the firewall never asks.
os.environ.setdefault("LYCHEE_HOST", "127.0.0.1")
WINDOWS = os.name == "nt"
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if WINDOWS else "lychee")
# Set by --other.
OTHER = False
DIR = "target/bootstrap"
SOURCE = "compiler/lyc.lych"
failed = []


def check(ok, text):
    print(("ok      " if ok else "FAILED  ") + text, flush=True)
    if not ok:
        failed.append(text)


class System:
    """Runs programs built for one system, from the root of the repository."""

    def __init__(self, target):
        self.target = target
        self.ext = ".exe" if target == "windows" else ""
        self.before = []
        if WINDOWS and target == "linux":
            self.before = ["wsl.exe", "-d", os.environ.get("LYCHEE_WSL_DISTRO", "parrot"), "--cd", ROOT, "--exec"]

    def path(self, name):
        return "%s/%s-%s%s" % (DIR, self.target, name, self.ext)

    def run(self, name, *args, timeout=1200):
        exe = "./" + self.path(name) if self.before or not WINDOWS else os.path.join(ROOT, self.path(name))
        return subprocess.run(self.before + [exe, *args], cwd=ROOT, capture_output=True, timeout=timeout)

    def works(self):
        try:
            return not self.before or subprocess.run(self.before + ["true"], cwd=ROOT, capture_output=True, timeout=60).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False


def digest(path):
    with open(os.path.join(ROOT, path), "rb") as f:
        data = f.read()
    return "%s, %d bytes" % (hashlib.sha256(data).hexdigest()[:16], len(data))


def bootstrap(s):
    if OTHER:
        # An older compiler builds the first stage, which carries the library of this tree
        # (tools/build.lych), and that builds the whole.
        r = subprocess.run([LYCHEE, "build", "--target", s.target, "compiler/stage1.lych", "-o", s.path("stage1")], cwd=ROOT, capture_output=True)
        check(r.returncode == 0, "%s: the other compiler builds the first stage %s" % (s.target, r.stderr.decode("utf-8", "replace")))
        if r.returncode != 0:
            return False
        r = s.run("stage1", s.target, SOURCE, s.path("lyc1"))
    else:
        r = subprocess.run([LYCHEE, "build", "--target", s.target, SOURCE, "-o", s.path("lyc1")], cwd=ROOT, capture_output=True)
    check(r.returncode == 0, "%s: lyc1 is built %s" % (s.target, r.stderr.decode("utf-8", "replace")))
    if r.returncode != 0:
        return False
    for old, new in [("lyc1", "lyc2"), ("lyc2", "lyc3")]:
        r = s.run(old, "build", SOURCE, "-o", s.path(new))
        check(r.returncode == 0, "%s: %s builds %s %s" % (s.target, old, new, r.stderr.decode("utf-8", "replace")))
        if r.returncode != 0:
            return False
        a, b = digest(s.path(old)), digest(s.path(new))
        if OTHER and old == "lyc1" and a != b:
            print("note    %s: lyc1 and lyc2 differ: the other compiler writes other code" % s.target, flush=True)
            continue
        check(a == b, "%s: %s and %s are the same file (%s)" % (s.target, old, new, a if a == b else a + " and " + b))
    return True


def cross(a, b):
    """The compiler running on one system builds the one for the other."""
    out = "%s/%s-from-%s%s" % (DIR, b.target, a.target, b.ext)
    r = a.run("lyc2", "build", "--target", b.target, SOURCE, "-o", out)
    check(r.returncode == 0 and digest(out) == digest(b.path("lyc2")), "%s: lyc2 builds the %s compiler, the same file %s" % (a.target, b.target, r.stderr.decode("utf-8", "replace")))


def lines(data):
    return data.replace(b"\r\n", b"\n")


def suite(s):
    """The test files of the repository, built and run by lyc2, with the result lychee gives."""
    files = sorted(glob.glob("tests/*.lych", root_dir=ROOT) + glob.glob("compiler/*tests.lych", root_dir=ROOT))
    total = 0
    for f in files:
        f = f.replace("\\", "/")
        r = s.run("lyc2", "test", f)
        out = lines(r.stdout).decode("utf-8", "replace")
        last = out.strip().split("\n")[-1]
        good = r.returncode == 0 and last.startswith("tests: ") and last.endswith(" 0 failed") and "leaked" not in out
        if not good:
            check(False, "%s: %s: exit code %d\n%s\n%s" % (s.target, f, r.returncode, out[-2000:], r.stderr.decode("utf-8", "replace")[-2000:]))
        else:
            total += int(last.split()[1])
    check(True, "%s: %d test files run with lyc2, %d tests passed" % (s.target, len(files), total))
    # Every other program at least compiles, and errors read the same.
    programs = sorted(p.replace("\\", "/") for d in ["examples", "docs/tokens", "docs/trials/*", "docs/bench", "docs/problems", "site/examples", "templates/*"] for p in glob.glob(d + "/*.lych", root_dir=ROOT))
    same = 0
    for f in programs:
        a = subprocess.run([LYCHEE, "check", "--target", s.target, f], cwd=ROOT, capture_output=True)
        b = s.run("lyc2", "check", f)
        if OTHER and a.returncode != 0 and b.returncode == 0:
            same += 1
            continue
        if (a.returncode, lines(a.stdout), lines(a.stderr)) == (b.returncode, lines(b.stdout), lines(b.stderr)):
            same += 1
        else:
            check(False, "%s: check %s differs\n%s\n%s" % (s.target, f, a.stderr.decode("utf-8", "replace"), b.stderr.decode("utf-8", "replace")))
    check(same == len(programs), "%s: %d programs checked with the same output and exit code" % (s.target, same))


def peak(p):
    """The most memory a process that has ended held at once, in MB."""
    if not WINDOWS:
        return 0
    import ctypes

    counters = (ctypes.c_size_t * 9)()
    ctypes.windll.kernel32.K32GetProcessMemoryInfo(ctypes.c_void_p(int(p._handle)), ctypes.byref(counters), ctypes.sizeof(counters))
    # PROCESS_MEMORY_COUNTERS: two 32-bit numbers, then PeakWorkingSetSize.
    return counters[1] / 1048576


def times(s):
    print("\non %s, the whole run of the command in ms, median (fastest) of 15, and the most memory:" % s.target)
    # The dirty bit of a disk cache or an antivirus scan falls on whoever is first: they take turns.
    rows = [["version"]] + [["build", f, "-o", DIR + "/timed"] for f in ["examples/hello.lych", "examples/app.lych", SOURCE]] + [["check", SOURCE], ["test", "compiler/tests.lych"]]
    compilers = {"lychee": LYCHEE, "lyc2": os.path.join(ROOT, s.path("lyc2"))}
    for args in rows:
        ts = {n: [] for n in compilers}
        mem = {}
        for _ in range(15):
            for name, exe in compilers.items():
                env = dict(os.environ, LYCHEE_EXE=os.path.join(ROOT, DIR, "timed"))
                t = time.perf_counter()
                p = subprocess.Popen([exe] + args, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env)
                p.communicate()
                ts[name].append((time.perf_counter() - t) * 1000)
                mem[name] = peak(p)
                if p.returncode != 0:
                    check(False, "%s cannot %s" % (name, " ".join(args)))
                    return
        print("  %-32s %s" % (" ".join(args[:2]), "   ".join("%s %5.1f (%5.1f) %4.0f MB" % (n, statistics.median(t), min(t), mem[n]) for n, t in ts.items())))
    print("  size of the compiler             " + "   ".join("%s %.2f MB" % (n, os.path.getsize(p) / 1e6) for n, p in compilers.items()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", action="store_true")
    ap.add_argument("--time", action="store_true")
    ap.add_argument("--no-wsl", action="store_true")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--other")
    a = ap.parse_args()
    global LYCHEE, OTHER
    if a.other:
        LYCHEE, OTHER = os.path.abspath(a.other), True
    os.makedirs(os.path.join(ROOT, DIR), exist_ok=True)
    systems = [System("windows" if WINDOWS else "linux")]
    if WINDOWS and not a.no_wsl:
        linux = System("linux")
        if linux.works():
            systems.append(linux)
        else:
            print("WSL does not answer: Linux is left out")
    done = [s for s in systems if bootstrap(s)]
    if len(done) == 2:
        cross(done[0], done[1])
        cross(done[1], done[0])
    if a.suite:
        for s in done:
            suite(s)
    if a.time and done:
        times(done[0])
    if not a.keep:
        shutil.rmtree(os.path.join(ROOT, DIR), ignore_errors=True)
    print("%d failed" % len(failed) if failed else "all passed")
    sys.exit(1 if failed else 0)


main()
