"""Uploads to files and the limits of http_serve, from raw sockets (Python standard library).

Builds tests/tools/upload_server.lych, starts it on 127.0.0.1 and checks: uploads whole and in
random pieces against their bytes, sizes refused before the body, Expect: 100-continue, that
no temporary file is left when the handler ends or fails, the client goes away or the server
stops, too many connections, clients that send too slowly or never read, and what a wave of
connections leaves behind. Run from the repository root:

    python tests/tools/http_limits.py                  about 20 seconds
    python tests/tools/http_limits.py --slow           also the limits that take 30 seconds
    python tests/tools/http_limits.py --server PATH    tests a server built before
    python tests/tools/http_limits.py --tls            all of it over https

Exit status 1 when a check fails.
"""
import argparse
import os
import random
import signal
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

import tls_wrap

# Servers that a test starts listen on this machine only: on every interface, Windows asks
# its user for permission for each new program.
os.environ["LYCHEE_HOST"] = "127.0.0.1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NT = os.name == "nt"
PORT = 0
CWD = ""
EXTRA = {}
failures = 0
checks = 0


def check(name, ok, detail=""):
    global failures, checks
    checks += 1
    if not ok:
        failures += 1
        print("FAIL %s %s" % (name, detail), flush=True)


def connect():
    s = socket.create_connection(("127.0.0.1", PORT), 15)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return tls_wrap.wrap(s)


def answer(f):
    line = f.readline()
    if not line:
        return 0, b"", {}
    status = int(line.split()[1])
    h = {}
    while True:
        line = f.readline().decode().strip()
        if not line:
            break
        k, v = line.split(": ", 1)
        h[k.lower()] = v
    return status, f.read(int(h.get("content-length", 0))), h


def head(method, path, length, ctype="", extra=""):
    t = "Content-Type: %s\r\n" % ctype if ctype else ""
    n = "" if length is None else "Content-Length: %d\r\n" % length
    return ("%s %s HTTP/1.1\r\nHost: x\r\n%s%s%s\r\n" % (method, path, t, n, extra)).encode()


def ask(method, path, body=b"", ctype="", extra="", pieces=None):
    try:
        s = connect()
    except OSError as e:
        return -1, repr(e).encode(), {}
    f = s.makefile("rb")
    data = head(method, path, len(body), ctype, extra) + body
    try:
        while data:
            n = pieces() if pieces else len(data)
            s.sendall(data[:n])
            data = data[n:]
        return answer(f)
    except OSError as e:
        return -1, repr(e).encode(), {}
    finally:
        s.close()


B = "----b0undary"
MULTI = 'multipart/form-data; boundary="%s"' % B


def part(field, data, name=None, ctype=None):
    h = 'Content-Disposition: form-data; name="%s"' % field
    if name is not None:
        h += '; filename="%s"' % name
    if ctype:
        h += "\r\nContent-Type: " + ctype
    return b"--" + B.encode() + b"\r\n" + h.encode() + b"\r\n\r\n" + data + b"\r\n"


def form(*parts):
    return b"".join(parts) + b"--" + B.encode() + b"--\r\n"


def temps():
    d = os.path.join(CWD, ".uploads")
    return os.listdir(d) if os.path.isdir(d) else []


def kept(name):
    with open(os.path.join(CWD, "kept", name), "rb") as f:
        return f.read()


def until(f, secs=5):
    end = time.time() + secs
    while time.time() < end:
        if f():
            return True
        time.sleep(0.02)
    return False


def clean(name):
    check("no files left: " + name, until(lambda: not temps()), temps())


