"""std/net, wss:// and http_stream against Python's sockets and `openssl s_server`.

    python tests/tools/net_check.py                     about a minute
    python tests/tools/net_check.py --client PATH       tests/tools/net_client.lych built before
    python tests/tools/net_check.py --check             the client in the interpreter that looks up
                                                        every access to memory; Linux
    python tests/tools/net_check.py --only cut,tls      some of the parts

100 MB in both directions, connections that end at every byte (plain, and inside a TLS
handshake), servers that send or take a byte now and then, certificates that are wrong in one
thing each, WebSockets over TLS with a server of our own that sends what no usual one does, and
UDP. The certificates and that server come from minitls.py. Exit status 1 when a check fails.
"""
import argparse
import base64
import hashlib
import os
import random
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import minitls as M  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
CLIENT, ENV, TMP = [], {}, ""
SLOW = 1
checks = failures = 0


def check(what, ok, more=""):
    global checks, failures
    checks += 1
    if not ok:
        failures += 1
        print("FAIL %s: %s" % (what, str(more)[:600]), flush=True)


def say(*words, timeout=120):
    """The lines that the client prints for its words, without the times, and the times."""
    p = subprocess.run(CLIENT + [str(w) for w in words], cwd=TMP, env=ENV, capture_output=True, timeout=timeout)
    out = p.stdout.decode("utf-8", "replace").splitlines()
    if p.returncode or p.stderr:
        return ["exit %d %s" % (p.returncode, p.stderr.decode("utf-8", "replace"))], [0]
    lines = [x.rsplit(" @", 1) for x in out]
    return [x[0] for x in lines], [int(x[1]) if len(x) == 2 else 0 for x in lines]


class Listener:
    """Runs serve(connection, number of the connection) for each connection, one by one."""

    def __init__(self, serve, context=None):
        self.s = socket.socket()
        self.s.bind(("127.0.0.1", 0))
        self.s.listen(64)
        self.port = self.s.getsockname()[1]
        self.serve, self.context = serve, context
        self.errors = []
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        i = 0
        while True:
            try:
                c = self.s.accept()[0]
            except OSError:
                return
            c.settimeout(60)
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            try:
                if self.context:
                    c = self.context.wrap_socket(c, server_side=True)
                self.serve(c, i)
            except Exception as e:
                self.errors.append(repr(e))
            finally:
                c.close()
            i += 1

    def close(self):
        self.s.close()


def digest(data):
    return "%d %s" % (len(data), hashlib.sha256(data).hexdigest()[:16])


def take(c, n):
    out = bytearray()
    while len(out) < n:
        b = c.recv(min(n - len(out), 1 << 20))
        if not b:
            break
        out += b
    return bytes(out)


# ---- certificates ----

ROOT_KEY, MID_KEY, LEAF_KEY, OTHER_KEY = (M.EcKey(x) for x in ("root", "mid", "leaf", "other"))
CA = [M.basic(), M.usage(0x06)]
ROOT_NAME, MID_NAME = M.name("Net Root"), M.name("Net Intermediate")


def leaf(host="localhost", signer=ROOT_KEY, issuer=ROOT_NAME, **kw):
    exts = [M.basic(False), M.usage(0x80), M.ext_usage(M.SERVER_AUTH), M.san(host)]
    return M.cert(M.name(host), issuer, LEAF_KEY, signer, exts, **kw)


def key_pem(key):
    der = M.seq(M.integer(1), M.tlv(4, key.d.to_bytes(32, "big")), M.tlv(0xA0, M.oid("1.2.840.10045.3.1.7")))
    return "-----BEGIN EC PRIVATE KEY-----\n%s\n-----END EC PRIVATE KEY-----\n" % base64.encodebytes(der).decode().strip()


def write(name, text):
    path = os.path.join(TMP, name)
    with open(path, "w", newline="\n") as f:
        f.write(text)
    return path


