"""Builds the program of docs/TUTORIAL.md from the code on the page, step by step, and runs it.

A code block without a mark is Lychee and goes into main.lych: a definition replaces the one
of the same name, as the page tells the reader. A comment before a block marks another kind:

    <!-- file: public/list.js -->   the block is that file
    <!-- run -->                    commands after `$ ` and exactly what they print
    <!-- error -->                  Lychee that must not compile, tried and thrown away
    <!-- output -->                 what `lychee check` says about the block before it

At the end of every step (a `## ` section) the program must compile and its tests pass, and
from step 4 on it is started and visited as the text says. Run from the repository root:

    python tests/tools/check_tutorial.py [--keep DIR]     DIR gets the finished program

Exit status 1 when the page and the program do not agree.
"""
import argparse
import http.cookiejar
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# Servers that a test starts listen on this machine only: on every interface, Windows asks
# its user for permission for each new program.
os.environ["LYCHEE_HOST"] = "127.0.0.1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ws_frames  # noqa: E402  (its raw WebSocket client)

NT = os.name == "nt"
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + (".exe" if NT else ""))
PAGE = os.path.join(ROOT, "docs", "TUTORIAL.md")
count = 0


def fail(where, text):
    print("FAIL %s:%d: %s" % (os.path.relpath(PAGE, ROOT), where, text))
    sys.exit(1)


def expect(where, ok, text):
    global count
    count += 1
    if not ok:
        fail(where, text)


def blocks():
    """(section, line, mark, code) for every fenced block, and (section, line, "end", "")."""
    out = []
    section, start, mark, code = "", 0, "", None
    for i, line in enumerate(open(PAGE, encoding="utf-8").read().split("\n"), 1):
        if code is not None:
            if line.startswith("```"):
                out.append((section, start, mark, "\n".join(code) + "\n"))
                mark, code = "", None
            else:
                code.append(line)
        elif line.startswith("```"):
            start, code = i, []
        elif m := re.match(r"<!-- (.*) -->$", line):
            mark = m.group(1)
        elif line.startswith("## "):
            if section:
                out.append((section, i, "end", ""))
            section = line[3:]
        elif line.strip() and mark:
            fail(i, "the mark <!-- %s --> has no block" % mark)
    out.append((section, i, "end", ""))
    return out


class Program:
    """The top-level items of main.lych in order, by name."""

    def __init__(self, items=()):
        self.items = dict(items)

    def add(self, code, where):
        name, body, lead, quoted = None, [], [], False
        for line in code.split("\n"):
            m = not quoted and re.match(r'(fn|const|struct|enum|test|import|extern)\s+("[^"]*"|\w+)', line)
            if m:
                name = m.group(1) + " " + m.group(2)
                # The std/web of a later step brings what the std/db of an earlier one did.
                body, lead = lead + [line], []
            elif name is None:
                if line.strip() and not line.startswith("//"):
                    fail(where, "code outside of a definition: " + line)
                if line.strip():
                    lead.append(line)
                continue
            else:
                body.append(line)
            quotes = len(re.findall(r'(?<!\\)"', line))
            quoted = quoted != (quotes % 2 == 1)
            one_line = m and m.group(1) in ("import", "const", "extern") and not quoted
            if not quoted and (line == "}" or one_line or (m and line.endswith("}")) or (name.startswith("const") and not m)):
                self.items[name] = "\n".join(body)
                name, body = None, []
        if name:
            fail(where, "%s has no end" % name)

    def text(self):
        # As a person would order it: imports first, main and the tests last.
        place = lambda k: 0 if k.startswith("import") else 2 if k == "fn main" else 3 if k.startswith("test") else 1
        first = [v for k, v in self.items.items() if place(k) == 0]
        rest = [v for n in (1, 2, 3) for k, v in self.items.items() if place(k) == n]
        return "\n".join(first) + ("\n\n" if first else "") + "\n\n".join(rest) + "\n"


def lychee(cwd, *args):
    r = subprocess.run([LYCHEE] + list(args), cwd=cwd, capture_output=True)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8").replace("\r\n", "\n")


# ---- visits ----

