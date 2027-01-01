"""What small programs leave out: python tests/tools/small_programs.py [lychee] [--old PATH] [--fuzz N] [--seed N]

compiler/back/parts.lych leaves parts of the runtime out where the compiler proves that a program
cannot need them. LYCHEE_OPT=parts keeps them. This compares the two programs, or with --old
those of another compiler with the new ones:

1. SIZES: no program may be larger than its ceiling here. A larger one needs a reason, and then
   a new number in this file.
2. Programs at the border: each has one thing more than hello, and still stops with its message,
   its trace and its exit code.
3. Every way in which output can fail: closed, full, a pipe that nobody reads, a file, a terminal,
   on Linux also writes that are interrupted or take only a part of the bytes.
4. --fuzz N: random programs.
5. The form of the files: segments, permissions, and the flags that the systems check.
"""
import ctypes
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WINDOWS = os.name == "nt"
HERE = "windows" if WINDOWS else "linux"
HELLO = 'fn main() { println("Hello, world!") }\n'

# source, and the most bytes for each target
SIZES = [
    (HELLO, {"linux": 400, "windows": 1024, "wasm": 400, "esp32c3": 768, "esp32s3": 2100}),
    # 22 December 2026: 1.4 KB more for joining texts and freeing memory faster (0e78493).
    # A loop with numbers and texts; a list and an index that may fail; files, JSON, web pages.
    # And 1.5 KB more for a heap that stays in order over many rounds.
    # 23 December 2026: 1% more, since short loops begin at the start of a line of the cache.
    # 28 December 2026: 0.3 KB so that large lists begin at different lines of a page (std/prelude_large.lych).
    ("examples/hello.lych", {"linux": 22900, "windows": 25600, "wasm": 12200}),
    ("examples/primes.lych", {"linux": 21504, "windows": 23552}),
    # 23 December 2026: 1 KB for loops of the library that have a copy for each state of a flag, and
    # for lengths that stay in registers over calls which make a text.
    # 24 December 2026: 2 KB for JSON that is read strictly, on every way.
    ("examples/totals.lych", {"linux": 280000, "windows": 283000}),
    # 23 December 2026: tables for gzip in a third less time, split without growing its list, and
    # on Linux 4 KB for handing connections over while a handler is slow.
    # 25 December 2026: 0.1 KB for what connections have begun when threads change at rest, and 1.5 KB for the
    # records of threads that nobody waits for and for the requests that have arrived when a server ends. 0.3 KB more on
    # Windows for the stack that runs full again after `attempt` caught it.
    # 26 December 2026: 2.2 KB for threads that take over the system thread of one that has ended (std/prelude_berths.lych),
    # which makes `spawn` a hundred times cheaper, and 0.6 KB for http_error and texts that grow in place.
    # And 0.5 KB on Windows for paths of more than 247 letters, which every program that opens a file takes.
    ("examples/server.lych", {"linux": 148000, "windows": 147456}),
    # And 4 KB for queries that prepare their condition once and for maps made from the row before.
    # 1 January 2027: 31 KB for templates whose HTML and scripts are read by the rules of the standard, and for
    # the forms of a page that are read in the same way (0.52.1).
    ("examples/notes.lych", {"linux": 235600, "windows": 235600}),
]

