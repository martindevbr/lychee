"""Runs what the documents say: python tests/tools/check_docs.py [target/release/lychee]

1. The programs of README.md and docs/TOUR.md. All definitions of a page are one program, in
   which a later one replaces an earlier one of the same name; statements that stand alone are
   compiled as the body of a function. A comment before a block marks what is no plain code:

    <!-- text -->                     not Lychee
    <!-- given: s str, xs []int -->   statements that use these variables
    <!-- program -->                  a program of its own, demo.lych
    <!-- error -->                    the same, and it must not compile
    <!-- output -->                   what `lychee check` says about the block before it
    <!-- output of: lychee test demo.lych -->      what a command prints for it
    <!-- output after: A => B -->     what `check` says of the page's program with B in place of A

2. CLAIMS: a sentence of a page, and a program that shows it to be true. When the program gives
   another answer, the page is behind; when the sentence is gone, its line here goes too.
   MESSAGES: the same for the messages of the compiler that the skill explains.
3. SIZES: numbers on a page that the compiler can give, within 10%, and tokens, to the nearest hundred.
   SAME: numbers that a page repeats from another place.
4. The pages of docs/modules/ name every public function of their module.
5. Links between the documents, and their `#sections`, lead somewhere.
"""
import glob
import os
import re
import subprocess
import sys
import tempfile

import check_tutorial as tutorial

ROOT = tutorial.ROOT
LYCHEE = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else tutorial.LYCHEE
os.environ["LYCHEE"] = LYCHEE  # for a claim about what `lychee run` does
failures = []
count = 0

LIMITS, SKILL, START, BUGS = "docs/LIMITS.md", "SKILLS/lychee/limits.md", "SKILLS/lychee/SKILL.md", "SKILLS/lychee/debugging.md"
PORT, CLI, WEB, TOUR, REF = "SKILLS/lychee/porting.md", "SKILLS/lychee/cli.md", "SKILLS/lychee/websites.md", "docs/TOUR.md", "docs/REFERENCE.md"
NO = "refused"      # the program must not compile
YES = "passes"      # it must, and its tests must pass; without a test it is the body of one
STOPS = "stops"     # it must, and running it ends with code 2; without `main` it is the body of one

