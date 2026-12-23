"""Compares the language server of the compiler with what is recorded, or with that of another
version: the same messages go to both, and every answer must be the same text.

    python tests/tools/compare_lsp.py [-k] [--seed N] [--edits N] [--only PART] [-v]
    python tests/tools/compare_lsp.py -k --time
    python tests/tools/compare_lsp.py --lyc PATH --other recorded    the messages and answers of
                                                                     tests/recorded/lsp.txt
    python tests/tools/compare_lsp.py --lyc PATH --record            writes that file

Builds compiler/lyc.lych with target/release/lychee (-k keeps the one in target/lyc-ir);
compilers.py says how to name two other compilers.
Each file is opened as it is and asked about at its names; then come random edits, half of
them small steps of typing and half damage (a cut line, a lost bracket, text in the wrong
place), each followed by questions near the edit. Nothing is written into the repository:
the edited texts exist only in the servers.

--time measures how long both servers take to check a file again after an edit.
"""
import argparse
import glob
import json
import os
import queue
import random
import re
import subprocess
import sys
import tempfile
import threading
import time

import compilers

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NO_ANSWER = "(no answer in 60 s)"
EXE = ".exe" if os.name == "nt" else ""
# Set by main: the other compiler (None for the recorded answers), and the one that is tested.
LYCHEE = LYC = None
os.environ["LYCHEE_PKG"] = os.path.join(ROOT, "tests", "pkgproj", "cache")

FILES = ["tests/lsp/*.lych", "tests/modules/*.lych", "tests/modules.lych", "tests/pkgproj/*.lych", "tests/errors.lych", "tests/generics.lych", "tests/closures.lych", "tests/threads.lych", "examples/*.lych", "examples/board/*.lych", "std/json.lych", "compiler/syntax/ast.lych", "compiler/load/pkg.lych"]
# Documents that exist only in the editor.
EXTRA = {
    "tests/lsp/empty.lych": "",
    "tests/lsp/units.lych": '// é😀 before\nconst PI = 3.5\nconst BIG = 1e21\nconst TINY = -2.5e-7\nconst T = "a\\"é\\n"\nconst N = -4\nconst OK = true\nstruct Ünused { a int }\nfn f(s str, k int) str {\n\treturn "é😀 ${s} ${k + len("😀${s}")}" + s\n}\nfn main() {\n\té := 1\n\tprintln(f("😀é", 2), PI, BIG, T, N, OK) // 😀\n\tx := "😀" + f("é", N)\n}\n',
    "tests/lsp/generic.lych": 'import "std/json"\nimport "std/heap"\nstruct Box[T] { v T  next ?Box[T] }\nenum Tree[K, V] { Leaf, Node(K, V, []Tree[K, V]) }\nstruct User { name str  tags []str  f fn(int) !str }\nfn wrap[T](x T) Box[T] { return Box{v: x, next: none} }\nfn grow[A, B](xs []A, f fn(A) B) []Box[B] {\n\tout := make([]Box[B], 0)\n\tfor i, x in xs {\n\t\tb := wrap(f(x))\n\t\tif n := b.next { append(out, n) }\n\t\tappend(out, b)\n\t}\n\treturn out\n}\nfn main() ! {\n\tk := 3\n\tg := grow([1, 2], n => n * k)\n\tu := User{name: "a", tags: ["b"], f: n => { m := n + k; return str(m) }}\n\tprintln(u.f(2)?, g[0].v, json_encode(g[0].v), u.name.trim())\n\tvar t Tree[str, int] = Node("a", 1, [Leaf])\n\tmatch t {\n\t\tNode(key, v, rest) { println(key, v, len(rest)) }\n\t\tLeaf { }\n\t}\n\tc := make(chan str, 2)\n\tspawn(work, c)\n\tprintln(recv(c, 5) or "late", select(c, 1))\n\tfs := [f1, f1]\n\tprintln(fs[0](2), map([1], f1))\n}\nfn f1(n int) int { return n }\nfn work(c chan str) { send(c, "x") catch e { println(e) } }\ntest "a \\"q\\"" { assert f1(1) == 1 }\n',
    "tests/lsp/clash.lych": 'import "../modules/csv_a.lych"\nimport "../modules/csv_b.lych"\nimport "nope.lych"\nimport "std/nope"\nimport "lib.lych" as x\nimport "main.lych" as x\nfn trim(a int) int { return a }\nfn main() {\n\tprintln(trim(1), parse("a"), x.double(2), x.none())\n\tJStr := 1\n}\nglobal q int\n',
    "tests/lsp/errors.lych": "struct low { a string }\nenum Kind { dot, Big(int) }\npub fn half(n int) !int { return n / 2 }\nfn go(k Kind) int {\n\tmatch k { Big { } }\n\tcount := half(2)\n\tcount := 3\n\tif count { } elif true { }\n\treturn cout + low{b: 1}.a\n}\nfn main() {\n\tprintln(go(Big(1))?, go(), half)\n\t}\n}\nfn cut(a int\n",
}
PIECES = [".", "(", ")", "{", "}", "[", "]", ",", '"', "${", ":=", "=", "?", " or ", " catch e { }", "\n", "\t", "x", "match x {", "if ", "for i in ", "fn ", "struct ", "é", "😀", "@", "~", "import \"", "return ", "//", "len(", "Item{", "1e", "0x", "'", "\\", "\r\n", "=>", "|x|"]