def certificates():
    root = M.cert(ROOT_NAME, ROOT_NAME, ROOT_KEY, ROOT_KEY, CA)
    other = M.cert(M.name("Other Root"), M.name("Other Root"), OTHER_KEY, OTHER_KEY, CA)
    mid = M.cert(MID_NAME, ROOT_NAME, MID_KEY, ROOT_KEY, CA)
    write("root.pem", M.pem(root))
    write("other.pem", M.pem(other))
    write("key.pem", key_pem(LEAF_KEY))
    write("good.pem", M.pem(leaf()))
    write("chain.pem", M.pem(leaf(signer=MID_KEY, issuer=MID_NAME)) + M.pem(mid))
    write("nomid.pem", M.pem(leaf(signer=MID_KEY, issuer=MID_NAME)))
    write("name.pem", M.pem(leaf("elsewhere.example")))
    write("expired.pem", M.pem(leaf(nb=M.NOW - 90 * M.DAY, na=M.NOW - M.DAY)))
    write("early.pem", M.pem(leaf(nb=M.NOW + M.DAY, na=M.NOW + 90 * M.DAY)))
    write("foreign.pem", M.pem(leaf(signer=OTHER_KEY, issuer=M.name("Other Root"))))
    # The right issuer by name, but signed by somebody else.
    write("forged.pem", M.pem(leaf(signer=OTHER_KEY)))


def context(cert="good.pem", cipher=None):
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain(os.path.join(TMP, cert), os.path.join(TMP, "key.pem"))
    if cipher:
        # TLS 1.2, which Linux speaks with servers that know no better.
        c.maximum_version = ssl.TLSVersion.TLSv1_2
        c.set_ciphers(cipher)
    return c


CIPHERS12 = ["ECDHE-ECDSA-AES128-GCM-SHA256", "ECDHE-ECDSA-AES256-GCM-SHA384", "ECDHE-ECDSA-CHACHA20-POLY1305"]


# ---- the parts ----


def big():
    n = 100 * 1024 * 1024
    data = random.Random(5).randbytes(1 << 20) * 100
    want = digest(b"0123456789abcdef" * (n // 16))
    for tls in (False, True):
        got = []

        def serve(c, i):
            if i % 2 == 0:
                c.sendall(data)
                if i == 0:
                    c.recv(1)
            else:
                got.append(digest(take(c, n)))
                c.sendall(b"thanks\n")
                if tls:
                    c.unwrap()
        s = Listener(serve, context() if tls else None)
        start = ["trust", "localhost", "root.pem", "limit", 60000, "connect", "localhost", s.port] + (["tls", "localhost"] if tls else [])
        skip = 4 if tls else 3
        out, ms = say(*start, "read", n, "write", "x")
        name = "TLS" if tls else "TCP"
        check(name + ": 100 MB in", out[skip:] == ["read " + digest(data), "write"], out)
        t_in = ms[skip]
        out, ms = say(*start, "fill", n, "line", "all")
        check(name + ": 100 MB out", out[skip:] == ["fill", "line thanks", "all " + digest(b"")] and got == [want], (out, got, s.errors))
        out2, ms2 = say(*start, "all")
        # Python ends without the last word of TLS here, which must show.
        end = "error: the TLS connection to localhost broke off: cut without a word, or damaged" if tls else "all " + digest(data)
        check(name + ": an end after 100 MB", out2[-1] == end, out2)
        print("%s, 100 MB: %d ms in, %d ms out" % (name, t_in, ms[skip] + ms[skip + 1]))
        s.close()


def served():
    """Lychee as the server, Python as the client."""
    p = subprocess.Popen(CLIENT + ["limit", "20000", "serve"], cwd=TMP, env=ENV, stdout=subprocess.PIPE)
    p.stdout.readline()
    port = int(p.stdout.readline().split()[1])
    n = 100 * 1024 * 1024 // SLOW
    data = random.Random(6).randbytes(1 << 20) * (n >> 20)
    c = socket.create_connection(("127.0.0.1", port), 30)
    t = time.time()
    threading.Thread(target=lambda: c.sendall(data), daemon=True).start()
    check("an echo of 100 MB", digest(take(c, n)) == digest(data))
    print("TCP echo, %d MB: %d ms" % (n >> 20, (time.time() - t) * 1000))
    c.close()
    # Clients that go away at once, or with a reset, do not end the server.
    for k in range(60):
        c = socket.create_connection(("127.0.0.1", port), 30)
        if k % 3:
            c.sendall(b"x" * (k * 1000))
        if k % 2:
            c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if os.name == "nt" else "ii", 1, 0))
        c.close()
    c = socket.create_connection(("127.0.0.1", port), 30)
    c.sendall(b"stop")
    check("the server is alive after them", c.recv(1) == b"" and p.wait(30) == 0, p.returncode)