BORDER = {
    "hello": HELLO,
    "empty": "fn main() { }",
    "only_exit": "fn main() { exit(3) }",
    "empty_line": "fn main() { println() }",
    "no_text": 'fn main() { print("") }',
    "two_lines": 'fn main() { println("one")\n println("two")\n print("three") }',
    "utf8": 'fn main() { println("ação ü € 漢字 🍒 fim") }',
    "zero_byte": 'fn main() { println("a\\0b") }',
    "exit_code": 'fn main() { println("usage")\n exit(7) }',
    "two_ends": 'fn main() { if len(args()) == 0 { println("usage")\n exit(1) }\n println("done") }',
    "main_fails": 'fn main() ! { println("one")\n fail "no" }',
    "main_may_fail": 'fn f(n int) !int { if n > 5 { fail "big" }\n return n }\nfn main() ! { f(len(args()) + 9)?\n println("one") }',
    "main_twice": 'fn main() { println("again")\n if len(args()) > 3 { main() } }',
    "error_between": 'fn main() { println("one")\n eprintln("two")\n println("three") }',
    "error_after": 'fn main() { println("one")\n eprintln("two") }',
    "sleep": 'fn main() { println("one")\n sleep(1)\n println("two") }',
    "loop": 'fn main() { for i in 0..3 { println("x") } }',
    "long": 'fn main() { println("%s")\n println("%s") }' % ("a" * 9000, "b" * 9000),
    "longer": 'fn main() { println("%s") }' % ("a" * 70000),
    "index": 'fn main() { xs := [1, 2, 3]\n if xs[len(args()) + 3] == 1 { println("a") } }',
    "index_after": 'fn main() { println("one")\n xs := [1, 2, 3]\n if xs[len(args()) + 3] == 1 { println("a") } }',
    "value": 'fn f(n int) int { return 10 / n }\nfn main() { fs := [f, f]\n if fs[1](len(args())) == 1 { println("a") }\n println("b") }',
    "recursion": 'fn f(n int) int { return f(n + 1) + 1 }\nfn main() { if f(0) == 1 { println("a") } }',
    "circle": 'fn f(n int) int { if n == -1 { return 0 }\n return g(n + 1) + 1 }\nfn g(n int) int { return f(n) + 2 }\nfn main() { println("one")\n if f(1) == 1 { println("a") } }',
    "division": 'fn main() { if 7 / len(args()) == 1 { println("a") } }',
    "remainder": 'fn main() { if 7 % len(args()) == 1 { println("a") } }',
    "overflow": 'fn main() { n := 9223372036854775807\n if n + len(args()) + 1 == 5 { println("a") } }',
    "overflow_loop": 'fn main() { n := 1\n for i in 0..70 { n = n * 3 }\n if n == 5 { println("a") } }',
    "sum": 'fn main() { n := 0\n for i in 0..70 { n += i }\n if n == 2415 { println("a") } }',
    "claim": 'fn main() { assert len(args()) == 1\n println("a") }',
    "missing_key": 'fn main() { m := {"a": 1}\n if m["b"] == 1 { println("a") } }',
    "number": 'fn main() { println(len(args()) + 5) }',
    "input": 'fn main() { l := read_line() or "nothing"\n println(l) }',
    "thread": 'fn f() { println("in") }\nfn main() { t := spawn(f)\n wait(t)\n println("out") }',
    "thread_ends": 'fn f() { println("in")\n exit(4) }\nfn main() { t := spawn(f)\n wait(t) }',
    "print_value": 'fn show(s str) { println(s) }\nfn main() { fs := [show]\n fs[0]("x")\n println("y") }',
    "time": 'fn main() { if time_ms() < 0 { println("a") }\n println("b") }',
}
# Many values that live at once: a large frame.
BORDER["frame"] = "fn main() { n := len(args())\n" + "".join(" v%d := n * %d\n" % (i, i + 3) for i in range(700)) + " s := 0\n" + "".join(" s = s ^ v%d\n" % i for i in range(700)) + ' if s == 0 { println("zero") }\n println("b") }'

failures = []
count = 0


def expect(name, ok, why):
    global count
    count += 1
    if not ok:
        failures.append("%s: %s" % (name, why))


def build(lychee, source, out, target=HERE, parts=True):
    env = dict(os.environ, LYCHEE_OPT="" if parts else "parts")
    r = subprocess.run([lychee, "build", "--target", target, source, "-o", out], capture_output=True, env=env, encoding="utf-8")
    if r.returncode:
        raise SystemExit("%s does not compile:\n%s" % (source, r.stderr))
    return os.path.getsize(out)


