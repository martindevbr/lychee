"""Compares the commands of the compiler with what is recorded, or with those of another version:
what they print, their exit codes and the files they write.

    python tests/tools/compare_cli.py [-k] [--only NAME] [-v] [--lyc PATH] [--other PATH]
    python tests/tools/compare_cli.py --lyc PATH --other recorded     with tests/recorded/cli.txt
    python tests/tools/compare_cli.py --lyc PATH --record             writes that file

Builds compiler/lyc.lych with target/release/lychee (-k keeps the one in target/lyc-ir.exe);
compilers.py says how to name other ones.
Every case runs once with each compiler, in a directory that is made anew with the same path,
so paths in messages are the same; INTENDED lists the differences that are meant. `build`, `run`, `test` and the executables themselves are
compared by compare_ir.py; the language server and `mcp` have tests of their own too.
"""
import argparse
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading

import compilers

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# Servers of the programs run here listen on this machine only: the firewall never asks.
os.environ.setdefault("LYCHEE_HOST", "127.0.0.1")
EXE = ".exe" if os.name == "nt" else ""
# Set by main: the other compiler (None for the recorded output), and the one that is tested.
LYCHEE = LYC = None
UPGRADE_PORT = 47800 + os.getpid() % 1000

FILES = {
    "main.lych": 'import "lib.lych"\nimport "sub/more"\n\nfn main() {\n\tprintln(args(), twice(4), more())\n\tif len(args()) > 2 { exit(9) }\n}\n\ntest "twice" { assert twice(2) == 4 }\n',
    "lib.lych": "// Twice.\nfn twice(n int) int { return n * 2 }\nfn _hidden() {}\n",
    "sub/more.lych": 'import "../lib"\nstruct Pair[A] { a A  b ?str }\nenum Shape { Dot, Many([]Shape, map[str]float) }\nfn more() int { return twice(1) }\n',
    "names.lych": 'const A = -5\nconst B = 1.5\nconst C = "x\\n\\"é\\x01\\\\"\nconst D = true\nconst _P = 1\nconst E = \'a\'\nextern "user32.dll" fn MessageBeep(k int) i32\nfn g[A, B](x A, f fn(A) !B) !B { return f(x)? }\nfn k(c chan int) ! {}\ntest "a \\"b\\"" {}\n',
    "syntax.lych": "fn main() {\n\tx := (1\n}\n",
    "trap.lych": "fn main() {\n\txs := [1]\n\tprintln(xs[len(xs)])\n}\n",
    "fails.lych": 'fn main() ! { fail "no" }\ntest "bad" { assert 1 == 2 }\n',
    "sp ace.lych": "fn main() { println(args()) }\n",
    "m.lych": "fn main() {}\n",
    "bad8.lych": b'fn main() { println("\xff") }\n',
    "full/x.txt": "x",
    # Every kind of fix that is an edit, and errors in an imported file.
    "fix.lych": 'import "fixlib.lych"\nstruct low { a int }\nenum Kind { dot, Big }\nfn half(n int) !int { return n / 2 }\n\nfn main() {\n\tcount := 4\n\tx := half(count)\n\ty := half(cout) + "é ${cuont} ${half(1)}"\n\tcount := 5\n\tz := len(count)?\n\tvar t string = "a"\n\tvar u Kinf = Big\n\tprintln("é", cuont, x, y); printn(count.lenght)\n}\n',
    "fixlib.lych": "fn helper(n int) int {\n\tvalue := n\n\treturn valu + nope(1)\n}\n",
    "fix2.lych": "pub fn main() {\n\tprintln(1)\n}\nstatic fn b() {}\n",
    "asserts.lych": 'struct C { n int }\nfn next(c C) int {\n\tc.n += 1\n\tprintln("called", c.n)\n\treturn c.n\n}\nfn may(c C) !int { return next(c) }\ntest "plain" {\n\tc := C{}\n\tassert next(c) == 5\n}\ntest "fallible" {\n\tc := C{}\n\tassert may(c)? == 5\n}\ntest "and" {\n\tc := C{}\n\tassert next(c) == 1 && next(c) == 7\n}\n',
    "layout.lych": 'fn f(a: int)->int{let b = a.min(2);return b}\nstruct P{a int,b str}   // p\n\n\n\nfn main(){}\n',
    "tests.lych": '// Half of n.\nfn half(n int) !int {\n\tif n % 2 != 0 { fail "odd" }\n\treturn n / 2\n}\nfn unused() int {\n\treturn 1\n}\ntest "half" { assert half(4)? == 2 }\ntest "Other" { assert 1 == 1 }\ntest "dice" { assert random(1000000) == -1 }\n',
    # A package, a program beside its files, one with a name that two files define, and errors.
    "shop/stock/item.lych": "struct Item { name str, n int }\nenum Size { Big(int), Small }\nconst LIMIT = 3\nfn _low(i Item) bool { return i.n < LIMIT }\n",
    "shop/stock/take.lych": 'import "../../orders"\nfn take(i Item, n int) int {\n\tif _low(i) { return 0 }\n\treturn n + orders.extra()\n}\n',
    "shop/stock/take_test.lych": 'test "take" { assert take(Item{name: "a", n: 4}, 1) == 2 }\n',
    "shop/stock/tool.lych": 'import "../stock"\nfn main() { println(stock.LIMIT) }\n',
    "shop/my-box/a.lych": "fn open() int { return 1 }\n",
    "orders/o.lych": 'import "../shop/stock"\nfn extra() int { return 1 }\nfn take() int { return stock.LIMIT }\n',
    "twice/a.lych": "fn same() {}\nenum E { One }\n",
    "twice/b.lych": "const One = 1\nfn same() {}\n",
    "packs.lych": 'import "shop/stock"\nimport "orders"\nimport "shop/my-box" as box\nfn main() {\n\ti := stock.Item{name: "tea", n: 4}\n\tprintln(i.take(1), stock.take(i, 2), orders.take(), box.open(), stock.Big(2))\n}\n',
    "packs1.lych": 'import "shop/my-box"\nfn main() {}\n',
    "packs2.lych": 'import "shop"\nfn main() {}\n',
    "packs3.lych": 'import "shop/stock"\nimport "orders" as stock\nfn main() {}\n',
    "packs4.lych": 'import "shop/stock"\nfn main() {\n\ti := stock.Item{name: "a", n: 1}\n\ttake(i, 1)\n\tprintln(stock._low(i), LIMIT, stock.tak(i), orders.extra(), extra(), _low(i))\n\tvar o orders.Order = 1\n\tj := Item{name: "b", n: 1}\n\tstock := 3\n\tprintln(stock.LIMIT, take(j, 1))\n}\n',
    "packs5.lych": 'import "twice"\nfn main() { twice.same() }\n',
    "mixed/a.lych": "fn use() int { return helper() + mian }\nfn embed(n int) int { return n }\nstruct Shape { n int }\n",
    "mixed/b.lych": "fn helper() int { return 1 }\nfn main() {}\n",
    "packs6.lych": 'import "mixed"\nfn main() {\n\tprintln(mixed.use(), len(embed("m.lych")), mixed.embed(1))\n\tx := Shap{n: 1}\n\ty := shape(1)\n}\n',
    "fix3.lych": 'fn main() {\n\tif true { println(1) } elif false { println("${x") }\n}\nfn b() { x := "\\q" }\n',
}
STD = "core std/http std/http_client std/x509 std/tls13 std/fs std/fs.lych std/json std/math std/time std/encoding std/hash std/csv std/regex std/template std/url std/crypto std/db std/ai std/web std/ws std/heap std/deque std/linalg std/sparse std/solve std/special std/stats std/fourier std/compress std/zip std/args std/net std/log std/jobs std/postgres std/mail std/oauth std/tls std/nothing".split()
ODD = ["x y", 'a"b', "%PATH%", "a&b|c", "\\", "end\\", "^", "", "$HOME", "ç日本"]