class Browser:
    def __init__(self, port):
        self.base = "http://127.0.0.1:%d" % port
        self.jar = http.cookiejar.CookieJar()
        self.o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.page = ""

    def get(self, path, data=None, headers={}):
        try:
            with self.o.open(urllib.request.Request(self.base + path, data, headers), timeout=10) as r:
                self.type = r.headers["Content-Type"]
                body = r.read()
        except urllib.error.HTTPError as e:
            self.type = e.headers["Content-Type"]
            body = e.read()
        if "text" in self.type:
            self.page = body.decode()
        return body

    def token(self, action):
        """The hidden field of the form that goes to this address, as the browser would send it."""
        m = re.search(r'<form[^>]*action="%s"[^>]*>(.*?)</form>' % re.escape(action), self.page, re.S)
        t = m and re.search(r'name="csrf" value="([^"]+)"', m.group(1))
        return t.group(1) if t else ""

    def send(self, path, form=None, **fields):
        fields["csrf"] = self.token(form or path)
        self.get(path, urllib.parse.urlencode(fields).encode())
        return self.page

    def photo(self, id, name, type, data):
        b = b"xBOUNDARYx"
        t = self.token("/photo/%d" % id).encode()
        body = b"--" + b + b'\r\nContent-Disposition: form-data; name="csrf"\r\n\r\n' + t + b"\r\n--" + b
        body += b'\r\nContent-Disposition: form-data; name="photo"; filename="' + name + b'"\r\nContent-Type: ' + type + b"\r\n\r\n" + data + b"\r\n--" + b + b"--\r\n"
        self.get("/photo/%d" % id, body, {"Content-Type": "multipart/form-data; boundary=" + b.decode()})
        return self.page

    def cookies(self):
        return "; ".join("%s=%s" % (c.name, c.value) for c in self.jar)


def visit(step, port, line):
    def check(ok, text):
        expect(line, ok, "step %d: %s" % (step, text))
    a = Browser(port)
    a.get("/")
    if step == 4:
        check("2 x milk" in a.page and "1 x bread" in a.page, "the items of step 3 are on the page")
        check("3 x &lt;b&gt;eggs" in a.send("/add", text="3 <b>eggs"), "a new item, escaped")
        check("What should we buy?" in a.send("/add", text="4"), "the message for an empty item")
        a.get("/")
        check("2 x milk" not in a.send("/bought/1") and "1 x bread" in a.page, "bought items go")
        check("missing or wrong CSRF token" in a.send("/add", "/nowhere", text="x"), "a form without the token")
        return
    check("Password" in a.page and "bread" not in a.page, "the login page for visitors")
    # Everyone of the house: the first step with accounts signs up, the next ones log in.
    way = "/signup" if step == 5 else "/login"
    if step == 5:
        check("eight letters" in a.send("/signup", "/login", name="ann", password="short"), "a short password")
    check("1 x bread" in a.send(way, "/login", name="ann", password="secret123"), "ann logs in")
    b = Browser(port)
    b.get("/")
    if step > 5:
        check("Wrong name or password." in b.send("/login", name="bob", password="secret123"), "a wrong password")
    check("1 x bread" in b.send(way, "/login", name="bob", password="secret456"), "bob logs in")
    item = "%d plums" % step
    if step == 5:
        check("5 x plums <small>(ann)</small>" in a.send("/add", text=item), "who wrote it")
        check("Password" in a.send("/logout", "/nowhere", x="") or "CSRF" in a.page, "log out")
        return
    ws_frames.PORT = port
    check(ws_frames.Conn("/live").status == 200, "no news for visitors")
    live = ws_frames.Conn("/live", {"Cookie": b.cookies()})
    check(live.accepted, "the WebSocket of a user")
    time.sleep(0.2)
    a.send("/add", text=item)
    check(live.frame() == (1, 1, b"changed"), "the news of a new item")
    b.get("/list")
    check("%d x plums" % step in b.page and "<h1>" not in b.page, "the list alone")
    n = int(re.search(r'x plums.*?/bought/(\d+)', b.page[b.page.index("%d x plums" % step):], re.S).group(1))
    if step >= 7:
        jpg = os.urandom(3000000)
        page = b.photo(n, b"../../x.jpg", b"image/jpeg", jpg)
        check('<img src="/photo/%d" alt="plums"' % n in page, "the photo is on the page")
        check(a.get("/photo/%d" % n) == jpg and a.type == "image/jpeg", "the photo itself")
        b.get("/")
        check("That is not a photo." in b.photo(n, b"x.html", b"text/html", b"<script>"), "a page is no photo")
        b.get("/")
        check("request too large" in b.photo(n, b"x.jpg", b"image/jpeg", b"x" * 21000000).lower() or "content too large" in b.page.lower(), "a photo of 21 MB")
        c = Browser(port)
        check(b"Password" in c.get("/photo/%d" % n), "no photos for visitors")
        b.get("/list")
        live.frame()
    check("%d x plums" % step not in b.send("/bought/%d" % n), "bob buys them")
    check(live.frame() == (1, 1, b"changed"), "the news of that")
    check(b"new WebSocket" in a.get("/list.js"), "the script")
    a.get("/")
    check("Password" in a.send("/logout"), "log out")
    check("Password" in a.get("/").decode(), "and stay out")


