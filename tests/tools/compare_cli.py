"""Compares the commands of the compiler in Lychee with those of the compiler in Rust: what
they print, their exit codes and the files they write.

    python tests/tools/compare_cli.py [-k] [--only NAME] [-v]

Builds compiler/lyc.lych with target/release/lychee (-k keeps the one in target/lyc-ir.exe).
Every case runs once with each compiler, in a directory that is made anew with the same path,
so paths in messages are the same. `build`, `run`, `test` and the executables themselves are
compared by compare_ir.py; the language server and `mcp` have tests of their own too.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# Servers of the programs run here listen on this machine only: the firewall never asks.
os.environ.setdefault("LYCHEE_HOST", "127.0.0.1")
EXE = ".exe" if os.name == "nt" else ""
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + EXE)
LYC = os.path.join(ROOT, "target", "lyc-ir" + EXE)

FILES = {
    "main.lych": 'import "lib.lych"\nimport "sub/more"\n\nfn main() {\n\tprintln(args(), twice(4), more())\n\tif len(args()) > 2 { exit(9) }\n}\n\ntest "twice" { assert twice(2) == 4 }\n',
    "lib.lych": "// Twice.\nfn twice(n int) int { return n * 2 }\nfn _hidden() {}\n",
    "sub/more.lych": 'import "../lib"\nstruct Pair[A] { a A  b ?str }\nenum Shape { Dot, Many([]Shape, map[str]float) }\nfn more() int { return twice(1) }\n',
    "names.lych": 'const A = -5\nconst B = 1.5\nconst C = "x\\n\\"é\\x01\\\\"\nconst D = true\nconst _P = 1\nconst E = \'a\'\nextern "user32.dll" fn MessageBeep(k int) i32\nfn g[A, B](x A, f fn(A) !B) !B { return f(x)? }\nfn k(c chan int) ! {}\ntest "a \\"b\\"" {}\n',
    "syntax.lych": "fn main() {\n\tx := (1\n}\n",
    "trap.lych": "fn main() {\n\txs := [1]\n\tprintln(xs[len(xs)])\n}\n",
    "fails.lych": 'fn main() ! { fail "no" }\ntest "bad" { assert 1 == 2 }\n',
    "sp ace.lych": "fn main() { println(args()) }\n",
    "bad8.lych": b'fn main() { println("\xff") }\n',
    "full/x.txt": "x",
    # Every kind of fix that is an edit, and errors in an imported file.
    "fix.lych": 'import "fixlib.lych"\nstruct low { a int }\nenum Kind { dot, Big }\nfn half(n int) !int { return n / 2 }\n\nfn main() {\n\tcount := 4\n\tx := half(count)\n\ty := half(cout) + "é ${cuont} ${half(1)}"\n\tcount := 5\n\tz := len(count)?\n\tvar t string = "a"\n\tvar u Kinf = Big\n\tprintln("é", cuont, x, y); printn(count.lenght)\n}\n',
    "fixlib.lych": "fn helper(n int) int {\n\tvalue := n\n\treturn valu + nope(1)\n}\n",
    "fix2.lych": "pub fn main() {\n\tprintln(1)\n}\nstatic fn b() {}\n",
    "fix3.lych": 'fn main() {\n\tif true { println(1) } elif false { println("${x") }\n}\nfn b() { x := "\\q" }\n',
}
STD = "core std/http std/http_client std/x509 std/fs std/fs.lych std/json std/math std/time std/encoding std/hash std/csv std/regex std/template std/url std/crypto std/db std/web std/ws std/heap std/deque std/linalg std/solve std/process std/tls std/nothing".split()
ODD = ["x y", 'a"b', "%PATH%", "a&b|c", "\\", "end\\", "^", "", "$HOME", "ç日本"]

FIXES = ["fix.lych", "fix2.lych", "fix3.lych", "syntax.lych", "bad8.lych", "none.lych", "main.lych"]

CASES = {
    "json": [["check", "--json", f] for f in FIXES] + [["check", f] for f in FIXES[:3]] + [["--json", "check", "fix.lych"], ["build", "--json", "--target", "linux", "fix.lych"], ["test", "--json", "fix2.lych", "fails.lych"], ["summary", "--json", "syntax.lych"], ["check", "fix.lych", "--json"], ["run", "main.lych", "--json"], ["--json"]],
    "version": [["version"], ["--version"], ["help"], ["--help"], ["nothing"], []],
    "spec": [["spec"], ["spec", "full"], ["spec", "x"]],
    "summary": [["summary", m] for m in STD + ["main.lych", "names.lych", "sub/more.lych", "syntax.lych", "bad8.lych", "none.lych", "full", "example.com/a/b"]] + [["summary"]],
    "new": [["new"], ["new", "site"], ["new", "zoo", "z"], ["new", "site", "full"], ["new", "site", "lib.lych"]] + [["new", t, "made/%s" % t] for t in ["site", "api", "cli", "worker"]],
    "check": [["check", f] for f in ["main.lych", "syntax.lych", "bad8.lych", "none.lych", "full"]] + [["check", "main.lych", "syntax.lych", "lib.lych"], ["check"], ["check", "--target", "mac", "main.lych"], ["check", "--target=linux", "names.lych"]],
    "build": [["build", "main.lych"], ["build", "--target", "linux", "main.lych"], ["build", "main.lych", "-o", "out.bin"], ["build", "main.lych", "-o", "no/dir/x"], ["build", "main.lych", "x", "y"], ["build", "syntax.lych"], ["build", "lib.lych"]],
    "run": [["run", "main.lych"], ["run", "main.lych", "a"], ["run", "sp ace.lych"] + ODD, ["run", "main.lych", "a", "b", "c"], ["run", "trap.lych"], ["run", "fails.lych"], ["run", "syntax.lych"]],
    "test": [["test", "main.lych"], ["test", "fails.lych"], ["test", "main.lych", "syntax.lych", "fails.lych"], ["test", "none.lych"]],
}


def rpc(method, id=1, **params):
    return json.dumps({"jsonrpc": "2.0", "id": id, "method": method, "params": params})


def tool(name, **args):
    return rpc("tools/call", name=name, arguments=args)


# Messages for `mcp`, one conversation.
MCP = [
    rpc("initialize", protocolVersion="2025-06-18"), rpc("initialize", id="é", protocolVersion="1"), rpc("ping", id=1.5), rpc("ping", id=None), rpc("tools/list"), rpc("nothing/here"),
    '{"jsonrpc":"2.0","method":"notifications/initialized"}', '{"id":7}', "{}", "[]", "3", "not json", "", '[{"id":1,"method":"ping"},{"method":"x"},{"id":2,"method":"y"}]', '{"id":1,"method":"tools/call"}',
    tool("spec"), tool("spec", full=True), tool("summary", module="std/json"), tool("summary", module="names.lych"), tool("summary", module="none.lych"), tool("summary"), tool("nothing"), tool("check"),
    tool("check", file="a", source="b"), tool("check", source="x", fix=True), tool("check", source="fn main() { println(1) }"), tool("check", file="syntax.lych"), tool("check", file="fix.lych"), tool("check", file="none.lych"),
    tool("check", file="fix.lych", fix=True), tool("check", file="fix2.lych", fix=True), tool("check", file="fix3.lych", fix=True), tool("check", file="main.lych", fix=True), tool("check", file="bad8.lych", fix=True), tool("check", file="fix.lych"),
    tool("test", file="main.lych"), tool("test", file="fails.lych"), tool("test", file="syntax.lych"), tool("test", source="fn f() {}"), tool("run", file="main.lych", args=["a", 'b "c"', "ç", 4]), tool("run", file="trap.lych"), tool("run", file="fails.lych"),
    tool("run", file="lib.lych"), tool("run", source='fn main() { println(read_line() or "none"); println(read_line() or "none") }', stdin="one\ntwo"), tool("run", source="fn main() { exit(3) }"), tool("run", source="fn main() { }"),
    tool("run", source='fn main() { print(repeat("é", 9000)) }'), tool("run", source="fn main() { print(str([byte(255), 65, byte(226), byte(130)])) }"), tool("run", source="fn main() { sleep(60000) }", timeout=0.5),
]


def write(root, files):
    for name, text in files.items():
        p = os.path.join(root, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode("utf-8"))


def tree(root, skip=()):
    out = {}
    for d, _, files in os.walk(root):
        rel = os.path.relpath(d, root).replace("\\", "/")
        if any(rel == s or rel.startswith(s + "/") for s in skip):
            continue
        out[rel + "/"] = None
        for f in files:
            with open(os.path.join(d, f), "rb") as h:
                out[rel + "/" + f] = h.read()
    return out


def run(exe, args, cwd, **env):
    r = subprocess.run([exe, *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=300, env=dict(os.environ, **env))
    return r.returncode, r.stdout, r.stderr


def talk(exe, at):
    write(at, FILES)
    r = subprocess.run([exe, "mcp"], cwd=at, input="\n".join(MCP).encode() + b"\n", capture_output=True, timeout=300)
    # The directory of a program given as text is in its messages, with a name made up each time.
    out = [re.sub(rb"[^ \"]*lychee-mcp-[0-9-]+(\\\\|/)", b"(temp)/", x) for x in r.stdout.split(b"\n")]
    return r.returncode, out, r.stderr, tree(at)


def in_fresh(work, step):
    """Runs step(directory) for both compilers, each in a new directory of the same name."""
    results = []
    for exe in (LYCHEE, LYC):
        shutil.rmtree(work, onerror=lambda f, p, e: (os.chmod(p, 0o700), f(p)))
        os.makedirs(work)
        results.append(step(exe, work))
    return results


def report(name, rust, lyc, verbose):
    if rust == lyc:
        if verbose:
            print("same       %s (exit code %s)" % (name, rust[0] if isinstance(rust, tuple) else "-"))
        return True
    print("DIFFERENT  " + name)
    for part, a, b in zip(["exit code", "stdout", "stderr", "files"], rust, lyc):
        if a == b:
            continue
        if isinstance(a, dict):
            for k in sorted(set(a) | set(b)):
                if a.get(k, b"(missing)") != b.get(k, b"(missing)"):
                    print("  file %s\n    rust: %.300r\n    lyc:  %.300r" % (k, a.get(k, "(missing)"), b.get(k, "(missing)")))
        else:
            print("  %s\n    rust: %.700r\n    lyc:  %.700r" % (part, a, b))
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-k", action="store_true")
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--only")
    a = ap.parse_args()
    if not a.k or not os.path.exists(LYC):
        subprocess.run([LYCHEE, "build", "compiler/lyc.lych", "-o", LYC], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    same = total = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        work = os.path.join(d, "work")
        os.makedirs(work)

        def one(args):
            def step(exe, at):
                write(at, FILES)
                return run(exe, args, at) + (tree(at),)

            return step

        for group, cases in CASES.items():
            if a.only and a.only != group:
                continue
            for args in cases:
                total += 1
                same += report(" ".join(args) or "(no arguments)", *in_fresh(work, one(args)), a.v)
        if a.only in (None, "mcp"):
            rust, lyc = in_fresh(work, talk)
            total += 1
            same += report("mcp: %d messages, exit code and files" % len(MCP), rust[:1] + (len(rust[1]),) + rust[2:], lyc[:1] + (len(lyc[1]),) + lyc[2:], a.v)
            for k, (x, y) in enumerate(zip(rust[1], lyc[1])):
                total += 1
                same += report("mcp: answer %d" % k, (0, x), (0, y), False)
    print("%d of %d commands the same" % (same, total))
    sys.exit(0 if same == total else 1)


main()
