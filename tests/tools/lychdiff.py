"""Shared helpers for the differential tests in this directory.

Each diff_*.py script generates inputs, runs them in batches through a
generated Lychee program (one result line per case) and compares the lines
with what Python computes. Run the scripts from the repository root:

    python tests/tools/diff_time.py --seed 1

Every script takes --seed (default 1, so runs are repeatable), --cases to
scale the number of random cases, and --lychee for the compiler path. With LYCHDIFF_ARM=1 in the
environment, on Linux, the programs are for ARM64 and run in the simulator. LYCHDIFF_WORK names
the directory for the programs, one for each run when several go side by side. They
print a summary and exit with status 1 when any case differs.
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WORK = os.path.join(ROOT, os.environ.get("LYCHDIFF_WORK") or os.path.join("target", "difftest"))

# Lychee helpers pasted into generated programs: fields travel as hex so any
# byte can be in them. They do not use std/encoding, which is itself under test.
HEX_HELPERS = r'''
fn hexv(c int) int {
	if c >= '0' && c <= '9' { return c - '0' }
	return c - 'a' + 10
}

fn unhex(s str) str {
	out := make([]byte, 0)
	i := 0
	while i + 1 < len(s) {
		append(out, byte(hexv(s[i]) * 16 + hexv(s[i + 1])))
		i += 2
	}
	return str(out)
}

fn tohex(s str) str {
	digits := "0123456789abcdef"
	out := make([]byte, 0)
	for c in s {
		append(out, digits[c >> 4])
		append(out, digits[c & 15])
	}
	return str(out)
}
'''


def default_lychee():
    exe = "lychee.exe" if os.name == "nt" else "lychee"
    return os.path.join(ROOT, "target", "release", exe)


def parser(description, cases):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--seed", type=int, default=1, help="seed of the random cases (default 1)")
    p.add_argument("--cases", type=int, default=cases, help="number of random cases (default %d)" % cases)
    p.add_argument("--lychee", default=default_lychee(), help="path of the lychee compiler")
    return p


def hx(data):
    if isinstance(data, str):
        data = data.encode("latin-1")
    return data.hex()


def unhx(text):
    return bytes.fromhex(text)


def run_lychee(lychee, name, source, lines, timeout=1800):
    """Compiles `source`, runs it with the input file as its only argument and
    returns the lines it printed. `lines` are the input lines."""
    os.makedirs(WORK, exist_ok=True)
    prog = os.path.join(WORK, name + ".lych")
    data = os.path.join(WORK, name + ".in")
    with open(prog, "w", encoding="utf-8", newline="\n") as f:
        f.write(source)
    with open(data, "w", encoding="latin-1", newline="\n") as f:
        f.write("\n".join(lines))
    cmd = [lychee, "run", prog, data]
    if os.environ.get("LYCHDIFF_ARM"):
        # A program for ARM64 in the simulator (compiler/arm_run.lych); arm.py builds that.
        import arm
        exe = os.path.join(WORK, name + ".arm")
        err = arm.build(prog, exe, "linux-arm64")
        if err:
            raise SystemExit(err)
        cmd = [*arm.simulator(), exe, data]
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    out = r.stdout.decode("latin-1").replace("\r\n", "\n")
    if r.returncode != 0:
        sys.stdout.write(out[-2000:])
        sys.stdout.write(r.stderr.decode("latin-1")[-4000:])
        raise SystemExit("%s: the Lychee program ended with status %d" % (name, r.returncode))
    got = out.split("\n")
    if got and got[-1] == "":
        got.pop()
    return got


class Report:
    """Counts cases and keeps the first mismatches of each kind."""

    def __init__(self, title):
        self.title = title
        self.total = 0
        self.bad = 0
        self.shown = {}
        self.notes = []

    def check(self, kind, case, got, want):
        self.total += 1
        if got == want:
            return True
        self.bad += 1
        n = self.shown.get(kind, 0)
        self.shown[kind] = n + 1
        if n < 5:
            print("MISMATCH %s: input %s\n   lychee: %s\n   python: %s" % (kind, case, got, want))
        return False

    def note(self, text):
        self.notes.append(text)

    def finish(self):
        for n in self.notes:
            print("note: " + n)
        for kind, n in sorted(self.shown.items()):
            print("  %s: %d mismatches" % (kind, n))
        print("%s: %d cases, %d mismatches" % (self.title, self.total, self.bad))
        sys.exit(1 if self.bad else 0)


def compare(report, kind, cases, got, want):
    """Compares result lines one by one; `cases` describe the inputs."""
    if len(got) != len(want):
        print("MISMATCH %s: %d result lines for %d cases" % (kind, len(got), len(want)))
        report.bad += 1
        report.shown[kind] = report.shown.get(kind, 0) + 1
    for c, g, w in zip(cases, got, want):
        report.check(kind, c, g, w)