def uploads(one):
    a = os.urandom(3000000)
    body = form(part("title", b"My photo"), part("f", a, "../../etc/a.png", "image/png"), part("g", b"", "empty.txt"), part("none", b"", ""))
    st, out, h = ask("POST", "/up?keep=1", body, MULTI)
    want = "title=My photo|f:a.png:image/png:3000000:True|g:empty.txt:application/octet-stream:0:True".replace("True", "true")
    check("upload", st == 200 and out.decode() == want, (st, out[:200]))
    check("upload: the bytes", kept("f") == a and kept("g") == b"")
    clean("handler that keeps them")
    st, out, h = ask("POST", "/up", body, MULTI)
    check("upload not kept", st == 200 and out.decode() == want, (st, out[:200]))
    clean("handler that does not keep them")
    # The boundary, whole or in part, and line breaks everywhere, in pieces of every size.
    rnd = random.Random(3)
    d = b"\r\n--" + B.encode()
    for k in range(120):
        data = b"".join(rnd.choice([d[:rnd.randrange(len(d))], b"\r\n", b"\r", b"--", os.urandom(rnd.choice([1, 50, 40000]))]) for _ in range(rnd.randrange(12)))
        if d in b"\r\n" + data:
            continue
        pre = rnd.choice([b"", b"preamble\r\n"])
        sizes = rnd.choice([[1, 2, 3], [100, 5000], [131056, 65536], [1000000]])
        body = pre + form(part("f", data, "x"), part("title", b"t")) + rnd.choice([b"", b"epilogue"])
        if len(body) > 20000 and sizes[0] == 1:
            sizes = [7000]
        st, out, h = ask("POST", "/up?keep=1", body, MULTI, pieces=lambda: rnd.choice(sizes))
        if st != 200 or kept("f") != data or b"title=t" not in out:
            check("random upload %d" % k, False, (st, out[:200], len(data), sizes))
            break
    clean("random uploads")
    # A raw body, and bodies that stay in memory on the same path.
    st, out, h = ask("PUT", "/raw", a, "video/mp4")
    check("raw body", st == 200 and out == b"3000000 video/mp4 true" and kept("raw") == a, (st, out))
    check("raw body without a type", ask("PUT", "/raw", b"abc")[1] == b"3  true")
    check("JSON stays in memory", ask("POST", "/raw", b'{"a":1}', "application/json; charset=utf-8")[1] == b"body 7")
    clean("raw bodies")
    # An answer that is the uploaded file itself.
    st, out, h = ask("POST", "/up/back", form(part("f", a, "x")), MULTI)
    check("upload sent back", st == 200 and out == a, st)
    clean("upload sent back")
    if not one:
        # With web_serve a runtime error ends the program: its state may be half changed.
        st, out, h = ask("POST", "/up/crash", form(part("f", a, "x")), MULTI)
        check("handler fails", st == 500, st)
        clean("handler that fails")
    # Broken forms.
    whole = form(part("f", b"x" * 100, "x"))
    for name, bad, status in [
        ("cut short", whole[:-30], 400), ("no parts", b"--" + B.encode() + b"--\r\n", 400), ("no boundary", b"x" * 500, 400),
        ("junk after the boundary", b"--" + B.encode() + b"junk" + b"x" * 90, 400), ("no name", whole.replace(b'name="f"; ', b""), 400),
        ("endless headers", b"--" + B.encode() + b"\r\n" + b"A: b\r\n" * 3000, 400), ("huge text field", form(part("title", b"x" * 1100000)), 413),
        ("too many parts", form(*[part("a", b"")] * 1001), 400),
    ]:
        st, out, h = ask("POST", "/up", bad, MULTI)
        check("form: " + name, st == status, (st, out[:100]))
    check("form: boundary missing", ask("POST", "/up", whole, "multipart/form-data")[0] == 400)
    clean("broken forms")
    # Two requests in one packet, the first an upload.
    s = connect()
    f = s.makefile("rb")
    s.sendall(head("POST", "/up", len(whole), MULTI) + whole + head("GET", "/x", None))
    check("upload, then another request", answer(f)[0] == 200 and answer(f)[1] == b"hi")
    s.close()
    # The browser's names never reach the disk.
    for name in ["../../x", "C:\\\\x\\\\y", "a\x00b", "nul", ".htaccess"]:
        ask("POST", "/up?keep=1", form(part("f", b"1", name)), MULTI)
    check("names are not paths", sorted(os.listdir(CWD)) in ([".uploads", "err", "kept"], [".uploads", "kept"]), os.listdir(CWD))