def serve(step, cwd, line):
    exe = os.path.join(cwd, "step.exe")
    code, out = lychee(cwd, "build", "main.lych", "-o", exe)
    expect(line, code == 0, out)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    flags = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) if NT else {}
    p = subprocess.Popen([exe, str(port)], cwd=cwd, env=dict(os.environ, LYCHEE_HOST="127.0.0.1"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **flags)
    guard = threading.Timer(60, p.kill)
    guard.start()
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), 1).close()
                break
            except OSError:
                time.sleep(0.05)
        visit(step, port, line)
        p.send_signal(signal.CTRL_BREAK_EVENT if NT else signal.SIGINT)
        out = p.communicate(timeout=15)[0].decode().replace("\r\n", "\n")
        expect(line, p.returncode == 0 and out == "open http://localhost:%d\n" % port, "step %d: the server ends with %s: %s" % (step, p.returncode, out))
    finally:
        guard.cancel()
        p.kill()
        p.wait()
        os.remove(exe)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", help="directory for the finished program")
    keep = ap.parse_args().keep
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as cwd:
        prog = Program()
        main_file = os.path.join(cwd, "main.lych")
        said = None

        def save(p):
            with open(main_file, "w", encoding="utf-8", newline="\n") as f:
                f.write(p.text())
        for section, line, mark, code in blocks():
            step = int(section.split(".")[0]) if section[:1].isdigit() else 0
            if mark == "":
                if code.startswith('import "std/web"'):
                    prog.items.pop('import "std/db"', None)
                prog.add(code, line)
                save(prog)
            elif mark.startswith("file: "):
                path = os.path.join(cwd, mark[6:])
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(code)
            elif mark == "error":
                wrong = Program(prog.items)
                wrong.add(code, line)
                save(wrong)
                status, said = lychee(cwd, "check", "main.lych")
                expect(line, status != 0, "this compiles")
                save(prog)
            elif mark == "output":
                expect(line, said is not None and said == code, "the compiler says:\n%s" % said)
                said = None
            elif mark == "run":
                for part in re.split(r"^\$ ", code, flags=re.M)[1:]:
                    command, _, want = part.partition("\n")
                    words = shlex.split(command)
                    expect(line, words[0] == "lychee", "unknown command " + command)
                    status, got = lychee(cwd, *words[1:])
                    if not want:
                        expect(line, status == 0, "`%s` fails:\n%s" % (command, got))
                    else:
                        expect(line, got == want, "`%s` prints:\n%s" % (command, got))
            elif mark == "end":
                if step == 0 or not prog.items:
                    continue
                status, out = lychee(cwd, "check", "main.lych")
                expect(line, status == 0, "step %d does not compile:\n%s" % (step, out))
                status, out = lychee(cwd, "test", "main.lych")
                expect(line, status == 0 and " 0 failed" in out, "the tests of step %d:\n%s" % (step, out))
                if "web_serve(" in prog.text():
                    serve(step, cwd, line)
            else:
                fail(line, "unknown mark <!-- %s -->" % mark)
        if keep:
            shutil.copytree(cwd, keep, dirs_exist_ok=True)
        print("tutorial: %d blocks, %d checks, 0 failed; main.lych has %d lines" % (len([b for b in blocks() if b[2] != "end"]), count, prog.text().count("\n")))


if __name__ == "__main__":
    main()
