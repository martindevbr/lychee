"""Talks to `lychee mcp` as a client does.

    python tests/mcp/test_mcp.py [path of lychee]
"""
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")


class Client:
    def __init__(self, cwd):
        self.p = subprocess.Popen([LYCHEE, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=cwd)
        self.n = 0

    def raw(self, line):
        self.p.stdin.write(line.encode() + b"\n")
        self.p.stdin.flush()

    def read(self):
        return json.loads(self.p.stdout.readline())

    def ask(self, method, **params):
        self.n += 1
        self.raw(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}))
        a = self.read()
        assert a["jsonrpc"] == "2.0" and a["id"] == self.n, a
        return a

    def tool(self, name, **args):
        r = self.ask("tools/call", name=name, arguments=args)["result"]
        assert [c["type"] for c in r["content"]] == ["text"]
        return r["content"][0]["text"], r["isError"]


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        c = Client(d)
        r = c.ask("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "test", "version": "1"})["result"]
        assert r["protocolVersion"] == "2025-06-18" and "tools" in r["capabilities"] and "spec" in r["instructions"]
        assert c.ask("initialize", protocolVersion="1999-01-01")["result"]["protocolVersion"] == "2025-11-25"
        c.raw(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        assert c.ask("ping")["result"] == {}
        tools = c.ask("tools/list")["result"]["tools"]
        assert [t["name"] for t in tools] == ["spec", "context", "edit", "test", "run"]
        assert all(t["inputSchema"]["type"] == "object" for t in tools)

        s, bad = c.tool("spec")
        assert not bad and "fn main()" in s and len(s) < 20000
        assert "http_serve" not in s and "http_serve" in c.tool("spec", topic="http")[0]
        assert len(c.tool("spec", topic="full")[0]) > 3 * len(s)
        assert c.tool("spec", topic="nothing")[1]
        assert "json_encode" in c.tool("summary", module="std/json")[0] or "json" in c.tool("summary", module="std/json")[0]
        assert c.tool("summary", module="std/nothing")[1]
        s, bad = c.tool("summary", names="sort_by, len")
        assert not bad and "fn sort_by[T, K]" in s and "fn len(" in s and "// " in s and "fn sort(" not in s, s
        assert c.tool("summary", names="nothing_like_it")[1] and c.tool("summary", module="std/time", names="Date")[0].count("fn ") == 0

        hello = 'fn main() {\n\tprintln("olá", args(), read_line() or "end")\n}\n'
        assert c.tool("check", source=hello) == ("ok", False)
        s, bad = c.tool("run", source=hello, args=["a b", "ç"], stdin="line\n")
        assert (s, bad) == ('olá ["a b", "ç"] line', False), s
        # Names and arguments beyond ASCII, and quotes, arrive as they were sent.
        words = ["ç", 'say "hi"', "end\\", "a b\\", "", "日本", 'x\\"y', "a\\\\b"]
        s, bad = c.tool("run", source='import "std/fs"\nimport "std/json"\nfn main() ! {\n\twrite_file("ação.txt", "é")?\n\tassert has(list_dir(".")?, "ação.txt")\n\tprintln(json_encode(args()))\n}\n', args=words)
        assert not bad and json.loads(s) == words, s
        assert open(os.path.join(d, "ação.txt"), encoding="utf-8").read() == "é"
        assert c.tool("run", source="fn main() { }") == ("no output, exit code 0", False)
        s, bad = c.tool("run", source="fn main() {\n\txs := [1]\n\tprintln(xs[len(xs)])\n}")
        assert bad and "index out of bounds" in s and "exit code 2" in s, s
        s, bad = c.tool("test", source='fn two() int { return 2 }\ntest "a" { assert two() == 2 }\ntest "b" { assert two() == 3 }\n')
        assert bad and "1 passed, 1 failed" in s, s
        two = 'fn two(n int) int {\n\tif n > 5 {\n\t\treturn 9\n\t}\n\treturn 2\n}\ntest "a" { assert two(1) == 2 }\ntest "b" { assert two(1) == 3 }\n'
        s, bad = c.tool("test", source=two, only="A", coverage=True)
        assert not bad and "tests: 1 passed, 0 failed" in s and "two 3" in s, s
        # A directory is a package, in every tool that takes a file.
        os.mkdir(os.path.join(d, "stock"))
        for n, text in [("a.lych", "// Doubles.\nfn twice(n int) int { return n * 2 }\n"), ("b.lych", "fn four() int { return twice(2) }\n"), ("a_test.lych", 'test "four" { assert four() == 4 }\n')]:
            with open(os.path.join(d, "stock", n), "w", encoding="utf-8") as f:
                f.write(text)
        s, bad = c.tool("test", file="stock", only="four", coverage=True)
        assert not bad and "every line ran" in s, s
        s, bad = c.tool("summary", module="stock", names="twice")
        assert not bad and "// Doubles." in s and "four" not in s, s
        s, bad = c.tool("test", source=two, only="zz")
        assert bad and 'no test has "zz"' in s and '"a", "b"' in s, s

        # An endless program ends at its limit, and its output is cut in the middle.
        t = time.time()
        s, bad = c.tool("run", source='fn main() {\n\tprintln("start")\n\twhile true { println("again and again") }\n}', timeout=1)
        assert bad and s.startswith("start") and "bytes left out" in s and "stopped after 1 seconds" in s and len(s) < 9000, s[-300:]
        assert time.time() - t < 8

        # Errors come with their fix, and the mechanical ones can be applied.
        path = os.path.join(d, "bad.lych")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write('fn half(n int) !int {\n\tif n % 2 == 1 { fail "odd é" }\n\treturn n / 2\n}\n\nfn main() ! {\n\tcount := 4\n\tx := half(count)\n\ty := half(cout)?\n\tprintln("é", cuont, x, y)\n}\n')
        s, bad = c.tool("check", file="bad.lych")
        assert bad and "fix:" in s and s.count("\n") >= 1, s
        s, bad = c.tool("check", file="bad.lych", fix=True)
        text = open(path, encoding="utf-8").read()
        assert (not bad) and "ok, after" in s, (s, text)
        assert "half(count)?" in text and "cout" not in text and "cuont" not in text, text
        assert c.tool("check", file="bad.lych") == ("ok", False)
        s, bad = c.tool("check", file="missing.lych")
        assert bad and "cannot read" in s, s

        # A change by name: what it needs, all or nothing, with the tests.
        os.mkdir(os.path.join(d, "shop"))
        with open(os.path.join(d, "shop", "fee.lych"), "w", encoding="utf-8", newline="\n") as f:
            f.write('fn late_fee(n int) int { return n * 2 }\n\ntest "late é" { assert late_fee(2) == 4 }\n')
        s, bad = c.tool("context", names='late_fee, "late é"', tokens=500)
        assert not bad and "fn late_fee(n int) int { return n * 2 }" in s and "test \"late é\"" in s, s
        assert "fn sort_by" in c.tool("context", names="sort_by")[0] and "json_encode" in c.tool("context", names="std/json")[0]
        s, bad = c.tool("context", names="late_fe")
        assert bad and "did you mean late_fee?" in s, s
        s, bad = c.tool("edit", edits="fn late_fee(n int) int { return n * 3 }\n", test=True)
        assert bad and "FAIL late é" in s and "exit code" not in s, s
        s, bad = c.tool("edit", edits='@"late é"\n-test "late é" { assert late_fee(2) == 4 }\n+test "late é" { assert late_fee(2) == 6 }\n', test=True)
        assert (s, bad) == ("ok\ntests: 1 passed, 0 failed", False), s
        s, bad = c.tool("edit", edits="fn late_fee(n int) int { return n }\n@delete nothing\n")
        assert bad and s.startswith("nothing written") and "n * 3" in open(os.path.join(d, "shop", "fee.lych"), encoding="utf-8").read(), s

        # Wrong requests get an error, and the server goes on.
        assert c.ask("tools/call", name="nothing", arguments={})["error"]["code"] == -32602
        assert c.ask("tools/call", name="check", arguments={})["error"]["code"] == -32602
        assert c.ask("tools/call", name="check", arguments={"file": "a", "source": "b"})["error"]["code"] == -32602
        assert c.ask("resources/list")["error"]["code"] == -32601
        c.raw("this is not json")
        assert c.read()["error"]["code"] == -32700
        c.raw(json.dumps([{"jsonrpc": "2.0", "id": "x", "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/cancelled"}]))
        assert c.read() == [{"jsonrpc": "2.0", "id": "x", "result": {}}]
        assert c.ask("ping")["result"] == {}

        c.p.stdin.close()
        assert c.p.wait(10) == 0
        left = [n for n in os.listdir(tempfile.gettempdir()) if n.startswith(f"lychee-mcp-{c.p.pid}-")]
        assert not left, left
    print("mcp: all passed")


main()