def cut():
    """The other side ends, or resets, after every number of bytes."""
    text = b"a line\r\n" + struct.pack(">I", 10) + b"0123456789"
    for reset in (False, True):
        def serve(c, i):
            c.sendall(text[:i])
            if reset:
                time.sleep(0.01)
                c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if os.name == "nt" else "ii", 1, 0))
        s = Listener(serve)
        out, _ = say("times", len(text) + 1, "connect", "127.0.0.1", s.port, "frame")
        frames = out[1::2]
        whole = "frame a line 0123456789"
        ok = len(frames) == len(text) + 1 and all(f.startswith("error: connection ") for f in frames[:-1])
        check("ends at every byte" + " (reset)" * reset, ok and (frames[-1] == whole or reset), frames)
        s.close()


class Cutter:
    """Between the client and a server: gives the i-th connection only its first i * step bytes."""

    def __init__(self, port, step):
        def serve(c, i):
            up = socket.create_connection(("127.0.0.1", port), 20)
            up.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            left = i * step
            self.sent = 0

            def forth():
                try:
                    while True:
                        b = c.recv(65536)
                        if not b:
                            break
                        up.sendall(b)
                except OSError:
                    pass
            t = threading.Thread(target=forth, daemon=True)
            t.start()
            while left > 0:
                b = up.recv(min(left, 65536))
                if not b:
                    break
                c.sendall(b)
                left -= len(b)
                self.sent += len(b)
            # Whether nothing was held back: the server closed, or it has no more to say.
            whole = left > 0
            if not whole:
                up.settimeout(0.5)
                try:
                    whole = not up.recv(1)
                except socket.timeout:
                    whole = True
            self.whole.append(whole)
            c.shutdown(socket.SHUT_WR)
            t.join(5)
            up.close()
        self.whole = []
        self.l = Listener(serve)


def tls_cut():
    cut_with(context())
    if os.name != "nt":
        cut_with(context(cipher=CIPHERS12[0]))


def cut_with(server):
    def serve(c, i):
        c.sendall(b"hello\n")
        c.sendall(b"x" * 50)
        try:
            c.unwrap()
        except OSError:
            pass
    s = Listener(serve, server)
    words = ["trust", "localhost", "root.pem", "limit", 5000, "connect", "localhost", 0, "tls", "localhost", "line", "all", "close"]
    # How long the whole is: the second connection gets all of it.
    k = Cutter(s.port, 1 << 30)
    words[7] = k.l.port
    say("times", 2, *words)
    # The last bytes are counted when that connection is through.
    until = time.time() + 20
    while len(k.whole) < 2 and time.time() < until:
        time.sleep(0.01)
    total = k.sent
    k.l.close()
    step = 23 if SLOW > 1 else 5 if os.name == "nt" else 1
    n = total // step + 3
    k = Cutter(s.port, step)
    words[7] = k.l.port
    out, _ = say("times", n, *words, timeout=900)
    rows = [out[i:i + 7] for i in range(0, len(out), 7)]
    # One may pass only when the cut was behind the last byte. That is not always at the same number:
    # the signature of the server has 70 to 72 bytes, and SChannel resumes sessions.
    passed = sum(1 for r, w in zip(rows, k.whole) if r[5].startswith("all ") and not w)
    good = [r for r in rows if r[5].startswith("all ")]
    bad = [r for r in rows if not r[5].startswith("all ")]
    check("TLS cut at every byte: no short answer passes for whole", len(rows) == n and good and all(r[4:6] == ["line hello", "all " + digest(b"x" * 50)] for r in good) and passed == 0, (passed, len(rows), n, len(good), [r for r in good if r[4] != "line hello"][:3]))
    check("TLS cut at every byte: errors", all(r[5].startswith("error: ") and "exit" not in r[5] for r in bad), bad[-3:])
    print("TLS: cut after each of %d bytes, %d whole" % (total, len(good)))
    s.close()
    k.l.close()