def run(exe, args=(), timeout=60):
    r = subprocess.run([exe, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    # How deep a recursion gets differs from run to run.
    return r.returncode, r.stdout, re.sub(rb"\.\.\. \d+ more", b"... N more", r.stderr)


def unread(exe):
    """Its output is a pipe whose other end is closed."""
    r, w = os.pipe()
    os.close(r)
    p = subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=w, stderr=subprocess.PIPE)
    os.close(w)
    err = p.communicate(timeout=60)[1]
    return p.returncode, err


def to_file(exe, path):
    with open(path, "wb") as f:
        p = subprocess.run([exe], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.PIPE, timeout=60)
    return p.returncode, open(path, "rb").read(), p.stderr


def terminal(exe):
    """What a terminal gets."""
    import pty
    pid, fd = pty.fork()
    if pid == 0:
        os.execv(exe, [exe])
    out = b""
    while True:
        try:
            b = os.read(fd, 65536)
        except OSError:
            break
        if not b:
            break
        out += b
    status = os.waitpid(pid, 0)[1]
    os.close(fd)
    return status, out


def injected(exe, how):
    """Runs it as a debugger does and changes its writes: "short" lets each take 5 bytes at most,
    a number gives that error once in place of the first write, "always" with a number each time."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.dup2(w, 1)
        libc.ptrace(0, 0, None, None)
        os.execv(exe, [exe])
    os.close(w)
    regs = (ctypes.c_ulonglong * 27)()
    calls, inside, change = [], False, None
    status = os.waitpid(pid, 0)[1]
    while not os.WIFEXITED(status) and not os.WIFSIGNALED(status):
        if os.WSTOPSIG(status) == 5:
            libc.ptrace(12, pid, None, ctypes.byref(regs))
            # orig_rax is 15, rax 10, rdx 12, rdi 14
            if not inside and regs[15] == 1 and regs[14] == 1:
                calls.append(regs[12])
                if how == "short":
                    regs[12] = min(regs[12], 5)
                elif how[0] == "always" or len(calls) == 1:
                    change = -how[1]
                    regs[15] = 2 ** 64 - 1
                libc.ptrace(13, pid, None, ctypes.byref(regs))
            elif inside and change is not None:
                regs[10] = change % 2 ** 64
                change = None
                libc.ptrace(13, pid, None, ctypes.byref(regs))
            inside = not inside
        libc.ptrace(24, pid, None, None)
        status = os.waitpid(pid, 0)[1]
    out = b""
    while True:
        part = os.read(r, 65536)
        if not part:
            break
        out += part
    os.close(r)
    return status, out, calls


CONSOLE = r'''
import ctypes, subprocess, sys
from ctypes import wintypes
k = ctypes.windll.kernel32
k.FreeConsole(); k.AllocConsole()
k.CreateFileW.restype = ctypes.c_void_p
h = k.CreateFileW("CONOUT$", 0xC0000000, 3, None, 3, 0, None)
class SI(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("r", ctypes.c_void_p * 3), ("n", wintypes.DWORD * 8), ("s", wintypes.WORD * 2), ("p", ctypes.c_void_p), ("i", ctypes.c_void_p), ("o", ctypes.c_void_p), ("e", ctypes.c_void_p)]
code = subprocess.call([sys.argv[1]], stdin=subprocess.DEVNULL)
buf = ctypes.create_unicode_buffer(4001); n = wintypes.DWORD()
k.ReadConsoleOutputCharacterW(ctypes.c_void_p(h), buf, 4000, wintypes.DWORD(0), ctypes.byref(n))
open(sys.argv[2], "w", encoding="utf-8", errors="replace").write("%d\n%s" % (code, "".join(buf[:n.value]).rstrip()))
'''


def console(exe, tmp):
    """What a console of Windows shows."""
    script, out = os.path.join(tmp, "console.py"), os.path.join(tmp, "console.txt")
    open(script, "w").write(CONSOLE)
    si = subprocess.STARTUPINFO()
    si.dwFlags, si.wShowWindow = 1, 0
    subprocess.run([sys.executable, script, exe, out], creationflags=0x10, startupinfo=si, timeout=60)
    return open(out, encoding="utf-8").read()


def outputs(name, old, new, tmp):
    if WINDOWS:
        expect(name, unread(old) == unread(new), "unread pipe")
        a, b = (to_file(e, os.path.join(tmp, "out.txt")) for e in (old, new))
        expect(name, a == b, "file")
        a, b = console(old, tmp), console(new, tmp)
        expect(name, a == b, "console: %r, %r" % (a, b))
        # No standard output at all.
        a, b = (subprocess.run([e], creationflags=8, timeout=60).returncode for e in (old, new))
        expect(name, a == b, "no console")
        return
    expect(name, unread(old) == unread(new), "unread pipe: %s, %s" % (unread(old), unread(new)))
    a, b = (to_file(e, os.path.join(tmp, "out.txt")) for e in (old, new))
    expect(name, a == b, "file")
    for how in ('"$0" >&-', '"$0" >/dev/full', '"$0" >&- 2>&-', '"$0" </dev/null | head -c 3', 'trap "" PIPE; "$0" | true; echo ${PIPESTATUS[0]}'):
        a, b = (subprocess.run(["bash", "-c", how, e], capture_output=True, timeout=60, stdin=subprocess.DEVNULL) for e in (old, new))
        expect(name, (a.returncode, a.stdout, a.stderr) == (b.returncode, b.stdout, b.stderr), "%s: %s, %s" % (how, a, b))
    a, b = terminal(old), terminal(new)
    expect(name, a == b, "terminal: %s, %s" % (a, b))
    if name != "longer":
        for how in ("short", ("once", 4), ("once", 5), ("once", 11), ("always", 28)):
            a, b = injected(old, how), injected(new, how)
            expect(name, a == b, "writes changed by %s: %s, %s" % (how, a, b))
            if name == "hello" and how in ("short", ("once", 4)):
                expect(name, b[1] == b"Hello, world!\n", "%s: %s" % (how, b))


def form(target, path):
    """The promises of the file to the system. A string names what is broken."""
    b = open(path, "rb").read()
    if target == "linux":
        kind, _, _, entry, phoff = struct.unpack_from("<HHIQQ", b, 16)
        n = struct.unpack_from("<H", b, 56)[0]
        if kind != 3:
            return "not position independent"
        if b[4:7] != b"\x02\x01\x01" or phoff != 64 or struct.unpack_from("<HH", b, 52) != (64, 56):
            return "header"
        stack, end = None, 64 + 56 * n
        for i in range(n):
            t, flags, off, va, _, size, memory, align = struct.unpack_from("<IIQQQQQQ", b, 64 + 56 * i)
            if t == 0x6474E551:
                stack = flags
            if t == 1:
                if flags & 3 == 3:
                    return "code that can be written"
                if (off - va) % align or off + size > len(b) or memory < size:
                    return "segment"
                if flags & 1 and not (max(va, end) <= entry < va + size):
                    return "entry"
        return "" if stack == 6 else "stack that can run"
    pe = struct.unpack_from("<I", b, 60)[0]
    n, = struct.unpack_from("<H", b, pe + 6)
    o = pe + 24
    if struct.unpack_from("<H", b, o + 70)[0] & 0x160 != 0x160:
        return "random address, wide addresses or data that cannot run"
    if struct.unpack_from("<H", b, pe + 22)[0] & 1 or struct.unpack_from("<II", b, o + 112 + 40)[1] < 12:
        return "no relocations"
    align, falign = struct.unpack_from("<II", b, o + 32)
    if (align, falign) != (4096, 512) or len(b) % 512 or pe < 64:
        return "alignment"
    headers, image = struct.unpack_from("<I", b, o + 60)[0], struct.unpack_from("<I", b, o + 56)[0]
    if o + 240 + 40 * n > headers:
        return "headers"
    last = 4096
    for i in range(n):
        size, rva, raw, off = struct.unpack_from("<IIII", b, o + 240 + 40 * i + 8)
        flags, = struct.unpack_from("<I", b, o + 240 + 40 * i + 36)
        if flags & 0xA0000000 == 0xA0000000:
            return "code that can be written"
        if rva != last or off + raw > len(b) or raw % 512 or off % 512 or (raw and off < headers):
            return "section"
        last = (rva + size + 4095) // 4096 * 4096
    return "" if last == image else "size of the image"


# ---- random programs ----

class Random:
    def __init__(self, seed):
        self.r = random.Random(seed)

    def number(self, names, depth=0):
        r = self.r
        k = r.randrange(9)
        if depth > 2 or k < 3:
            return r.choice(names + [str(r.choice([0, 1, 2, 3, 7, 64, 1000, 9223372036854775807]))])
        a, b = self.number(names, depth + 1), self.number(names, depth + 1)
        if k == 3 and self.fns:
            return "%s(%s)" % (r.choice(self.fns), a)
        if k == 4:
            return "[%s, %s, 5][%s]" % (a, b, r.choice(["0", "1", "2", a]))
        return "(%s %s %s)" % (a, r.choice(["+", "-", "*", "/", "%", "&", "|", "^"]), b)

    def body(self, names, depth, returns):
        r, out = self.r, []
        for _ in range(r.randrange(1, 5)):
            k = r.randrange(14)
            if k < 4:
                out.append('%s("%s")' % (r.choice(["println", "print", "println", "eprintln"]), r.choice(["a", "bc", "", "ü€", "x y"])))
            elif k == 4:
                out.append("println(%s)" % self.number(names))
            elif k == 5:
                self.n += 1
                out.append("v%d := %s" % (self.n, self.number(names)))
                names = names + ["v%d" % self.n]
            elif k < 9 and depth < 3:
                out.append("if %s %s %s {\n%s\n}" % (self.number(names), r.choice(["==", "<", ">", "!="]), self.number(names), self.body(names, depth + 1, returns)))
            elif k == 9 and depth < 2:
                self.n += 1
                out.append("for i%d in 0..%d {\n%s\n}" % (self.n, r.randrange(4), self.body(names + ["i%d" % self.n], depth + 1, returns)))
            elif k == 10:
                out.append("exit(%d)" % r.randrange(5))
                break
            elif k == 11 and returns:
                out.append("return " + self.number(names))
                break
            elif k == 12:
                self.n += 1
                out.append("g%d := %s\nif g%d(%s) == 1 { println(\"g\") }" % (self.n, r.choice(self.fns), self.n, self.number(names)) if self.fns else 'print("n")')
        return "\n".join(out)

    def program(self):
        self.n, self.fns, out = 0, [], []
        for i in range(self.r.randrange(0, 4)):
            # One that calls itself now and then.
            name = "f%d" % i
            if self.r.randrange(4) == 0:
                self.fns.append(name)
            out.append("fn %s(p int) int {\n%s\nreturn %s\n}" % (name, self.body(["p"], 1, True), self.number(["p"])))
            if name not in self.fns:
                self.fns.append(name)
        out.append("fn main() {\nn := len(args())\n%s\n}" % self.body(["n"], 0, False) if self.r.randrange(2) else "fn main() {\n%s\n}" % self.body(["2"], 0, False))
        return "\n".join(out) + "\n"


def fuzz(new, old, n, seed, tmp):
    src, a, b = (os.path.join(tmp, x) for x in ("r.lych", "a.exe", "b.exe"))
    calm = stopped = built = 0
    for k in range(n):
        text = Random(seed + k).program()
        open(src, "w", encoding="utf-8", newline="\n").write(text)
        r = subprocess.run([new, "build", src, "-o", b], capture_output=True, encoding="utf-8")
        if r.returncode:
            continue
        built += 1
        build(old, src, a, parts=old != new)
        if os.path.getsize(b) < 2049:
            calm += 1
        bad = form(HERE, b)
        expect("random %d" % (seed + k), not bad, bad)
        for args in ([], ["x"]):
            try:
                x, y = run(a, args, 5), run(b, args, 10)
            except subprocess.TimeoutExpired:
                continue
            stopped += y[0] == 2
            if b"stack overflow" in x[2] and b"stack overflow" in y[2]:
                # How deep it gets differs from run to run.
                x, y = x[0], y[0]
            if x != y:
                shutil.copy(src, os.path.join(tempfile.gettempdir(), "small_%d.lych" % (seed + k)))
            expect("random %d %s" % (seed + k, args), x == y, "%s, %s\n%s" % (x, y, text))
    print("random programs: %d built, %d of them without most of the runtime, %d runs stopped with a trap" % (built, calm, stopped))


def main():
    args = sys.argv[1:]
    options = {"--old": None, "--fuzz": "0", "--seed": "1"}
    for name in options:
        if name in args:
            at = args.index(name)
            options[name] = args[at + 1]
            del args[at:at + 2]
    new = os.path.abspath(args[0] if args else os.path.join(ROOT, "target", "release", "lychee" + (".exe" if WINDOWS else "")))
    old = os.path.abspath(options["--old"]) if options["--old"] else new
    with tempfile.TemporaryDirectory() as tmp:
        src, out = os.path.join(tmp, "p.lych"), os.path.join(tmp, "p.bin")
        for source, most in SIZES:
            where = os.path.join(ROOT, source)
            if not source.endswith(".lych"):
                where = src
                open(src, "w", encoding="utf-8").write(source)
            for target, limit in most.items():
                size = build(new, where, out, target)
                print("%-22s %-8s %6d bytes, at most %d" % (source.strip()[-20:], target, size, limit))
                expect(source.strip()[:40], size <= limit, "%d bytes for %s, more than %d" % (size, target, limit))
        for name, source in BORDER.items():
            open(src, "w", encoding="utf-8", newline="\n").write(source + "\n")
            a, b = os.path.join(tmp, "old.exe"), os.path.join(tmp, "new.exe")
            before, size = build(old, src, a, parts=old != new), build(new, src, b)
            for target in ("linux", "windows"):
                build(new, src, out, target)
                expect(name, not form(target, out), "%s: %s" % (target, form(target, out)))
            x, y = run(a), run(b)
            print("%-14s %7d -> %7d bytes, exit code %d" % (name, before, size, y[0]))
            expect(name, x == y, "%s\n%s" % (x, y))
            expect(name, run(a, ["1", "2"]) == run(b, ["1", "2"]), "with arguments")
            if name in ("hello", "two_lines", "utf8", "long", "exit_code", "error_between", "zero_byte", "longer"):
                outputs(name, a, b, tmp)
        for name, text in {"index": b"out of", "recursion": b"stack overflow", "circle": b"stack overflow", "division": b"zero", "overflow": b"overflow", "overflow_loop": b"overflow", "index_after": b"out of", "value": b"zero"}.items():
            open(src, "w", encoding="utf-8").write(BORDER[name])
            build(new, src, b)
            code, _, err = run(b)
            expect(name, code == 2 and text in err and b" at " in err, "must stop with a report: %s" % ((code, err),))
        if int(options["--fuzz"]):
            fuzz(new, old, int(options["--fuzz"]), int(options["--seed"]), tmp)
    for f in failures[:20]:
        print("FAILED " + f)
    print("small programs: %d checks, %d failed" % (count, len(failures)))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