FIXES = ["fix.lych", "fix2.lych", "fix3.lych", "syntax.lych", "bad8.lych", "none.lych", "main.lych"]

CASES = {
    "json": [["check", "--json", f] for f in FIXES] + [["check", f] for f in FIXES[:3]] + [["--json", "check", "fix.lych"], ["build", "--json", "--target", "linux", "fix.lych"], ["test", "--json", "fix2.lych", "fails.lych"], ["summary", "--json", "syntax.lych"], ["check", "fix.lych", "--json"], ["run", "main.lych", "--json"], ["--json"]],
    "version": [["version"], ["--version"], ["help"], ["--help"], ["nothing"], []],
    "spec": [["spec"], ["spec", "full"], ["spec", "all"], ["spec", "x"], ["spec", "chip"], ["spec", "http"], ["spec", "std/http", "db"], ["spec", "json"], ["spec", "heap", "x"], ["spec", "full", "http"], ["spec", "std/std/ws", "fs", "solve"], ["spec", "http_client"], ["spec", ""]],
    "summary": [["summary", m] for m in STD + ["main.lych", "names.lych", "sub/more.lych", "syntax.lych", "bad8.lych", "none.lych", "full", "example.com/a/b"]] + [["summary"]],
    "new": [["new"], ["new", "site"], ["new", "zoo", "z"], ["new", "site", "full"], ["new", "site", "lib.lych"]] + [["new", t, "made/%s" % t] for t in ["site", "api", "cli", "worker"]],
    "check": [["check", f] for f in ["main.lych", "syntax.lych", "bad8.lych", "none.lych", "full"]] + [["check", "main.lych", "syntax.lych", "lib.lych"], ["check"], ["check", "--target", "mac", "main.lych"], ["check", "--target=linux", "names.lych"]],
    "build": [["build", "main.lych"], ["build", "m.lych"], ["build", "--target", "linux", "main.lych"], ["build", "main.lych", "-o", "out.bin"], ["build", "main.lych", "-o", "no/dir/x"], ["build", "main.lych", "x", "y"], ["build", "syntax.lych"], ["build", "lib.lych"]],
    "run": [["run", "main.lych"], ["run", "main.lych", "a"], ["run", "main.lych", "--", "--x"], ["run", "main.lych", "--", "--", "a"], ["run", "main.lych", "a", "--"], ["run", "main.lych", "--"], ["run", "sp ace.lych"] + ODD, ["run", "main.lych", "a", "b", "c"], ["run", "trap.lych"], ["run", "fails.lych"], ["run", "syntax.lych"]],
    "test": [["test", "main.lych"], ["test", "fails.lych"], ["test", "main.lych", "syntax.lych", "fails.lych"], ["test", "none.lych"], ["test", "tests.lych", "--only", "HALF", "--coverage"], ["test", "--only", "nope", "tests.lych"], ["test", "tests.lych", "main.lych", "--only", "twice"], ["test", "tests.lych", "--seed", "5"], ["test", "asserts.lych"], ["test", "--only"], ["test", "--what", "main.lych"], ["test", "--json", "tests.lych", "--only", "x"]],
    "fmt": [["fmt", "--check", "layout.lych", "main.lych"], ["fmt", "--check"], ["fmt", "layout.lych"], ["fmt", "syntax.lych"], ["fmt", "--json", "syntax.lych"], ["fmt", "none.lych"], ["fmt", "--fast"], ["fmt", "sub"]],
    "doc": [["doc"], ["doc", "sort_by"], ["doc", "http_serve", "len"], ["doc", "tests.lych"], ["doc", "sub/more.lych", "Pair"], ["doc", "nothing_such"], ["doc", "none.lych"], ["doc", "syntax.lych"], ["doc", "std/time", "Date"]],
    "packages": [["run", "packs.lych"], ["run", "shop/stock/tool.lych"], ["build", "shop/stock"], ["test", "shop/stock"], ["test", "shop/stock/take_test.lych"], ["test", "shop/stock/take.lych"], ["test", "shop/stock", "--coverage"], ["test", "shop/stock", "orders", "tests.lych", "--only", "ha", "--coverage"], ["test", "shop/stock", "--only", "none"], ["doc", "shop/stock"], ["doc", "orders", "extra"], ["doc", "shop"], ["fmt", "--check", "shop", "orders"], ["summary", "shop/stock"], ["summary", "shop"], ["summary", "packs.lych"], ["check", "shop/stock", "orders", "shop/stock/take.lych", "shop"], ["check", "--json", "packs4.lych"]] + [["check", "packs%d.lych" % k] for k in range(1, 6)],
}