CLAIMS = [
    (LIMITS, "macOS and Windows on ARM are missing", NO, "--target macos"),
    (LIMITS, "No `a, b = b, a`", NO, "a := 1\n b := 2\n a, b = b, a"),
    (LIMITS, "no `fn f() (int, int)`", NO, "fn f() (int, int) { return 1, 2 }"),
    (LIMITS, "A `for` range goes up by one", NO, "for i in 0..9 step 2 { }"),
    (LIMITS, "there is no `~`", NO, "x := ~5"),
    (LIMITS, "write `x ^ -1`", YES, "assert 5 ^ -1 == -6"),
    (LIMITS, "operators work on int and float only", NO, 'import "std/big"\nfn main() { println(big(1) + big(2)) }'),
    (LIMITS, "`${x}` shows the fields of a `Big`", YES, 'import "std/big"\ntest "x" { assert starts_with("${big(5)}", "Big{") }'),
    (LIMITS, "cannot be assigned inside the literal or after it", NO, "n := 0\n f := (x int) => x + n\n n = 3"),
    (LIMITS, "A literal cannot call itself", NO, "f := fn(n int) int { return f(n) }"),
    (LIMITS, "a function that is never called is checked only in its signature", YES, 'fn f[T](x T) T { return x.nothing }\ntest "x" { }'),
    (LIMITS, "There are no interfaces", NO, "interface A { }"),
    (LIMITS, "a function literal that captures values cannot go to another thread", NO, "n := 1\n spawn(() => println(n))"),
    (LIMITS, "`make(chan T)` takes any number of values", YES, "c := make(chan int)\n for i in 0..1000 { send(c, i) }"),
    (LIMITS, "`make(chan T, n)` makes `send` wait instead", YES, "c := make(chan int, 2)\n send(c, 1)\n d := make(chan int)\n assert select(d, c, 10) == 1\n assert error_of(recv(d, 5)) == \"timeout\""),
    (LIMITS, "std/net gives plain connections over TCP, TLS and UDP", YES, 'import "std/net"\nfn main() ! {\n net_connect("a", 1)?\n net_connect_tls("a", 1)?\n udp_open(0)?\n}'),
    (LIMITS, "none for MySQL, SQLite or Redis", NO, 'import "std/mysql"\nfn main() { }'),
    (LIMITS, "one join per query", YES, 'import "std/db"\ntest "x" { q := Query{table: "a", join: "b", on: "b"} }'),
    (LIMITS, "hold only int, float, bool, byte, str", NO, 'import "std/db"\nstruct R { id int  tags []str }\nfn main() ! { db_insert(db_open("x.db")?, "r", R{})? }'),
    (LIMITS, "The threads of the program share it", YES, 'import "std/db"\nimport "std/fs"\nfn add(db Db) { db_put(db, "a", "1") catch e { println(e) } }\ntest "x" {\n db := db_open("claim.db")?\n t := spawn(add, db)\n wait(t)\n assert db_get(db, "a") == "1" && db_check(db) == []\n db_close(db)\n delete_file("claim.db")?\n}'),
    (LIMITS, "I2C and SPI exist on the ESP32-S3", YES, '--target esp32s3\nimport "std/bus"\nfn main() ! { i2c_open(1, 2, 400000)? }'),
    (LIMITS, "and threads are missing", NO, '--target esp32s3\nfn f() { }\nfn main() { spawn(f) }'),
    (LIMITS, "Forms are flat", YES, 'import "std/json"\nstruct F { a []str }\ntest "x" { assert error_of(form_decode[F]("a=1&a=2")) != none }'),
    (LIMITS, "count bytes of UTF-8", YES, 'assert len("\u00e9") == 2'),
    (LIMITS, "`is_letter` knows a to z only", YES, 'assert !is_letter("\u00e9"[0]) && upper("\u00e9") == "\u00c9"'),
    (LIMITS, "On Linux there is nothing like it", NO, '--target linux\nextern "libc.so" fn getpid() int\nfn main() { println(getpid()) }'),
    (LIMITS, "Behind `if os_name() == \"windows\"` they do no harm", YES, '--target linux\nextern "kernel32.dll" fn GetCurrentProcessId() i32\nfn main() {\n if os_name() == "windows" { println(GetCurrentProcessId()) }\n}'),
    (SKILL, "programs without radio for the ESP32-S3", YES, '--target esp32s3\nassert 1 + 1 == 2'),
    (SKILL, "`std/js` calls JavaScript", YES, '--target wasm\nimport "std/js"\nfn main() { js("", []) }'),
    (SKILL, "`http_tls_auto` gets the certificate, `http_tls` takes files", YES, 'import "std/http"\nfn main() ! {\n http_tls("a", "b")?\n http_tls_auto(AutoTls{names: []})?\n}'),
    (SKILL, "`linux-arm64`", YES, '--target linux-arm64\nfn main() { println(1) }'),
    (SKILL, "`std/ai`, `std/mail`, `std/oauth`", YES, 'import "std/ai"\nimport "std/mail"\nimport "std/oauth"\nfn main() { }'),
    (SKILL, "default arguments", NO, "fn f(a int = 3) { }"),
    (SKILL, "operator overloading", NO, "struct A { }\nfn main() { println(A{} + A{}) }"),
    (SKILL, "exceptions", NO, "try { } catch e { }"),
    (SKILL, "threads with channels and `select`", YES, "c := make(chan int)\n assert select(c, 0) == -1"),
    (START, "There are no ternaries", NO, "x := true ? 1 : 2"),
    (START, "tuples", NO, "x := (1, 2)"),
    (START, "default arguments, globals", NO, "var n = 0\nfn main() { }"),
    (START, "methods inside structs", NO, "struct A {\n x int\n fn f() int { return 1 }\n}"),
    (START, "(`x.f()` calls the function `f(x)`)", YES, 'struct A { x int }\nfn f(a A) int { return a.x }\ntest "x" { assert A{x: 3}.f() == 3 }'),
    (START, "`if` and `match` give no value", NO, "x := if true { 1 } else { 2 }"),
    (START, "`match` takes enums, int, byte and str", YES, 'n := 0\n match "a" { "a" | "b" { n = 1 } else { } }\n assert n == 1'),
    (START, "Parameters and fields: `a, b int`", YES, 'struct A { x, y int }\nfn f(a, b int) A { return A{x: a, y: b} }\ntest "x" { assert f(1, 2).y == 2 }'),
    (START, "(without n, no step)", YES, "n := 0\n for i in 0..3 { n += i }\n assert n == 3"),
    (START, "`if v := m[k] { } else { }` for a key or any `?T`", YES, 'm := {"a": 1}\n if v := m["b"] { assert v == 9 } else { assert true }'),
    (START, "`or return z`, `or continue`, `or fail \"message\"`", YES, 'm := {"a": 1}\n for k in ["a", "b"] {\n  v := m[k] or continue\n  assert v == 1\n }\n x := m["a"] or fail "no"\n assert x == 1'),
    (START, "It takes in all that follows", YES, 'm := {"a": 1}\n n := m["a"] or 0 + 5\n assert n == 1 && (m["a"] or 0) + 5 == 6'),
    (START, "`m[k]` without the key", STOPS, 'm := {"a": 1}\n println(m["b"])'),
    (START, "also in `m[k] += 1`", STOPS, 'm := {"a": 1}\n m["b"] += 1'),
    (START, "`append(m[k], v)`", STOPS, 'm := {"a": [1]}\n append(m["b"], 1)'),
    (START, "so no `xs[-1]`", STOPS, "xs := [1]\n println(xs[-1])"),
    (START, "`s[..min(9, len(s))]`", STOPS, 's := "abc"\n println(s[..9])'),
    (START, "int overflow", STOPS, "x := 9223372036854775807\n println(x + len(args()) + 1)"),
    (START, "division by zero", STOPS, "println(1 / len(args()))"),
    (START, "`b := a` shares, `a[..]` copies a list", YES, "a := [1]\n b := a\n c := a[..]\n append(b, 2)\n assert a == [1, 2] && c == [1]"),
    (START, "is n rows of them", YES, "g := map(make([]int, 2), _ => make([]int, 2, 0))\n g[0][0] = 1\n assert g[1][0] == 0 && len(g) == 2"),
    (START, "is n rows of them", NO, "g := make([][]int, 2, make([]int, 2, 0))"),
    (START, "`s[i]` and `for c in s` give bytes", YES, 's := "ab"\n for c in s { assert c == s[0] || c == \'b\' }\n assert "${s[0]}" == "97" && chr(s[0]) == "a"'),
    (START, "the order is that of insertion", YES, 'assert keys({"b": 1, "a": 2}) == ["b", "a"]'),
    (START, "Keys are str or int", NO, "m := make(map[float]int)"),
    (START, "`7 / 2` is 3", YES, "assert 7 / 2 == 3 && 7 / 2.0 == 3.5"),
    (START, "`fmt(x, 2)` rounds to text", YES, 'assert fmt(2.345678, 2) == "2.35" && "n" + 5 + true == "n5true"'),
    (START, "A function literal copies outer variables", NO, "n := 0\n f := () => { n += 1 }"),
    (START, "has to give the fields that are enums, functions, channels, or structs with one", NO, "enum K { X }\nstruct A { x K }\nstruct B { a A }\nfn main() { println(B{}) }"),
    (START, "Variants of all enums", NO, "enum A { X }\nenum B { X }\nfn main() { }"),
    (CLI, "and gives 1", YES, 'import "std/fs"\ntest "x" {\n write_file("claim.lych", "fn main() ! { fail \\"boom\\" }")?\n r := run([env("LYCHEE") or "", "run", "claim.lych"])?\n assert r.code == 1 && starts_with(r.err, "error: boom")\n delete_file("claim.lych")?\n}'),
    (CLI, "makes those above it too and is fine when it is there", YES, 'import "std/fs"\ntest "x" {\n make_dir("claimed/a")?\n make_dir("claimed/a")?\n assert is_dir("claimed/a")\n delete_tree("claimed")?\n}'),
    (CLI, "with `/` on every system", YES, 'import "std/fs"\ntest "x" { assert path_join("a", "b.c") == "a/b.c" && path_parent("a/b.c") == "a" && path_name("a/b.c") == "b.c" && path_ext("a/b.c") == ".c" && path_normalize("a/../b") == "b" }'),
    (PORT, "sorting is stable", YES, "xs := [[1, 2], [0, 2], [2, 1]]\n sort_by(xs, x => x[1])\n assert xs == [[2, 1], [1, 2], [0, 2]]"),
    (PORT, "is never negative", YES, 'import "std/math"\ntest "x" { assert mod(-7, 3) == 2 && wrapping_mul(9223372036854775807, 2) == -2 }'),
    (BUGS, "keeps empty pieces", YES, 'assert split("a  b", " ") == ["a", "", "b"] && split("", ",") == [""]'),
    (BUGS, "`parse_int(\" 5\")` fails", YES, 'assert error_of(parse_int(" 5")) != none && parse_int(trim(" 5"))? == 5'),
    (WEB, "`w.no_csrf = [\"/api/\"]`", YES, 'import "std/web"\ntest "x" {\n w := Web{key: bytes(repeat("k", 32)), no_csrf: ["/api/"]}\n assert web(Request{method: "POST", path: "/api/x"}, w).stop == none\n assert web(Request{method: "POST", path: "/x"}, w).stop != none\n}'),
    (REF, "`==` and `!=` compare any two values of the same type by content", YES, "assert [1, 2] == [1, 2] && {\"a\": 1} != {\"a\": 2}"),
    (REF, "write the smallest one as `0x8000000000000000`", YES, "assert 0x8000000000000000 < -9223372036854775807"),
    (REF, "write the smallest one as `0x8000000000000000`", NO, "x := -9223372036854775808"),
]

