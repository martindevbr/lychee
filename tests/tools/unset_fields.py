"""Whether fields that are taken for unset are: python tests/tools/unset_fields.py [lychee] [--each] [NAME...]

compiler/lower/fields.lych leaves out what the library does for fields that a program never sets.
With LYCHEE_OPT=fields a program reads them all the same and stops when one has a value. This
builds and runs programs that way once: the examples that end by themselves and the suites. A
suite sets nearly every field of its module in some test, which hides mistakes, so with --each
every test of a suite is a program of its own. First, a field taken for unset on purpose has to be
found.

A suite that starts its own executable is never taken apart: the child would lack the block that
ends it, run the test again and start another one, without end. And whatever goes wrong, all that
this starts together may have PROCESSES processes, and on Windows ends with it.
"""
import concurrent.futures
import glob
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WINDOWS = os.name == "nt"
WORD = "taken for unset"
PROCESSES = 60
# This suite starts hundreds of processes at once, so it runs alone, after the others, and may.
ALONE, MANY = "proc_module", 400
SUITES = "args csv db db_join decimal fs http_client http_gzip json proc_module process regex template time unset_fields url web xlsx zip".split()
PLANTED = """struct Options {
	name str
	most int
	next ?int
}
fn show(o Options) { println("${o.most}", o.name, o.next or 3) }
fn main() { show(Options{%s}) }
"""


def lychee(exe, args, cwd=ROOT, opt="fields"):
    env = dict(os.environ, LYCHEE_OPT=opt, LYCHEE_HOST="127.0.0.1")
    # The limit counts all threads of the user, also those that other checks beside this one begin later: wait for those to end.
    for left in reversed(range(120)):
        try:
            r = subprocess.run([exe, *args], cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=240)
            break
        except subprocess.TimeoutExpired:
            return -1, "no end after 240 s"
        except BlockingIOError:
            if left == 0:
                raise
            time.sleep(1)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def limit():
    """Limits this program and all it starts, before it starts anything. Gives a function that changes the
    number on Windows, where it counts only what this program started; elsewhere the limit leaves room."""
    if not WINDOWS:
        import resource
        mine = 0
        for p in glob.glob("/proc/[0-9]*"):
            try:
                if os.stat(p).st_uid == os.getuid():
                    mine += len(os.listdir(p + "/task"))
            except OSError:
                pass
        # Counted for the whole user, threads too; some tests start 64 of them.
        most = mine + 8 * PROCESSES
        hard = resource.getrlimit(resource.RLIMIT_NPROC)[1]
        if hard != resource.RLIM_INFINITY:
            most = min(most, hard)
        resource.setrlimit(resource.RLIMIT_NPROC, (most, most))
        return lambda n: None
    import ctypes
    from ctypes import wintypes

    class Limits(ctypes.Structure):
        _fields_ = [("times", ctypes.c_int64 * 2), ("flags", wintypes.DWORD), ("sets", ctypes.c_size_t * 2), ("active", wintypes.DWORD), ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD * 2), ("counters", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = k.GetCurrentProcess.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = k.CreateJobObjectW(None, None)
    # JOB_OBJECT_LIMIT_ACTIVE_PROCESS and JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE; the handle stays
    # open until this program ends.
    limits = Limits(flags=0x2008, active=PROCESSES)
    if not job or not k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)) or not k.AssignProcessToJobObject(job, k.GetCurrentProcess()):
        sys.exit("cannot limit the number of processes: error %d" % ctypes.get_last_error())

    def change(n):
        limits.active = n
        if not k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            sys.exit("cannot change the number of processes: error %d" % ctypes.get_last_error())
    return change


def starts_itself(text):
    return "child process" in text or "LYCHEE_SELF" in text or ("exe_path" in text and re.search(r"\b(run|start|spawn_proc|proc_start|run_input)\(", text) is not None)


def split(text):
    """A suite as one program for each test."""
    parts = re.split(r"(?m)^(?=test \")", text)
    blocks = []
    rest = parts[0]
    for p in parts[1:]:
        end = p.index("\n}\n") + 3 if "\n}\n" in p else len(p)
        blocks.append(p[:end])
        rest += p[end:]
    return [rest + b for b in blocks]


def main():
    args = sys.argv[1:]
    each = "--each" in args
    args = [a for a in args if a != "--each"]
    exe = os.path.join(ROOT, "target", "release", "lychee" + (".exe" if WINDOWS else ""))
    if args and os.path.isfile(args[0]):
        exe = os.path.abspath(args.pop(0))
    change = limit()
    failed, count = [], 0
    with tempfile.TemporaryDirectory() as tmp:
        for k, given in enumerate(['name: "n"', "most: 4", "next: 5"]):
            path = os.path.join(tmp, "planted.lych")
            open(path, "w").write(PLANTED % given)
            code, out = lychee(exe, ["run", path], opt="fields")
            if code != 0:
                failed.append("the program without a mistake: " + out)
            code, out = lychee(exe, ["run", path], opt="fields,fields:Options#%d" % k)
            if code != 2 or WORD not in out:
                failed.append("a mistake put there on purpose was not found (%s): %s" % (given, out))
        jobs = []
        for name in args or SUITES:
            path = os.path.join(ROOT, "tests", name + ".lych")
            if not os.path.isfile(path):
                continue
            jobs.append((name, ["test", path]))
            text = open(path, encoding="utf-8").read()
            if each and starts_itself(text):
                print("not taken apart, it starts itself: " + name)
            elif each:
                # Beside the suite, because some read files next to it.
                for k, text in enumerate(split(text)):
                    part = os.path.join(ROOT, "tests", "one-%d-%s-%d.lych" % (os.getpid(), name, k))
                    open(part, "w", encoding="utf-8", newline="\n").write(text)
                    jobs.append(("%s, test %d" % (name, k + 1), ["test", part]))
        if not args:
            for path in sorted(glob.glob(os.path.join(ROOT, "site", "examples", "*.lych"))) + [os.path.join(ROOT, "examples", n + ".lych") for n in ("hello", "primes", "shapes", "totals", "orders")]:
                jobs.append((os.path.relpath(path, ROOT), ["run", path]))

        def one(job):
            cwd = tempfile.mkdtemp(dir=tmp) if job[1][0] == "run" else ROOT
            code, out = lychee(exe, job[1], cwd)
            if job[1][0] == "test" and code != 0 and WORD not in out:
                # A failure of another kind, such as a wait that took too long on a busy machine,
                # counts when it comes twice and the usual program does not have it.
                code, out = lychee(exe, job[1], cwd)
                if code == 0:
                    return job[0], True, out
                usual, _ = lychee(exe, job[1], cwd, "parts")
                if usual != 0:
                    return job[0], None, out
            return job[0], (code == 0 or job[1][0] == "run") and WORD not in out and "leaked: " not in out, out

        def in_turn():
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                yield from pool.map(one, [j for j in jobs if not j[0].startswith(ALONE)])
            change(MANY)
            yield from map(one, [j for j in jobs if j[0].startswith(ALONE)])

        try:
            for name, good, out in in_turn():
                count += 1
                if good is None:
                    print("not counted, fails without the check too: %s: %s" % (name, out[-300:]))
                elif not good:
                    failed.append("%s: %s" % (name, out[-1500:]))
        finally:
            for path in glob.glob(os.path.join(ROOT, "tests", "one-%d-*" % os.getpid())):
                os.remove(path)
    for f in failed:
        print("FAILED " + f)
    print("unset fields: %d programs, %d failed" % (count, len(failed)))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