def rpc(method, id=1, **params):
    return json.dumps({"jsonrpc": "2.0", "id": id, "method": method, "params": params})


def tool(name, **args):
    return rpc("tools/call", name=name, arguments=args)


# Messages for `mcp`, one conversation.
MCP = [
    rpc("initialize", protocolVersion="2025-06-18"), rpc("initialize", id="é", protocolVersion="1"), rpc("ping", id=1.5), rpc("ping", id=None), rpc("tools/list"), rpc("nothing/here"),
    '{"jsonrpc":"2.0","method":"notifications/initialized"}', '{"id":7}', "{}", "[]", "3", "not json", "", '[{"id":1,"method":"ping"},{"method":"x"},{"id":2,"method":"y"}]', '{"id":1,"method":"tools/call"}',
    tool("spec"), tool("spec", topic="full"), tool("spec", topic="http, db"), tool("spec", topic="x"), tool("spec", topic=3), tool("spec", topic=" "), tool("summary", module="std/json"), tool("summary", module="names.lych"), tool("summary", module="none.lych"), tool("summary"), tool("nothing"), tool("check"),
    tool("check", file="a", source="b"), tool("check", source="x", fix=True), tool("check", source="fn main() { println(1) }"), tool("check", file="syntax.lych"), tool("check", file="fix.lych"), tool("check", file="none.lych"),
    tool("check", file="fix.lych", fix=True), tool("check", file="fix2.lych", fix=True), tool("check", file="fix3.lych", fix=True), tool("check", file="main.lych", fix=True), tool("check", file="bad8.lych", fix=True), tool("check", file="fix.lych"),
    tool("test", file="main.lych"), tool("test", file="fails.lych"), tool("test", file="syntax.lych"), tool("test", source="fn f() {}"), tool("run", file="main.lych", args=["a", 'b "c"', "ç", 4]), tool("run", file="trap.lych"), tool("run", file="fails.lych"),
    tool("run", file="lib.lych"), tool("run", source='fn main() { println(read_line() or "none"); println(read_line() or "none") }', stdin="one\ntwo"), tool("run", source="fn main() { exit(3) }"), tool("run", source="fn main() { }"),
    tool("run", source='fn main() { print(repeat("é", 9000)) }'), tool("run", source="fn main() { print(str([byte(255), 65, byte(226), byte(130)])) }"), tool("run", source="fn main() { sleep(60000) }", timeout=0.5),
]


