"""Compares the back end of the compiler with that of another version of it.

Builds compiler/lyc.lych with target/release/lychee, then, for every program given, compares
function by function and byte by byte:

    lyc ir file       with  LYCHEE_IR='*' LYCHEE_IR_ONLY=lowered lychee build file
    lyc homes file    with  LYCHEE_IR='*' LYCHEE_IR_ONLY=homes lychee build file

that is, the lowered form, and the optimized form with the home of every register; and the
executable files as a whole:

    lyc build file    with  lychee build file

When two files differ, the machine code of their functions is compared (`lyc code`), then the
sections of the file. Run after `lychee run tools/build.lych`, with the compiler to compare with,
which here is `lychee`: --other PATH, for example the last release:

    python tests/tools/compare_ir.py --other PATH    examples, docs/bench, tests, compiler
    python tests/tools/compare_ir.py --other PATH a.lych b.lych   these files only
    python tests/tools/compare_ir.py --fuzz 20       that many rounds of random programs from the
                                                     generators of fuzz_loops, fuzz_floats,
                                                     fuzz_refs and difftest (--seed N)
    python tests/tools/compare_ir.py --record        writes tests/ir/*.ir and *.opt, what lyc gives
                                                     for tests/ir/*.lych, which
                                                     compiler/ir_tests.lych compares without Python
    options: -k               keeps the built lyc in target/lyc-ir.exe instead of building it again
             --lyc PATH, --other PATH   any two compilers instead; see compilers.py. Two versions
                              carry different libraries, so their executables differ when a
                              function of the library that the program uses was changed
             -v               shows the first differing line of every function, not of three
             --target linux   programs for Linux
             --opt LIST       with LYCHEE_OPT=LIST; `--opt each` turns each pass off in turn
             --only ir|homes|file  one of the three comparisons

A file with `fn main` is compared as a program, and one with `test` blocks as its test
program as well (`lyc ... --test`, `lychee test`).
"""
import argparse
import concurrent.futures
import glob
import os
import random
import re
import subprocess
import sys
import tempfile

import compilers

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# Servers of the programs run here listen on this machine only: the firewall never asks.
os.environ.setdefault("LYCHEE_HOST", "127.0.0.1")
EXE = ".exe" if os.name == "nt" else ""
# Set by main: the other compiler, and the one that is tested.
LYCHEE = LYC = ""
PASSES = ["", "0", "consts", "copies", "dce", "rc", "inline", "strength", "addr", "peep", "early", "ranges", "reuse", "guards", "select", "borrow", "consts,copies", "reuse,ranges"]
STAGES = {"ir": "lowered", "homes": "homes", "file": None}


def run(cmd, **env):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=dict(os.environ, **env))
    return r.returncode, r.stdout.replace(b"\r\n", b"\n"), r.stderr.replace(b"\r\n", b"\n")


def dump(compiler, path, tests, stage, target="windows", opt=""):
    """Exit code, the dump of a stage, and errors. There is a command for each stage; releases up to
    0.14 print them on standard error while they build, errors too."""
    if not compilers.is_rust(compiler):
        return run([compiler, stage, "--target", target] + (["--test"] if tests else []) + [path], LYCHEE_OPT=opt)
    unused = os.path.join(tempfile.gettempdir(), "compare_ir_unused" + EXE)
    cmd = [compiler, "test" if tests else "build", "--target", target, path] + ([] if tests else ["-o", unused])
    only = {} if stage == "code" else {"LYCHEE_IR_ONLY": STAGES[stage]}
    code, _, text = run(cmd, LYCHEE_IR="*", LYCHEE_OPT=opt, LYCHEE_EXE=unused, **only)
    if stage == "code":
        # The lowered form comes first here.
        text = text[text.find(b"; optimized\n") :]
    return code, text, text


def functions(text):
    """The dumps in order, as (name, text); the homes belong to the function before them."""
    out = []
    for part in re.split(rb"^; (?:lowered|optimized)\n", text, flags=re.M)[1:]:
        m = re.match(rb"fn (.*)\(", part.split(b"\n", 1)[0])
        out.append((m.group(1).decode() if m else "?", part))
    return out


def built(compiler, path, tests, target, opt, out):
    """The executable that a compiler makes of a program, or its errors."""
    cmd = [compiler, "test" if tests else "build", "--target", target, path] + ([] if tests else ["-o", out])
    env = {"LYCHEE_OPT": opt}
    if tests:
        env["LYCHEE_EXE"] = out
    code, _, err = run(cmd, **env)
    if code != 0:
        return None, err
    with open(out, "rb") as f:
        data = f.read()
    os.remove(out)
    return data, err