def going_away():
    big = 50000000
    # A client that goes away in the middle, politely or not.
    for reset in (False, True):
        s = connect()
        s.sendall(head("POST", "/up", big, MULTI) + part("a", b"1" * 1000, "a") + part("f", b"x" * 300000, "x")[:-2])
        check("on its way to a file", until(lambda: len(temps()) == 2), temps())
        if reset:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\1\0\0\0" if NT else b"\1\0\0\0\0\0\0\0")
        s.close()
        clean("client went away")
    # And while the handler runs.
    s = connect()
    body = form(part("f", b"x" * 1000, "x"))
    s.sendall(head("POST", "/up/slow", len(body), MULTI) + body)
    time.sleep(0.2)
    s.close()
    clean("client went away during the handler")
    # A static path cannot reach them.
    s = connect()
    s.sendall(head("POST", "/up", big, MULTI) + part("f", b"x" * 1000, "x")[:-2])
    until(temps)
    check("not served", ask("GET", "/.uploads/" + temps()[0])[1] == b"hi")
    s.close()
    clean("end")


def junk():
    """The whole boundary with something else behind it, by chance or not, is a boundary."""
    got = ask("POST", "/up", b"--" + B.encode() + b'\r\nContent-Disposition: form-data; name="f"; filename="x"\r\n\r\nabc\r\n--' + B.encode() + b"junk" * 50, MULTI)
    check("a 400 says why", got[0] == 400 and got[1] == b"bad request: bad multipart boundary line\n", got)


def limits():
    # Too large is said before the body is sent, and arrives although the body follows.
    for path, ctype, n, status in [("/up", MULTI, 2000 * 1048576 + 1, 413), ("/up/small", MULTI, 5001, 413), ("/up/small/x", "a/b", 5001, 413), ("/len", "a/b", 16777217, 413), ("/raw", "text/plain", 16777217, 413), ("/upper", "a/b", 16777217, 413)]:
        s = connect()
        s.sendall(head("POST", path, n, ctype))
        st, out, h = answer(s.makefile("rb"))
        check("413 before the body " + path, st == 413 and h["connection"] == "close", st)
        s.close()
    st, out, h = ask("POST", "/len", b"x" * 17000000, "a/b")
    check("413 with the body on its way", st == 413, (st, out))
    check("16 MB are fine", ask("POST", "/raw", b"x" * 16777216, "text/plain")[1] == b"body 16777216")
    # Expect: 100-continue.
    s = connect()
    f = s.makefile("rb")
    body = form(part("f", b"abc", "x"))
    s.sendall(head("POST", "/up", len(body), MULTI, "Expect: 100-continue\r\n"))
    check("100 Continue", f.readline() == b"HTTP/1.1 100 Continue\r\n" and f.readline() == b"\r\n")
    s.sendall(body)
    check("after 100 Continue", answer(f)[0] == 200)
    s.sendall(head("POST", "/x", 3, "a/b", "Expect: 100-Continue\r\n"))
    check("100 Continue in memory", f.readline() == b"HTTP/1.1 100 Continue\r\n" and f.readline() == b"\r\n")
    s.sendall(b"abc")
    check("after it", answer(f)[0] == 200)
    s.sendall(head("POST", "/up", 1 << 40, MULTI, "Expect: 100-continue\r\n"))
    check("413 instead of 100", answer(f)[0] == 413)
    s.close()
    for name, req, status in [
        ("chunked", b"POST /up HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n", 411),
        ("negative length", head("POST", "/x", -5), 400),
        ("length with a sign", b"POST /x HTTP/1.1\r\nContent-Length: +5\r\n\r\n", 400),
        ("no number", b"POST /x HTTP/1.1\r\nContent-Length: 1x\r\n\r\n", 400),
        ("two lengths", b"POST /x HTTP/1.1\r\nContent-Length: 1\r\nContent-Length: 2\r\n\r\n", 400),
        # Lines that another program on the way may read in another way.
        ("space before the colon", b"POST /x HTTP/1.1\r\nContent-Length : 5\r\n\r\nhello", 400),
        ("a line that begins with a space", b"GET /x HTTP/1.1\r\nA: b\r\n c: d\r\n\r\n", 400),
        ("a line without a colon", b"GET /x HTTP/1.1\r\nhello\r\n\r\n", 400),
        ("a line without a name", b"GET /x HTTP/1.1\r\n: x\r\n\r\n", 400),
        ("a line feed alone", b"GET /x HTTP/1.1\r\nA: b\nTransfer-Encoding: chunked\r\n\r\n", 400),
        ("a carriage return alone", b"GET /x HTTP/1.1\r\nA: b\rTransfer-Encoding: chunked\r\n\r\n", 400),
        ("a zero byte", b"GET /x HTTP/1.1\r\nA: b\x00\r\n\r\n", 400),
        ("a control character in the path", b"GET /x\x1b[2J HTTP/1.1\r\n\r\n", 400),
        ("no method", b" /x HTTP/1.1\r\n\r\n", 400),
        ("no path", b"GET\r\n\r\n", 400),
        ("120 headers", head("GET", "/", None, "", "A: b\r\n" * 120), 431),
        ("70 KB of headers", head("GET", "/", None, "", "A: %s\r\n" % ("b" * 70000)), 431),
    ]:
        s = connect()
        s.sendall(req)
        check("refused: " + name, answer(s.makefile("rb"))[0] == status)
        s.close()


