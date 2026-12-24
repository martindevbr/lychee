"""How much memory programs take that leave cycles behind: every size of a block, groups of 2 to a million.

    python tests/tools/cycles_memory.py [--mb N] [--only TEXT] [--lychee PATH] [--std DIR]

Each program makes groups of objects that only refer to each other, one after the other, about --mb
megabytes in all, and keeps none. The peak of its memory has to stay below a limit that is far below
that: 200 MB and eight groups (std/prelude_cycles.lych waits until the heap has
grown by 64 MB when a few objects picked at random show no sign, and a group is only found when it is
whole). The last column is the same without the collector, which must be above the limit: else the test
would say nothing.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")

# Words of a node besides its two references, and the block that it then lies in.
SIZES = [(1, 32), (3, 48), (5, 64), (13, 128), (29, 256), (61, 512), (100, 1024)]
GROUPS = [2, 3, 47, 48, 49, 100, 1000, 30000, 1000000]


def ring(extra):
    fields = "".join(f"\tw{k} int\n" for k in range(extra))
    return f"""struct Node {{
	a ?Node
	b ?Node
{fields}}}

fn group(n int) {{
	first := Node{{w0: 1}}
	last := first
	for i in 1..n {{
		x := Node{{w0: i}}
		last.a = x
		x.b = last
		last = x
	}}
	last.a = first
	first.b = last
}}
"""


# Other shapes, with the bytes for each object of a group, more or less.
SHAPES = {
    "a hub with a list": (100, """struct Node {
	hub ?Node
	kids []Node
}

fn group(n int) {
	hub := Node{}
	for _ in 1..n { append(hub.kids, Node{hub: hub}) }
}
"""),
    "maps of each other": (500, """struct Node {
	id int
	by map[int]Node
}

fn group(n int) {
	first := Node{by: make(map[int]Node)}
	last := first
	for i in 1..n {
		x := Node{id: i, by: make(map[int]Node)}
		last.by[i] = x
		x.by[0] = last
		last = x
	}
	last.by[-1] = first
}
"""),
    "function values": (180, """struct Node {
	id int
	calls []fn() int
}

fn on(x Node, f fn() int) { append(x.calls, f) }

fn group(n int) {
	first := Node{}
	last := first
	for i in 1..n {
		x := Node{id: i}
		y := last
		on(x, () => y.id)
		on(last, () => x.id)
		last = x
	}
	on(first, () => last.id)
}
"""),
    "enums with a text": (180, """struct Node {
	name str
	to Way
}

enum Way {
	Nowhere
	On(Node, Node, int, int, int)
}

fn group(n int) {
	first := Node{name: "first ${n}", to: Nowhere}
	last := first
	for i in 1..n {
		x := Node{name: "node ${i}", to: Nowhere}
		last.to = On(x, first, i, i, i)
		last = x
	}
	last.to = On(first, last, 0, 0, 0)
}
"""),
    "lists of 20 KB": (20500, """struct Node {
	id int
	next ?Node
	data []int
}

fn group(n int) {
	first := Node{data: make([]int, 2500, 1)}
	last := first
	for i in 1..n {
		x := Node{id: i, data: make([]int, 2500, 1)}
		last.next = x
		last = x
	}
	last.next = first
}
"""),
    "lists of 1.2 MB": (1300000, """struct Node {
	id int
	next ?Node
	data []int
}

fn group(n int) {
	first := Node{data: make([]int, 150000, 1)}
	last := first
	for i in 1..n {
		x := Node{id: i, data: make([]int, 150000, 1)}
		last.next = x
		last = x
	}
	last.next = first
}
"""),
    "lists that grow to 20 MB": (20000000, """struct Node {
	id int
	next ?Node
	data []int
}

fn group(n int) {
	first := Node{}
	last := first
	for i in 0..n {
		x := Node{id: i}
		for k in 0..2500000 { append(x.data, k) }
		last.next = x
		last = x
	}
	last.next = first
}
"""),
    "a list of 1.2 MB in the cycle": (1300000, """struct Node {
	all [][]Node
	kids []Node
}