def slow():
    """A byte now and then holds nobody longer than the limit."""
    def drip(data, pause):
        def serve(c, i):
            for b in data:
                c.sendall(bytes([b]))
                time.sleep(pause)
        return serve

    def within(what, out, ms, at, limit, word="timed out"):
        check(what, word in out[at] and limit * 0.9 - 30 <= ms[at] <= limit + 700, (out, ms))
    s = Listener(drip(b"x" * 200, 0.05))
    out, ms = say("limit", 1000, "connect", "127.0.0.1", s.port, "read", 1000)
    within("a byte now and then", out, ms, 2, 1000)
    out, ms = say("limit", 1000, "connect", "127.0.0.1", s.port, "line")
    within("a line in bytes", out, ms, 2, 1000)
    # A TLS record that announces much and brings little, in the handshake.
    t = Listener(drip(b"\x16\x03\x03\x40\x00" + b"\x02" * 200, 0.05))
    out, ms = say("limit", 1000, "connect", "127.0.0.1", t.port, "tls", "localhost")
    within("a TLS handshake in bytes", out, ms, 2, 1000)
    h = Listener(drip(b"HTTP/1.1 200 OK\r\nX: " + b"y" * 200, 0.05))
    out, ms = say("limit", 1000, "get", "http://127.0.0.1:%d/" % h.port)
    within("the headers of an answer in bytes", out, ms, 1, 1000)
    # Records of one byte.
    u = Listener(drip(b"x" * 200, 0.05), context())
    out, ms = say("trust", "localhost", "root.pem", "limit", 1000, "connect", "localhost", u.port, "tls", "localhost", "read", 1000)
    within("TLS records of one byte", out, ms, 4, 1000)

    # Nobody reads, or a little at a time.
    def sip(c, i):
        c.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        for _ in range(100):
            if i:
                c.recv(100)
            time.sleep(0.05)
    v = Listener(sip)
    for how in ("nobody reads", "a little is read"):
        out, ms = say("limit", 1000, "connect", "127.0.0.1", v.port, "fill", 200000000, "write", "x")
        # What the system takes into its own memory counts as data that moves.
        check("writing while " + how, "timed out while sending" in out[2] and ms[2] < 9000 and "is closed" in out[3], (out, ms))

    # Much data over a slow line is not cut off: 600 KB in 3 seconds, with a limit of one.
    def steady(c, i):
        for _ in range(30):
            c.sendall(b"z" * 20000)
            time.sleep(0.1)
    w = Listener(steady)
    out, ms = say("limit", 1000, "connect", "127.0.0.1", w.port, "read", 600000)
    check("a slow line that goes on", out[2] == "read " + digest(b"z" * 600000), (out, ms))
    for x in (s, t, u, v, w, h):
        x.close()


def tls_changed():
    """One bit of every byte changed on the way, those of the client and those of the server: nothing
    of that may pass for a good answer."""
    if os.name == "nt":
        return
    for what, server in (("1.3", context()), ("1.2, AES", context(cipher=CIPHERS12[1])), ("1.2, ChaCha20", context(cipher=CIPHERS12[2]))):
        for side in ("server", "client"):
            changed(what, side, server)