def rss(p):
    """Memory of the process in MB: (now, highest)."""
    if NT:
        import ctypes

        class C(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_uint32), ("pf", ctypes.c_uint32)] + [(n, ctypes.c_size_t) for n in "peak ws a b c d commit peakcommit".split()]
        c = C()
        c.cb = ctypes.sizeof(c)
        ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(p._handle)), ctypes.byref(c), c.cb)
        return c.commit / 2 ** 20, c.peakcommit / 2 ** 20
    t = open("/proc/%d/status" % p.pid).read()
    return tuple(int(t.split(k)[1].split()[0]) / 1024 for k in ("VmRSS:", "VmHWM:"))


def cpu(p):
    if NT:
        import ctypes
        v = [ctypes.c_uint64() for _ in range(4)]
        ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(int(p._handle)), *map(ctypes.byref, v))
        return (v[2].value + v[3].value) / 1e7
    a = open("/proc/%d/stat" % p.pid).read().rsplit(")", 1)[1].split()
    return (int(a[11]) + int(a[12])) / 100


def memory(p, mb, many):
    before = rss(p)[0]
    # Never the last letter of the boundary behind the others: random bytes had it one time in 256,
    # and then it is a boundary with junk behind it, which gets a 400.
    piece = b"\r\n--" + B.encode()[:-1] + b"Y" + os.urandom((1 << 20) - 16)
    tail = b"\r\n--" + B.encode() + b"--\r\n"
    first = part("f", b"", "big")[:-2]
    res = []

    def one():
        s = connect()
        s.settimeout(120)
        s.sendall(head("POST", "/up", len(first) + mb * len(piece) + len(tail), MULTI) + first)
        for _ in range(mb):
            s.sendall(piece)
        s.sendall(tail)
        res.append(answer(s.makefile("rb"))[1].decode())
        s.close()
    t = time.time()
    ts = [threading.Thread(target=one) for _ in range(many)]
    [x.start() for x in ts]
    [x.join() for x in ts]
    dt = time.time() - t
    peak = rss(p)[1]
    check("%d uploads of %d MB" % (many, mb), res == ["title=|f:big:application/octet-stream:%d:true" % (mb * len(piece))] * many, res)
    check("memory of large uploads", peak - before < 40, "%.1f MB before, %.1f at most" % (before, peak))
    print("%d uploads of %d MB at once: %.0f MB/s, memory %.1f MB before, %.1f at most" % (many, mb, many * mb / dt, before, peak), flush=True)
    clean("large uploads")


def no_reading(p):
    """Requests without end from a client that takes no answer."""
    before = rss(p)[1]
    s = connect()
    s.settimeout(3)
    one = head("GET", "/big", None) * 200
    try:
        for _ in range(3000):
            s.sendall(one)
    except OSError:
        pass
    after = rss(p)[1]
    check("a client that never reads", after - before < 60, "%.0f MB more" % (after - before))
    s.close()