fn group(n int) {
	x := Node{}
	for i in 0..n {
		xs := make([]Node, 0)
		for _ in 0..140000 { append(xs, x) }
		append(x.all, xs)
	}
}
"""),
}

MAIN = """
fn main() {
	n := parse_int(args()[0]) or 0
	for _ in 0..(parse_int(args()[1]) or 0) { group(n) }
	println("ok")
}
"""


def peak(cmd, timeout):
    """Megabytes at most, and what is wrong or ""."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    timer = threading.Timer(timeout, p.kill)
    timer.start()
    out = p.stdout.read()
    most = 0
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes as w

        class Counters(ctypes.Structure):
            _fields_ = [("cb", w.DWORD), ("faults", w.DWORD)] + [(n, ctypes.c_size_t) for n in ("peak", "ws", "a", "b", "c", "d", "page", "peak_page")]
        p.wait()
        c = Counters()
        c.cb = ctypes.sizeof(c)
        get = ctypes.windll.psapi.GetProcessMemoryInfo
        get.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD]
        get(int(p._handle), ctypes.byref(c), c.cb)
        most = c.peak
        code = p.returncode
    else:
        _, status, used = os.wait4(p.pid, 0)
        code = os.waitstatus_to_exitcode(status)
        p.returncode = code
        most = used.ru_maxrss * 1024
    late = not timer.is_alive()
    timer.cancel()
    if late:
        return most / 1e6, "takes too long"
    return most / 1e6, "" if code == 0 and out.strip() == "ok" else f"exit {code}: {out.strip()[:200]}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mb", type=int, default=1100)
    p.add_argument("--only", default="")
    p.add_argument("--lychee", default=LYCHEE)
    p.add_argument("--std")
    p.add_argument("--timeout", type=int, default=100)
    a = p.parse_args()
    lychee = os.path.abspath(a.lychee)
    programs = [(f"blocks of {block}", block, ring(extra)) for extra, block in SIZES] + [(n, b, t) for n, (b, t) in SHAPES.items()]
    bad = 0
    with tempfile.TemporaryDirectory() as base:
        for k, (name, size, text) in enumerate(programs):
            if a.only not in name:
                continue
            path = os.path.join(base, f"p{k}.lych")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text + MAIN)
            exes = []
            for v, env in (("with", {}), ("without", {"LYCHEE_OPT": "cycles"})):
                exe = os.path.join(base, f"p{k}{v}" + (".exe" if os.name == "nt" else ""))
                e = dict(os.environ, **env)
                if a.std:
                    e["LYCHEE_STD"] = os.path.abspath(a.std)
                r = subprocess.run([lychee, "build", path, "-o", exe], capture_output=True, text=True, env=e)
                if r.returncode != 0:
                    sys.exit(f"{name}: {r.stdout}{r.stderr}")
                exes.append(exe)
            for n in GROUPS:
                one = n * size / 1e6
                limit = 200 + 8 * one
                # Enough to be far above the limit without the collector.
                times = int(max(a.mb, 2.5 * limit) / one) + 1
                if one * times > 4000:
                    continue
                t = time.perf_counter()
                most, why = peak([exes[0], str(n), str(times)], a.timeout)
                t = time.perf_counter() - t
                least, _ = peak([exes[1], str(n), str(times)], a.timeout)
                if not why and most > limit:
                    why = f"over the limit of {limit:.0f} MB"
                if not why and least < limit:
                    why = "says nothing: below the limit without the collector too"
                bad += bool(why)
                print(f"{name}, groups of {n}: {most:.0f} MB, {t:.1f} s, without {least:.0f} MB{' FAULT ' + why if why else ''}", flush=True)
    print("faults:", bad)
    sys.exit(1 if bad else 0)


main()
