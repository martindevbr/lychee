"""Reads the lines of std/log with Python: every one must be one line, valid, and say what was logged.

    python tests/tools/log_check.py [--seed 1] [--cases 20000] [--lychee PATH]

Messages, names and values are random bytes, pieces of the format itself, orders for terminals
and characters that turn the direction of writing. Each event is written as JSON, read by json.loads,
and as text, read by a small parser of `name=value`. Then the labels of counters are such
texts, and the answer of log_metrics() is read by the rules of Prometheus' text form.
"""
import json
import os
import random
import re
import subprocess
import sys

import lychdiff

PROGRAM = r'''
import "std/fs"
import "std/log"
''' + lychdiff.HEX_HELPERS + r'''
fn main() ! {
	for json in [true, false] {
		log_setup("info", json)?
		for line in lines(read_file(args()[0])?) {
			p := split(line, " ")
			log_info(unhex(p[0]), {unhex(p[1]): unhex(p[2]), unhex(p[3]): unhex(p[4])})
		}
	}
	for line in lines(read_file(args()[0])?)[..5000] {
		p := split(line, " ")
		log_count(unhex(p[0]), {unhex(p[1]): unhex(p[2]), "k": unhex(p[4])}, 1)
	}
	print(log_metrics())
}
'''

PIECES = [b"\n", b"\r", b"\t", b"=", b'"', b"\\", b" ", b"\x1b[31m", b"\x00", b"\x7f", b"\xc2\x9b", b"\xe2\x80\xa8", b"\xe2\x80\xae",
          b"\xe2\x81\xa6", b"\xef\xbb\xbf", "é".encode(), "漢".encode(), "😀".encode(), b"\xff", b"\xc3", b"\xed\xa0\x80", b"\xf4\x90\x80\x80",
          b"\xc0\x80", b"2026-01-01T00:00:00.000Z ERROR ", b"user=root", b'","level":"error"', b"}", b"{", b"a", b"b", b"order", b"1", b"\\n", b"\\u0041", b"/x"]
NAMES = [b"user", b"order", b"level", b"msg", b"time", b"request", b"x", b"n"]
ODD = re.compile("[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]")
SECRET = re.compile("passw|token|secret|authorization|cookie|passphrase|pwd|apikey|privatekey|credential")
TEXT = r'"(?:[^"\\]|\\.)*"'


def same(b):
    """The text that a line should give back, with a run of broken bytes as one mark."""
    return re.sub("\ufffd+", "\ufffd", b.decode("utf-8", "replace"))


def folded(s):
    return re.sub("\ufffd+", "\ufffd", s)


def value(rng):
    if rng.random() < 0.1:
        return bytes(rng.randrange(256) for _ in range(rng.randrange(12)))
    return b"".join(rng.choice(PIECES) for _ in range(rng.randrange(6)))


def main():
    a = lychdiff.parser(__doc__.split("\n")[0], 20000).parse_args()
    rng = random.Random(a.seed)
    cases = []
    while len(cases) < a.cases:
        k1, k2 = (rng.choice(NAMES) if rng.random() < 0.6 else value(rng) for _ in range(2))
        if k1 != k2:
            cases.append((value(rng), k1, value(rng), k2, value(rng)))
    src, data = lychdiff.WORK + "/log_check.lych", lychdiff.WORK + "/log_check.in"
    lychdiff.os.makedirs(lychdiff.WORK, exist_ok=True)
    open(src, "w", encoding="utf-8", newline="\n").write(PROGRAM)
    open(data, "w", newline="\n").write("\n".join(" ".join(f.hex() for f in c) for c in cases))
    r = subprocess.run([a.lychee, "run", src, data], capture_output=True, timeout=600)
    problems = []
    if r.returncode != 0:
        problems.append("the program ended with %d: %r" % (r.returncode, r.stderr[-500:]))
    text = r.stderr.decode("utf-8")
    got = text.split("\n")[:-1]
    if len(got) != 2 * len(cases):
        problems.append("%d lines for %d events" % (len(got), 2 * len(cases)))
    reserved = {"time", "level", "msg", "request"}
    for i, line in enumerate(got[:2 * len(cases)]):
        msg, k1, v1, k2, v2 = cases[i % len(cases)]
        want = []
        for k, v in ((k1, v1), (k2, v2)):
            name = same(k)
            low = re.sub("[_\\-. ]", "", name).lower()
            want.append(("field_" + name if name in reserved else name, "[hidden]" if SECRET.search(low) else same(v)))
        try:
            if ODD.search(line):
                raise ValueError("an odd character")
            if i < len(cases):
                pairs = json.loads(line, object_pairs_hook=lambda x: x)
                if [p[0] for p in pairs[:3]] != ["time", "level", "msg"] or pairs[1][1] != "info":
                    raise ValueError("the start")
                if folded(pairs[2][1]) != same(msg):
                    raise ValueError("the message")
                have = [(folded(k), folded(v)) for k, v in pairs[3:]]
            else:
                m = re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z INFO  (" + TEXT + r'|[^"=]*?)((?: (?:' + TEXT + r'|[^ "=]+)=(?:' + TEXT + r'|[^ "]+))*)$', line)
                if not m:
                    raise ValueError("the form")
                back = lambda s: folded(json.loads(s) if s[0] == '"' else s) if s else s
                have = [(back(k), back(v)) for k, v in re.findall(" (" + TEXT + r'|[^ "=]+)=(' + TEXT + r'|[^ "]+)', m.group(2))]
                if back(m.group(1)) != same(msg):
                    raise ValueError("the message")
            if have != want:
                raise ValueError("the fields %r, not %r" % (have, want))
        except (ValueError, IndexError) as e:
            problems.append("%s in %r from %r" % (e, line, cases[i % len(cases)]))
    metrics = r.stdout.decode("utf-8").replace("\r\n", "\n")
    label = r'[a-zA-Z_][a-zA-Z0-9_]*="(?:[^"\\\n]|\\["\\n])*"'
    row = re.compile(r"[a-zA-Z_:][a-zA-Z0-9_:]*_total(?:\{%s(?:,%s)*\})? \d+$" % (label, label))
    seen, total, families = set(), 0, []
    lines = metrics.split("\n")[:-1]
    # The memory of the program, once, as a gauge of a believable size; Windows has none. The
    # other gauges belong to servers, and this program has no server.
    if os.name != "nt":
        at = lines.index("# TYPE process_resident_memory_bytes gauge")
        memory = lines[at + 1]
        del lines[at:at + 2]
        if not re.match(r"process_resident_memory_bytes \d+$", memory) or not 1 << 18 < int(memory.split(" ")[1]) < 1 << 32:
            problems.append("the memory: %r" % memory)
    for line in lines:
        if line.startswith("# TYPE "):
            families.append(line.split(" ")[2])
            if line.split(" ")[3:] != ["counter"]:
                problems.append("a line of metrics: %r" % line)
            continue
        series, n = line.rsplit(" ", 1)
        names = re.findall(r'([a-zA-Z_][a-zA-Z0-9_]*)="(?:[^"\\]|\\.)*"', series)
        if not row.match(line) or ODD.search(line) or series in seen or len(names) != len(set(names)) or series.split("{")[0] != families[-1]:
            problems.append("a line of metrics: %r" % line)
        seen.add(series)
        total += int(n)
    if len(families) != len(set(families)):
        problems.append("a family twice")
    if total != min(5000, len(cases)):
        problems.append("%d counted" % total)
    for p in problems[:10]:
        print(p)
    print("std/log: %d events as JSON and as text, %d series, %d problems" % (len(cases), len(seen), len(problems)))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