def announced(p):
    """Lengths announced and not sent cost nothing."""
    before = rss(p)[0]
    cs = []
    for _ in range(40):
        s = connect()
        s.sendall(head("POST", "/len", 16777216, "a/b") + b"x")
        cs.append(s)
    time.sleep(0.5)
    after = rss(p)[0]
    check("bodies announced and not sent", after - before < 100, "%.0f MB more" % (after - before))
    [s.close() for s in cs]


def too_slow():
    got = []

    def drip(first, byte):
        s = connect()
        s.settimeout(60)
        s.sendall(first)
        t = time.time()
        try:
            while time.time() - t < 50:
                s.settimeout(1)
                try:
                    d = s.recv(100)
                    got.append((d[:12], time.time() - t))
                    return
                except socket.timeout:
                    s.sendall(byte)
        except OSError as e:
            got.append((e, time.time() - t))
        finally:
            s.close()
    ts = [threading.Thread(target=drip, args=a) for a in [
        (b"GET / HTTP/1.1\r\nA: ", b"x"),
        (head("POST", "/len", 1000000, "a/b"), b"x"),
        (head("POST", "/up", 1000000, MULTI) + part("f", b"", "x")[:-2], b"x" * 100),
    ]]
    [t.start() for t in ts]
    # At 5,000 bytes a second an upload may take as long as it needs.
    s = connect()
    s.settimeout(60)
    f = s.makefile("rb")
    data = b"x" * 5000 * 40
    body = form(part("f", data, "x"))
    s.sendall(head("POST", "/up", len(body), MULTI))
    for i in range(0, len(body), 5000):
        s.sendall(body[i:i + 5000])
        time.sleep(1)
    check("slow but steady", answer(f)[0] == 200)
    [t.join() for t in ts]
    check("a byte a second", len(got) == 3 and all(d == b"HTTP/1.1 408" and 29 < t < 48 for d, t in got), got)
    s.close()
    clean("slow uploads")


def crowded(p):
    """A server with http_max_conns(50)."""
    cs = [connect() for _ in range(49)]
    ws = connect()
    ws.sendall(b"GET /ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n")
    check("WebSocket", b" 101 " in ws.recv(4096))
    for s in cs:
        s.sendall(head("GET", "/", None))
    check("50 connections are served", all(answer(s.makefile("rb"))[0] == 200 for s in cs))
    st, out, h = ask("GET", "/")
    # Over https the connection only closes: the answer would cost a handshake.
    check("51 is refused with 503", st == -1 if EXTRA else st == 503 and h.get("retry-after") == "5", (st, out))
    # Refused ones do not take the place of others for long, however many come.
    more = []
    for _ in range(400):
        try:
            more.append(connect())
        except OSError:
            if not EXTRA:
                break
    cs[0].sendall(head("GET", "/", None))
    check("the first ones are still served", answer(cs[0].makefile("rb"))[0] == 200)
    [s.close() for s in more]
    ws.close()
    check("a WebSocket that ends makes room", until(lambda: ask("GET", "/")[0] == 200), ask("GET", "/")[0])
    [s.close() for s in cs]
    check("room again", until(lambda: ask("GET", "/")[0] == 200))
    # The places come back: many short connections, some refused.
    for _ in range(300):
        ask("GET", "/")
    cs = [connect() for _ in range(50)]
    for s in cs:
        s.sendall(head("GET", "/", None))
    check("50 again", until(lambda: True) and [answer(s.makefile("rb"))[0] for s in cs].count(200) >= 49)
    [s.close() for s in cs]


