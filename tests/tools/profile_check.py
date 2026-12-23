"""Runs `lychee profile` on programs whose answer is known, and compares.

    python tests/tools/profile_check.py [path of lychee]

Time: by the counters of the Linux kernel, by the timer inside the program (Linux with
LYCHEE_PERF=0) and by the sampling thread on Windows. Where the kernel forbids its counters, the
command takes the timer by itself, and the check says so. Objects: the counts are exact but for the
last few in a thousand.
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WIN = os.name == "nt"
LYCHEE = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(ROOT, "target", "release", "lychee.exe" if WIN else "lychee")

# heavy does 3 of 4 rounds, 2 of these for often; the threads share theirs with one more line.
TIME = """fn heavy(n int) int {
	s := 0
	for i in 0..n {
		s = (s ^ (i * 7)) % 1000003
	}
	return s
}

fn light(n int) int {
	s := 0
	for i in 0..n {
		s = (s ^ (i * 3)) % 1000003
	}
	return s
}

fn often(n int) int { return heavy(2 * n) }

fn seldom(n int) int { return heavy(n) }

fn main() {
	t := 0
	for r in 0..20 {
		t += often(3000000)
		t += seldom(3000000)
		t += light(3000000)
	}
	println("sum ${t} ${len(args())}")
}
"""

# Two threads that work, one that sleeps: it has no share.
THREADS = """fn spin(n int) int {
	s := 0
	for i in 0..n { s = (s ^ (i * 7)) % 1000003 }
	return s
}

fn worker(out chan int) { send(out, spin(120000000)) }

fn idle(out chan int) {
	for _ in 0..100 { sleep(4) }
	send(out, 0)
}

fn main() ! {
	out := make(chan int)
	spawn(worker, out)
	spawn(idle, out)
	spin(120000000)
	println(recv(out)? + recv(out)? >= 0)
}
"""

# Many threads that live for a moment: a sample may come while one starts or ends. Before the
# timer knew of that, this program was stopped by it every time.
SHORT = """fn spin(n int) int {
	s := 0
	for i in 0..n { s = (s ^ (i * 7)) % 1000003 }
	return s
}

fn small(out chan int) { send(out, spin(2000)) }

fn main() ! {
	n := 0
	for _ in 0..1500 {
		out := make(chan int)
		ts := make([]int, 0)
		for _ in 0..4 { append(ts, spawn(small, out)) }
		for _ in 0..4 { if recv(out)? >= 0 { n += 1 } }
		for t in ts { wait(t) }
	}
	println(n)
}
"""

BRIEF = """fn main() {
	s := 0
	n := parse_int(args()[0]) or 0
	for i in 0..n { s = (s ^ (i * 7)) % 1000003 }
	println(s >= 0)
}
"""

# 100000 objects at one line, 300000 at the other.
OBJECTS = """struct P { a int  b int }

fn names(n int) []str {
	out := make([]str, 0)
	for i in 0..n { append(out, "name ${i}") }
	return out
}

fn points(n int) int {
	t := 0
	for i in 0..n {
		ps := [P{a: i, b: 1}, P{a: 2, b: i}]
		t += len(ps)
	}
	return t
}

fn main() {
	println(len(names(100000)) + points(100000))
	exit(7)
}
"""

failed = 0
checks = 0


def check(what, ok, text):
    global failed, checks
    checks += 1
    if not ok:
        failed += 1
        print("FAIL %s\n%s" % (what, text))


def profile(name, source, options, args, env):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, name)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(source)
        r = subprocess.run([LYCHEE, "profile"] + options + [path] + args, capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, **env), timeout=120)
        return r.returncode, r.stdout, r.stderr


def ends(what, code, out, err, want_code, want_out):
    """The program's own exit code and output, each named when it is wrong."""
    check(what + ": exit code %r, not %r" % (code, want_code), code == want_code, "output %r\n%s" % (out, err))
    check(what + ": output %r, not %r" % (out, want_out), out == want_out, err)


def share(text, pattern):
    m = re.search(r"^ *([0-9.]+)%  " + pattern, text, re.M)
    return float(m.group(1)) if m else -1.0


def near(text, pattern, want, by):
    return abs(share(text, pattern) - want) <= by


def times(what, env):
    code, out, err = profile("known.lych", TIME, [], ["a", "b"], env)
    check(what + ": exit code %r and output %r" % (code, out), code == 0 and re.match(r"sum \d+ 2\n$", out), err)
    check(what + ": heavy", near(err, r"known\.lych:4 in heavy", 75, 8), err)
    check(what + ": light", near(err, r"known\.lych:12 in light", 25, 8), err)
    check(what + ": the way", re.search(r"from often known\.lych:17 < main known\.lych:24 \((5[5-9]|6\d|7[0-7])\.\d% of", err), err)
    check(what + ": functions", near(err, r" *0\.\d%  main  known", 100, 2) and near(err, r" *\d+\.\d%  heavy  known", 75, 8), err)
    check(what + ": short", len(err.split("\n")) < 40, err)
    code, out, err = profile("threads.lych", THREADS, [], [], env)
    ends(what + ": threads", code, out, err, 0, "true\n")
    check(what + ": threads, the line", near(err, r"threads\.lych:3 in spin", 100, 6), err)
    for _ in range(3):
        code, out, err = profile("short.lych", SHORT, [], [], env)
        ends(what + ": short threads", code, out, err, 0, "6000\n")
    if "timer" in err:
        print("%s: by the timer" % what)


times("time", {})
if not WIN:
    times("timer", {"LYCHEE_PERF": "0"})
code, out, err = profile("objects.lych", OBJECTS, ["--memory"], [], {})
ends("objects", code, out, err, 7, "300000\n")
code, out, err = profile("short.lych", SHORT, ["--memory"], [], {})
ends("objects: short threads", code, out, err, 0, "6000\n")
code, out, err = profile("objects.lych", OBJECTS, ["--memory"], [], {})
total = re.search(r"about (\d+) objects", err)
check("objects: how many", total and 396000 <= int(total.group(1)) <= 401000, err)
check("objects: points", near(err, r"objects\.lych:12 in points", 75, 1.5), err)
check("objects: names", near(err, r"objects\.lych:5 in names", 25, 1.5), err)
# A short program many times, each time with another length, so that it ends at every point of the
# sampler's round. On Windows the sampler could have the program stopped just then, and nobody was
# left to let it go on.
for i in range(50):
    code, out, err = profile("brief.lych", BRIEF, [], [str(600000 + i * 77777)], {})
    ends("brief run %d" % i, code, out, err, 0, "true\n")
# A program that would run for ever.
code, out, err = profile("ever.lych", "fn main() {\n\ts := 1\n\twhile s != -1 { s = (s * 31 + 7) % 1000003 }\n}\n", ["--for", "1"], [], {})
check("--for", code == 0 and near(err, r"ever\.lych:3 in main", 100, 2), err)
code, out, err = profile("wrong.lych", "fn main() { x }\n", [], [], {})
check("an error of the program", code == 1 and "wrong.lych:1:13" in err and "samples" not in err, err)
print("%d checks, %d failed" % (checks, failed))
sys.exit(1 if failed else 0)
