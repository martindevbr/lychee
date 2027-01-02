"""Drives `lychee lsp` over stdin and stdout with scripted requests and checks the answers.

Run from the repository root after `lychee run tools/build.lych`:

    python tests/lsp/test_lsp.py [path/to/lychee]

No editor and no packages are needed. It also prints how long the server takes to recheck
a large file after an edit.
"""

import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import unquote

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, "tests", "lsp")


def default_exe():
    for name in ("lychee.exe", "lychee"):
        p = os.path.join(ROOT, "target", "release", name)
        if os.path.exists(p):
            return p
    sys.exit("build the compiler first: lychee run tools/build.lych")


def uri(path):
    path = os.path.abspath(path).replace("\\", "/")
    if not path.startswith("/"):
        path = "/" + path
    return "file://" + path.replace(" ", "%20")


class Client:
    def __init__(self, exe):
        self.p = subprocess.Popen([exe, "lsp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr)
        self.q = queue.Queue()
        self.next_id = 1
        self.diags = {}
        self.diag_count = 0
        threading.Thread(target=self.reader, daemon=True).start()

    def reader(self):
        out = self.p.stdout
        while True:
            length = None
            while True:
                line = out.readline()
                if not line:
                    self.q.put(None)
                    return
                line = line.strip()
                if not line:
                    break
                if line.lower().startswith(b"content-length:"):
                    length = int(line.split(b":")[1])
            body = out.read(length)
            self.q.put(json.loads(body.decode("utf-8")))

    def send(self, msg):
        msg["jsonrpc"] = "2.0"
        body = json.dumps(msg).encode("utf-8")
        self.p.stdin.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
        self.p.stdin.flush()

    def notify(self, method, params):
        self.send({"method": method, "params": params})

    def take(self, timeout=10):
        m = self.q.get(timeout=timeout)
        if m is None:
            raise RuntimeError("server closed its output")
        if m.get("method") == "textDocument/publishDiagnostics":
            self.diags[m["params"]["uri"]] = m["params"]["diagnostics"]
            self.diag_count += 1
        return m

    def request(self, method, params):
        i = self.next_id
        self.next_id += 1
        self.send({"id": i, "method": method, "params": params})
        while True:
            m = self.take()
            if m.get("id") == i:
                if "error" in m:
                    return {"error": m["error"]}
                return m["result"]

    def wait_diags(self, u):
        """Waits for the next diagnostics of a document."""
        count = self.diag_count
        start = time.perf_counter()
        while True:
            m = self.take()
            if m.get("method") == "textDocument/publishDiagnostics" and m["params"]["uri"] == u and self.diag_count > count:
                return m["params"]["diagnostics"], time.perf_counter() - start

    def wait_until(self, u, pred, timeout=10):
        """Waits until the diagnostics of a document satisfy pred."""
        deadline = time.time() + timeout
        while not pred(self.diags.get(u, None) if u in self.diags else None):
            left = deadline - time.time()
            if left <= 0:
                return False
            try:
                self.take(timeout=left)
            except queue.Empty:
                return False
        return True


def at(text, needle, offset=0, nth=0):
    """Protocol position of `needle` (its nth occurrence) plus offset characters."""
    i = -1
    for _ in range(nth + 1):
        i = text.index(needle, i + 1)
    i += offset
    line = text.count("\n", 0, i)
    col = i - (text.rfind("\n", 0, i) + 1)
    return {"line": line, "character": col}


failures = []


def check(cond, what):
    if cond:
        print("ok   " + what)
    else:
        print("FAIL " + what)
        failures.append(what)


def labels(result):
    items = result["items"] if isinstance(result, dict) else result
    return {i["label"]: i for i in items}


def main():
    exe = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else default_exe()
    # Packages of the fixture project tests/pkgproj come from its own cache.
    os.environ["LYCHEE_PKG"] = os.path.join(ROOT, "tests", "pkgproj", "cache")
    c = Client(exe)
    init = c.request("initialize", {"processId": None, "rootUri": uri(ROOT), "capabilities": {}})
    caps = init["capabilities"]
    check(caps.get("hoverProvider") and caps.get("definitionProvider") and "completionProvider" in caps, "initialize lists the features")
    c.notify("initialized", {})

    main_path = os.path.join(HERE, "main.lych")
    lib_path = os.path.join(HERE, "lib.lych")
    text = open(main_path, encoding="utf-8").read().replace("\r\n", "\n")
    mu = uri(main_path)
    doc = {"uri": mu}
    c.notify("textDocument/didOpen", {"textDocument": {"uri": mu, "languageId": "lychee", "version": 1, "text": text}})
    diags, _ = c.wait_diags(mu)
    check(diags == [], "a correct file has no diagnostics")

    def hover(needle, offset=0, nth=0):
        r = c.request("textDocument/hover", {"textDocument": doc, "position": at(text, needle, offset, nth)})
        return r["contents"]["value"] if r else ""

    h = hover("total(items)")
    check("fn total(items []Item) int" in h and "Total quantity" in h, "hover on a call shows the signature and the doc comment")
    check("n int" in hover("n := total", 0), "hover on a declaration shows its type")
    check("sum int" in hover("sum += it", 0), "hover on a local shows its type")
    check("it Item" in hover("it.qty"), "hover on a loop variable")
    check("Item.qty int" in hover("it.qty", 3), "hover on a field")
    check("fn read_file(path str) !str" in hover("read_file") and "std/fs" in hover("read_file"), "hover on a std function")
    check("Built into the compiler" in hover("println(n"), "hover on a builtin")
    check("Circle(float)" in hover("Circle(1.0)") and "Shape" in hover("Circle(1.0)"), "hover on a variant")
    check("struct Item" in hover("[]Item) int", 2) and "A thing to count" in hover("[]Item) int", 2), "hover on a type name")
    check("const LIMIT = 3" in hover("LIMIT)"), "hover on a const")
    check("fn read_file" in hover("std/fs", 2), "hover on an import lists the module")

    def definition(needle, offset=0, nth=0):
        return c.request("textDocument/definition", {"textDocument": doc, "position": at(text, needle, offset, nth)})

    d = definition("double(n)")
    check(d and d["uri"].endswith("lib.lych") and d["range"]["start"]["line"] == 1, "definition in an imported file")
    d = definition("it.qty", 3)
    check(d and d["uri"] == mu and d["range"]["start"] == at(text, "qty int"), "definition of a field")
    d = definition("sum += it")
    check(d and d["range"]["start"] == at(text, "sum := 0"), "definition of a local")
    d = definition("Circle(1.0)")
    check(d and d["range"]["start"] == at(text, "Circle(float)"), "definition of a variant")
    d = definition("Item{")
    check(d and d["range"]["start"] == at(text, "Item {"), "definition of a struct from a literal")
    d = definition("name: \"nuts\"")
    check(d and d["range"]["start"] == at(text, "name str"), "definition of a field from a literal key")
    d = definition("read_file")
    std_ok = d and d["uri"].endswith("std/fs.lych")
    if std_ok:
        p = d["uri"][len("file://"):].lstrip("/") if os.name == "nt" else d["uri"][len("file://"):]
        std_ok = os.path.exists(p.replace("%20", " "))
    check(std_ok, "definition in the standard library opens a real file")
    d = definition("r * r", 0)
    check(d and d["range"]["start"] == at(text, "r) {"), "definition of a match binding")

    refs = c.request("textDocument/references", {"textDocument": doc, "position": at(text, "sum := 0"), "context": {"includeDeclaration": True}})
    check(len(refs) == 3, "references of a local: %d" % len(refs))
    refs = c.request("textDocument/references", {"textDocument": doc, "position": at(text, "qty int"), "context": {"includeDeclaration": True}})
    check(len(refs) == 3, "references of a field, literal key included: %d" % len(refs))
    refs = c.request("textDocument/references", {"textDocument": doc, "position": at(text, "Circle(float)"), "context": {"includeDeclaration": True}})
    check(len(refs) == 3, "references of a variant, match arm included: %d" % len(refs))
    refs = c.request("textDocument/references", {"textDocument": doc, "position": at(text, "Item {"), "context": {"includeDeclaration": True}})
    check(len(refs) == 3, "references of a struct: %d" % len(refs))

    r = c.request("textDocument/rename", {"textDocument": doc, "position": at(text, "sum := 0"), "newName": "acc"})
    edits = r.get("changes", {}).get(mu, []) if r else []
    check(len(edits) == 3 and all(e["newText"] == "acc" for e in edits), "rename a local")
    r = c.request("textDocument/rename", {"textDocument": doc, "position": at(text, "double(n)"), "newName": "twice"})
    files = sorted(os.path.basename(u) for u in (r or {}).get("changes", {}))
    check(files == ["lib.lych", "main.lych"], "rename a function across files: %s" % files)
    r = c.request("textDocument/rename", {"textDocument": doc, "position": at(text, "read_file"), "newName": "x"})
    check("error" in r, "a std function cannot be renamed")
    r = c.request("textDocument/prepareRename", {"textDocument": doc, "position": at(text, "total(items)")})
    check(r and r.get("placeholder") == "total", "prepare rename")

    syms = c.request("textDocument/documentSymbol", {"textDocument": doc})
    names = [s["name"] for s in syms]
    item = next((s for s in syms if s["name"] == "Item"), {})
    check(names == ["LIMIT", "Item", "Shape", "total", "area", "main"], "document symbols: %s" % names)
    check([k["name"] for k in item.get("children", [])] == ["name", "qty"], "struct fields are children")

    def change(new_text):
        nonlocal text
        text = new_text
        c.notify("textDocument/didChange", {"textDocument": {"uri": mu, "version": 2}, "contentChanges": [{"text": text}]})
        return c.wait_diags(mu)[0]

    # Signature help and completion while typing.
    base = text
    change(base.replace("\tprintln(len(text)", "\tx := total(\n\tprintln(len(text)"))
    s = c.request("textDocument/signatureHelp", {"textDocument": doc, "position": at(text, "total(\n", 6)})
    check(s and s["signatures"][0]["label"] == "fn total(items []Item) int" and s["activeParameter"] == 0, "signature help")
    change(base.replace("\tprintln(len(text)", "\tx := items[0].\n\tprintln(len(text)"))
    comp = labels(c.request("textDocument/completion", {"textDocument": doc, "position": at(text, "items[0].", 9)}))
    check("name" in comp and "qty" in comp and comp["qty"]["detail"] == "int", "completion of fields after a dot")
    change(base.replace("\tprintln(len(text)", "\tx := text.\n\tprintln(len(text)"))
    comp = labels(c.request("textDocument/completion", {"textDocument": doc, "position": at(text, "text.", 5)}))
    check("trim" in comp and "split" in comp and "len" in comp, "completion of str functions as methods")
    change(base.replace("\tprintln(len(text)", "\tx := Shape.\n\tprintln(len(text)"))
    comp = labels(c.request("textDocument/completion", {"textDocument": doc, "position": at(text, "Shape.", 6)}))
    check(set(comp) == {"Circle", "Square", "Dot"}, "completion of variants after an enum name")
    change(base.replace("\tprintln(len(text)", "\tx := it\n\tprintln(len(text)"))
    raw = c.request("textDocument/completion", {"textDocument": doc, "position": at(text, "x := it", 7)})
    comp = labels(raw)
    local = {i["label"] for i in (raw["items"] if isinstance(raw, dict) else raw) if i["kind"] == 6}
    check("items" in comp and "n" in comp and "text" in comp, "completion of locals in scope")
    check("sum" not in local and "it" not in local, "locals of other functions and closed blocks are left out")
    check("total" in comp and "double" in comp and "println" in comp and "while" in comp and "Item" in comp, "completion of functions, builtins, keywords, types")
    jp = comp.get("json_parse")
    check(jp and "import \"std/json\"" in jp["additionalTextEdits"][0]["newText"], "completion offers std functions with their import")
    change(base.replace("\tprintln(len(text)", "\tx := Item{name: \"a\", q\n\tprintln(len(text)"))
    comp = labels(c.request("textDocument/completion", {"textDocument": doc, "position": at(text, "\", q", 4)}))
    check("qty" in comp and comp["qty"].get("insertText") == "qty: ", "completion of field names in a struct literal")
    change(base.replace("import \"std/fs\"", "import \"std/"))
    comp = labels(c.request("textDocument/completion", {"textDocument": doc, "position": at(text, "import \"std/", 12)}))
    check("std/json" in comp, "completion of module names in an import")

    # Diagnostics, quick fixes and recovery after errors.
    diags = change(base.replace("n := total(items)", "n := totl(items)"))
    check(len(diags) == 1 and diags[0]["code"] == "E011" and "fix: did you mean `total`?" in diags[0]["message"], "a diagnostic with its fix")
    acts = c.request("textDocument/codeAction", {"textDocument": doc, "range": diags[0]["range"], "context": {"diagnostics": diags}})
    edit = acts[0]["edit"]["changes"][mu][0] if acts else {}
    check(edit.get("newText") == "total" and edit["range"]["start"] == at(text, "totl"), "quick fix replaces the name")
    diags = change(base.replace("text := read_file(\"x.txt\") or \"\"", "text := read_file(\"x.txt\")"))
    acts = c.request("textDocument/codeAction", {"textDocument": doc, "range": diags[0]["range"], "context": {"diagnostics": diags}}) if diags else []
    edit = acts[0]["edit"]["changes"][mu][0] if acts else {}
    check(edit.get("newText") == "?" and edit["range"]["start"] == at(text, "(\"x.txt\")", 9), "quick fix adds `?`")
    diags = change(base.replace("\tsum := 0\n", "\tsum := 0\n\tbroken := (\n", 1).replace("n := total(items)", "n := total(itemz)"))
    codes = [d["code"] for d in diags]
    check(codes == ["E001", "E010"], "a syntax error does not hide errors in other functions: %s" % codes)
    check("main" in [s["name"] for s in c.request("textDocument/documentSymbol", {"textDocument": doc})], "symbols survive a syntax error")
    check("fn total" in hover("total(itemz)"), "hover works after a syntax error")
    change(base.replace("\tsum := 0\n", "\tsum := 0\n\tbad := 1 + * 2\n"))
    check("sum int" in hover("sum += it", 0), "a broken statement keeps the rest of its function")
    diags = change(base.replace("\tsum := 0\n", "\tsum := 0\n\tif sum > {\n"))
    check([d["code"] for d in diags] == ["E001", "E001"] and "fn total" in hover("total(items)"), "an unclosed block does not swallow the next functions")
    diags = change(base.replace("fn area(s Shape) float {", "fn area(s Shape float {"))
    check([d["code"] for d in diags] == ["E001"], "a broken function header does not make its callers report an unknown function")
    diags = change(base.replace("read_file(\"x.txt\")", "read_file(\"x.txt)"))
    check([d["code"] for d in diags] == ["E001"] and "fn total" in hover("total(items)"), "an unterminated string does not stop the analysis")

    # Generic functions and function literals: their bodies are checked as instances and
    # lifted functions, and the notes still point at the code as written.
    gen = """
struct Box[T] {
	v T
}

fn pick[T](xs []T, k int) T {
	head := xs[k]
	return head
}

fn lits() int {
	step := 3
	ys := map([1, 2], y => y * step)
	b := Box{v: pick(ys, 0)}
	return pick(ys, 1) + b.v
}
"""
    diags = change(base + gen)
    check(diags == [], "generics and function literals have no diagnostics: %s" % [d["message"] for d in diags])
    check("head int" in hover("head", 0, 1), "hover in a generic function shows the type of its first instance")
    check("y int" in hover("y * step"), "hover on a parameter of a function literal")
    check("step int" in hover("step)"), "hover on a captured local")
    check("fn pick" in hover("pick(ys, 1)"), "hover on a call of a generic function")
    d = definition("pick(ys, 1)")
    check(d and d["range"]["start"] == at(text, "pick[T]"), "definition of a generic function")
    d = definition("step)")
    check(d and d["range"]["start"] == at(text, "step := 3"), "definition of a captured local")
    d = definition("y * step")
    check(d and d["range"]["start"]["line"] == at(text, "y => y")["line"], "definition of a literal's parameter")
    d = definition("b.v", 2)
    check(d and d["range"]["start"] == at(text, "v T"), "definition of a field of a generic struct")
    names = [s["name"] for s in c.request("textDocument/documentSymbol", {"textDocument": doc})]
    check(names == ["LIMIT", "Item", "Shape", "total", "area", "main", "Box", "pick", "lits"], "no instances or lifted literals in the symbols: %s" % names)
    change(base)

    # Imports with `as` and private names.
    al_path = os.path.join(HERE, "aliases.lych")
    atext = open(al_path, encoding="utf-8").read().replace("\r\n", "\n")
    au = uri(al_path)
    adoc = {"uri": au}
    c.notify("textDocument/didOpen", {"textDocument": {"uri": au, "languageId": "lychee", "version": 1, "text": atext}})
    diags, _ = c.wait_diags(au)
    check(diags == [], "a file with aliases has no diagnostics: %s" % [d["message"] for d in diags])

    # Directories as packages.
    pk_path = os.path.join(ROOT, "tests", "packages.lych")
    ptext = open(pk_path, encoding="utf-8").read().replace("\r\n", "\n")
    pu = uri(pk_path)
    pdoc = {"uri": pu}
    c.notify("textDocument/didOpen", {"textDocument": {"uri": pu, "languageId": "lychee", "version": 1, "text": ptext}})
    diags, _ = c.wait_diags(pu)
    check(diags == [], "a file with packages has no diagnostics: %s" % [d["message"] for d in diags])

    def pask(what, needle, offset=0, **more):
        return c.request("textDocument/" + what, {"textDocument": pdoc, "position": at(ptext, needle, offset), **more})

    d = pask("definition", "stock.take", 7)
    check(d and d["uri"].endswith("/shop/stock/take.lych"), "definition in a package: %r" % d)
    d = pask("definition", "stock.take")
    check(d and d["uri"].endswith("/shop/stock/item.lych"), "definition of a package opens its first file: %r" % d)
    d = pask("definition", "packages/orders")
    check(d and d["uri"].endswith("/orders/order.lych"), "definition of an import of a package: %r" % d)
    h = pask("hover", "stock.take")["contents"]["value"]
    check("fn take(i Item, n int) !int" in h and "struct Item" in h and "fn _low" not in h, "hover on a package lists its public names")
    r = pask("rename", "stock.is_low", 7, newName="few")
    files = sorted(u.rsplit("/", 1)[1] for u in r.get("changes", {}))
    check(files == ["packages.lych", "take.lych"], "rename of a name of a package: %s" % files)
    ptext = ptext.replace("\ti := stock.Item", "\tstock.\n\ti := stock.Item", 1)
    c.notify("textDocument/didChange", {"textDocument": {"uri": pu, "version": 2}, "contentChanges": [{"text": ptext}]})
    comp = labels(pask("completion", "\tstock.\n", 7))
    check({"take", "Item", "LIMIT", "Big", "describe"} <= set(comp) and "_low" not in comp and "println" not in comp, "completion of the names of a package")

    def ahover(needle, offset=0, nth=0):
        r = c.request("textDocument/hover", {"textDocument": adoc, "position": at(atext, needle, offset, nth)})
        return r["contents"]["value"] if r else ""

    def adef(needle, offset=0, nth=0):
        return c.request("textDocument/definition", {"textDocument": adoc, "position": at(atext, needle, offset, nth)})

    csv_a = open(os.path.join(ROOT, "tests", "modules", "csv_a.lych"), encoding="utf-8").read().replace("\r\n", "\n")
    h = ahover("a.parse", 2)
    check("fn parse(line str) Row" in h and "@" not in h, "hover on a name through an alias: %r" % h)
    check("struct Row" in ahover("a.Row) int", 2), "hover on a type through an alias")
    check("fn parse" in ahover("a.parse"), "hover on an alias lists the module")
    d = adef("a.parse", 2)
    check(d and d["uri"].endswith("csv_a.lych") and d["range"]["start"] == at(csv_a, "parse(line"), "definition through an alias")
    d = adef("a.parse")
    check(d and d["uri"].endswith("csv_a.lych") and d["range"]["start"]["line"] == 0, "definition of an alias opens the file")
    d = adef("Num(n)")
    check(d and d["uri"].endswith("csv_a.lych") and d["range"]["start"] == at(csv_a, "Num(int)"), "definition of a qualified match arm")
    d = adef("Text(s)")
    check(d and d["uri"].endswith("csv_a.lych") and d["range"]["start"] == at(csv_a, "Text(str)"), "an arm is the variant of the subject's enum, not a plain import's")
    h = ahover("a.first[", 2)
    check("fn first(xs []T) ?T" in h, "hover on a generic function through an alias with type arguments: %r" % h)
    d = adef("a.first[", 2)
    check(d and d["uri"].endswith("csv_a.lych") and d["range"]["start"] == at(csv_a, "first[T]"), "definition of a generic function through an alias with type arguments")
    check("enum Cell" in ahover("a.Cell](", 2), "hover on a type argument through an alias")
    d = adef("parse(\"p,q\")")
    check(d and d["uri"].endswith("csv_b.lych"), "definition of a plain import's name")
    d = adef("width()")
    check(d and d["uri"].endswith("csv_a.lych"), "definition of a method found in the receiver's file")
    refs = c.request("textDocument/references", {"textDocument": adoc, "position": at(atext, "_helper(r"), "context": {"includeDeclaration": True}})
    check(len(refs) == 2, "references of a private function: %d" % len(refs))
    r = c.request("textDocument/rename", {"textDocument": adoc, "position": at(atext, "a.parse", 2), "newName": "read"})
    ch = (r or {}).get("changes", {})
    alias_edits = ch.get(au, [])
    check(any(e["range"]["start"] == at(atext, "a.parse", 2) for e in alias_edits) and any(u.endswith("csv_a.lych") for u in ch), "rename through an alias edits both files")
    r = c.request("textDocument/rename", {"textDocument": adoc, "position": at(atext, "width()"), "newName": "_width"})
    check("error" in r, "a name used in other files cannot become private")

    def acomplete(new_text, needle, offset):
        nonlocal atext
        atext = new_text
        c.notify("textDocument/didChange", {"textDocument": {"uri": au, "version": 2}, "contentChanges": [{"text": atext}]})
        c.wait_diags(au)
        return labels(c.request("textDocument/completion", {"textDocument": adoc, "position": at(atext, needle, offset)}))

    abase = atext
    comp = acomplete(abase.replace("\tk := a.SEP", "\tk := a.\n\tj := a.SEP"), "k := a.", 7)
    check("parse" in comp and "Row" in comp and "Num" in comp and "SEP" in comp and "first" in comp, "completion after an alias lists its public names")
    check("_clean" not in comp and "_cell" not in comp and "count_parts" not in comp, "private names and other files' names are left out")
    comp = acomplete(abase.replace("\tk := a.SEP", "\tk := r.\n\tj := a.SEP"), "k := r.", 7)
    check("width" in comp and "cells" in comp, "method completion finds functions of the receiver's file")
    comp = acomplete(abase.replace("\tk := a.SEP", "\tk := co\n\tj := a.SEP"), "k := co", 7)
    check("count_parts" in comp and "_helper" in comp and "a" in comp, "plain completion: imported names, own private names and aliases")
    check("_clean" not in comp and "width" not in comp, "plain completion leaves out others' private names and names behind an alias")
    c.notify("textDocument/didClose", {"textDocument": {"uri": au}})

    # A document of a project with packages; it exists only in the editor.
    pu = uri(os.path.join(ROOT, "tests", "pkgproj", "editor.lych"))
    pdoc = {"uri": pu}
    ptext = 'import "example.com/acme/good" as good\n\nfn main() {\n\tprintln(good.greet("ana"))\n}\n'
    c.notify("textDocument/didOpen", {"textDocument": {"uri": pu, "languageId": "lychee", "version": 1, "text": ptext}})
    diags, _ = c.wait_diags(pu)
    check(diags == [], "a package import has no diagnostics: %s" % [d["message"] for d in diags])
    r = c.request("textDocument/hover", {"textDocument": pdoc, "position": at(ptext, "greet")})
    check(r and "fn greet(name str) str" in r["contents"]["value"], "hover on a function of a package")
    d = c.request("textDocument/definition", {"textDocument": pdoc, "position": at(ptext, "greet")})
    check(d and "good@" in unquote(d["uri"]) and d["uri"].endswith("lib.lych"), "definition in a package opens its file in the cache")
    d = c.request("textDocument/definition", {"textDocument": pdoc, "position": at(ptext, "example.com")})
    check(d and "good@" in unquote(d["uri"]), "definition on a package import opens the package")
    r = c.request("textDocument/hover", {"textDocument": pdoc, "position": at(ptext, "example.com")})
    check(r and "fn greet" in r["contents"]["value"] and "_polite" not in r["contents"]["value"], "hover on a package import lists its public names")
    c.notify("textDocument/didClose", {"textDocument": {"uri": pu}})

    # A project that asks for a newer compiler: said in its lychee.mod, also when nothing imports a package.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = os.path.realpath(tmp)
        mod = os.path.join(tmp, "lychee.mod")
        with open(mod, "w") as f:
            f.write("name x\nversion 0.1.0\nlychee 99.0\n")
        nu = uri(os.path.join(tmp, "main.lych"))
        mod_diags = lambda: next((d for u, d in c.diags.items() if u.endswith("/lychee.mod")), None)
        plain = "fn main() {}\n"
        c.notify("textDocument/didOpen", {"textDocument": {"uri": nu, "languageId": "lychee", "version": 1, "text": plain}})
        c.request("textDocument/documentSymbol", {"textDocument": {"uri": nu}})
        ds = mod_diags() or []
        check(len(ds) == 1 and ds[0]["range"] == {"start": {"line": 2, "character": 0}, "end": {"line": 2, "character": 11}} and "needs lychee 99.0 or newer" in ds[0]["message"] and "lychee upgrade" in ds[0]["message"], "a project for a newer lychee is an error in its lychee.mod: %s" % ds)
        check(c.diags[nu] == [], "and none in the program")
        c.notify("textDocument/didChange", {"textDocument": {"uri": nu, "version": 2}, "contentChanges": [{"text": 'fn f() {}\n\nimport "example.com/a/b" as b\n\nfn main() {}\n'}]})
        c.request("textDocument/documentSymbol", {"textDocument": {"uri": nu}})
        check(any(d["range"]["start"]["line"] == 2 and "lychee.mod:3: this project needs" in d["message"] for d in c.diags[nu]), "an import of a package says it at the import: %s" % c.diags[nu])
        with open(mod, "w") as f:
            f.write("name x\nversion 0.1.0\nlychee 0.10\n")
        c.notify("textDocument/didChange", {"textDocument": {"uri": nu, "version": 3}, "contentChanges": [{"text": plain}]})
        c.request("textDocument/documentSymbol", {"textDocument": {"uri": nu}})
        check(mod_diags() == [], "once lychee.mod is right the error goes")
        with open(mod, "w") as f:
            f.write("name x\nlychee latest\n")
        c.notify("textDocument/didSave", {"textDocument": {"uri": nu}})
        c.request("textDocument/documentSymbol", {"textDocument": {"uri": nu}})
        ds = mod_diags() or []
        check(len(ds) == 1 and ds[0]["range"]["start"] == {"line": 1, "character": 7}, "a word that is no version is marked: %s" % ds)
        mu2 = next(u for u in c.diags if u.endswith("/lychee.mod"))
        with open(mod, "w") as f:
            f.write("name x\n")
        check(c.wait_until(mu2, lambda d: d == []), "a file that is corrected outside of the editor loses its error without an edit")
        with open(mod, "w") as f:
            f.write("name x\nlychee latest\n")
        c.notify("textDocument/didSave", {"textDocument": {"uri": nu}})
        check(c.wait_until(mu2, lambda d: d), "and gets it again")
        os.remove(mod)
        check(c.wait_until(mu2, lambda d: d == []), "a deleted one too")
        with open(mod, "w") as f:
            f.write("name x\nlychee latest\n")
        c.notify("textDocument/didSave", {"textDocument": {"uri": nu}})
        check(c.wait_until(mu2, lambda d: d), "and once more")
        c.notify("textDocument/didClose", {"textDocument": {"uri": nu}})
        c.request("textDocument/documentSymbol", {"textDocument": {"uri": nu}})
        check(mod_diags() == [], "closing the last document of a project takes its errors back")

    # An extern function with `out` shows what a call gives and gets.
    cu = uri(os.path.join(ROOT, "tests", "lsp", "unsaved_c.lych"))
    ctext = 'extern "c.dll" fn pipe(out near int, out far int, size int) i32\n\nfn main() {\n\tr := pipe(5)\n\tprintln(r.near)\n\tprintln(r.)\n}\n'
    c.notify("textDocument/didOpen", {"textDocument": {"uri": cu, "languageId": "lychee", "version": 1, "text": ctext}})
    where = lambda needle, n=0: {"textDocument": {"uri": cu}, "position": at(ctext, needle, n)}
    want = "fn pipe(size int) {result int, near int, far int}"
    check(want in c.request("textDocument/hover", where("pipe(5)"))["contents"]["value"], "hover on an extern function with out")
    check(c.request("textDocument/signatureHelp", where("5)"))["signatures"][0]["label"] == want, "signature help of it")
    check({"result", "near", "far"} <= set(labels(c.request("textDocument/completion", where("r.)", 2)))), "completion of its result")
    c.notify("textDocument/didClose", {"textDocument": {"uri": cu}})

    # Editing an imported file updates the importer.
    lu = uri(lib_path)
    lib = open(lib_path, encoding="utf-8").read().replace("\r\n", "\n")
    c.notify("textDocument/didOpen", {"textDocument": {"uri": lu, "languageId": "lychee", "version": 1, "text": lib.replace("fn double", "fn doubled")}})
    check(c.wait_until(mu, lambda ds: any(d["code"] == "E011" for d in ds)), "an unsaved change in an imported file rechecks the importer")
    c.notify("textDocument/didClose", {"textDocument": {"uri": lu}})
    check(c.wait_until(mu, lambda ds: ds == []), "closing it goes back to the file on disk")

    # Incremental change: `total(items)` becomes `totl(items)`.
    rng = {"start": at(text, "total(items)"), "end": at(text, "total(items)", 5)}
    c.notify("textDocument/didChange", {"textDocument": {"uri": mu, "version": 9}, "contentChanges": [{"range": rng, "text": "totl"}]})
    check(c.wait_until(mu, lambda ds: len(ds) == 1 and ds[0]["code"] == "E011"), "incremental changes are applied")

    # Speed on a large file: the checker written in Lychee, with its imports.
    big_path = os.path.join(ROOT, "compiler", "check", "check.lych")
    big = open(big_path, encoding="utf-8").read().replace("\r\n", "\n")
    bu = uri(big_path)
    c.notify("textDocument/didOpen", {"textDocument": {"uri": bu, "languageId": "lychee", "version": 1, "text": big}})
    diags, _ = c.wait_diags(bu)
    check(diags == [], "compiler/check/check.lych has no diagnostics")
    times = []
    for k in range(10):
        edited = big + "\n// edit %d\n" % k
        c.notify("textDocument/didChange", {"textDocument": {"uri": bu, "version": k + 2}, "contentChanges": [{"text": edited}]})
        _, t = c.wait_diags(bu)
        times.append(t)
    times.sort()
    lines = big.count("\n") + 1
    print("     recheck of compiler/check/check.lych (%d lines, and its imports): median %.1f ms, best %.1f ms" % (lines, times[5] * 1000, times[0] * 1000))
    t0 = time.perf_counter()
    for _ in range(20):
        c.request("textDocument/hover", {"textDocument": {"uri": bu}, "position": at(big, "fn ", 3, 2)})
    print("     hover on it: %.2f ms each" % ((time.perf_counter() - t0) / 20 * 1000))
    check(times[5] < 1.0, "a recheck takes well under a second")

    c.request("shutdown", None)
    c.notify("exit", None)
    code = c.p.wait(timeout=10)
    check(code == 0, "exit after shutdown")

    if failures:
        print("%d failed" % len(failures))
        sys.exit(1)
    print("all passed")


if __name__ == "__main__":
    main()