def greedy(p):
    """A server with http_max_conns(50) for which only 127.0.0.1 is private: another address
    gets 12 places."""
    def hold(ip, n):
        cs = []
        for _ in range(n):
            s = socket.create_connection(("127.0.0.1", PORT), timeout=10, source_address=(ip, 0))
            s.sendall(head("GET", "/", None))
            cs.append(s)
        return cs

    def served(cs):
        got = 0
        for s in cs:
            try:
                got += s.recv(4096).startswith(b"HTTP/1.1 200")
            except OSError:
                pass
        return got

    a = hold("127.0.0.7", 30)
    check("one address gets a quarter of the places", served(a) == 12)
    b = hold("127.0.0.8", 5)
    check("another address is served", served(b) == 5)
    c = hold("127.0.0.1", 20)
    check("a proxy is not counted", served(c) == 20)
    [s.close() for s in a]
    n = []

    def again():
        d = hold("127.0.0.7", 12)
        n.append(served(d))
        [s.close() for s in d]
        return n[-1] == 12
    check("the places come back", until(again), n)
    # A WebSocket keeps its place, and gives it back.
    ws = socket.create_connection(("127.0.0.1", PORT), timeout=10, source_address=("127.0.0.9", 0))
    ws.sendall(b"GET /ws HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n")
    check("WebSocket", b" 101 " in ws.recv(4096))
    e = hold("127.0.0.9", 14)
    check("a WebSocket counts", served(e) == 11)
    [s.close() for s in e + [ws]]

    def all_again():
        d = hold("127.0.0.9", 12)
        ok = served(d) == 12
        [s.close() for s in d]
        return ok
    check("and gives its place back", until(all_again))
    [s.close() for s in b + c]


