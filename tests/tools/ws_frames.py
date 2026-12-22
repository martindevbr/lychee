"""WebSockets and Range requests against raw sockets (Python standard library only).

Builds tests/tools/ws_server.lych, starts it on 127.0.0.1 and sends it what a well-behaved
client never would: unmasked frames, bad opcodes, huge lengths, oversized control frames,
broken UTF-8, fragments in every split, bytes one by one, foreign origins; then clients that
do not read, Range requests over a file, and a stop with connections open (Linux).
Run from the repository root:

    python tests/tools/ws_frames.py                       builds with target/release/lychee
    python tests/tools/ws_frames.py --server PATH         tests a server built before
    python tests/tools/ws_frames.py --tls                 all of it over https

Exit status 1 when a check fails.
"""
import argparse
import base64
import hashlib
import os
import random
import signal
import socket
import struct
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
PORT = 0
failures = 0
checks = 0


def check(name, ok, detail=""):
    global failures, checks
    checks += 1
    if not ok:
        failures += 1
        print("FAIL %s %s" % (name, detail), flush=True)


class Closed(Exception):
    pass


class Conn:
    """A WebSocket client that sends exactly the bytes it is told to."""

    def __init__(self, path="/echo", headers=None, extra=b"", rcvbuf=0):
        self.s = socket.socket()
        if rcvbuf:
            self.s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)
        self.s.settimeout(15)
        self.s.connect(("127.0.0.1", PORT))
        self.s = tls_wrap.wrap(self.s)
        self.buf = b""
        key = base64.b64encode(os.urandom(16)).decode()
        h = {
            "Host": "127.0.0.1:%d" % PORT,
            "Upgrade": "websocket",
            "Connection": "keep-alive, Upgrade",
            "Sec-WebSocket-Key": key,
            "Sec-WebSocket-Version": "13",
        }
        h.update(headers or {})
        req = "GET %s HTTP/1.1\r\n" % path + "".join("%s: %s\r\n" % kv for kv in h.items() if kv[1] is not None) + "\r\n"
        self.s.sendall(req.encode() + extra)
        while b"\r\n\r\n" not in self.buf:
            d = self.s.recv(4096)
            if not d:
                raise Closed("in handshake")
            self.buf += d
        head, self.buf = self.buf.split(b"\r\n\r\n", 1)
        self.head = head.decode()
        self.status = int(self.head.split()[1])
        want = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        self.accepted = "Sec-WebSocket-Accept: " + want in self.head

    def need(self, n):
        while len(self.buf) < n:
            try:
                d = self.s.recv(65536)
            except ConnectionError:
                raise Closed("reset")
            if not d:
                raise Closed("eof")
            self.buf += d

    def frame(self):
        """(fin, opcode, payload) of the next frame."""
        self.need(2)
        b0, n = self.buf[0], self.buf[1]
        at = 2
        if n == 126:
            self.need(4)
            n, at = struct.unpack(">H", self.buf[2:4])[0], 4
        elif n == 127:
            self.need(10)
            n, at = struct.unpack(">Q", self.buf[2:10])[0], 10
        self.need(at + n)
        p = self.buf[at:at + n]
        self.buf = self.buf[at + n:]
        return b0 >> 7, b0 & 15, p

    def close_code(self):
        """The code of the close frame that comes next, skipping messages; then the end."""
        while True:
            fin, op, p = self.frame()
            if op == 8:
                break
        code = struct.unpack(">H", p[:2])[0] if len(p) >= 2 else 0
        try:
            self.need(1)
            return "data after close"
        except Closed as e:
            return code if str(e) == "eof" else "reset after %d" % code

    def send(self, data):
        self.s.sendall(data)

    def text(self, t):
        self.send(frame(1, t.encode()))