def changed(what, side, server):
    def serve(c, i):
        c.recv(100)
        c.sendall(b"hello\n")
        c.unwrap()

    def between(c, i):
        # The first connection passes whole and is counted.
        up = socket.create_connection(("127.0.0.1", s.port), 20)
        up.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        def pump(a, b, mine):
            at = 0
            try:
                while True:
                    d = a.recv(65536)
                    if not d:
                        break
                    k = i * step - 1 - at
                    if mine and i and 0 <= k < len(d):
                        d = d[:k] + bytes([d[k] ^ 1 << i % 8]) + d[k + 1:]
                        c.settimeout(3)
                    at += len(d)
                    b.sendall(d)
            except OSError:
                pass
            if mine:
                counts.append(at)
            for x in (a, b):
                try:
                    x.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        t = threading.Thread(target=pump, args=(c, up, side == "client"), daemon=True)
        t.start()
        pump(up, c, side == "server")
        t.join(5)
        up.close()
    counts, step = [], 1
    s = Listener(serve, server)
    k = Listener(between)
    words = ["trust", "localhost", "root.pem", "limit", 300 if SLOW == 1 else 5000, "connect", "localhost", k.port, "tls", "localhost", "write", "x", "line", "close"]
    say(*words)
    # The client may be done before the thread between has counted.
    for _ in range(400):
        if counts:
            break
        time.sleep(0.05)
    total = counts[0]
    step = 23 if SLOW > 1 else 1
    k.close()
    k = Listener(between)
    words[7] = k.port
    n = total // step + 1
    out, _ = say("times", n, *words, timeout=900)
    rows = [out[i:i + 7] for i in range(0, len(out), 7)]
    good = [i * step - 1 for i, r in enumerate(rows) if i and len(r) == 7 and r[5] == "line hello"]
    # The minor version of a record means nothing in TLS 1.3, nor before the version is agreed on.
    # The last records are the close, behind the answer: 24 or 31 bytes.
    odd = [b for b in good if b > 2 and b < total - 40]
    if what == "1.3" and len(odd) < 4:
        odd = []
    check("TLS %s, the %s's bytes changed one by one" % (what, side), len(rows) == n and rows[0][5] == "line hello" and not odd, (len(rows), n, odd, rows[0]))
    check("TLS %s, the %s's bytes changed: errors" % (what, side), not any("exit" in x for r in rows for x in r), rows[-1])
    print("TLS %s: %d bytes of the %s changed, %s made no difference" % (what, n - 1, side, good))
    s.close()
    k.close()


def openssl_server(cert, *more):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    first = os.path.join(TMP, cert)
    p = subprocess.Popen(["openssl", "s_server", "-quiet", "-accept", "127.0.0.1:%d" % port, "-cert", first, "-cert_chain", first, "-key", os.path.join(TMP, "key.pem"), "-rev", *more], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=TMP)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            break
        except OSError:
            time.sleep(0.05)
    return p, port