def lost():
    """How the system itself carries connections now: 300 to a listener of this program, one after
    the other, each accepted at once. A slow one is a packet that was lost and sent again."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen(50)
        slow, t0 = 0, time.time()
        for n in range(300):
            t = time.time()
            try:
                c = socket.create_connection(s.getsockname(), 5)
                s.accept()[0].close()
                c.close()
            except OSError:
                pass
            slow += time.time() - t > 0.25
            if time.time() - t0 > 20:
                break
    return slow, "of %d connections without the server %d were slow" % (n + 1, slow)


def wave(p, again=2):
    """What a thousand connections leave behind. Promised is that each is answered; how soon also
    depends on the system, so the time is printed and has a wide limit. When the system loses
    connections, it is tried again: Windows refuses one that finds no room with a server, so one that
    nobody answers was lost on the way, and others without the server are measured as well."""
    before = rss(p)[0]
    cs, where, done = [], "connecting", 0
    t0 = t1 = t2 = time.time()
    try:
        for _ in range(1000):
            s = socket.create_connection(("127.0.0.1", PORT), 60)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            cs.append(tls_wrap.wrap(s))
        t1, where = time.time(), "sending"
        for s in cs:
            s.sendall(head("GET", "/", None))
        where = "waiting for answers"
        for s in cs:
            if answer(s.makefile("rb"))[0] != 200:
                break
            done += 1
        t2 = time.time()
        check("1000 connections", done == 1000, "%d answered with 200" % done)
        print("1000 connections: open in %.1f s, answered in %.1f s more" % (t1 - t0, t2 - t1), flush=True)
    except OSError as e:
        after = time.time() - t0
        slow, without = lost()
        what = "%r after %.1f s while %s: %d were open, %d answered; %s" % (e, after, where, len(cs), done, without)
        if again and (slow or (where == "connecting" and getattr(e, "winerror", 0) == 10060)):
            print("tried again, the system loses connections: 1000 connections: " + what, flush=True)
            [s.close() for s in cs]
            time.sleep(5)
            return wave(p, again - 1)
        check("1000 connections", False, what)
    [s.close() for s in cs]
    ok = until(lambda: rss(p)[0] - before < 150)
    check("memory after a wave of connections", ok, "%.0f MB before, %.0f after" % (before, rss(p)[0]))
    ask("GET", "/")


def few_files(server):
    """Linux: a server with few descriptors neither spins nor stops answering."""
    global PORT
    p = start(server, "0", before=["bash", "-c", 'ulimit -Hn 100; ulimit -Sn 100; exec "$@"', "x"])
    cs = []
    for _ in range(200):
        cs.append(connect())
    t, c = time.time(), cpu(p)
    time.sleep(2)
    check("no descriptors left: no busy loop", (cpu(p) - c) / (time.time() - t) < 0.3, (cpu(p) - c) / 2)
    [s.close() for s in cs]
    check("and it answers again", until(lambda: ask("GET", "/")[0] == 200))
    p.kill()
    p.wait()


def stop(p):
    s = connect()
    s.sendall(head("POST", "/up", 50000000, MULTI) + part("f", b"x" * 300000, "x")[:-2])
    check("upload under way", until(temps))
    t = time.time()
    p.send_signal(signal.CTRL_BREAK_EVENT if NT else signal.SIGTERM)
    out = p.communicate(timeout=15)[0]
    check("stop", b"bye" in out and p.returncode == 0 and time.time() - t < 5, (out, p.returncode, time.time() - t))
    clean("server stopped")


def start(server, conns, *mode, before=[]):
    global PORT
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        PORT = s.getsockname()[1]
    flags = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) if NT else {}
    p = subprocess.Popen(before + [server, str(PORT), conns] + list(mode), cwd=CWD, env=dict(os.environ, LYCHEE_HOST="127.0.0.1", **EXTRA), stdout=subprocess.PIPE, stderr=open(os.path.join(CWD, "err"), "ab"), **flags)
    time.sleep(0.5)
    return p


def main():
    global CWD, EXTRA
    a = argparse.ArgumentParser()
    a.add_argument("--server")
    a.add_argument("--slow", action="store_true")
    a.add_argument("--tls", action="store_true")
    a.add_argument("--mb", type=int, default=100)
    a = a.parse_args()
    exe = ".exe" if NT else ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        server = a.server and os.path.abspath(a.server)
        if not server:
            server = os.path.join(tmp, "server" + exe)
            lychee = os.path.join(ROOT, "target", "release", "lychee" + exe)
            subprocess.run([lychee, "build", os.path.join(ROOT, "tests", "tools", "upload_server.lych"), "-o", server], check=True, stdout=subprocess.DEVNULL)
        CWD = os.path.join(tmp, "run")
        if a.tls:
            EXTRA = tls_wrap.use_tls(tmp)
        # Left by a process that is gone, and one that belongs to a living process.
        os.makedirs(os.path.join(CWD, ".uploads"))
        old = os.path.join(CWD, ".uploads", "999999999-00.part")
        mine = os.path.join(CWD, ".uploads", "%d-00.part" % os.getpid())
        for f in (old, mine):
            open(f, "w").close()
        for mode in ([], ["one"]):
            p = start(server, "0", *mode)
            try:
                if not mode:
                    check("files of a killed server are deleted", not os.path.exists(old) and os.path.exists(mine), temps())
                    os.remove(mine)
                uploads(mode)
                going_away()
                junk()
                limits()
                announced(p)
                memory(p, a.mb, 4)
                no_reading(p)
                if not mode:
                    wave(p)
                    if a.slow:
                        too_slow()
                check("server alive", p.poll() is None, p.returncode)
                stop(p)
            finally:
                p.kill()
                p.wait()
        p = start(server, "50")
        try:
            crowded(p)
            check("crowded server alive", p.poll() is None, p.returncode)
        finally:
            p.kill()
            p.wait()
        if not a.server and not a.tls:
            # The clients here have addresses of this machine: a copy of std/ that takes them for others.
            shutil.copytree(os.path.join(ROOT, "std"), os.path.join(tmp, "std"))
            f = os.path.join(tmp, "std", "http.lych")
            text = open(f, encoding="utf-8").read()
            assert 'starts_with(ip, "127.")' in text
            with open(f, "w", encoding="utf-8", newline="\n") as out:
                out.write(text.replace('starts_with(ip, "127.")', 'ip == "127.0.0.1"'))
            other = os.path.join(tmp, "greedy" + exe)
            subprocess.run([lychee, "build", os.path.join(ROOT, "tests", "tools", "upload_server.lych"), "-o", other], check=True, stdout=subprocess.DEVNULL, env=dict(os.environ, LYCHEE_STD=os.path.join(tmp, "std")))
            p = start(other, "50")
            try:
                greedy(p)
                check("greedy server alive", p.poll() is None, p.returncode)
            finally:
                p.kill()
                p.wait()
        if not NT:
            few_files(server)
        log = open(os.path.join(CWD, "err"), encoding="utf-8", errors="replace").read()
        check("only the failure that was asked for in the log", log.count("http_serve:") == log.count("/up/crash: trap: division by zero") == 1, log[:1500])
    print("%d checks, %d failed" % (checks, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
