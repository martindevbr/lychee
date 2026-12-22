"""The checking mode of the interpreter (LYCHEE_INTERP=check) catches planted memory bugs.

    python tests/tools/memory_check.py [path to lychee]

Each case is a small program that uses the raw intrinsics of the standard library, which only
the checking mode lets a program do (the first line asks for it). Most of them do one thing
wrong: the mode has to stop the program at that access, with exit code 3, a report that says
what was touched, and the functions that led there. The rest do nothing wrong and must run.
"""

import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LYCHEE = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(ROOT, "target", "release", "lychee" + (".exe" if os.name == "nt" else ""))

HEAD = "// raw memory: LYCHEE_INTERP=check\n"

# name, program, what the report must contain; None when the program is right
CASES = [
    ("right", """
fn main() {
	p := __raw(24)
	__st(p + 16, 7)
	println(__ld(p + 16))
	__rawfree(p)
	xs := make([]int, 3)
	xs[2] = 5
	println(xs, "text"[1..3])
}
""", None),
    ("a word past the end", """
fn sum(p int, n int) int {
	t := 0
	for i in 0..n + 1 { t += __ld(p + i * 8) }
	return t
}
fn main() {
	p := __raw(40)
	println(sum(p, 5))
}
""", ["read of 8 bytes", "0 bytes after the end of a block of 40 bytes from __raw", "at main"]),
    # A native block has 48 bytes here: only the exact size of the checking mode shows it.
    ("a byte past the end, inside the rounding", """
fn main() {
	p := __raw(33)
	__stb(p + 33, 1)
}
""", ["write of 1 bytes", "0 bytes after the end of a block of 33 bytes"]),
    ("a word that straddles the end", """
fn main() {
	p := __raw(20)
	println(__ld(p + 16))
}
""", ["read of 8 bytes", "byte 4 is not allowed", "0 bytes after the end"]),
    ("before the start", """
fn main() {
	p := __raw(32)
	__stb(p - 1, 1)
}
""", ["write of 1 bytes", "the header of a block", "1 bytes before"]),
    ("read after free", """
fn main() {
	p := __raw(32)
	__rawfree(p)
	println(__ld(p + 8))
}
""", ["read of 8 bytes", "at byte 8 of a freed block of 32 bytes", "and freed in main"]),
    ("write after free, with other blocks made since", """
fn main() {
	p := __raw(32)
	__rawfree(p)
	for i in 0..1000 { q := __raw(32); __rawfree(q) }
	__st(p, 1)
}
""", ["write of 8 bytes", "a freed block of 32 bytes"]),
    ("an object used after its last reference", """
fn address() int {
	xs := make([]int, 4)
	return __addr(xs)
}
fn main() {
	println(__ld(address()))
}
""", ["read of 8 bytes", "a freed block", "from __alloc"]),
    ("free twice", """
fn main() {
	p := __raw(32)
	__rawfree(p)
	__rawfree(p)
}
""", ["free of a block that was freed before"]),
    ("the wrong free", """
fn main() {
	p := __salloc(32)
	__rawfree(p)
}
""", ["a block from __salloc given to __rawfree"]),
    ("free inside a block", """
fn main() {
	p := __raw(64)
	__rawfree(p + 16)
}
""", ["where no block starts"]),
    ("copy past the end of the target", """
fn main() {
	xs := make([]byte, 100)
	p := __raw(99)
	__copy(p, __buf(__addr(xs)), 100)
}
""", ["write of 100 bytes", "byte 99 is not allowed", "0 bytes after the end of a block of 99 bytes"]),
    ("copy past the end of the source", """
fn main() {
	s := repeat("x", 50)
	p := __raw(5000)
	__copy(p, __buf(__addr(s)), 5000)
}
""", ["read of 5000 bytes"]),
    ("fill past the end", """
fn main() {
	p := __raw(64)
	__fill(p, 65, 0)
}
""", ["write of 65 bytes", "byte 64"]),
    ("a write into a literal", """
fn main() {
	s := "constant"
	__stb(__buf(__addr(s)), 65)
	println(s)
}
""", ["write of 1 bytes", "constant data of the program"]),
    ("a count taken on a freed object", """
fn address() int {
	xs := make([]int, 4)
	return __addr(xs)
}
fn main() {
	__inc(address())
}
""", ["a freed block"]),
    ("a system call that would read past a buffer", """
fn main() {
	p := __raw(16)
	__syscall(1, 1, p, 17, 0, 0, 0)
}
""", ["read of 17 bytes", "byte 16 is not allowed"]),
    ("a system call that would write past a buffer", """
fn main() {
	p := __raw(15)
	__syscall(228, 1, p, 0, 0, 0, 0)
}
""", ["write of", "after the end of a block of 15 bytes"]),
    ("an address that is no memory", """
fn main() {
	println(__ld(12))
}
""", ["read of 8 bytes at 0xc", "no block is near"]),
    ("the heap of a thread that ended", """
fn work(c chan int) {
	xs := make([]int, 4)
	send(c, __addr(xs))
	sleep(20)
}
fn main() ! {
	c := make(chan int)
	t := spawn(work, c)
	p := recv(c)?
	wait(t)
	println(__ld(p))
}
""", ["a freed block"]),
]


def main():
    failed = 0
    # Without inlining the report names the function that made the access.
    env = dict(os.environ, LYCHEE_INTERP="check", LYCHEE_OPT="inline", LYCHEE_HOST="127.0.0.1")
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "case.lych")
        for name, src, want in CASES:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(HEAD + src)
            r = subprocess.run([LYCHEE, "run", path], capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
            if want is None:
                good = r.returncode == 0
            else:
                good = r.returncode == 3 and "memory check: " in r.stderr and "  at main" in r.stderr and all(w in r.stderr for w in want)
            if not good:
                failed += 1
                print("FAIL %s: exit %d\n%s%s" % (name, r.returncode, r.stdout, r.stderr))
        # Without the mode the first line gives nothing away.
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(HEAD + CASES[0][1])
        r = subprocess.run([LYCHEE, "check", path], capture_output=True, text=True, env={k: v for k, v in env.items() if k != "LYCHEE_INTERP"})
        if r.returncode == 0:
            failed += 1
            print("FAIL raw memory was allowed without the checking mode")
    print("memory check: %d cases, %d failed" % (len(CASES) + 1, failed))
    sys.exit(failed > 0)


if __name__ == "__main__":
    main()