WORK = ""


def as_bytes(text):
    return text if isinstance(text, bytes) else text.encode("utf-8")


def write(root, files):
    for name, text in files.items():
        p = os.path.join(root, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(as_bytes(text))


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


# Differences that are intended: what lyc prints, and what lychee prints in its place. Only the
# compiler in Lychee makes WebAssembly.
INTENDED = {
    b"--target windows|linux|wasm|esp32c3  system": b"--target windows|linux      system",
    b"`--target windows`, `--target linux`, `--target wasm` or `--target esp32c3`": b"`--target windows` or `--target linux`",
}


def run(exe, args, cwd, **env):
    r = subprocess.run([exe, *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=300, env=dict(os.environ, **env))
    err = r.stderr
    if exe == LYC and LYCHEE and compilers.is_rust(LYCHEE) and not compilers.is_rust(LYC):
        for mine, theirs in INTENDED.items():
            err = err.replace(mine, theirs)
    return r.returncode, r.stdout, err


def talk(exe, at):
    write(at, FILES)
    r = subprocess.run([exe, "mcp"], cwd=at, input="\n".join(MCP).encode() + b"\n", capture_output=True, timeout=300)
    # The directory of a program given as text is in its messages, with a name made up each time.
    out = [re.sub(rb"[^ \"]*lychee-mcp-[0-9-]+(\\\\|/)", b"(temp)/", x) for x in r.stdout.split(b"\n")]
    return r.returncode, out, r.stderr, tree(at)


def git(at, *args):
    who = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}
    subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=at, env=dict(os.environ, **who), check=True, capture_output=True)