def compare_files(path, tests, target, opt, verbose):
    label = "%s%s file" % (path, " (tests)" if tests else "")
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "x" + EXE)
        want, err = built(LYCHEE, path, tests, target, opt, out)
        got, err2 = built(LYC, path, tests, target, opt, out)
    if want is None and got is None:
        same = err.strip() == err2.strip()
        return 0, int(not same), "%-52s no program%s" % (label, "" if same else ", with different errors:\n%s\n%s" % (err.decode(), err2.decode()))
    if want == got:
        return 1, 1, "%-52s %d bytes identical" % (label, len(want))
    if want is None or got is None:
        return 0, 1, "%-52s only one compiler builds it: %s%s" % (label, err.decode("utf-8", "replace")[:500], err2.decode("utf-8", "replace")[:500])
    lines = ["%-52s DIFFERENT: %d and %d bytes, first at %s" % (label, len(want), len(got), next((hex(i) for i, (x, y) in enumerate(zip(want, got)) if x != y), "the end"))]
    text = dump(LYCHEE, path, tests, "code", target, opt)[1]
    mine = dict(functions(dump(LYC, path, tests, "code", target, opt)[1]))
    shown = 0
    for name, part in functions(text):
        if mine.get(name, b"").strip() != part.strip() and (shown < 3 or verbose):
            shown += 1
            n, x, y = first_difference(part.strip(), mine.get(name, b"").strip())
            k = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), 0)
            lines.append("  %s: line %d, column %d\n    other: %s\n    lyc:   %s" % (name, n, k, x[max(0, k - 60) : k + 60], y[max(0, k - 60) : k + 60]))
    if not shown:
        lines.append("  the code of every function is identical")
    return 0, 1, "\n".join(lines)


def first_difference(a, b):
    la, lb = a.split(b"\n"), b.split(b"\n")
    for i in range(max(len(la), len(lb))):
        x = la[i] if i < len(la) else b"(end)"
        y = lb[i] if i < len(lb) else b"(end)"
        if x != y:
            return i + 1, x.decode("utf-8", "replace"), y.decode("utf-8", "replace")
    return 0, "", ""


def compare(path, tests, stage, target, opt, verbose):
    """Returns (identical, total, what to print)."""
    if stage == "file":
        return compare_files(path, tests, target, opt, verbose)
    label = "%s%s %s" % (path, " (tests)" if tests else "", stage)
    _, other, err = dump(LYCHEE, path, tests, stage, target, opt)
    want = functions(other)
    code2, out, err2 = dump(LYC, path, tests, stage, target, opt)
    got = functions(out)
    if not want and not got:
        if err.strip() == err2.strip():
            return 0, 0, "%-52s no program" % label
        return 0, 1, "%-52s no program, with different errors:\n%s\n%s" % (label, err.decode(), err2.decode())
    if code2 != 0:
        return 0, len(want), "%-52s lyc failed (%d): %s" % (label, code2, err2.decode("utf-8", "replace")[:2000])
    if out == other:
        return len(want), len(want), "%-52s %5d / %d identical" % (label, len(want), len(want))
    names, mine = [n for n, _ in want], dict(got)
    same, shown, lines = 0, 0, []
    for name, text in want:
        if mine.get(name) == text:
            same += 1
            continue
        if shown < 3 or verbose:
            shown += 1
            if name not in mine:
                lines.append("  %s: missing in lyc" % name)
            else:
                lines.append("  %s: line %s\n    other: %s\n    lyc:   %s" % ((name,) + tuple(str(x)[:300] for x in first_difference(text, mine[name]))))
    extra = [n for n, _ in got if n not in names]
    if extra:
        lines.append("  only in lyc: %s" % ", ".join(extra[:10]))
    elif same == len(want):
        lines.append("  the functions are equal but their order is not")
        same -= 1
    lines.append("%-52s %5d / %d identical" % (label, same, len(want)))
    return same, len(want), "\n".join(lines)


def renumber(text):
    """Numbers the static objects of one function by their first use, because the real numbers
    change with every edit of the standard library."""
    ids = {}

    def new(m):
        return re.sub(r"\d+", lambda d: str(ids.setdefault(d.group(0), len(ids))), m.group(0))

    # Copies are numbered in the order they are made, over the whole program.
    text = re.sub(r" in copy \d+", "", text)
    return re.sub(r"\(static \d+, \d+\)|= static \d+$|(?<= (?:add|sub|mul)o)\(\d+\)", new, text, flags=re.M)


