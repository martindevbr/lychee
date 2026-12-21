"""Compares the lowered form of the compiler in Lychee with that of the compiler in Rust.

Builds compiler/lyc.lych with target/release/lychee, then, for every program given, compares
`lyc ir file` with what `LYCHEE_IR='*' LYCHEE_IR_ONLY=lowered lychee build file` prints before
any optimization, function by function and byte by byte. Run after `cargo build --release`:

    python tests/tools/compare_ir.py                 examples, docs/bench, tests, compiler
    python tests/tools/compare_ir.py a.lych b.lych   these files only
    python tests/tools/compare_ir.py --record        writes tests/ir/*.ir, what the Rust compiler
                                                     gives for tests/ir/*.lych, which
                                                     compiler/ir_tests.lych compares without Python
    options: -k keeps the built lyc in target/lyc-ir.exe instead of building it again
             -v shows the first differing line of every function, not of the first three

A file with `fn main` is compared as a program, and one with `test` blocks as its test
program as well (`lyc ir-test`, `lychee test`).
"""
import glob
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + EXE)
LYC = os.path.join(ROOT, "target", "lyc-ir" + EXE)


def run(cmd, **env):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=dict(os.environ, **env))
    return r.returncode, r.stdout.replace(b"\r\n", b"\n"), r.stderr.replace(b"\r\n", b"\n")


def functions(text):
    """The dumps in order, as (name, text)."""
    out = []
    for part in text.split(b"; lowered\n")[1:]:
        m = re.match(rb"fn (.*)\(", part.split(b"\n", 1)[0])
        out.append((m.group(1).decode() if m else "?", part))
    return out


def first_difference(a, b):
    la, lb = a.split(b"\n"), b.split(b"\n")
    for i in range(max(len(la), len(lb))):
        x = la[i] if i < len(la) else b"(end)"
        y = lb[i] if i < len(lb) else b"(end)"
        if x != y:
            return i + 1, x.decode("utf-8", "replace"), y.decode("utf-8", "replace")
    return 0, "", ""


def compare(path, tests, verbose):
    """Returns (identical, total), or None when the two compilers agree that it does not compile."""
    label = path + (" (tests)" if tests else "")
    code, _, err = run([LYCHEE, "test" if tests else "build", path] + ([] if tests else ["-o", os.path.join(ROOT, "target", "unused" + EXE)]), LYCHEE_IR="*", LYCHEE_IR_ONLY="lowered")
    want = functions(err)
    code2, out, err2 = run([LYC, "ir-test" if tests else "ir", path])
    got = functions(out)
    if not want and not got:
        same = err.strip() == err2.strip()
        print("%-44s no program%s" % (label, "" if same else ", with different errors:\n%s\n%s" % (err.decode(), err2.decode())))
        return (0, 0) if same else (0, 1)
    if code2 != 0:
        print("%-44s lyc failed (%d): %s" % (label, code2, err2.decode("utf-8", "replace")[:2000]))
        return 0, len(want)
    if out == err:
        print("%-44s %5d / %d identical" % (label, len(want), len(want)))
        return len(want), len(want)
    names, theirs = [n for n, _ in want], dict(got)
    same, shown = 0, 0
    for name, text in want:
        if theirs.get(name) == text:
            same += 1
            continue
        if shown < 3 or verbose:
            shown += 1
            if name not in theirs:
                print("  %s: missing in lyc" % name)
            else:
                print("  %s: line %d\n    rust: %s\n    lyc:  %s" % ((name,) + first_difference(text, theirs[name])))
    extra = [n for n, _ in got if n not in names]
    if extra:
        print("  only in lyc: %s" % ", ".join(extra[:10]))
    elif same == len(want):
        print("  the functions are equal but their order is not")
        same -= 1
    print("%-44s %5d / %d identical" % (label, same, len(want)))
    return same, len(want)


def renumber(text):
    """Numbers the static objects of one function by their first use, because the real numbers
    change with every edit of the standard library."""
    ids = {}

    def new(m):
        return re.sub(r"\d+", lambda d: str(ids.setdefault(d.group(0), len(ids))), m.group(0))

    return re.sub(r"\(static \d+, \d+\)|= static \d+$|(?<= (?:add|sub|mul)o)\(\d+\)", new, text, flags=re.M)


def record():
    """Records the functions that each case defines itself."""
    for path in sorted(glob.glob("tests/ir/*.lych", root_dir=ROOT)):
        path = path.replace("\\", "/")
        source = open(os.path.join(ROOT, path), encoding="utf-8").read()
        own = set(re.findall(r"^fn (\w+)", source, re.M))
        _, _, err = run([LYCHEE, "build", path], LYCHEE_IR="*", LYCHEE_IR_ONLY="lowered")
        out = [renumber(text.decode("utf-8")) for name, text in functions(err) if name.split("[")[0] in own or name.startswith("__lambda")]
        with open(os.path.join(ROOT, path[:-5] + ".ir"), "w", encoding="utf-8", newline="\n") as f:
            f.write("".join(out))
        print("%s: %d functions" % (path[:-5] + ".ir", len(out)))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    opts = [a for a in sys.argv[1:] if a.startswith("-")]
    if "--record" in opts:
        return record()
    if "-k" not in opts or not os.path.exists(LYC):
        code, out, err = run([LYCHEE, "build", "compiler/lyc.lych", "-o", LYC])
        if code != 0:
            sys.exit((out + err).decode("utf-8", "replace"))
    files = args
    if not files:
        for d in ["docs/bench", "examples", "tests", "tests/ir", "compiler"]:
            files += sorted(p.replace("\\", "/") for p in glob.glob(d + "/*.lych", root_dir=ROOT))
    same = total = 0
    for f in files:
        text = open(os.path.join(ROOT, f), encoding="utf-8").read()
        modes = []
        if re.search(r"^fn main\(", text, re.M):
            modes.append(False)
        if re.search(r'^test "', text, re.M):
            modes.append(True)
        for tests in modes:
            s, t = compare(f, tests, "-v" in opts)
            same += s
            total += t
    print("%d of %d functions identical" % (same, total))
    sys.exit(0 if same == total else 1)


main()