# Page, what stands around the number, the target, the program (or a page, for its tokens).
SIZES = [
    ("docs/MEASUREMENTS.md", r"Hello world executable, Windows \| ([\d,]+) bytes", "windows", "docs/bench/hello.lych"),
    ("docs/LINUX.md", r"A hello world is about ([\d.]+) KB", "linux", "docs/bench/hello.lych"),
    ("docs/WASM.md", r"`docs/bench/hello.lych` \| ([\d,]+) \|", "wasm", "docs/bench/hello.lych"),
    ("docs/WASM.md", r"`docs/bench/trees.lych` \| ([\d,]+) \|", "wasm", "docs/bench/trees.lych"),
    ("docs/WASM.md", r"`docs/bench/words.lych` \| ([\d,]+) \|", "wasm", "docs/bench/words.lych"),
    ("docs/WASM.md", r"with the library as text \| ([\d,]+) \|", "wasm", "compiler/playground.lych"),
    ("docs/WASM.md", r"`docs/bench/hello.lych` \| [\d,]+ \| [\d,]+ \| ([\d,]+) \|", "windows", "docs/bench/hello.lych"),
    ("docs/WASM.md", r"`docs/bench/words.lych` \| [\d,]+ \| [\d,]+ \| ([\d,]+) \|", "windows", "docs/bench/words.lych"),
    ("docs/EMBEDDED.md", r"`examples/hello.lych` \| ([\d,]+) \|", "esp32c3", "examples/hello.lych"),
    ("docs/EMBEDDED.md", r"`examples/chip/console.lych`, a map and parsing \| ([\d,]+) \|", "esp32c3", "examples/chip/console.lych"),
    ("docs/EMBEDDED.md", r"`examples/hello.lych` takes ([\d,]+) bytes", "esp32s3", "examples/hello.lych"),
    ("docs/EMBEDDED.md", r"`examples/chip/console.lych` ([\d,]+)\.", "esp32s3", "examples/chip/console.lych"),
    ("SKILLS/README.md", r"about ([\d,]+) tokens", "tokens", START),
] + [(p, r"about ([\d,]+) tokens", "tokens", "SPEC.md") for p in ("README.md", "docs/WHY.md", "llms.txt", "site/templates/home.html")]