def tls():
    """`openssl s_server -rev` sends each line back with its letters in reverse."""
    if not shutil.which("openssl"):
        print("no openssl: the part tls is left out")
        return
    ca = "not from a trusted authority"
    cases = [
        ("good.pem", "root.pem", "localhost", None),
        ("chain.pem", "root.pem", "localhost", None),
        ("nomid.pem", "root.pem", "localhost", ca),
        ("good.pem", "root.pem", "other.example", "for another host name"),
        ("name.pem", "root.pem", "localhost", "for another host name"),
        ("expired.pem", "root.pem", "localhost", "has expired or is not valid yet"),
        ("early.pem", "root.pem", "localhost", "has expired or is not valid yet"),
        ("foreign.pem", "root.pem", "localhost", ca),
        ("forged.pem", "root.pem", "localhost", ca),
        ("good.pem", "other.pem", "localhost", ca),
        ("good.pem", None, "localhost", ca),
        ("expired.pem", None, "localhost", "TLS with localhost: the certificate"),
    ]
    versions = [["-tls1_3"], ["-tls1_3", "-ciphersuites", "TLS_CHACHA20_POLY1305_SHA256"], ["-tls1_3", "-groups", "P-256"], ["-tls1_3", "-groups", "P-384"], ["-tls1_2"]]
    if os.name == "nt":
        versions = [["-tls1_3"], ["-tls1_2"]]
    for v, more in enumerate(versions):
        for cert, ca_file, host, want in cases if more in (["-tls1_3"], ["-tls1_2"]) else cases[:1]:
            p, port = openssl_server(cert, *more)
            try:
                trust = ["trust", host, ca_file] if ca_file else []
                out, _ = say(*trust, "connect", "localhost", port, "tls", host, "write", "stressed\n", "line")
                what = "%s with %s as %s %s" % (cert, ca_file, host, more[0])
                out = out[len(trust) // 3:]
                if want is None:
                    check(what, out == ["connect", "tls", "write", "line desserts"], out)
                else:
                    check(what, out[1].startswith("error: TLS with " + host) and want in out[1] and "is closed" in out[2], out)
            finally:
                p.kill()
                p.wait()


# ---- WebSockets ----


def ws_accept(head):
    key = head.split(b"Sec-WebSocket-Key: ")[1].split(b"\r\n")[0]
    said = base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
    return b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: WebSocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + said + b"\r\n\r\n"


def frame(op, data, fin=True):
    n = len(data)
    head = bytes([op | (128 if fin else 0)])
    return head + (bytes([n]) if n < 126 else struct.pack(">BH", 126, n) if n < 65536 else struct.pack(">BQ", 127, n)) + data


def read_frame(read):
    a, b = read(2)
    n = b & 127
    if n == 126:
        n = struct.unpack(">H", read(2))[0]
    elif n == 127:
        n = struct.unpack(">Q", read(8))[0]
    mask = read(4)
    data = read(n)
    if n > 100000:
        return a, data, mask
    return a, bytes(x ^ mask[i & 3] for i, x in enumerate(data)), mask


def wss():
    size = 20000000 // SLOW

    def serve(c, i):
        head = b""
        while b"\r\n\r\n" not in head:
            head += c.recv(4096)
        # The first message comes with the answer.
        c.sendall(ws_accept(head) + frame(1, b"first"))
        if i == 1:
            c.sendall(frame(1, b"half", False))
            c.close() if not isinstance(c, ssl.SSLSocket) else socket.socket.shutdown(c, socket.SHUT_RDWR)
            return
        read = lambda n: take(c, n)
        op, text, _ = read_frame(read)
        c.sendall(frame(9, b"ping") + frame(1, text[:3], False) + frame(0, text[3:]))
        assert read_frame(read)[:2] == (0x8A, b"ping")
        op, data, mask = read_frame(read)
        want = (b"0123456789abcdef" * (size // 16))
        m = int.from_bytes((mask * (size // 4 + 1))[:size], "big")
        assert (int.from_bytes(data, "big") ^ m).to_bytes(size, "big") == want
        c.sendall(frame(2, data))
        op, data2, _ = read_frame(read)
        assert op == 0x88, op
        got.append(digest(data))
        c.sendall(frame(8, data2))
    for cipher in [None, ""] + (CIPHERS12 if os.name != "nt" else []):
        got = []
        tls = cipher is not None
        s = Listener(serve, context(cipher=cipher) if tls else None)
        url = "%s://localhost:%d/chat" % ("wss" if tls else "ws", s.port)
        out, ms = say("trust", "localhost", "root.pem", "limit", 20000, "ws", url, "ws_text", "ws_send", "hello", "ws_text", "ws_fill", size, "ws_read", "ws_close")
        check(url[:4] + " against Python " + (cipher or ""), out[2:7] == ["ws", "ws_text first", "ws_send", "ws_text hello", "ws_fill"] and out[7:] == ["ws_read " + (got or ["?"])[0], "ws_close"] and not s.errors, (out, s.errors))
        print("%s %s: %d MB there and back in %d ms" % (url[:3], cipher or "", size // 1000000, sum(ms)))
        out, _ = say("trust", "localhost", "root.pem", "limit", 20000, "ws", url, "ws_text", "ws_text")
        check(url[:4] + " cut inside a message", out[2:] == ["ws", "ws_text first", "error: websocket closed (1006)"], out)
        s.close()
    s = Listener(serve, context("name.pem"))
    out, _ = say("trust", "localhost", "root.pem", "ws", "wss://localhost:%d/" % s.port)
    check("wss with a certificate for another host", "for another host name" in out[1], out)
    s.close()
    if os.name != "nt":
        odd_wss()
        damaged_wss()


def odd_wss():
    """After the handshake: tickets whole and in pieces, new keys, and what is not allowed."""
    ticket = M.message(4, struct.pack(">II", 7200, 5) + b"\x02ab" + struct.pack(">H", 300) + b"t" * 300 + b"\0\0")

    def update(s, ask):
        s.send(22, M.message(24, bytes([ask])))
        s.writer = s.writer.update()

    def tickets(s):
        s.send(22, ticket)
        s.send(22, ticket[:2])
        s.send(22, ticket[2:100])
        s.send(22, ticket[100:] + ticket)

    def ask(s):
        update(s, 1)
        s.send(23, frame(9, b"p"))
        kind, body = s.read()
        assert kind == 22 and body == M.message(24, b"\0"), (kind, body)
        s.reader = s.reader.update()
        assert s.read()[0] == 23

    cases = {
        "nothing": (lambda s: None, True),
        "tickets": (tickets, True),
        "tickets before the answer": ("early", True),
        "new keys": (lambda s: update(s, 0), True),
        "new keys, asked for ours": (ask, True),
        "data inside a ticket": (lambda s: (s.send(22, ticket[:50]), s.send(23, frame(1, b"x"))), False),
        "a second hello request": (lambda s: s.send(22, M.message(0, b"")), False),
        "new keys with more behind": (lambda s: s.send(22, M.message(24, b"\0") + ticket), False),
        "a certificate request": (lambda s: s.send(22, M.message(13, b"\0\0\0")), False),
        "a huge ticket": (lambda s: s.send(22, b"\x04\x10\0\0" + b"x" * 100), False),
        "an alert": (lambda s: s.send(21, b"\x02\x50"), False),
        "a record that is none": (lambda s: s.sock.sendall(b"HTTP/1.1 400 Bad\r\n\r\n"), False),
        "a damaged record": (lambda s: s.sock.sendall(s.writer.seal(23, frame(1, b"x"))[:-1] + b"\0"), False),
    }
    old = {
        "1.2: nothing more": (lambda s: None, True),
        "1.2: a request for a second handshake": (lambda s: s.send(22, M.message(0, b"")), False),
        "1.2: a ticket": (lambda s: s.send(22, M.message(4, b"t" * 40)), False),
        "1.2: a second change_cipher_spec": (lambda s: s.sock.sendall(M.record(20, b"\1")), False),
        "1.2: a record of another version": (lambda s: s.sock.sendall(M.record(23, b"a" * 40, 0x0302)), False),
        "1.2: a record too short for its tag": (lambda s: s.sock.sendall(M.record(23, b"a" * 9)), False),
    }
    for name, (do, good) in {**cases, **old}.items():
        def serve(c, i):
            s = (M.Server12 if name in old else M.Server)(c, [leaf()], LEAF_KEY, {})
            s.handshake()
            if do == "early":
                tickets(s)
            head = s.request()
            s.send(23, ws_accept(head))
            if do != "early":
                do(s)
            s.send(23, frame(1, b"after"))
            try:
                while True:
                    s.read()
            except M.Closed:
                ends.append(s.alert)
        ends = []
        s = Listener(serve)
        out, _ = say("trust", "localhost", "root.pem", "limit", 5000, "ws", "wss://localhost:%d/" % s.port, "ws_text", "ws_close")
        if good:
            check("wss, " + name, out[2:4] == ["ws", "ws_text after"] and not s.errors, (out, s.errors))
        else:
            check("wss, " + name, "error: websocket closed (1006)" in out[3], out)
        s.close()


def damaged_wss():
    """Records behind the handshake, sealed and then changed, or changed before they are sealed."""
    rnd = random.Random(7)
    n = 60

    def damage(b):
        b = bytearray(b)
        for _ in range(rnd.choice([1, 1, 3])):
            at = rnd.randrange(len(b) + 1)
            k = rnd.randrange(4)
            if k == 0:
                b[at:at + 1] = rnd.randbytes(1)
            elif k == 1:
                del b[at:at + rnd.randrange(1, 9)]
            elif k == 2:
                b[at:at] = rnd.randbytes(rnd.randrange(1, 9))
            else:
                b[at:at] = b[at:at + 40]
        return bytes(b)

    def serve(c, i):
        s = (M.Server12 if i % 2 else M.Server)(c, [leaf()], LEAF_KEY, {})
        s.handshake()
        s.send(23, ws_accept(s.request()))
        body = [(23, frame(1, b"text")), (22, M.message(4, b"t" * 40)), (22, M.message(24, b"\1")), (21, b"\1\0")]
        for kind, data in rnd.sample(body, 3):
            if rnd.randrange(2):
                s.send(kind, damage(data))
            else:
                c.sendall(damage(s.writer.seal(kind, data)))
        c.shutdown(socket.SHUT_WR)
        c.settimeout(5)
        while c.recv(4096):
            pass
    s = Listener(serve)
    out, _ = say("times", n, "trust", "localhost", "root.pem", "limit", 2000, "ws", "wss://localhost:%d/" % s.port, "ws_text", "ws_text", "ws_close", timeout=600)
    rows = [out[i:i + 6] for i in range(0, len(out), 6)]
    check("wss, %d damaged streams of records" % n, len(rows) == n and all(r[2] == "ws" and r[4].startswith("error: websocket closed") for r in rows), [r for r in rows if len(r) < 5 or not r[4].startswith("error: ")][:4] or out[-6:])
    s.close()


def streams():
    """Pieces arrive when they are sent, not at the end."""
    def serve(c, i):
        while b"\r\n\r\n" not in c.recv(65536):
            pass
        c.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n")
        for k in range(3):
            c.sendall(b"6\r\nword %d\r\n" % k)
            times.append(time.time())
            time.sleep(0.3)
        for k in range(200):
            c.sendall(b"10000\r\n" + b"x" * 65536 + b"\r\n")
        c.sendall(b"0\r\n\r\n")
        c.recv(1)
    for tls in (False, True):
        times = []
        s = Listener(serve, context() if tls else None)
        p = subprocess.Popen(CLIENT + ["trust", "localhost", "root.pem", "stream", "%s://localhost:%d/" % ("https" if tls else "http", s.port)], cwd=TMP, env=ENV, stdout=subprocess.PIPE)
        lines = []
        for line in p.stdout:
            lines.append((line.decode().split(" @")[0].strip(), time.time()))
        p.wait()
        texts = [x for x, _ in lines]
        check("an answer in pieces", texts == ["trust", "status 200", "piece word 0", "piece word 1", "piece word 2", "stream %d" % (18 + 200 * 65536)], texts)
        check("each when it is sent", len(times) == 3 and all(lines[2 + k][1] - times[k] < 0.25 for k in range(3) if len(lines) > 4), (lines, times))
        s.close()


def udp():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    s.settimeout(10)
    if hasattr(socket, "SO_RCVBUF"):
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
    for n in (0, 1, 1472, 65507):
        data = random.randbytes(n)
        out = []
        t = threading.Thread(target=lambda: out.append(say("udp", s.getsockname()[1])[0]))
        t.start()
        hello, who = s.recvfrom(65536)
        check("UDP: who sends", hello == b"hello %d" % who[1], hello)
        s.sendto(data, who)
        check("UDP: %d bytes come back" % n, s.recvfrom(65536)[0] == data)
        t.join()
        check("UDP: %d bytes" % n, out == [["udp %s 127.0.0.1" % digest(data)]], out)
    s.close()


PARTS = {f.__name__: f for f in (big, served, cut, tls_cut, tls_changed, slow, tls, wss, streams, udp)}


def main():
    global CLIENT, ENV, TMP, SLOW
    p = argparse.ArgumentParser()
    p.add_argument("--client")
    p.add_argument("--check", action="store_true")
    p.add_argument("--only", default=",".join(PARTS))
    p.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee" + EXE))
    a = p.parse_args()
    ENV = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    source = os.path.join(ROOT, "tests", "tools", "net_client.lych")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as TMP:
        if a.check:
            ENV["LYCHEE_INTERP"] = "check"
            CLIENT = [os.path.abspath(a.lychee), "run", source]
            SLOW = 100
        else:
            client = a.client and os.path.abspath(a.client)
            if not client:
                client = os.path.join(TMP, "net_client" + EXE)
                subprocess.run([os.path.abspath(a.lychee), "build", source, "-o", client], check=True, stdout=subprocess.DEVNULL)
            CLIENT = [client]
        certificates()
        for name in a.only.split(","):
            if a.check and name in ("big", "slow"):
                continue
            t = time.time()
            PARTS[name]()
            print("%s: %.1f s" % (name, time.time() - t), flush=True)
    print("%d checks, %d failed" % (checks, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
