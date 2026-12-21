"""Records again what `lychee check` says about each standard module checked as a user file.

compiler/check_cases.lych keeps that output in ckt_std_expected(), and it names line
numbers of the std files, so it goes stale when one of them is edited. Run from the
repository root after building the compiler:

    python tests/tools/record_std_checks.py
"""
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")
CASES = os.path.join(ROOT, "compiler", "check_cases.lych")


def quote(s):
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("\n", "\\n")


def main():
    text = open(CASES, encoding="utf-8").read()
    changed = 0

    def record(m):
        nonlocal changed
        path = m.group(1)
        r = subprocess.run([LYCHEE, "check", path], cwd=ROOT, capture_output=True)
        out = (r.stdout + r.stderr).decode("utf-8").replace("\r\n", "\n").strip("\n")
        line = '\tm["%s"] = "%s"' % (path, quote(out if out else "ok"))
        if line != m.group(0):
            changed += 1
        return line

    new = re.sub(r'^\tm\["(std/[a-z0-9_]+\.lych)"\] = ".*"$', record, text, flags=re.M)
    if new != text:
        with open(CASES, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
    print("%d entries recorded again" % changed)


if __name__ == "__main__":
    sys.exit(main())