# Characters for each token, for a machine without tiktoken.
CHARS = {"SPEC.md": 3.207, START: 3.384}

HOME = "site/templates/home.html"
# Page, the number on it, where it comes from, and how it reads there. One group is compared as
# text; of two numbers it is how much larger the first is, in %.
SAME = [
    ("README.md", r"Status: version (\d+\.\d+),", "VERSION", r"^(\d+\.\d+)"),
    (HOME, r">([\d.]+ to [\d.]+ times)<", LIMITS, r"a session in Lychee costs ([\d.]+ to [\d.]+ times) one in Python"),
    ("README.md", r"\[([\d.]+ to [\d.]+ times)\]", LIMITS, r"a session in Lychee costs ([\d.]+ to [\d.]+ times) one in Python"),
    (HOME, r"the solutions are (\d+)% longer", "docs/MEASUREMENTS.md", r"tokens of the solutions \| ([\d,]+) \| ([\d,]+) \|"),
]


def expect(where, ok, text):
    global count
    count += 1
    if not ok:
        failures.append(where)
        print("FAIL %s: %s" % (where, text))


def read(page):
    with open(os.path.join(ROOT, page), encoding="utf-8") as f:
        return f.read()


def lychee(cwd, *args):
    r = subprocess.run([LYCHEE] + list(args), cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    return r.returncode, r.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def save(cwd, text, name="demo.lych"):
    with open(os.path.join(cwd, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def split(code):
    """The definitions of a block, and the statements that stand outside of them."""
    items, loose, inside = [], [], False
    for line in code.split("\n"):
        starts = re.match(r"(fn|struct|enum|test|const|import|extern) ", line)
        (items if inside or starts else loose).append(line)
        inside = (inside or bool(starts)) and not (line == "}" or starts and (line.endswith("}") or starts.group(1) in ("const", "import", "extern")))
    return "\n".join(items), "\n".join(loose)


def check_page(cwd, page):
    tutorial.PAGE = os.path.join(ROOT, page)
    text = read(page)
    prog, parts, said, last = tutorial.Program(), [], "", ""
    for _, line, mark, code in tutorial.blocks():
        where = "%s:%d" % (page, line)
        if mark in ("text", "end"):
            continue
        if mark in ("program", "error"):
            save(cwd, code)
            last, (status, said) = code, lychee(cwd, "check", "demo.lych")
            expect(where, (status != 0) == (mark == "error"), said or "this compiles")
        elif mark == "output":
            expect(where, said == code, "the compiler says:\n" + said)
        elif mark.startswith("output of: lychee "):
            save(cwd, last)
            got = lychee(cwd, *mark.split()[3:])[1]
            expect(where, got == code, "it prints:\n" + got)
        elif mark.startswith("output after: "):
            a, b = mark[14:].split(" => ")
            whole = prog.text()
            expect(where, whole.count(a) == 1, "the program does not have: " + a)
            # The place depends on where a definition stands in the program: compare the rest.
            save(cwd, whole.replace(a, b))
            got = lychee(cwd, "check", "demo.lych")[1]
            expect(where, re.sub(r":\d+:", ":", got) == re.sub(r":\d+:", ":", code), "the compiler says:\n" + got)
        elif mark == "" or mark.startswith("given: "):
            items, loose = split(code)
            if items.strip():
                prog.add(items, line)
            if loose.strip():
                parts.append("fn page_%d(%s) ! {\n%s\n}" % (line, mark[7:], loose.replace("\n", "\n\t")))
        else:
            expect(where, False, "unknown mark <!-- %s -->" % mark)
    body = prog.text() + "\n" + "\n".join(parts)
    save(cwd, body + ("" if "fn main" in prog.items else "\nfn main() { }\n"))
    status, out = lychee(cwd, "check", "demo.lych")
    expect(page, status == 0, "its program does not compile:\n" + out)
    if status == 0:
        status, out = lychee(cwd, "test", "demo.lych")
        expect(page, status == 0, "its tests fail:\n" + out)


def check_claim(cwd, page, words, kind, code):
    where = "%s, \"%s\"" % (page, words)
    if words not in read(page):
        return expect(where, False, "the page does not say this any more: change CLAIMS in check_docs.py")
    target, _, rest = code.partition("\n") if code.startswith("--target") else ("", "", code)
    if not re.search(r"^(fn|test|import|struct|extern|interface) ", rest, re.M):
        rest = 'test "claim" {\n %s\n}\n' % rest
    elif not re.search(r"^(fn main|test)", rest, re.M):
        rest += "\nfn main() { }\n"
    save(cwd, rest)
    if kind == STOPS:
        if "fn main" not in rest:
            rest = re.sub(r'^test "claim"', "fn main()", rest)
            save(cwd, rest)
        status, out = lychee(cwd, "run", "demo.lych")
        return expect(where, status == 2 and out.startswith("trap: "), "it does not stop:\n%s\n%s" % (code, out))
    command = "test" if kind == YES and "test \"" in rest else "check"
    status, out = lychee(cwd, command, *target.split(), "demo.lych")
    if kind == YES:
        expect(where, status == 0, "this fails now:\n%s\n%s" % (code, out))
    else:
        expect(where, status == 1 or status == 2 and target, "this works now, so the page is behind:\n" + code)


# Each message in the table of debugging.md that has no useful `fix:`, and a program that gets it.
MESSAGES = {
    "the name 'Add' is already used": "struct Add { x int }\nenum E { Add(Add) }",
    "'?' needs a fallible function around it": "fn f() int { return parse_int(\"1\")? }",
    "cannot infer U for 'map'": "map([1], x => println(x))",
}


def check_messages(cwd):
    said = re.findall(r"^\| `([^`]+)`", read(BUGS), re.M)
    expect(BUGS, set(said) == set(MESSAGES), "its table and MESSAGES in check_docs.py differ: %s" % (set(said) ^ set(MESSAGES)))
    for message, code in MESSAGES.items():
        if not re.match(r"(fn|struct|enum) ", code):
            code = 'test "claim" {\n %s\n}\n' % code
        save(cwd, code)
        out = lychee(cwd, "check", "demo.lych")[1]
        expect("%s, %s" % (BUGS, message), message in out, "the compiler says now:\n" + out)


def check_sizes(cwd):
    try:
        import tiktoken
        tokens = lambda text: len(tiktoken.get_encoding("o200k_base").encode(text))
    except ImportError:
        tokens = None
    for page, around, target, source in SIZES:
        m = re.search(around, read(page))
        if not m:
            expect(page, False, "no number at: " + around)
            continue
        said = float(m.group(1).replace(",", "")) * (1000 if " KB" in around else 1)
        if target == "tokens":
            text = read(source).split("## Modules in detail")[0]
            is_ = tokens(text) if tokens else round(len(text) / CHARS[source])
            expect(page, abs(said - is_) <= (50 if tokens else 100), "it says %s tokens, but %s has %d" % (m.group(1), source, is_))
            continue
        out = os.path.join(cwd, "size.bin")
        status, text = lychee(ROOT, "build", "--target", target, source, "-o", out)
        expect(source, status == 0, text)
        is_ = os.path.getsize(out)
        expect(page, abs(said - is_) <= is_ * 0.1, "it says %s, but it is %d (%s, %s)" % (m.group(1), is_, source, target))


def check_same():
    for page, here, source, there in SAME:
        a, b = re.search(here, read(page)), re.search(there, read(source))
        if not a or not b:
            expect(page if not a else source, False, "no number at: " + (here if not a else there))
            continue
        is_ = b.group(1)
        if len(b.groups()) == 2:
            x, y = (int(n.replace(",", "")) for n in b.groups())
            is_ = str(round(100 * (x - y) / y))
        expect(page, a.group(1) == is_, "it says %s, but by %s it is %s" % (a.group(1), source, is_))


def check_modules():
    for path in sorted(glob.glob(os.path.join(ROOT, "docs", "modules", "*.md"))):
        name = os.path.basename(path)[:-3]
        text = read("docs/modules/%s.md" % name)
        status, out = lychee(ROOT, "summary", "std/" + name)
        expect(name, status == 0, out)
        for f in re.findall(r"^fn (\w+)", out, re.M):
            expect("docs/modules/%s.md" % name, re.search(r"\b%s\b" % f, text), "it does not name the function " + f)
        expect("docs/MODULES.md", "modules/%s.md" % name in read("docs/MODULES.md"), "it does not list std/" + name)


def anchors(text):
    text = re.sub(r"^```.*?^```$", "", text, flags=re.M | re.S)
    heads = [re.sub(r"\]\([^)]*\)|[`\[*]", "", h) for h in re.findall(r"^#+ (.+)$", text, re.M)]
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in heads}


def check_links():
    pages = ["README.md", "CONTRIBUTING.md", "TODO.md", "SPEC.md", "SKILLS/README.md", "editors/README.md"]
    pages += [os.path.relpath(p, ROOT) for d in ("docs", "docs/modules", "docs/measurements", "docs/todo") for p in glob.glob(os.path.join(ROOT, d, "*.md"))]
    for page in pages:
        prose = re.sub(r"^```.*?^```$|`[^`\n]*`", "", read(page), flags=re.M | re.S)
        for link in re.findall(r"\]\(([^)\s]+)\)", prose):
            if "://" in link or link.startswith("mailto:"):
                continue
            path, _, section = link.partition("#")
            full = os.path.normpath(os.path.join(ROOT, os.path.dirname(page), path)) if path else os.path.join(ROOT, page)
            expect(page, os.path.exists(full), "broken link " + link)
            if section and full.endswith(".md") and os.path.exists(full):
                expect(page, section in anchors(read(full)), "no such section: " + link)


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as cwd:
        for page in ("README.md", TOUR):
            check_page(cwd, page)
        for claim in CLAIMS:
            check_claim(cwd, *claim)
        check_messages(cwd)
        check_sizes(cwd)
    check_same()
    check_modules()
    check_links()
    print("documents: %d checks, %d failed" % (count, len(failures)))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