def repo(at, files, tag):
    if not os.path.exists(os.path.join(at, ".git")):
        os.makedirs(at)
        git(at, "init", "-q", ".")
    write(at, files)
    git(at, "add", ".")
    git(at, "commit", "-q", "-m", tag)
    git(at, "tag", tag)


def packages(exe, at):
    """`add`, `get` and builds with packages from git repositories in this directory, whose
    commits are the same each time. Every step's output, and the files at the end of each."""
    util, csv, proj, cache = (os.path.join(at, *p) for p in [("repos", "util"), ("repos", "csv"), ("proj",), ("cache",)])
    repo(util, {"lib.lych": 'fn shout(s str) str {\n\treturn upper(s) + "!"\n}\n'}, "v0.1.0")
    needs = "name example.com/acme/csv\nversion 1.0.0\nlychee 0.10\nrequire example.com/acme/util v0.1.0 from file://%s\n" % util.replace("\\", "/")
    lib = 'import "example.com/acme/util"\n\nfn parse(line str) []str { return split(line, ",") }\nfn loud(s str) str { return shout(s) }\nfn _own() {}\n'
    repo(csv, {"lib.lych": lib, "extra/more.lych": "fn count(s str) int { return len(s) }\n", "lychee.mod": needs, "bin.dat": b"\x00\xff\r\n"}, "v1.0.0")
    write(proj, {
        "main.lych": 'import "example.com/acme/csv" as csv\nimport "example.com/acme/csv/extra/more"\nfn main() { println(csv.parse("a,b"), csv.loud("hi"), count("abc")) }\n',
        "bad.lych": 'import "example.com/acme/csv"\nimport "example.com/nobody/x"\nfn main() { _own() }\n',
        "own.lych": 'import "example.com/acme/csv"\nfn main() { _own(); shouted() }\n',
    })
    out = []

    def do(*args, cwd=proj):
        code, o, e = run(exe, args, cwd, LYCHEE_PKG=cache)
        out.append((args, code, o, e, tree(proj), {k: v for k, v in tree(cache).items() if ".tmp-" not in k} if os.path.exists(cache) else None))

    source = ["--from", "../repos/csv"]
    do("check", "main.lych")
    do("get")
    do("add")
    do("add", "example.com/acme/csv", *source)
    do("add", "../evil@v1")
    do("add", "example.com/acme/csv@-x", *source)
    do("add", "example.com/acme/csv@v9.9.9", *source)
    do("add", "example.com/acme/csv@v1.0.0", "--from", "../repos/none")
    do("add", "example.com/acme/csv@v1.0.0", *source)
    lock = tree(proj).get("./lychee.lock", b"").decode()
    kept = [l.split()[2] for l in lock.splitlines() if not l.startswith("//")]
    for f in ["main.lych", "bad.lych", "own.lych"]:
        do("check", f)
        do("check", "--json", f)
    do("run", "main.lych")
    do("summary", "example.com/acme/csv")
    do("summary", "main.lych")
    do("summary", "example.com/acme/csv/extra/none")
    do("get")
    if len(kept) == 2:
        # A changed file and a missing package are downloaded again.
        write(os.path.join(cache, "example.com", "acme", "csv@" + kept[0]), {"lib.lych": lib + "// changed\n"})
        do("check", "main.lych")
        do("get")
        shutil.rmtree(os.path.join(cache, "example.com", "acme", "util@" + kept[1]))
        do("check", "main.lych")
        do("get")
        do("check", "main.lych")
    # A newer version that needs a newer version of the other one, then an older one again.
    repo(util, {"lib.lych": 'fn shout(s str) str { return upper(s) + "!!" }\n'}, "v0.2.0")
    repo(csv, {"lychee.mod": needs.replace("v0.1.0", "v0.2.0")}, "v1.10.0")
    do("add", "example.com/acme/csv@v1.10.0", "--from=../repos/csv")
    do("run", "main.lych")
    do("add", "example.com/acme/csv@v1.0.0", *source)
    repo(csv, {"lychee.mod": "name example.com/acme/csv\nversion 2.0.0\nlychee 99.0\n"}, "v2.0.0")
    do("add", "example.com/acme/csv@v2.0.0", *source)
    repo(csv, {"lychee.mod": "nonsense here\n"}, "v3.0.0")
    do("add", "example.com/acme/csv@v3.0.0", *source)
    # Files written by hand.
    good = tree(proj)["./lychee.lock"]
    write(proj, {"lychee.lock": good.replace(b"v1.0.0", b"v0.9.0")})
    do("check", "main.lych")
    do("get")
    write(proj, {"lychee.lock": re.sub(rb"sha256-....", b"sha256-0000", good)})
    do("get")
    write(proj, {"lychee.lock": b"one two\n"})
    do("check", "main.lych")
    do("get")
    write(proj, {"lychee.lock": b""})
    do("check", "main.lych")
    do("get")
    write(proj, {"lychee.mod": b"name x\nrequire a\n"})
    do("check", "main.lych")
    do("summary", "main.lych")
    do("get")
    return out


