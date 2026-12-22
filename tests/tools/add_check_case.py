"""Adds erroneous programs to compiler/check_cases.lych with the output of `lychee check`.

    python tests/tools/add_check_case.py file1.lych file2.lych ...
    python tests/tools/add_check_case.py --record     writes again what every case gives, after a
                                                      change of the diagnostics, and prints the
                                                      ones that differ

Each file is one case. It is checked as t.lych from the repository root, the way the cases
of compiler/check_tests.lych are, and its text and the diagnostics are appended to
ckt_cases() and ckt_expected().
"""
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")
CASES = os.path.join(ROOT, "compiler", "check_cases.lych")


def quote(s):
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("\n", "\\n").replace("\t", "\\t")


def unquote(s):
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), s)


def diagnostics(src):
    tmp = os.path.join(ROOT, "t.lych")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(src)
    try:
        r = subprocess.run([LYCHEE, "check", "t.lych"], cwd=ROOT, capture_output=True)
    finally:
        os.remove(tmp)
    return (r.stdout + r.stderr).decode("utf-8").replace("\r\n", "\n").strip("\n") or "ok"


def record(text):
    """The text of CASES with the expected output of every case as it is now."""
    lines = text.split("\n")
    part = [i for i, s in enumerate(lines) if s.startswith("fn ckt_cases(") or s.startswith("fn ckt_expected(")]
    of = [[i for i in range(at, lines.index("}", at)) if lines[i].startswith('\t\t"')] for at in part]
    assert len(of) == 2 and len(of[0]) == len(of[1])
    for case, want in zip(*of):
        src = unquote(lines[case].strip()[1:-2])
        new = '\t\t"%s",' % quote(diagnostics(src))
        if new != lines[want]:
            print(src, "\n--- was\n", unquote(lines[want]), "\n--- is\n", unquote(new), sep="")
            lines[want] = new
    return "\n".join(lines)


def main():
    text = open(CASES, encoding="utf-8").read()
    if sys.argv[1:] == ["--record"]:
        text = record(text)
        sys.argv = sys.argv[:1]
    for path in sys.argv[1:]:
        src = open(path, encoding="utf-8").read()
        out = diagnostics(src)
        end_cases = text.index("\t]\n}\n\n// The output of `lychee check t.lych`")
        text = text[:end_cases] + '\t\t"%s",\n' % quote(src) + text[end_cases:]
        end_expected = text.index("\t]\n}\n\n// The output of `lychee check` for each standard module")
        text = text[:end_expected] + '\t\t"%s",\n' % quote(out) + text[end_expected:]
        print(out)
    with open(CASES, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


if __name__ == "__main__":
    main()