def uri(path):
    path = os.path.abspath(path).replace("\\", "/")
    return "file://" + ("" if path.startswith("/") else "/") + path.replace(" ", "%20")


class Server:
    def __init__(self, exe):
        # "Go to definition" writes the library to the directory of temporary files, each server
        # to one of its own: the libraries of two versions differ.
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        env = dict(os.environ, TEMP=self.temp.name, TMP=self.temp.name, TMPDIR=self.temp.name)
        self.p = subprocess.Popen([exe, "lsp"], cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.q = queue.Queue()
        self.err = []
        threading.Thread(target=self.read, daemon=True).start()
        threading.Thread(target=lambda: self.err.extend(self.p.stderr), daemon=True).start()

    def read(self):
        while True:
            size = None
            while True:
                line = self.p.stdout.readline()
                if not line:
                    self.q.put(None)
                    return
                line = line.strip()
                if not line:
                    break
                size = int(line.split(b":")[1])
            self.q.put(self.p.stdout.read(size).decode("utf-8", "backslashreplace").replace(uri(self.temp.name), "file:///(temp)"))

    def send(self, body):
        try:
            self.p.stdin.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
            self.p.stdin.flush()
        except OSError:
            pass

    def take(self):
        """The next message, or None when the server has ended."""
        try:
            return self.q.get(timeout=60)
        except queue.Empty:
            return NO_ANSWER


class Pair:
    """Both servers, the documents they have, and what differed."""

    def __init__(self, args):
        self.args = args
        self.servers = [Server(e) for e in (LYCHEE, LYC) if e]
        self.log = []
        self.id = 0
        self.count = 0
        self.bad = []
        self.where = ""
        self.ask("initialize", {"capabilities": {}})

    def message(self, method, params, answers, **more):
        body = json.dumps({"jsonrpc": "2.0", "method": method, "params": params, **more}).encode("utf-8")
        for s in self.servers:
            s.send(body)
        a = None
        self.log.append("> " + place(json.dumps(json.loads(body), ensure_ascii=False)))
        for _ in range(answers):
            a, b = (self.servers[0].take(), self.servers[-1].take()) if LYCHEE else [self.servers[0].take()] * 2
            self.log.append("< " + lasting(b))
            self.count += 1
            if a != b:
                self.differ(method, params, a, b)
            if a is None or b is None or NO_ANSWER in (a, b):
                err = b"".join(self.servers[-1].err).decode("utf-8", "replace")
                sys.exit("%s: a server ended or hangs\n  other  %s\n  lychee %s\n%s" % (self.where, (a or "ended")[:200], (b or "ended")[:200], err[-3000:]))
        return a

    def differ(self, method, params, a, b):
        if self.args.verbose or len(self.bad) < 10:
            k = next((i for i in range(min(len(a or ""), len(b or ""))) if a[i] != b[i]), min(len(a or ""), len(b or "")))
            short = {k: v for k, v in params.items() if k != "contentChanges" and not (k == "textDocument" and "text" in v)}
            print("DIFF %s %s %s\n  other  %s\n  lychee %s" % (self.where, method, json.dumps(short)[:300], (a or "")[max(0, k - 80):k + 200], (b or "")[max(0, k - 80):k + 200]))
        self.bad.append((self.where, method))

    def ask(self, method, params, answers=1):
        self.id += 1
        return self.message(method, params, answers, id=self.id)

    def open(self, u, text):
        self.message("textDocument/didOpen", {"textDocument": {"uri": u, "languageId": "lychee", "version": 1, "text": text}}, 1)

    def change(self, u, changes):
        self.message("textDocument/didChange", {"textDocument": {"uri": u, "version": 2}, "contentChanges": changes}, 1)

    def close(self, u):
        self.message("textDocument/didClose", {"textDocument": {"uri": u}}, 1)

    def questions(self, u, pos, everything):
        p = {"textDocument": {"uri": u}, "position": pos}
        for m in ["hover", "definition"] + (["completion", "signatureHelp"] if everything else []):
            self.ask("textDocument/" + m, p)
        if everything:
            self.ask("textDocument/references", {**p, "context": {"includeDeclaration": pos["line"] % 2 == 0}})
            self.ask("textDocument/prepareRename", p)
            self.ask("textDocument/rename", {**p, "newName": ["other", "Other", "_mine", "for", "9", "é"][pos["character"] % 6]})

    def document(self, u):
        self.ask("textDocument/documentSymbol", {"textDocument": {"uri": u}})
        self.ask("textDocument/codeAction", {"textDocument": {"uri": u}, "range": {"start": {"line": 0, "character": 0}, "end": {"line": 100000, "character": 0}}, "context": {"diagnostics": []}})


def place(text):
    """A message without the path of the repository on this machine."""
    return text.replace(uri(ROOT), "file:///(root)").replace(ROOT.replace("\\", "/"), "(root)")


def lasting(text):
    """An answer without what changes for other reasons: what the library offers, and where its
    definitions are."""
    if not text or text == NO_ANSWER:
        return "(nothing)"
    m = json.loads(text)
    result = m.get("result")
    if isinstance(result, dict) and "items" in result:
        # Names of the program sort under 0 and 1, those of the library after them.
        result["items"] = [{k: v for k, v in i.items() if k != "documentation"} for i in result["items"] if i.get("sortText", "2")[0] in "01"]
    for x in result if isinstance(result, list) else [result]:
        if isinstance(x, dict) and "(temp)" in str(x.get("uri")):
            x["range"] = "(somewhere)"
    if isinstance(result, dict) and len(str(result.get("contents"))) > 1500:
        result["contents"] = "(long)"
    text = place(json.dumps(m, ensure_ascii=False, separators=(",", ":")))
    return compilers.tidy(re.sub(r"\((?:root|temp)\)[^'\" ]*", lambda x: x.group(0).replace("\\\\", "/"), text))


def replay():
    """Sends the recorded messages and compares the answers with the recorded ones."""
    s = Server(LYC)
    same = total = 0
    sent = ""
    for line in compilers.read_record("lsp.txt").rstrip("\n").split("\n"):
        if line.startswith("> "):
            sent = line
            s.send(line[2:].replace("file:///(root)", uri(ROOT)).encode("utf-8"))
        else:
            total += 1
            got = lasting(s.take())
            if got == line[2:]:
                same += 1
            elif total - same <= 10:
                k = next((i for i, (x, y) in enumerate(zip(got, line[2:])) if x != y), 0)
                print("DIFF %s\n  recorded %s\n  now      %s" % (sent[:300], line[2:][max(0, k - 80):k + 200], got[max(0, k - 80):k + 200]))
    s.p.stdin.close()
    print("%d of %d answers the same" % (same, total))
    sys.exit(same != total)


def position(text, i):
    start = text.rfind("\n", 0, i) + 1
    return {"line": text.count("\n", 0, i), "character": len(text[start:i].encode("utf-16-le")) // 2}


def edit(rng, text):
    """A random edit: where it starts, how much it replaces and by what."""
    n = len(text)
    i = rng.randrange(n + 1)
    kind = rng.randrange(8)
    if kind < 3:
        return i, 0, rng.choice(PIECES)
    if kind == 3:
        return i, min(rng.randrange(1, 4), n - i), ""
    if kind == 4:  # the rest of a line is not typed yet
        end = text.find("\n", i)
        return i, (n if end < 0 else end) - i, ""
    words = [m for m in re.finditer(r"[A-Za-z_]\w*|\S", text)]
    if not words:
        return i, 0, "fn "
    w = rng.choice(words)
    if kind == 5:  # a word or a sign goes
        return w.start(), w.end() - w.start(), ""
    if kind == 6:  # a word becomes another one of the file
        return w.start(), w.end() - w.start(), rng.choice(words).group()
    return w.end(), 0, rng.choice([".", "(", "[0].", "{", ", ", " "])


def session(pair, rng, name, text, edits):
    u = uri(os.path.join(ROOT, name))
    pair.where = name
    pair.open(u, text)
    pair.document(u)
    names = [m.start() for m in re.finditer(r"[A-Za-z_]\w*", text)]
    for i in rng.sample(names, min(len(names), 120 if LYCHEE else 30)):
        pair.questions(u, position(text, i + rng.randrange(2)), rng.random() < 0.25)
    original = text
    for k in range(edits):
        pair.where = "%s, edit %d" % (name, k + 1)
        # Edits pile up for a while, as when a program is being written.
        if k % 6 == 0 and text != original:
            text = original
            pair.change(u, [{"text": text}])
        i, size, new = edit(rng, text)
        change = {"range": {"start": position(text, i), "end": position(text, i + size)}, "text": new}
        text = text[:i] + new + text[i + size:]
        pair.change(u, [change])
        pair.questions(u, position(text, i + len(new)), True)
        for _ in range(3):
            j = max(0, min(len(text), i + rng.randrange(-200, 200)))
            pair.questions(u, position(text, j), rng.random() < 0.3)
        if k % 3 == 0:
            pair.document(u)
    pair.close(u)


def odd_messages(pair):
    pair.where = "odd messages"
    u = uri(os.path.join(ROOT, "tests/lsp/main.lych"))
    for m in ["nothing", "textDocument/nothing", "textDocument/didNothing", "hover", "shutdown/x"]:
        pair.ask(m, {})
    pair.ask("textDocument/hover", {"textDocument": {"uri": u}, "position": {"line": 0, "character": 0}})
    pair.message("textDocument/didChange", {"textDocument": {"uri": u}, "contentChanges": [{"text": "x"}]}, 0)
    pair.message("$/setTrace", {"value": "off"}, 0)
    pair.message("textDocument/hover", {"textDocument": {"uri": u}}, 1, id="a \"b\"")
    pair.open(u, "fn main() { println(1) }\n")
    for pos in [{"line": 99, "character": 0}, {"line": 0, "character": 999}, {"line": -1, "character": -5}, {}]:
        pair.questions(u, {"line": 0, "character": 0, **pos}, True)
    pair.ask("textDocument/hover", {"textDocument": {"uri": u}})
    pair.change(u, [{"range": {"start": {"line": 0, "character": 3}, "end": {"line": 0, "character": 7}}, "text": "go"}, {"text": "fn main() { }\n"}, {"range": {"start": {"line": 5, "character": 3}, "end": {"line": 0, "character": 1}}, "text": "\nfn x() { main() }"}])
    # Two documents that see each other, and an import that is open and changed.
    lib = uri(os.path.join(ROOT, "tests/lsp/lib.lych"))
    pair.change(u, [{"text": 'import "lib.lych"\nfn main() { println(double(2)) }\n'}])
    pair.message("textDocument/didOpen", {"textDocument": {"uri": lib, "text": "fn double(x str) str { return x }\nfn broken( {\n"}}, 2)
    pair.message("textDocument/didSave", {"textDocument": {"uri": lib}}, 2)
    pair.message("textDocument/didClose", {"textDocument": {"uri": lib}}, 2)
    pair.close(u)


def measure(args):
    for name in ["compiler/check/check.lych", "examples/app.lych", "examples/hello.lych"]:
        path = os.path.join(ROOT, name)
        text = open(path, encoding="utf-8", newline="").read()
        for label, exe in [(compilers.side(LYCHEE), LYCHEE), ("lyc", LYC)]:
            s = Server(exe)
            u = uri(path)
            times = []
            for k in range(21):
                t0 = time.perf_counter()
                new = text + "\n// %d\n" % k
                if k == 0:
                    s.send(json.dumps({"method": "textDocument/didOpen", "params": {"textDocument": {"uri": u, "text": new}}}).encode())
                else:
                    s.send(json.dumps({"method": "textDocument/didChange", "params": {"textDocument": {"uri": u}, "contentChanges": [{"text": new}]}}).encode())
                s.take()
                times.append((time.perf_counter() - t0) * 1000)
            times = sorted(times[1:])
            print("%-24s %-7s median %6.1f ms, best %6.1f ms" % (name, label, times[len(times) // 2], times[0]))
            s.p.stdin.close()
            s.p.wait()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-k", action="store_true", help="keep the compiler built last time")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--edits", type=int, default=12, help="edits per file")
    ap.add_argument("--only", default="", help="only files with this in their name")
    ap.add_argument("--time", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    compilers.options(ap)
    args = ap.parse_args()
    global LYCHEE, LYC
    LYCHEE, LYC = compilers.choose(args, args.k)
    if args.other == "recorded" and not args.record:
        return replay()
    if args.time:
        return measure(args)
    texts = dict(EXTRA)
    for pattern in ["tests/lsp/*.lych"] if args.record else FILES:
        for path in sorted(glob.glob(os.path.join(ROOT, pattern))):
            texts[os.path.relpath(path, ROOT).replace("\\", "/")] = open(path, encoding="utf-8").read()
    pair = Pair(args)
    if not args.only:
        odd_messages(pair)
    for name, text in texts.items():
        if args.only in name:
            session(pair, random.Random("%d %s" % (args.seed, name)), name, text, args.edits)
    pair.where = "the end"
    pair.ask("shutdown", None)
    pair.message("exit", None, 0)
    codes = [s.p.wait(timeout=20) for s in pair.servers]
    if any(codes):
        print("exit codes: %s" % codes)
        pair.bad.append(("the end", "exit"))
    if args.record:
        return compilers.write_record("lsp.txt", "\n".join(pair.log) + "\n")
    print("%d of %d answers the same" % (pair.count - len(pair.bad), pair.count))
    sys.exit(1 if pair.bad else 0)


if __name__ == "__main__":
    main()