def upgrades(exe, at):
    """`upgrade` as far as it goes without replacing anything: from a server on this machine
    that has the files given. tests/install tests the rest."""
    release = os.path.join(at, "release")
    os.makedirs(release)
    handler = functools.partial(type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None}), directory=release)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", UPGRADE_PORT), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # The upgrade is asked of a copy, in case it does replace it.
    copy = os.path.join(at, "lychee" + EXE)
    shutil.copy(exe, copy)
    before = open(copy, "rb").read()
    out = []
    asset = "lychee-windows-x86_64.zip" if os.name == "nt" else "lychee-linux-x86_64.tar.gz"
    try:
        for files, args in [({}, []), ({}, ["--now"]), ({"VERSION": "<html>"}, []), ({"VERSION": "0.0.1\n"}, []), ({"VERSION": "99.0.0"}, []), ({"SHA256SUMS": "ab  x\n"}, []),
                            ({"SHA256SUMS": "AB" * 32 + " *" + asset + "\n"}, []), ({asset: "not an archive"}, []),
                            ({"SHA256SUMS": hashlib.sha256(b"not an archive").hexdigest() + "  " + asset + "\n"}, []), ({"VERSION": "0.0.1"}, ["--force"])]:
            write(release, files)
            code, o, e = run(copy, ["upgrade"] + args, at, LYCHEE_RELEASE_URL="http://127.0.0.1:%d/" % UPGRADE_PORT)
            e = re.sub(rb"lychee-upgrade-[0-9-]+", b"(temp)", e)
            out.append((" ".join(list(files) + args), code, o, e, {"same executable": open(copy, "rb").read() == before}))
    finally:
        server.shutdown()
        server.server_close()
    return out


def in_fresh(work, step):
    """Runs step(directory) for both compilers, each in a new directory of the same name. With
    the recorded output there is only the tested one, twice."""
    results = []
    for exe in (LYCHEE, LYC) if LYCHEE else (LYC,):
        shutil.rmtree(work, onerror=lambda f, p, e: (os.chmod(p, 0o700), f(p)))
        os.makedirs(work)
        results.append(step(exe, work))
    return results if LYCHEE else results * 2


# What the tested compiler did, as text by the name of the case, for tests/recorded/cli.txt.
CASES_DONE = {}


