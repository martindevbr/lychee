"""WebAssembly programs against native ones.

    python tests/tools/wasm.py                    the test suites that need neither threads nor
                                                  the network nor other programs, the examples of
                                                  the site and the benchmarks: the same output and
                                                  exit code as the native program
    python tests/tools/wasm.py tests/core.lych    these files only, without the check of the whole
                                                  library that --library makes alone
    python tests/tools/wasm.py --graphs 300       random graphs of blocks, most with loops that
                                                  have several entries (compiler/wasm_tests.lych)
    python tests/tools/wasm.py --plant            breaks the generator in several ways, one at a
                                                  time, and checks that the tests notice; about
                                                  20 minutes

The random programs of the other tools run against it with --against wasm: fuzz_loops.lych,
fuzz_floats.lych and fuzz_refs.lych. Programs run in node (NODE names it). The compiler is target/lyc-wasm, built
from compiler/lyc.lych by target/release/lychee whenever a source is newer.

A test block that needs something WebAssembly lacks is left out on both sides; the compiler
names those places (E051), so nothing is listed here. LINUX_FILES has the tests that Windows
cannot compare, by name.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
LYCHEE = os.environ.get("LYCHEE") or os.path.join(ROOT, "target", "release", "lychee" + EXE)
LYC = os.path.join(ROOT, "target", "lyc-wasm" + EXE)
NODE = os.environ.get("NODE") or shutil.which("node") or "node"
# LYCHEE_TRACE: a native program says where an error left main, as the others always do.
ENV = {**os.environ, "LYCHEE_HOST": "127.0.0.1", "LYCHEE_TRACE": "1"}
# Suites about sockets and other programs: too little is left without them. The files
# part of process.lych is about the native systems, and threads share no memory (db_threads); compiler/wasm_tests.lych has one for this.
SKIP = {"threads_memory", "std_rules", "process", "http_client", "http_serve", "web", "ws", "tls", "tls_server", "acme", "acme_damage", "acme_renew", "proc", "errors", "db_threads", "huge_lists", "text_ends", "app_functions"}
# Tests that read files of Linux, which a module under node finds there and not on Windows, while
# the native program for Windows asks the system: the time zones, and /proc.
LINUX_FILES = {"jobs": ["once a day, also when clocks change"], "proc_module": ["files that say that they are empty"]} if os.name == "nt" else {}


def lyc(sources="compiler", out=LYC):
    """The path of lyc, built again when a source is newer. LYC names another one."""
    if os.environ.get("LYC") and out == LYC:
        return os.environ["LYC"]
    std = os.path.join(ROOT, sources, "..", "std")
    files = glob.glob(os.path.join(ROOT, sources, "**", "*.lych"), recursive=True) + glob.glob(os.path.join(std, "*"))
    if not os.path.exists(out) or any(os.path.getmtime(f) > os.path.getmtime(out) for f in files):
        r = subprocess.run([LYCHEE, "build", f"{sources}/lyc.lych", "-o", out], cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            sys.exit(r.stderr[:2000])
    return out


def build(path, out, opt="", test=False, compiler=None):
    """Compiles path to out (.wasm); "" or the errors. With test, its test blocks."""
    env = {**ENV, "LYCHEE_OPT": opt}
    if test:
        # With LYCHEE_EXE, `lyc test` writes the program there instead of running it.
        env["LYCHEE_EXE"] = out
        r = subprocess.run([compiler or lyc(), "test", "--target", "wasm", path], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    else:
        r = subprocess.run([compiler or lyc(), "build", "--target", "wasm", path, "-o", out], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return "" if r.returncode == 0 else r.stderr or f"exit code {r.returncode}"


def command(out):
    """The command line that runs a module built by build."""
    return [NODE, "--stack-size=3900", out[:-5] + ".js"]


def run(cmd, cwd, stdin="", timeout=300, temp=None):
    env = {**ENV, "TEMP": temp, "TMP": temp, "TMPDIR": temp} if temp else ENV
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout, input=stdin.encode(), env=env)
    except subprocess.TimeoutExpired:
        return ("time", "", "")
    return (r.returncode, r.stdout.decode("utf-8", "replace").replace("\r\n", "\n"), r.stderr.decode("utf-8", "replace").replace("\r\n", "\n"))


def result(path, out, test=False):
    """Compiles path and runs it, as subprocess.run gives it."""
    err = build(path, out, test=test)
    if err:
        return subprocess.CompletedProcess([], 99, "", err)
    code, text, errors = run(command(out), os.path.dirname(out))
    return subprocess.CompletedProcess([], code, text, errors)


def without(src, lines):
    """The source without the test blocks that hold one of the lines, or that call a function
    that does. Lines keep their numbers. Returns it and how many tests are gone."""
    rows = src.split("\n")
    blocks, start = [], None
    for n, row in enumerate(rows):
        if re.match(r"(test|fn) ", row):
            start = n
        if start is not None and (row == "}" or (n == start and row.endswith("}") and row.count("{") == row.count("}"))):
            blocks.append((start, n))
            start = None
    gone, names = set(), set()
    more = True
    while more:
        more = False
        for a, b in blocks:
            if a in gone:
                continue
            text = "\n".join(rows[a:b + 1])
            hit = any(a < n <= b + 1 for n in lines) or any(re.search(r"\b" + x + r"\b", text) for x in names)
            if hit:
                gone.add(a)
                more = True
                m = re.match(r"fn (\w+)", text)
                if m:
                    names.add(m.group(1))
    tests = 0
    for a, b in blocks:
        if a in gone:
            tests += rows[a].startswith("test ")
            rows[a:b + 1] = [""] * (b + 1 - a)
    return "\n".join(rows), tests


def compare(path, d, compiler=None):
    """Compares one file; an error text or "", and a note."""
    path = os.path.relpath(path, ROOT).replace("\\", "/")
    with open(os.path.join(ROOT, path), encoding="utf-8", newline="") as f:
        src = f.read().replace("\r\n", "\n")
    test = re.search(r"^fn main\(", src, re.M) is None
    wasm = os.path.join(d, "p.wasm")
    use, note = path, ""
    err = build(path, wasm, test=test, compiler=compiler)
    left_out = LINUX_FILES.get(os.path.basename(path)[:-5], []) if test else []
    if (" E051 " in err or left_out) and test:
        lines = [int(m) for m in re.findall(re.escape(path) + r":(\d+):\d+ E051", err)]
        for name in left_out:
            at = src.find(f'\ntest "{name}" {{')
            if at < 0:
                sys.exit(f"{path} has no test \"{name}\" any more: change LINUX_FILES")
            lines.append(src.count("\n", 0, at) + 2)
        src, n = without(src, lines)
        use = os.path.join(os.path.dirname(path), "wasm_part_" + os.path.basename(path)).replace("\\", "/")
        with open(os.path.join(ROOT, use), "w", encoding="utf-8", newline="\n") as f:
            f.write(src)
        note = f" ({n} tests left out: they need what WebAssembly lacks{' or files of Linux' if left_out else ''})"
    try:
        if note:
            err = build(use, wasm, test=test, compiler=compiler)
        if err:
            return err[:1500], note
        exe = os.path.join(d, "p.exe")
        r = subprocess.run([LYCHEE, "test" if test else "build", use] + ([] if test else ["-o", exe]), cwd=ROOT, capture_output=True, text=True, env={**ENV, "LYCHEE_EXE": exe}, encoding="utf-8", errors="replace")
        if r.returncode:
            return r.stderr[:1500], note
        os.chmod(exe, 0o755)
        # Tests read files of the repository; other programs may write some, each in its own place.
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            a, b = run([exe], ROOT if test else one, temp=one), run(command(wasm), ROOT if test else two, temp=two)
        os.remove(exe)
    finally:
        if note:
            os.remove(os.path.join(ROOT, use))
    if test:
        last = a[1].strip().split("\n")[-1]
        note = " " + last + note
    if a != b:
        for x, y, what in zip(a[1:] + a[:1], b[1:] + b[:1], ("output", "errors", "exit code")):
            if x != y:
                x, y = str(x).split("\n"), str(y).split("\n")
                k = next((k for k, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
                return f"{what} differs at line {k + 1}\n  native: {' | '.join(x[k:k + 3])[:400]}\n  wasm:   {' | '.join(y[k:k + 3])[:400]}", note
    return "", note


def suites(browser=True):
    # threads_reuse starts thousands of threads: each is a worker of node with files of its own, which are used up.
    skip = SKIP | {"threads_reuse"} if browser else SKIP
    return [f for f in sorted(glob.glob(os.path.join(ROOT, "tests", "*.lych"))) if os.path.basename(f)[:-5] not in skip]


def programs():
    # What prints times or needs threads is left out.
    site = [f for f in sorted(glob.glob(os.path.join(ROOT, "site", "examples", "*.lych"))) if not re.search("mistakes", f)]
    bench = [os.path.join(ROOT, "docs", "bench", n + ".lych") for n in ("hello", "numbers", "trees", "words", "pipeline")]
    return [os.path.join(ROOT, "tests", "tools", "int_edges.lych")] + site + bench


def check_all(files, compiler=None, quiet=False):
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        for f in files:
            err, note = compare(f, d, compiler)
            name = os.path.relpath(f, ROOT).replace("\\", "/")
            if err:
                bad += 1
            if not quiet:
                print(f"{'DIFFERENT' if err else 'same'}  {name}{note}{chr(10) + err if err else ''}", flush=True)
            elif err:
                return err
    return bad if not quiet else ""


# Errors for --plant: what, the file, the text and what takes its place.
PLANTS = [
    ("a function that waits forgets one register in seven", "compiler/wasm/waits.lych", "& 1 == 1 { append(saved, v) }", "& 1 == 1 && v % 7 != 3 { append(saved, v) }"),
    ("function values are taken as never waiting", "compiler/wasm/waits.lych", "{ return w.values }", "{ return false }"),
    ("a call that waited is made again with the number of the one after it", "compiler/wasm/waits.lych", "{ return returns[lo] }", "{ return returns[min(lo + 1, len(returns) - 1)] }"),
    ("a channel with a limit takes one more", "std/os_wasm_threads.js", "x.cap && x.list.length >= x.cap", "x.cap && x.list.length > x.cap"),
    ("select looks at the last channel first", "std/os_wasm_threads.js", "list.findIndex(", "list.findLastIndex("),
    ("the last reference to a channel goes one too early", "std/os_wasm_threads.js", "refs <= 0", "refs <= 1"),
    ("the overflow check of a sum with a constant looks the wrong way", "compiler/wasm/inst.lych", "up := (b > 0) == (op == ir.IB_ADDO)", "up := (b > 0) != (op == ir.IB_ADDO)"),
    ("every second operand of a checked sum is taken as not negative", "compiler/wasm/inst.lych", "} else if signs & WS_B != 0 {", "} else if signs < 4 {"),
    ("factors of 33 bits are taken as safe", "compiler/wasm/inst.lych", "wx_const(e, 2147483647, WT_I64)", "wx_const(e, 8589934591, WT_I64)"),
    ("a float out of range goes to the instruction that traps", "compiler/wasm/emit.lych", "wx_const(e, 0x43E0000000000000, WT_F64)", "wx_const(e, 0x7FF0000000000000, WT_F64)"),
    ("<= and > of floats change places", "compiler/wasm/emit.lych", "[0x61, 0x62, 0x63, 0x65, 0x64, 0x66]", "[0x61, 0x62, 0x63, 0x64, 0x65, 0x66]"),
    ("a branch turned around keeps its condition", "compiler/wasm/func.lych", "\t\tno = i.x\n\t\tcc = ir.negate(cc)", "\t\tno = i.x"),
    ("a load moves past a call or a release", "compiler/wasm/func.lych", "op == ir.IR_SYSCALL { return 7 }", "op == ir.IR_SYSCALL { return 0 }"),
    ("a load moves past a store", "compiler/wasm/func.lych", "if i.sub == ir.IS_BUF || i.sub == ir.IS_OBJ || i.sub == ir.IS_REF { return 2 }\n\t\treturn 3", "return 0"),
    ("a value moves past a write of what it is made from", "compiler/wasm/func.lych", "if j.d >= 0 && contains(mine, j.d) { break }", ""),
    ("an object is freed at a count of 1", "compiler/wasm/inst.lych", "\t\twx_val(e, ir.reg(q), WT_I32)\n\t\twx_op(e, 0x45)", "\t\twx_val(e, ir.reg(q), WT_I32)\n\t\twx_const(e, 1, WT_I32)\n\t\twx_op(e, 0x46)"),
    ("the shift to the right loses the sign", "compiler/wasm/emit.lych", "\treturn 0x86 + op - ir.IB_SHL", "\tif op == ir.IB_SAR { return 0x88 }\n\treturn 0x86 + op - ir.IB_SHL"),
    ("a loop does not return what only the code after it reads", "compiler/wasm/loops.lych", "for t in exits { wanted = wanted || wl_has(live, t, v) }", ""),
    ("a loop loses a value that it writes in some turns only", "compiler/wasm/loops.lych", "(read[v] || written[v])", "read[v]"),
    ("a loop that ran out of turns counts as over", "compiler/wasm/loops.lych", "a: ir.reg(code), b: -1, x: again, y: again + 1}", "a: ir.reg(code), b: -2, x: again, y: again + 1}"),
    ("the high half of a product loses a carry", "std/os_wasm.lych", "return ah * bh + (t >> 32) + (u >> 32)", "return ah * bh + (t >> 32)"),
    ("a short copy forgets its last bytes", "std/os_wasm.lych", "\t\t__st(d + n - 8, last)\n", ""),
]


def plant(cases, part, plants, flag, suites_differ, own):
    """Breaks a copy of the compiler in one way after another and runs the tests with it. flag is
    --wasm or --chip, the way of the fuzzers, suites_differ() says whether a suite does, own is its environment."""
    base = os.path.join(ROOT, "target", "plant")
    tests = [("loops", ["fuzz_loops.lych", "--cases", str(cases)]), ("floats", ["fuzz_floats.lych", "--programs", str(cases // 4)]), ("refs", ["fuzz_refs.lych", "--programs", str(cases // 4)])]
    if flag == "--wasm":
        tests.append(("waits", ["fuzz_waits.lych", "--programs", str(cases // 4)]))
    missed = 0
    # First nothing is broken: the tests must be silent then.
    for what, file, old, new in [("nothing", "SPEC.md", "", "")] + plants:
        if file != "SPEC.md" and part not in what:
            continue
        shutil.rmtree(base, ignore_errors=True)
        # The compiler embeds files of the other directories.
        for d in ("compiler", "std", "templates"):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(base, d))
        os.makedirs(os.path.join(base, "docs"))
        for f in ("VERSION", "SPEC.md", "docs/REFERENCE.md"):
            shutil.copy(os.path.join(ROOT, f), os.path.join(base, f))
        path = os.path.join(base, file)
        with open(path, encoding="utf-8") as f:
            src = f.read()
        if old and src.count(old) != 1:
            sys.exit(f"--plant: {file} does not have this text once: {old}")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(src.replace(old, new) if old else src)
        env = {**os.environ, "LYC": lyc("target/plant/compiler", os.path.join(base, "lyc" + EXE)), "LYCHEE_STD": os.path.join(base, "std")}
        found = []
        for name, args in tests:
            r = subprocess.run([LYCHEE, "run", "tests/tools/" + args[0], *([] if args[0] == "fuzz_waits.lych" else ["--against", flag[2:]]), "--seed", "12", *args[1:]], cwd=ROOT, capture_output=True, env=env)
            if r.returncode:
                found.append(name)
        # The suites, until one differs.
        os.environ.update(LYC=env["LYC"], LYCHEE_STD=env["LYCHEE_STD"])
        own["LYCHEE_STD"] = env["LYCHEE_STD"]
        if suites_differ():
            found.append("suites")
        for k in ("LYC", "LYCHEE_STD"):
            del os.environ[k]
        del own["LYCHEE_STD"]
        if file == "SPEC.md":
            if found:
                sys.exit(f"without any error, these differ: {', '.join(found)}")
            continue
        missed += not found
        print(f"{'found' if found else 'MISSED'}  {what}: {', '.join(found)}", flush=True)
    shutil.rmtree(base, ignore_errors=True)
    sys.exit(1 if missed else 0)


def check_library():
    # Programs check only the library functions they reach: here all of them, for this target.
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "all.lych")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join(f'import "std/{m}"\n' for m in ("http ws web db js solve linalg math time encoding hash csv regex template url crypto heap deque json fs").split()))
        r = subprocess.run([lyc(), "check", "--target", "wasm", path], cwd=ROOT, capture_output=True, text=True, env={**ENV, "LYCHEE_CHECK": "all"})
        if r.returncode:
            sys.exit("the library does not check for WebAssembly:\n" + r.stderr[:3000])


THREAD = """fn work(c chan int) { send(c, 41) }
fn main() {
	c := make(chan int)
	spawn(work, c)
	println((recv(c) or 0) + 1)
}
"""


def check_threads():
    """A thread that cannot start ends the program with a message; nothing waits for ever."""
    start = "const instance = await WebAssembly.instantiate("
    silent = "new (class { on() {} postMessage() {} terminate() {} ref() {} unref() {} })("
    cases = [
        ("as it is", [], 0, "42\n", ""),
        ("no memory for a thread", [(start, 'if (own.crew) throw new Error("no memory"); ' + start)], 1, "", "error: a thread cannot run: no memory\n"),
        ("no memory, in turns", [(start, 'if (own.crew) throw new Error("no memory"); ' + start), ("own.threads ?? ", "0 * ")], 1, "", "error: a thread cannot run: no memory\n"),
        ("a worker that never starts", [("new node.Worker(", silent), ("let left = 30;", "let left = 2;")], 1, "", "error: a thread cannot run: its worker does not start\n"),
        ("a worker that starts late", [("post({ op: \"here\" });", "setTimeout(() => post({ op: \"here\" }), 1500);")], 0, "42\n", ""),
    ]
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "thread.lych")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(THREAD)
        err = build(path, os.path.join(d, "thread.wasm"))
        if err:
            sys.exit(err)
        with open(os.path.join(d, "thread.js"), encoding="utf-8") as f:
            loader = f.read()
        for name, changes, code, out, said in cases:
            text = loader
            for a, b in changes:
                if a not in text:
                    sys.exit(f"{name}: the loader has no {a}")
                text = text.replace(a, b)
            with open(os.path.join(d, "thread.js"), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            try:
                r = subprocess.run([NODE, os.path.join(d, "thread.js")], capture_output=True, text=True, timeout=60)
            except subprocess.TimeoutExpired:
                sys.exit(f"{name}: the program never ends")
            if (r.returncode, r.stdout, r.stderr) != (code, out, said):
                sys.exit(f"{name}: exit {r.returncode}\n{r.stdout}{r.stderr[:2000]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--library", action="store_true", help="only check the whole library for this target, and what a thread that cannot start does")
    ap.add_argument("--graphs", type=int, default=0)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--plant", nargs="?", const="", metavar="TEXT", help="all the errors, or those with TEXT in their name")
    ap.add_argument("--cases", type=int, default=40, help="functions of fuzz_loops for each error of --plant")
    a = ap.parse_args()
    if a.graphs:
        sys.exit(subprocess.run([LYCHEE, "run", "compiler/wasm_tests.lych", str(a.graphs), str(a.seed)], cwd=ROOT).returncode)
    if a.plant is not None:
        plant(a.cases, a.plant, PLANTS, "--wasm", lambda: check_all(programs()[:1] + suites(), quiet=True), ENV)
    lyc()
    if a.library or not a.files:
        check_library()
        check_threads()
    if a.library:
        return
    bad = check_all([os.path.abspath(f) for f in a.files] or suites() + programs())
    print(f"{bad} different" if bad else "all the same")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