def frame(op, payload=b"", fin=1, mask=True, rsv=0, form=None, length=None):
    """A frame; form forces the 7, 16 or 64 bit length, length lies about it."""
    n = len(payload) if length is None else length
    b = bytes([fin << 7 | rsv << 4 | op])
    bit = 128 if mask else 0
    form = form or (7 if n < 126 else 16 if n < 65536 else 64)
    if form == 7:
        b += bytes([bit | n])
    elif form == 16:
        b += bytes([bit | 126]) + struct.pack(">H", n)
    else:
        b += bytes([bit | 127]) + struct.pack(">Q", n)
    if not mask:
        return b + payload
    key = os.urandom(4)
    pad = (key * (len(payload) // 4 + 1))[:len(payload)]
    return b + key + (int.from_bytes(payload, "big") ^ int.from_bytes(pad, "big")).to_bytes(len(payload), "big")


def refused(name, data, code, path="/echo"):
    c = Conn(path)
    try:
        c.send(data)
        got = c.close_code()
    except (Closed, socket.timeout) as e:
        got = repr(e)
    check(name, got == code, "wanted %s, got %s" % (code, got))
    c.s.close()


def handshakes():
    c = Conn()
    check("handshake", c.status == 101 and c.accepted, c.head)
    check("no body headers in the 101", "content-length" not in c.head.lower())
    c.s.close()
    for name, h, status in [
        ("no upgrade", {"Upgrade": None}, 426),
        ("other upgrade", {"Upgrade": "h2c"}, 426),
        ("no connection token", {"Connection": "keep-alive"}, 426),
        ("old version", {"Sec-WebSocket-Version": "8"}, 426),
        ("no key", {"Sec-WebSocket-Key": None}, 400),
        ("short key", {"Sec-WebSocket-Key": "YWJj"}, 400),
        ("key not base64", {"Sec-WebSocket-Key": "!" * 24}, 400),
        ("foreign origin", {"Origin": "https://evil.example"}, 403),
        ("null origin", {"Origin": "null"}, 403),
        ("host as a prefix", {"Origin": "http://127.0.0.1:%d.evil.example" % PORT}, 403),
        ("other port", {"Origin": "http://127.0.0.1:1"}, 403),
        ("own origin", {"Origin": "http://127.0.0.1:%d" % PORT}, 101),
        ("upper case tokens", {"Upgrade": "WebSocket", "Connection": "UPGRADE"}, 101),
    ]:
        c = Conn(headers=h)
        check("handshake: " + name, c.status == status, c.head)
        c.s.close()
    # The first frame in the same packet as the request.
    c = Conn(extra=frame(1, b"early"))
    check("frame with the handshake", c.frame() == (1, 1, b"early"))
    c.s.close()


def messages():
    c = Conn("/big")
    for n in [0, 1, 7, 8, 125, 126, 127, 65535, 65536, 70001, 3000000]:
        data = os.urandom(n)
        c.send(frame(2, data))
        check("binary %d" % n, c.frame() == (1, 2, data))
    s = "aé€😀" * 5000
    c.text(s)
    check("text", c.frame() == (1, 1, s.encode()))
    c.send(frame(1, b"one") + frame(1, b"two") + frame(9, b"p") + frame(1, b"three"))
    got = [c.frame() for _ in range(4)]
    # The pong may overtake a message.
    check("several in one packet", (1, 10, b"p") in got and [p for _, op, p in got if op == 1] == [b"one", b"two", b"three"], got)
    c.send(frame(10, b"unasked"))
    c.send(frame(9, b"x" * 125))
    check("ping of 125 bytes", c.frame() == (1, 10, b"x" * 125))
    c.send(frame(8, struct.pack(">H", 3001) + "até".encode()))
    t = time.time()
    check("close is answered with its code", c.close_code() == 3001)
    check("and at once", time.time() - t < 1)

    # Fragments: every kind of split, control frames between them.
    c = Conn()
    c.send(frame(1, b"ab", fin=0) + frame(9, b"mid") + frame(0, b"", fin=0) + frame(0, b"cd"))
    check("ping inside a message", c.frame() == (1, 10, b"mid"))
    check("fragments", c.frame() == (1, 1, b"abcd"))
    s = "x😀é" * 50
    raw = s.encode()
    out = b"".join(frame(0 if i else 1, raw[i:i + 1], fin=i == len(raw) - 1) for i in range(len(raw)))
    c.send(out)
    check("a character cut by fragments", c.frame() == (1, 1, raw))
    for b in frame(1, b"slow bytes", form=7):
        c.send(bytes([b]))
        time.sleep(0.002)
    check("one byte at a time", c.frame() == (1, 1, b"slow bytes"))
    rnd = random.Random(5)
    for k in range(60):
        data = bytes(rnd.randrange(256) for _ in range(rnd.choice([3, 200, 9000, 70000])))
        cuts = sorted(rnd.randrange(len(data) + 1) for _ in range(rnd.randrange(5)))
        parts = [data[a:b] for a, b in zip([0] + cuts, cuts + [len(data)])]
        wire = b"".join(frame(0 if i else 2, p, fin=i == len(parts) - 1) for i, p in enumerate(parts))
        while wire:
            n = rnd.choice([1, 5, 1000, 50000])
            c.send(wire[:n])
            wire = wire[n:]
        if c.frame() != (1, 2, data):
            check("random split %d" % k, False)
            break
    c.send(frame(8))
    check("close without a code", c.close_code() == 1000)


def attacks():
    refused("unmasked", frame(1, b"hi", mask=False), 1002)
    for bit in (1, 2, 4):
        refused("reserved bit %d" % bit, frame(1, b"hi", rsv=bit), 1002)
    for op in (3, 4, 5, 6, 7, 11, 12, 13, 14, 15):
        refused("opcode %d" % op, frame(op, b""), 1002)
    refused("ping of 126 bytes", frame(9, b"x" * 126), 1002)
    refused("fragmented ping", frame(9, b"x", fin=0), 1002)
    refused("continuation of nothing", frame(0, b"x"), 1002)
    refused("message inside a message", frame(1, b"a", fin=0) + frame(1, b"b"), 1002)
    refused("length in 16 bits for 5 bytes", frame(1, b"hello", form=16), 1002)
    refused("length in 64 bits for 200 bytes", frame(1, b"h" * 200, form=64), 1002)
    refused("length with the top bit", frame(1, b"", form=64, length=1 << 63), 1002)
    refused("length of 2^64-1", frame(2, b"", form=64, length=(1 << 64) - 1), 1002)
    refused("length of 2^62", frame(2, b"x" * 10, form=64, length=1 << 62), 1009)
    refused("one byte too many", frame(2, b"x" * 100001), 1009)
    refused("too much in fragments", frame(2, b"x" * 60000, fin=0) + frame(0, b"x" * 60000), 1009)
    for name, bad in [
        ("lone continuation", b"\x80"), ("overlong slash", b"\xc0\xaf"), ("overlong 3", b"\xe0\x80\xaf"), ("overlong 4", b"\xf0\x80\x80\xaf"),
        ("surrogate", b"\xed\xa0\x80"), ("above 10FFFF", b"\xf4\x90\x80\x80"), ("cut character", b"abc\xe2\x82"), ("fe", b"\xfe"),
        ("bad after ASCII", b"a" * 64 + b"\xff"),
    ]:
        refused("utf-8: " + name, frame(1, bad), 1007)
    refused("close with 1 byte", frame(8, b"\x03"), 1002)
    for code in (0, 999, 1004, 1005, 1006, 1015, 2999, 5000, 65535):
        refused("close code %d" % code, frame(8, struct.pack(">H", code)), 1002)
    refused("close reason not UTF-8", frame(8, b"\x03\xe8\xff"), 1007)
    refused("runtime error in the handler", frame(1, b"xyz"), 1011, "/crash")
    refused("error in the handler", b"", 1011, "/bad")
    # Random bytes must never take the server down.
    rnd = random.Random(9)
    for k in range(200):
        c = Conn()
        try:
            c.send(bytes(rnd.randrange(256) for _ in range(rnd.randrange(1, 60))))
        except OSError:
            pass
        c.s.close()
    c = Conn()
    c.text("still here")
    check("alive after random input", c.frame() == (1, 1, b"still here"))
    c.s.close()


def handlers():
    c = Conn("/idle")
    check("ws.timeout", c.frame() == (1, 1, b"none: websocket: no message"))
    c.need(2)
    fin, op, p = c.frame()
    check("ws_close", op == 8 and p == struct.pack(">H", 4001) + b"enough", p)
    c.send(frame(8, p))
    try:
        c.need(1)
        check("end after ws_close", False)
    except Closed as e:
        check("end after ws_close", str(e) == "eof", str(e))
    # A handler that only sends still answers pings and notices the close.
    c = Conn("/tick")
    c.frame()
    c.send(frame(9, b"hey"))
    seen = [c.frame()[1] for _ in range(6)]
    check("ping to a handler that only sends", 10 in seen, seen)
    c.send(frame(8, struct.pack(">H", 1000)))
    check("close to a handler that only sends", c.close_code() == 1000)

    cs = [Conn("/chat?name=n%d" % i) for i in range(20)]
    until(lambda: get("/count")[1] == b"20")
    # Everyone gets the same messages in the same order.
    ts = [threading.Thread(target=lambda c=c, i=i: [c.text("%d-%d" % (i, k)) for k in range(50)]) for i, c in enumerate(cs)]
    [t.start() for t in ts]
    got = [[c.frame()[2] for _ in range(1000)] for c in cs]
    [t.join() for t in ts]
    check("chat: all messages", len(set(got[0])) == 1000)
    check("chat: one order for all", all(g == got[0] for g in got))
    for c in cs[1:]:
        c.s.close()
    until(lambda: get("/count")[1] == b"1")
    check("chat: who left is out", get("/count")[1] == b"1", get("/count"))
    # A member that does not read is dropped and does not hold up the others.
    slow = Conn("/chat?name=slow", rcvbuf=4096)
    cs[0].s.settimeout(15)
    big = "y" * 90000
    t = time.time()
    for k in range(200):
        cs[0].text(big)
        cs[0].frame()
    check("chat: a slow member does not hold up the others", time.time() - t < 10, time.time() - t)
    until(lambda: get("/count")[1] == b"1")
    check("chat: the slow member is dropped", get("/count")[1] == b"1", get("/count"))
    slow.s.close()
    cs[0].s.close()
    # 200 MB to a client that reads: the handler waits for it instead of filling memory.
    c = Conn("/flood")
    n = 0
    try:
        while True:
            fin, op, p = c.frame()
            if op == 8:
                break
            n += len(p)
    except Closed:
        pass
    check("200 MB of messages", n == 200000000, n)
    check("ws_accept without its answer", get("/drop") [1] == b"changed my mind")


def until(f):
    for _ in range(100):
        if f():
            return
        time.sleep(0.05)


def get(path, headers="", method="GET", sock=None):
    s = sock or tls_wrap.wrap(socket.create_connection(("127.0.0.1", PORT), 15))
    s.sendall(("%s %s HTTP/1.1\r\nHost: x\r\n%s\r\n" % (method, path, headers)).encode())
    r = answer(s, method)
    if not sock:
        s.close()
    return r


def answer(s, method="GET"):
    f = s.makefile("rb")
    status = int(f.readline().split()[1])
    h = {}
    while True:
        line = f.readline().decode().strip()
        if not line:
            break
        k, v = line.split(": ", 1)
        h[k.lower()] = v
    body = b"" if method == "HEAD" else f.read(int(h.get("content-length", 0)))
    return status, body, h


def files(pub):
    # std/web knows that the site is on https.
    check("HSTS over https only", ("strict-transport-security" in get("/hello")[2]) == (tls_wrap.CONTEXT is not None))
    big = os.urandom(1 << 20) * 5 + b"tail"
    size = len(big)
    with open(os.path.join(pub, "big.bin"), "wb") as f:
        f.write(big)
    with open(os.path.join(pub, "a.txt"), "wb") as f:
        f.write(b"0123456789")
    open(os.path.join(pub, "empty.txt"), "wb").close()
    st, body, h = get("/big.bin")
    check("whole file", st == 200 and body == big and h["accept-ranges"] == "bytes")
    etag, modified = h["etag"], h["last-modified"]
    st, body, h = get("/big.bin", method="HEAD")
    check("HEAD", st == 200 and int(h["content-length"]) == size)
    for spec, a, b in [
        ("bytes=0-0", 0, 1), ("bytes=5-9", 5, 10), ("bytes=1000000-", 1000000, size), ("bytes=-4", size - 4, size),
        ("bytes=-99999999999999999999999", 0, size), ("bytes=3-99999999999999999999999", 3, size), ("Bytes=0-131056", 0, 131057),
        ("bytes=%d-" % (size - 1), size - 1, size), ("bytes=0-40000", 0, 40001),
    ]:
        st, body, h = get("/big.bin", "Range: %s\r\n" % spec)
        ok = st == 206 and body == big[a:b] and h["content-range"] == "bytes %d-%d/%d" % (a, b - 1, size)
        check("range " + spec, ok, (st, len(body), h.get("content-range")))
    for spec in ["bytes=%d-" % size, "bytes=99999999999999999999999-", "bytes=-0"]:
        st, body, h = get("/big.bin", "Range: %s\r\n" % spec)
        check("range " + spec, st == 416 and body == b"" and h["content-range"] == "bytes */%d" % size, (st, h))
    st, body, h = get("/empty.txt", "Range: bytes=0-\r\n")
    check("range of an empty file", st == 416)
    check("empty file", get("/empty.txt")[:2] == (200, b""))
    for spec in ["bytes=9-5", "bytes=-", "bytes=a-b", "bytes=1-2,5-6", "lines=1-2", "bytes=--5", "bytes=+1-5", "5-9"]:
        st, body, h = get("/a.txt", "Range: %s\r\n" % spec)
        check("range ignored: " + spec, st == 200 and body == b"0123456789", st)
    for v, want in [(etag, 206), (modified, 206), ('"other"', 200), ("W/" + etag, 200), ("Sun, 06 Nov 1994 08:49:37 GMT", 200)]:
        st, body, h = get("/big.bin", "Range: bytes=0-9\r\nIf-Range: %s\r\n" % v)
        check("if-range " + v, st == want and len(body) == (10 if want == 206 else size), st)
    check("304 before range", get("/big.bin", "Range: bytes=0-9\r\nIf-None-Match: %s\r\n" % etag)[0] == 304)
    st, body, h = get("/file", "Range: bytes=7-8\r\n")
    check("web_file range", st == 206 and body == big[7:9] and "etag" in h)
    st, body, h = get("/raw", "Range: bytes=2-3\r\n")
    check("Response file", st == 206 and body == b"23" and h["content-type"] == "text/plain; charset=utf-8", h)
    check("Response file missing", get("/gone")[0] == 404)
    # Keep-alive and pipelining across files sent in pieces.
    s = tls_wrap.wrap(socket.create_connection(("127.0.0.1", PORT), 15))
    one = b"GET /big.bin HTTP/1.1\r\nHost: x\r\n\r\n"
    s.sendall(one + b"GET /hello HTTP/1.1\r\nHost: x\r\n\r\n" + one + b"HEAD /big.bin HTTP/1.1\r\nHost: x\r\n\r\nGET /a.txt HTTP/1.1\r\nHost: x\r\n\r\n")
    f = s.makefile("rb")
    out = []
    for m in ("GET", "GET", "GET", "HEAD", "GET"):
        n = 0
        while True:
            line = f.readline()
            if line.lower().startswith(b"content-length:"):
                n = int(line.split(b":")[1])
            if line == b"\r\n":
                break
        out.append(f.read(n) if m == "GET" else b"")
    check("pipelined", out == [big, b"hi", big, b"", b"0123456789"], [len(x) for x in out])
    s.close()
    # Clients that take a little and stay do not stop the others.
    stuck = []
    for _ in range(30):
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        s.connect(("127.0.0.1", PORT))
        s = tls_wrap.wrap(s)
        s.sendall(one)
        stuck.append(s)
    t = time.time()
    check("others while clients are stuck", get("/hello")[1] == b"hi" and get("/big.bin")[1] == big and time.time() - t < 5, time.time() - t)
    [s.close() for s in stuck]


def stop(proc):
    c = Conn("/chat")
    c.text("x")
    c.frame()
    t = time.time()
    proc.send_signal(signal.SIGTERM)
    check("stop: close frame", c.close_code() == 1001)
    out = proc.communicate(timeout=15)[0]
    check("stop: http_serve returns", b"bye" in out and proc.returncode == 0, (out, proc.returncode))
    check("stop: soon", time.time() - t < 5, time.time() - t)


def main():
    global PORT
    p = argparse.ArgumentParser()
    p.add_argument("--server")
    p.add_argument("--tls", action="store_true")
    a = p.parse_args()
    exe = ".exe" if os.name == "nt" else ""
    with tempfile.TemporaryDirectory() as tmp:
        server = a.server and os.path.abspath(a.server)
        if not server:
            server = os.path.join(tmp, "server" + exe)
            lychee = os.path.join(ROOT, "target", "release", "lychee" + exe)
            subprocess.run([lychee, "build", os.path.join(ROOT, "tests", "tools", "ws_server.lych"), "-o", server], check=True, stdout=subprocess.DEVNULL)
        extra = tls_wrap.use_tls(tmp) if a.tls else {}
        pub = os.path.join(tmp, "pub")
        os.mkdir(pub)
        for mode in ([], ["one"]):
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                PORT = s.getsockname()[1]
            err = open(os.path.join(tmp, "err"), "w+b")
            proc = subprocess.Popen([server, str(PORT)] + mode, cwd=tmp, env=dict(os.environ, LYCHEE_HOST="127.0.0.1", **extra), stdout=subprocess.PIPE, stderr=err)
            try:
                time.sleep(0.5)
                for part in (handshakes, messages, attacks, handlers, lambda: files(pub)):
                    part()
                check("server alive", proc.poll() is None, proc.returncode)
                if os.name != "nt":
                    stop(proc)
            finally:
                proc.kill()
                proc.wait()
            err.seek(0)
            log = err.read().decode("utf-8", "replace")
            check("handler error in the log", "websocket: /bad: oh no" in log, log[:500])
            check("handler trap in the log", "websocket: /crash: trap: index" in log and "ws_server.lych" in log, log[:500])
            check("nothing else in the log", log.count("websocket: ") == 2, log[:800])
            err.close()
    print("%d checks, %d failed" % (checks, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
