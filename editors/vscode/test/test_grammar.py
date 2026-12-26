#!/usr/bin/env python3
"""Checks the Lychee TextMate grammar without VS Code.

1. Every regular expression in the grammar is compiled with Python's `re`.
   Oniguruma constructs that `re` lacks are skipped and listed, not failed.
2. A small TextMate-style tokenizer (begin/end rules, includes, captures)
   runs the grammar over sample lines and checks the scope of chosen tokens.
3. The same tokenizer runs over every .lych file in the repository and checks
   that no line produces an `invalid.illegal` token and that no string or
   block rule is left open at the end of a file.

Usage: python editors/vscode/test/test_grammar.py
Exit status is 0 when all checks pass.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GRAMMAR = os.path.join(HERE, "..", "syntaxes", "lychee.tmLanguage.json")
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))

# Oniguruma features that Python's `re` does not have. A regex that fails to
# compile and uses one of these is skipped; any other failure is an error.
UNSUPPORTED = [
    (r"\G", "\\G anchor"),
    (r"\h", "\\h hex class"),
    (r"\p{", "\\p{...} property"),
    (r"\K", "\\K keep"),
    (r"\R", "\\R linebreak"),
    (r"\X", "\\X grapheme"),
]
POSSESSIVE = re.compile(r"(?<!\\)[*+?}]\+")


def load_grammar():
    with open(GRAMMAR, encoding="utf-8") as f:
        return json.load(f)


def collect_regexes(node, path="$"):
    """Yield (path, key, regex) for every match/begin/end/while string."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("match", "begin", "end", "while") and isinstance(v, str):
                yield (path, k, v)
            else:
                yield from collect_regexes(v, path + "." + k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from collect_regexes(v, "%s[%d]" % (path, i))


def check_compile(grammar):
    ok, skipped, bad = 0, [], []
    for path, key, rx in collect_regexes(grammar["repository"]):
        try:
            re.compile(rx)
            ok += 1
        except re.error as e:
            why = [d for tok, d in UNSUPPORTED if tok in rx]
            if POSSESSIVE.search(rx):
                why.append("possessive quantifier")
            if why:
                skipped.append((path, key, rx, ", ".join(why)))
            else:
                bad.append((path, key, rx, str(e)))
    return ok, skipped, bad


class Tokenizer:
    def __init__(self, grammar):
        self.g = grammar
        self.repo = grammar["repository"]
        self.cache = {}
        self.resolved = {}

    def rx(self, s):
        if s not in self.cache:
            self.cache[s] = re.compile(s)
        return self.cache[s]

    def expand(self, patterns, seen=None):
        out = []
        for p in patterns:
            if "include" in p:
                inc = p["include"]
                if inc == "$self":
                    out += self.expand(self.g["patterns"])
                elif inc.startswith("#"):
                    out += self.expand([self.repo[inc[1:]]])
                else:
                    raise KeyError("unsupported include " + inc)
            elif "match" in p or "begin" in p:
                out.append(p)
            else:
                out += self.expand(p.get("patterns", []))
        return out

    def rules_for(self, rule):
        key = id(rule)
        if key not in self.resolved:
            pats = self.g["patterns"] if rule is None else rule.get("patterns", [])
            self.resolved[key] = self.expand(pats)
        return self.resolved[key]

    @staticmethod
    def names(s):
        return s.split() if s else []

    def tokenize_line(self, line, stack):
        """Returns tokens [(text, [scopes])]. `stack` is a list of rules (begin rules)."""
        tokens = []

        def base(upto=None):
            sc = []
            frames = stack if upto is None else stack[:upto]
            for r in frames:
                sc += self.names(r.get("name")) + self.names(r.get("contentName"))
            return sc

        def emit_plain(text, scopes, split=True):
            parts = re.findall(r"\s+|\w+|[^\w\s]", text) if split else [text]
            for part in parts:
                tokens.append((part, list(scopes)))

        def emit_match(m, rule_name, caps, scopes):
            bounds = {m.start(), m.end()}
            groups = []
            for idx in range(0, (m.re.groups or 0) + 1):
                if idx == 0 and "0" not in caps:
                    continue
                if str(idx) in caps and m.start(idx) != -1 and m.end(idx) > m.start(idx):
                    groups.append((idx, m.start(idx), m.end(idx), caps[str(idx)].get("name")))
                    bounds.add(m.start(idx))
                    bounds.add(m.end(idx))
            pts = sorted(bounds)
            for a, b in zip(pts, pts[1:]):
                sc = list(scopes) + self.names(rule_name)
                for idx, s, e, nm in groups:
                    if s <= a and b <= e:
                        sc += self.names(nm)
                emit_plain(line[a:b], sc, split=False)

        pos = 0
        n = len(line)
        guard = 0
        while pos < n:
            guard += 1
            if guard > 10000:
                raise RuntimeError("tokenizer loop on line: " + line)
            top = stack[-1] if stack else None
            cands = self.rules_for(top)
            best = None
            for i, r in enumerate(cands):
                rxs = r.get("match") or r.get("begin")
                m = self.rx(rxs).search(line, pos)
                if m and (best is None or m.start() < best[0].start()):
                    best = (m, r)
            end_m = self.rx(top["end"]).search(line, pos) if top else None
            if end_m and (best is None or end_m.start() <= best[0].start()):
                if end_m.start() > pos:
                    emit_plain(line[pos:end_m.start()], base())
                emit_match(end_m, top.get("name"), top.get("endCaptures", {}), base(len(stack) - 1))
                pos = end_m.end() if end_m.end() > pos else pos + 1
                stack.pop()
                continue
            if not best:
                emit_plain(line[pos:], base())
                break
            m, r = best
            if m.start() > pos:
                emit_plain(line[pos:m.start()], base())
            if "match" in r:
                emit_match(m, r.get("name"), r.get("captures", {}), base())
            else:
                emit_match(m, r.get("name"), r.get("beginCaptures", {}), base())
                stack.append(r)
            pos = m.end() if m.end() > pos else pos + 1
        return tokens


def scopes_of(tokens, text, nth=0):
    hits = [t for t in tokens if t[0] == text]
    if len(hits) <= nth:
        return None
    return hits[nth][1]


# Each case: source lines, then checks (line index, token text, scope fragment,
# nth occurrence on that line). A scope fragment starting with "!" means the
# token must not carry that fragment.
CASES = [
    ("fallible fn", ["fn parse(line str) !Cmd {"], [
        (0, "fn", "storage.type.function", 0),
        (0, "parse", "entity.name.function", 0),
        (0, "line", "variable.parameter", 0),
        (0, "str", "support.type.builtin", 0),
        (0, "!", "keyword.operator.fallible", 0),
        (0, "Cmd", "entity.name.type", 0),
    ]),
    ("fallible main", ["fn main() ! {"], [
        (0, "main", "entity.name.function", 0),
        (0, "!", "keyword.operator.fallible", 0),
    ]),
    ("optional return", ["fn lookup(items []Item, name str) ?Item {"], [
        (0, "?", "keyword.operator.fallible", 0),
        (0, "Item", "entity.name.type", 0),
        (0, "Item", "entity.name.type", 1),
        (0, "items", "variable.parameter", 0),
    ]),
    ("names that share a type", ["fn area(w, h int, p Item, q str) int {", "struct P { x, y int  a Item, b int }"], [
        (0, "w", "variable.parameter", 0),
        (0, "h", "variable.parameter", 0),
        (0, "Item", "entity.name.type", 0),
        (0, "q", "variable.parameter", 0),
        (1, "x", "variable.other.member", 0),
        (1, "y", "variable.other.member", 0),
        (1, "Item", "entity.name.type", 0),
    ]),
    ("fn value param", ["fn apply(f fn(int) int, n int) int {"], [
        (0, "f", "variable.parameter", 0),
        (0, "fn", "storage.type.function", 1),
        (0, "int", "support.type.builtin", 0),
        (0, "n", "variable.parameter", 0),
    ]),
    ("fallible fn type", ["var g fn(str) !int = parse"], [
        (0, "var", "storage.type.var", 0),
        (0, "g", "variable.other.readwrite", 0),
        (0, "!", "keyword.operator.fallible", 0),
    ]),
    ("struct", ["struct Item {", "\tname str", "\tqty int", "}", "x := 1"], [
        (0, "struct", "storage.type.struct", 0),
        (0, "Item", "entity.name.type.struct", 0),
        (1, "name", "variable.other.member", 0),
        (1, "str", "support.type.builtin", 0),
        (2, "qty", "variable.other.member", 0),
        (3, "}", "punctuation.section.block.end", 0),
        (4, "x", "!meta.struct", 0),
    ]),
    ("struct one line", ["struct Route { path str, handler fn(str) str }"], [
        (0, "path", "variable.other.member", 0),
        (0, "handler", "variable.other.member", 0),
        (0, "fn", "storage.type.function", 0),
    ]),
    ("enum", ["enum Json {", "\tJNull", "\tJList([]Json)", "\tJObj(map[str]Json)", "\tAdd(str, int)", "}"], [
        (0, "enum", "storage.type.enum", 0),
        (1, "JNull", "entity.name.tag.variant", 0),
        (2, "JList", "entity.name.tag.variant", 0),
        (2, "Json", "entity.name.type", 0),
        (3, "map", "support.type.builtin", 0),
        (4, "Add", "entity.name.tag.variant", 0),
        (4, "int", "support.type.builtin", 0),
    ]),
    ("numbers", ["x := 0xFF_AA + 1_000 + 3.14 + 1e9 + 2.5e-1 + 7"], [
        (0, "0xFF_AA", "constant.numeric.hex", 0),
        (0, "1_000", "constant.numeric.integer", 0),
        (0, "3.14", "constant.numeric.float", 0),
        (0, "1e9", "constant.numeric.float", 0),
        (0, "2.5e-1", "constant.numeric.float", 0),
        (0, "7", "constant.numeric.integer", 0),
    ]),
    ("range is not a float", ["for i in 0..n { s[1..] }"], [
        (0, "0", "constant.numeric.integer", 0),
        (0, "..", "keyword.operator.range", 0),
        (0, "..", "keyword.operator.range", 1),
        (0, "for", "keyword.control", 0),
    ]),
    ("string escapes", ['println("a\\n \\t \\" \\\\ \\$ b")'], [
        (0, "println", "support.function.builtin", 0),
        (0, "\\n", "constant.character.escape", 0),
        (0, '\\"', "constant.character.escape", 0),
        (0, "\\\\", "constant.character.escape", 0),
        (0, "\\$", "constant.character.escape", 0),
        (0, "b", "string.quoted.double", 0),
    ]),
    ("bad escape", ['"\\q"'], [(0, "\\q", "invalid.illegal.escape", 0)]),
    ("interpolation", ['"x=${total(items) + 1} and ${k}"'], [
        (0, "${", "punctuation.section.interpolation.begin", 0),
        (0, "total", "entity.name.function.call", 0),
        (0, "1", "constant.numeric.integer", 0),
        (0, "+", "keyword.operator.arithmetic", 0),
        (0, "items", "meta.embedded", 0),
        (0, "k", "meta.embedded", 0),
        (0, "and", "!meta.embedded", 0),
        (0, "}", "punctuation.section.interpolation.end", 1),
    ]),
    ("nested string in interpolation", ['s := "[${join(parts, ",")}] ${f("a ${g}")}" + t'], [
        (0, "join", "support.function.builtin", 0),
        (0, "+", "keyword.operator.arithmetic", 0),
        (0, "t", "!string", 0),
        (0, "g", "meta.embedded", 0),
    ]),
    ("map index and braces in interpolation", ['"${m["a"]} ${ {1} }"'], [
        (0, "m", "meta.embedded", 0),
    ]),
    ("char literals", ["v := 'a' + '\\n' + '\\\\' + '\\'' + '$'"], [
        (0, "a", "constant.character", 0),
        (0, "\\n", "constant.character", 0),
        (0, "\\\\", "constant.character", 0),
        (0, "\\'", "constant.character", 0),
        (0, "$", "constant.character", 0),
    ]),
    ("comment hides a quote", ['x := 1 // say "hi" ${y}'], [
        (0, '// say "hi" ${y}', "comment.line", 0),
        (0, "1", "constant.numeric", 0),
    ]),
    ("error handling", ["v := f()? + g(x) or 0"], [
        (0, "?", "keyword.operator.propagate", 0),
        (0, "or", "keyword.control.error", 0),
        (0, "f", "entity.name.function.call", 0),
        (0, ":=", "keyword.operator.declare", 0),
    ]),
    ("propagate after call", ["server := http_listen(8080)?"], [
        (0, "?", "keyword.operator.propagate", 0),
    ]),
    ("catch binding", ["c := parse(line) catch e {", "\tcontinue", "}"], [
        (0, "catch", "keyword.control.error", 0),
        (0, "e", "variable.other.error", 0),
        (1, "continue", "keyword.control", 0),
    ]),
    ("defer", ["defer close(h)", "errdefer {", "}", "defer := 1"], [
        (0, "defer", "keyword.control", 0),
        (0, "close", "entity.name.function.call", 0),
        (1, "errdefer", "keyword.control", 0),
    ]),
    ("fail", ['fail "bad command: ${line}"'], [
        (0, "fail", "keyword.control.error", 0),
        (0, "line", "meta.embedded", 0),
    ]),
    ("optional var", ["var maybe ?Shape = none"], [
        (0, "maybe", "variable.other.readwrite", 0),
        (0, "?", "storage.modifier.optional", 0),
        (0, "Shape", "entity.name.type", 0),
        (0, "none", "constant.language.none", 0),
    ]),
    ("test block", ['test "apply items" {', "\tassert 1 == 1", "}"], [
        (0, "test", "keyword.other.test", 0),
        (0, "apply items", "entity.name.function.test", 0),
        (1, "assert", "keyword.control", 0),
        (1, "==", "keyword.operator.comparison", 0),
    ]),
    ("import", ['import "std/fs"'], [
        (0, "import", "keyword.control.import", 0),
        (0, "std/fs", "string.quoted.double.module", 0),
    ]),
    ("const", ["const LIMIT = 3"], [
        (0, "const", "storage.type.const", 0),
        (0, "LIMIT", "variable.other.constant", 0),
    ]),
    ("operators", ["a += 1; b = !c && d != e || f >= g << 2"], [
        (0, "+=", "keyword.operator.assignment.compound", 0),
        (0, "=", "keyword.operator.assignment", 0),
        (0, "!", "keyword.operator.logical.not", 0),
        (0, "&&", "keyword.operator.logical", 0),
        (0, "!=", "keyword.operator.comparison", 0),
        (0, "||", "keyword.operator.logical", 0),
        (0, ">=", "keyword.operator.comparison", 0),
        (0, "<<", "keyword.operator.bitwise.shift", 0),
    ]),
    ("struct literal and variant call", ["append(items, Item{name: name, qty: n}); Add(p[1], 2)"], [
        (0, "append", "support.function.builtin", 0),
        (0, "Item", "entity.name.type.struct", 0),
        (0, "name", "variable.other.member", 0),
        (0, "qty", "variable.other.member", 0),
        (0, "Add", "entity.name.tag.variant", 0),
    ]),
    ("match arms", ["match s {", "\tRect(w, _) { return w }", "\telse { }", "}"], [
        (0, "match", "keyword.control", 0),
        (1, "Rect", "entity.name.tag.variant", 0),
        (1, "_", "variable.language.placeholder", 0),
        (2, "else", "keyword.control", 0),
    ]),
    ("properties and calls", ["it.qty += n; r.handler(\"x\"); a.b.c"], [
        (0, "qty", "variable.other.property", 0),
        (0, "handler", "entity.name.function.call", 0),
        (0, "c", "variable.other.property", 0),
    ]),
    ("extern", ['extern "kernel32.dll" fn Sleep(ms int)'], [
        (0, "extern", "storage.type", 0),
        (0, "Sleep", "entity.name.function", 0),
        (0, "ms", "variable.parameter", 0),
        (0, "int", "support.type.builtin", 0),
    ]),
    ("for with index", ["for i, it in items {"], [
        (0, "for", "keyword.control", 0),
        (0, "in", "keyword.control", 0),
    ]),
    ("conversion call vs type", ["x := int(y) + float(z)", "var n int = 3"], [
        (0, "int", "support.function.builtin", 0),
        (0, "float", "support.function.builtin", 0),
        (1, "int", "support.type.builtin", 0),
    ]),
    ("booleans", ["ok := true && !false"], [
        (0, "true", "constant.language.boolean", 0),
        (0, "false", "constant.language.boolean", 0),
    ]),
]


def run_cases(tk):
    failed = 0
    for name, lines, checks in CASES:
        stack = []
        per_line = [tk.tokenize_line(l, stack) for l in lines]
        for (ln, text, frag, nth) in checks:
            sc = scopes_of(per_line[ln], text, nth)
            neg = frag.startswith("!")
            want = frag[1:] if neg else frag
            if sc is None:
                print("FAIL [%s] line %d: token %r (#%d) not found" % (name, ln, text, nth))
                failed += 1
                continue
            has = any(want in s for s in sc)
            if has == neg:
                print("FAIL [%s] line %d: token %r scopes %s, expected %s%s" % (
                    name, ln, text, sc, "no " if neg else "", want))
                failed += 1
    return failed


def run_files(tk):
    failed = 0
    count = 0
    for top in ("examples", "tests", "std"):
        d = os.path.join(REPO_ROOT, top)
        if not os.path.isdir(d):
            continue
        for root, _, files in os.walk(d):
            for fn in sorted(files):
                if not fn.endswith(".lych"):
                    continue
                p = os.path.join(root, fn)
                with open(p, encoding="utf-8") as f:
                    lines = f.read().split("\n")
                stack = []
                count += 1
                for i, l in enumerate(lines, 1):
                    for text, sc in tk.tokenize_line(l, stack):
                        if any("invalid.illegal" in s for s in sc):
                            print("FAIL %s:%d invalid token %r" % (os.path.relpath(p, REPO_ROOT), i, text))
                            failed += 1
                if stack:
                    print("FAIL %s: rule left open at end of file: %s" % (
                        os.path.relpath(p, REPO_ROOT), [r.get("name") for r in stack]))
                    failed += 1
    return count, failed


def main():
    grammar = load_grammar()
    failures = 0

    ok, skipped, bad = check_compile(grammar)
    print("regex compile: %d compiled, %d skipped, %d failed" % (ok, len(skipped), len(bad)))
    for path, key, rx, why in skipped:
        print("  skipped %s (%s): %s" % (path, key, why))
    for path, key, rx, err in bad:
        print("  FAIL %s (%s): %s -> %s" % (path, key, rx, err))
    failures += len(bad)

    tk = Tokenizer(grammar)
    print("sample lines: %d cases" % len(CASES))
    failures += run_cases(tk)

    count, bad_files = run_files(tk)
    print("repository files tokenized: %d, problems: %d" % (count, bad_files))
    failures += bad_files

    print("OK" if failures == 0 else "%d failure(s)" % failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