def record():
    """Records the functions that each case defines itself."""
    for path in sorted(glob.glob("tests/ir/*.lych", root_dir=ROOT)):
        path = path.replace("\\", "/")
        source = open(os.path.join(ROOT, path), encoding="utf-8").read()
        own = set(re.findall(r"^fn (\w+)", source, re.M))
        # A name that the library has too gets the number of its file, which the test does not see.
        numbered = re.compile(r"\b(%s)@\d+" % "|".join(sorted(own)))
        for stage, ext in [("ir", ".ir"), ("homes", ".opt")]:
            out = [numbered.sub(r"\1", renumber(text.decode("utf-8"))) for name, text in functions(dump(LYC, path, False, stage)[1]) if re.split(r"[\[@]", name)[0] in own or name.startswith("__lambda")]
            with open(os.path.join(ROOT, path[:-5] + ext), "w", encoding="utf-8", newline="\n") as f:
                f.write("".join(out))
            print("%s: %d functions" % (path[:-5] + ext, len(out)))


def generators():
    """The generators of the other tools, as functions from a random source to a program and
    whether it runs as tests."""

    def load(name):
        src = open(os.path.join(ROOT, "tests", "tools", name + ".py"), encoding="utf-8").read()
        src = re.sub(r'^(main\(\)|if __name__ == "__main__":\n(?:    .*\n?)+)\s*\Z', "", src, flags=re.M)
        space = {"__name__": name, "__file__": os.path.join(ROOT, "tests", "tools", name + ".py")}
        exec(compile(src, name, "exec"), space)
        return space

    diff = load("difftest")

    def difftest(kind):
        return lambda r: diff["program"](diff[kind + "_cases"](r, 40), kind == "float")

    def written(kind, size):
        def make(r):
            with tempfile.TemporaryDirectory() as d:
                subprocess.run([LYC, "run", "tests/tools/random_programs.lych", kind, "--size", str(size), "--count", "1", "--seed", str(r.randrange(1 << 30)), "--to", d], cwd=ROOT, check=True)
                with open(os.path.join(d, "0.lych"), encoding="utf-8") as f:
                    return f.read()
        return make

    return [
        ("fuzz_refs", True, written("refs", 12)),
        ("fuzz_loops", False, written("loops", 20)),
        ("fuzz_floats", False, written("floats", 20)),
        ("difftest_int", False, difftest("int")),
        ("difftest_prog", False, difftest("prog")),
        ("difftest_float", False, difftest("float")),
    ]


def jobs(files):
    for f in files:
        text = open(os.path.join(ROOT, f), encoding="utf-8").read()
        if re.search(r"^fn main\(", text, re.M):
            yield f, False
        if re.search(r'^test "', text, re.M):
            yield f, True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("-k", action="store_true")
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--target", default="windows")
    ap.add_argument("--opt", default="")
    ap.add_argument("--only", choices=list(STAGES))
    ap.add_argument("--fuzz", type=int, default=0)
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    compilers.options(ap, recorded=False)
    a = ap.parse_args()
    global LYCHEE, LYC
    LYCHEE, LYC = compilers.choose(a, a.k)
    if a.record:
        return record()
    stages = [a.only] if a.only else list(STAGES)
    opts = PASSES if a.opt == "each" else [a.opt]
    same = total = 0
    with tempfile.TemporaryDirectory() as d, concurrent.futures.ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
        work = []
        if a.fuzz:
            print("seed", a.seed, flush=True)
            r = random.Random(a.seed)
            for k in range(a.fuzz):
                for name, tests, make in generators():
                    path = os.path.join(d, "%s_%d.lych" % (name, k))
                    with open(path, "w", encoding="utf-8", newline="\n") as f:
                        f.write(make(r))
                    work.append((path, tests))
        else:
            files = a.files
            if not files:
                for x in ["docs/bench", "examples", "tests", "tests/ir", "compiler", "compiler/*"]:
                    files += sorted(p.replace("\\", "/") for p in glob.glob(x + "/*.lych", root_dir=ROOT))
            work = list(jobs(files))
        for opt in opts:
            if len(opts) > 1:
                print("LYCHEE_OPT=" + opt, flush=True)
            before = same, total
            # Turning passes off does not change the lowered form, but `borrow` and 0 do.
            todo = [(p, t, s, a.target, opt, a.v) for p, t in work for s in stages]
            for (path, tests, *_), (s, t, text) in zip(todo, pool.map(lambda x: compare(*x), todo)):
                same += s
                total += t
                if s != t or (len(opts) == 1 and not a.fuzz):
                    print(text, flush=True)
                if s != t and a.fuzz:
                    keep = os.path.join(ROOT, "target", "compare_ir_fail_" + os.path.basename(path))
                    with open(path, encoding="utf-8") as i, open(keep, "w", encoding="utf-8", newline="\n") as o:
                        o.write(i.read())
                    print("  program kept in " + keep)
            if len(opts) > 1:
                print("  %d of %d functions identical" % (same - before[0], total - before[1]), flush=True)
    print("%d of %d functions identical" % (same, total))
    sys.exit(0 if same == total else 1)


main()