def written(name, result):
    """A result as recorded: exit code, output, and the files that were not there before. Text
    that comes from the library, the specification and the templates is cut to a line."""
    work = [(os.path.join(tempfile.gettempdir(), WORK), "(work)")]
    long = name.startswith(("spec", "summary core", "summary std/", "new ")) or "mcp: answer 13" == name
    out = ["exit code %s" % (result[0],)]
    for part, data in zip(["stdout", "stderr"], result[1:3]):
        if not data:
            continue
        text = compilers.tidy(data if isinstance(data, (bytes, str)) else str(data), work)
        text = re.sub(r"\b[0-9a-f]{12}\b", "(commit)", text)
        text = re.sub(r"(\.exe)? \(\d+ bytes\)", " (n bytes)", text)
        # What git says depends on its version.
        text = re.sub(r"(cannot download \S+: ).*", r"\1(what git says)", text, flags=re.S)
        lines = text.rstrip("\n").split("\n")
        if long or sum(map(len, lines)) > 6000:
            lines = [lines[0][:200]] + (["(more)"] if len(lines) > 1 or len(lines[0]) > 200 else [])
        out += [part] + ["  " + l for l in lines]
    for f, data in sorted((result[3] if len(result) > 3 else {}).items()):
        f = f[2:] if f.startswith("./") else f
        if f.endswith("/") or f.startswith("cache/") or name.startswith("packages") and f.endswith(".lych") or f in FILES and data == as_bytes(FILES[f]):
            continue
        out.append("file " + (f[:-4] if f.endswith(".exe") else f))
        if f.endswith((".lych", ".mod", ".lock")) and not name.startswith("new "):
            out += ["  " + l for l in compilers.tidy(data, work).rstrip("\n").split("\n")]
    return "\n".join(out) + "\n"


def report(name, rust, lyc, verbose):
    if not LYCHEE:
        key, k = name, 2
        while key in CASES_DONE:
            key, k = "%s (%d)" % (name, k), k + 1
        CASES_DONE[key] = written(name, lyc)
        return True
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
                    print("  file %s\n    other: %.300r\n    lyc:   %.300r" % (k, a.get(k, "(missing)"), b.get(k, "(missing)")))
        else:
            print("  %s\n    other: %.700r\n    lyc:   %.700r" % (part, a, b))
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-k", action="store_true")
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--only")
    compilers.options(ap)
    a = ap.parse_args()
    global LYCHEE, LYC, WORK
    LYCHEE, LYC = compilers.choose(a, a.k)
    same = total = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        work = os.path.join(d, "work")
        WORK = os.path.join(os.path.basename(d), "work")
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
        if a.only in (None, "packages") and shutil.which("git"):
            rust, lyc = in_fresh(work, packages)
            for x, y in zip(rust, lyc):
                total += 1
                files = [dict(z[4], **{"cache/" + k: v for k, v in (z[5] or {}).items()}) for z in (x, y)]
                same += report("packages: " + " ".join(x[0]), x[1:4] + (files[0],), y[1:4] + (files[1],), a.v)
        # What fails there is said by tools of the system, so it is not recorded.
        if a.only in (None, "upgrade") and LYCHEE:
            for x, y in zip(*in_fresh(work, upgrades)):
                total += 1
                same += report("upgrade: " + x[0], x[1:], y[1:], a.v)
        if a.only in (None, "mcp"):
            rust, lyc = in_fresh(work, talk)
            total += 1
            same += report("mcp: %d messages, exit code and files" % len(MCP), rust[:1] + (len(rust[1]),) + rust[2:], lyc[:1] + (len(lyc[1]),) + lyc[2:], a.v)
            for k, (x, y) in enumerate(zip(rust[1], lyc[1])):
                total += 1
                same += report("mcp: answer %d" % k, (0, x), (0, y), False)
    if a.record:
        return compilers.write_record("cli.txt", "".join("=== %s\n%s" % x for x in CASES_DONE.items()))
    if not LYCHEE:
        want = compilers.blocks(compilers.read_record("cli.txt"))
        for name, text in CASES_DONE.items():
            if want.get(name) != text:
                same -= 1
                print("DIFFERENT  %s\n--- recorded\n%s--- now\n%s" % (name, want.get(name, "(nothing)\n"), text))
    print("%d of %d commands the same" % (same, total))
    sys.exit(0 if same == total else 1)


main()
