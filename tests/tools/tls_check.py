"""The https server (http_tls, http_to_https) against other people's clients, over sockets.

Builds tests/tools/tls_server.lych, starts it on 127.0.0.1 and talks to it with Python's ssl
(OpenSSL), curl, `openssl s_client` and Lychee's own client, whichever are here: versions,
ciphers, names, HelloRetryRequest, resumed sessions, big bodies, files, WebSockets, the redirect,
renewed certificates and the stop; then a hostile side: the bytes of real clients cut, changed,
repeated and put in another order at every stage, silence, floods and clients that go away. The
checks of the protocol itself, in memory, are in tests/tls_server.lych, and ws_frames.py and
http_limits.py run over https with --tls. From the repository root:

    python tests/tools/tls_check.py                  a minute or two
    python tests/tools/tls_check.py --slow           also the limits that take 30 seconds
    python tests/tools/tls_check.py --check --cases 2000 --seed 5    the hostile side against a
                                                     server in the interpreter that looks up every
                                                     access to memory (docs/PLAYGROUND.md); Linux
    python tests/tools/tls_check.py --server PATH --client PATH    programs built before

The certificates come from tests/tls_server.lych. Exit status 1 when a check fails.
"""
import argparse
import base64
import hashlib
import os
import random
import re
import shutil
import signal
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time

import http_limits
import tls_wrap
from http_limits import rss, until

ROOT = tls_wrap.ROOT
NT = os.name == "nt"
PORT = 0
PLAIN = 0
CASES = 400
SEED = 11
CHECKING = False
DIR = ""
failures = 0
checks = 0


def check(name, ok, detail=""):
    global failures, checks
    checks += 1
    if not ok:
        failures += 1
        print("FAIL %s %s" % (name, str(detail)[:600]), flush=True)


def path(name):
    return os.path.join(DIR, name)


def tcp(port=None):
    s = socket.create_connection(("127.0.0.1", port or PORT), 20)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return s


def tls(ctx=None, name="localhost", session=None):
    return (ctx or CTX).wrap_socket(tcp(), server_hostname=name, session=session)


def request(method, target, body=b"", extra=""):
    n = "Content-Length: %d\r\n" % len(body) if body or method == "POST" else ""
    return ("%s %s HTTP/1.1\r\nHost: localhost:%d\r\n%s%s\r\n" % (method, target, PORT, n, extra)).encode() + body


def answer(f):
    line = f.readline()
    if not line:
        return 0, b"", {}
    h = {}
    while True:
        x = f.readline().decode().strip()
        if not x:
            break
        k, v = x.split(": ", 1)
        h[k.lower()] = v
    return int(line.split()[1]), f.read(int(h.get("content-length", 0))), h


def ask(method, target, body=b"", extra="", **kw):
    try:
        with tls(**kw) as s:
            s.sendall(request(method, target, body, extra))
            return answer(s.makefile("rb"))
    except OSError as e:
        return -1, repr(e).encode(), {}


def alive(name):
    check("still answers: " + name, ask("GET", "/hello")[:2] == (200, b"hello true"), ask("GET", "/hello"))


def python_client():
    with tls() as s:
        check("TLS 1.3", s.version() == "TLSv1.3", s.version())
        check("ALPN", s.selected_alpn_protocol() == "http/1.1", s.selected_alpn_protocol())
        f = s.makefile("rb")
        for i in range(50):
            s.sendall(request("POST", "/echo", b"x" * i * 100))
            if answer(f)[:2] != (200, b"x" * i * 100):
                check("keep-alive %d" % i, False)
                break
        # Three requests in one record, then one cut into many.
        s.sendall(request("GET", "/hello") * 3)
        check("pipelined", [answer(f)[1] for _ in range(3)] == [b"hello true"] * 3)
        for b in request("POST", "/echo", b"abc"):
            s.sendall(bytes([b]))
        check("a byte in each record", answer(f)[1] == b"abc")
        s.sendall(request("GET", "/crash"))
        check("a failed handler", answer(f)[0] == 500)
        s.sendall(request("GET", "/hello", extra="Connection: close\r\n"))
        check("and on", answer(f)[1] == b"hello true")
    # A client of HTTP/1.0 that asks to keep the connection hears that it stays.
    with tls() as s:
        f = s.makefile("rb")
        for _ in range(2):
            s.sendall(b"GET /hello HTTP/1.0\r\nConnection: Keep-Alive\r\n\r\n")
            st, out, h = answer(f)
            check("HTTP/1.0 keep-alive", st == 200 and h.get("connection") == "keep-alive", h)
    # The end is said, so that a cut connection can be told from it.
    s = tcp()
    s = CTX.wrap_socket(s, server_hostname="localhost", suppress_ragged_eofs=False)
    s.sendall(request("GET", "/hello", extra="Connection: close\r\n"))
    data = b""
    try:
        while True:
            d = s.recv(65536)
            if not d:
                break
            data += d
        check("close_notify", data.endswith(b"hello true"))
    except ssl.SSLError as e:
        check("close_notify", False, e)
    s.close()
    # The other side of the same: a client that says goodbye gets one back.
    s = tls()
    try:
        s.unwrap()
        check("goodbye", True)
    except OSError as e:
        check("goodbye", False, e)
    s.close()


def resumed():
    session = None
    for i in range(6):
        with tls(session=session) as s:
            s.sendall(request("GET", "/hello"))
            check("answer %d of a chain of sessions" % i, answer(s.makefile("rb"))[1] == b"hello true")
            check("session resumed %d" % i, s.session_reused == (i > 0), s.session_reused)
            session = s.session
    # One ticket several times at once.
    got = []

    def one():
        with tls(session=session) as s:
            s.sendall(request("GET", "/hello"))
            got.append((answer(s.makefile("rb"))[1], s.session_reused))
    ts = [threading.Thread(target=one) for _ in range(20)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    check("one ticket for many", got == [(b"hello true", True)] * 20, got[:3])


def names():
    for name, want in [("localhost", "cert"), ("a.example.test", "cert"), ("other.test", "cert384"), ("x.other.test", "cert384"), ("big.test", "rsa2048_cert")]:
        with tls(name=name) as s:
            der = ssl.PEM_cert_to_DER_cert(open(path(want + ".pem")).read())
            check("certificate for " + name, s.getpeercert(True) == der)
    try:
        tls(name="wrong.invalid")
        check("wrong name", False)
    except ssl.SSLCertVerificationError as e:
        check("wrong name", "Hostname mismatch" in str(e), e)
    any_name = tls_wrap.context(DIR)
    any_name.check_hostname = False
    with tls(any_name, name="wrong.invalid") as s:
        s.sendall(request("GET", "/hello"))
        check("a client that takes any name", answer(s.makefile("rb"))[1] == b"hello true")
    # Without trust the client says so with an alert and leaves.
    try:
        tls(ssl.create_default_context())
        check("no trust", False)
    except ssl.SSLCertVerificationError:
        pass
    alive("names")


def versions():
    old = tls_wrap.context(DIR)
    old.maximum_version = ssl.TLSVersion.TLSv1_2
    try:
        tls(old)
        check("TLS 1.2 is refused", False)
    except ssl.SSLError as e:
        check("TLS 1.2 is refused with protocol_version", "PROTOCOL_VERSION" in str(e).upper().replace(" ", "_"), e)
    h2 = tls_wrap.context(DIR)
    h2.set_alpn_protocols(["h2"])
    try:
        tls(h2)
        check("only h2 is refused", False)
    except ssl.SSLError as e:
        check("only h2 is refused with its alert", "NO_APPLICATION_PROTOCOL" in str(e).upper().replace(" ", "_"), e)
    h2.set_alpn_protocols(["h2", "http/1.1"])
    with tls(h2) as s:
        check("http/1.1 is chosen", s.selected_alpn_protocol() == "http/1.1")


def bodies():
    big = os.urandom(1 << 20) * 15
    want = b"%d %s" % (len(big), hashlib.sha256(big).hexdigest().encode())
    st, out, h = ask("POST", "/sum", big)
    check("15 MB in memory", (st, out) == (200, want), (st, out[:100]))
    st, out, h = ask("POST", "/sum", b"x" * (1 << 24) + b"x")
    check("over 16 MB is 413", st == 413, (st, out[:100]))
    huge = big * 7
    st, out, h = ask("POST", "/up/x", huge, "Content-Type: application/octet-stream\r\n")
    check("105 MB to a file", (st, out) == (200, b"%d %s" % (len(huge), hashlib.sha256(huge).hexdigest().encode())), (st, out[:100]))
    st, out, h = ask("GET", "/big?%d" % (50 << 20))
    check("50 MB out of memory", st == 200 and out == b"0123456789abcdef" * (50 << 16), (st, len(out)))
    data = os.urandom(1 << 20) * 30 + b"tail"
    with open(path("big.bin"), "wb") as f:
        f.write(data)
    st, out, h = ask("GET", "/file")
    check("a file of 30 MB", st == 200 and out == data, (st, len(out)))
    st, out, h = ask("GET", "/file", extra="Range: bytes=16380-49999\r\n")
    check("a part of it", st == 206 and out == data[16380:50000], (st, len(out)))
    # Many at once, some of which do not read.
    stuck = []
    for _ in range(20):
        s = tls()
        s.sendall(request("GET", "/file"))
        stuck.append(s)
    got = []
    ts = [threading.Thread(target=lambda: got.append(ask("GET", "/file")[1] == data)) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    check("8 files at once", got == [True] * 8, got)
    f = stuck[0].makefile("rb")
    check("one that waited gets all of it", answer(f)[1] == data)
    [s.close() for s in stuck]


def websocket(name=""):
    s = tls()
    key = base64.b64encode(os.urandom(16)).decode()
    s.sendall(request("GET", "/ws?" + name, extra="Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n" % key))
    f = s.makefile("rb")
    return s, f, answer(f)[0]


def frame(op, data):
    n = len(data)
    head = bytes([128 | op]) + (bytes([128 | n]) if n < 126 else bytes([254]) + struct.pack(">H", n) if n < 65536 else bytes([255]) + struct.pack(">Q", n))
    key = os.urandom(4)
    pad = (key * (n // 4 + 1))[:n]
    return head + key + (int.from_bytes(data, "big") ^ int.from_bytes(pad, "big")).to_bytes(n, "big")


def unframe(f):
    a, n = f.read(2)
    if n == 126:
        n = struct.unpack(">H", f.read(2))[0]
    elif n == 127:
        n = struct.unpack(">Q", f.read(8))[0]
    return a & 15, f.read(n)


def websockets():
    s, f, st = websocket()
    check("WebSocket", st == 101, st)
    for n in (0, 5, 16384, 70000, 1000000):
        data = os.urandom(n)
        s.sendall(frame(2, data))
        check("WebSocket: %d bytes" % n, unframe(f) == (2, data))
    s.close()
    cs = [websocket("n%d" % i) for i in range(10)]
    time.sleep(0.2)
    for i, (s, f, st) in enumerate(cs):
        for k in range(20):
            s.sendall(frame(1, b"all:%d" % k))
    got = [[unframe(f)[1] for _ in range(200)] for s, f, st in cs]
    check("WebSocket: a room, written to by many threads", len(set(got[0])) == 200 and all(g == got[0] for g in got))
    [s.close() for s, f, st in cs]


def plain(data, port=None):
    with tcp(port) as s:
        s.sendall(data)
        return answer(s.makefile("rb"))


def redirect():
    for port, who in ((PLAIN, "http_to_https"), (PORT, "plain http on the https port")):
        st, out, h = plain(b"GET /a/b?c=d&e=%20f HTTP/1.1\r\nHost: example.test:80\r\n\r\n", port)
        check(who, (st, h.get("location")) == (308, "https://example.test:%d/a/b?c=d&e=%%20f" % PORT), (st, h))
        st, out, h = plain(b"GET / HTTP/1.1\r\nHost: [::1]\r\n\r\n", port)
        check(who + ": IPv6", h.get("location") == "https://[::1]:%d/" % PORT, h)
        for bad in (b"", b"Host: a.test/@evil\r\n", b"Host: a b\r\n", b"Host: x\\y\r\n"):
            check(who + ": bad host", plain(b"GET / HTTP/1.1\r\n" + bad + b"\r\n", port)[0] == 400, bad)
        st, out, h = plain(b"POST /x HTTP/1.1\r\nHost: a.test\r\nContent-Length: 1000000\r\n\r\n" + b"x" * 1000000, port)
        check(who + ": a body is not waited for", st == 308, st)
        st, out, h = plain(b"GET //evil.example/ HTTP/1.1\r\nHost: a.test\r\n\r\n", port)
        check(who + ": two slashes", h.get("location") == "https://a.test:%d//evil.example/" % PORT, h)
    for i in range(100):
        if plain(b"GET / HTTP/1.1\r\nHost: a.test\r\n\r\n", PLAIN)[0] != 308:
            check("100 redirects", False, i)
            break


def run(cmd, data=b"", secs=30, **kw):
    try:
        p = subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=secs, **kw)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        return -1, e.stdout or b"", b"timed out"


def curl():
    exe = shutil.which("curl")
    if not exe:
        print("no curl here", flush=True)
        return
    base = [exe, "-sS", "--max-time", "30", "--cacert", path("cert.pem")] + (["--ssl-no-revoke"] if NT else [])
    url = "https://localhost:%d" % PORT
    to = ["--resolve", "localhost:%d:127.0.0.1" % PORT]
    rc, out, err = run(base + to + [url + "/hello", url + "/hello", "-w", "%{num_connects}"])
    check("curl, twice on one connection", rc == 0 and out == b"hello true1hello true0", (rc, out, err))
    body = os.urandom(3000000)
    with open(path("body"), "wb") as f:
        f.write(body)
    rc, out, err = run(base + to + ["--data-binary", "@" + path("body"), url + "/sum"])
    check("curl: 3 MB", out == b"%d %s" % (len(body), hashlib.sha256(body).hexdigest().encode()), (rc, out, err))
    rc, out, err = run(base + ["--resolve", "wrong.invalid:%d:127.0.0.1" % PORT, "https://wrong.invalid:%d/hello" % PORT])
    check("curl: wrong name", rc in (51, 60), (rc, err))
    rc, out, err = run(base + to + ["--tls-max", "1.2", url + "/hello"])
    check("curl: TLS 1.2", rc == 35, (rc, err))
    rc, out, err = run(base + ["-L", "--resolve", "localhost:%d:127.0.0.1" % PLAIN] + to + ["http://localhost:%d/hello" % PLAIN])
    check("curl -L over the redirect", out == b"hello true", (rc, out, err))


def schannel():
    """The client of Windows Server 2022 and 2025, which has no X25519."""
    if not NT:
        return
    import tls_schannel
    groups, keys, result = tls_schannel.handshake(PORT)
    if result.startswith("no credentials"):
        print("SChannel here cannot leave X25519 out: %s" % result, flush=True)
        return
    check("SChannel without X25519", result == "done" and 0x17 in groups and 0x1D not in groups, (groups, keys, result))


def openssl():
    exe = shutil.which("openssl")
    if not exe:
        print("no openssl here", flush=True)
        return
    base = [exe, "s_client", "-connect", "127.0.0.1:%d" % PORT, "-CAfile", path("cert.pem"), "-verify_return_error", "-servername", "localhost", "-ign_eof"]
    get = request("GET", "/hello", extra="Connection: close\r\n")
    for name, args, want in [
        ("AES-128-GCM", ["-ciphersuites", "TLS_AES_128_GCM_SHA256"], b"Cipher is TLS_AES_128_GCM_SHA256"),
        ("ChaCha20-Poly1305", ["-ciphersuites", "TLS_CHACHA20_POLY1305_SHA256"], b"Cipher is TLS_CHACHA20_POLY1305_SHA256"),
        ("HelloRetryRequest", ["-groups", "P-384:X25519", "-msg"], b"X25519"),
        ("P-256", ["-groups", "P-256"], b"prime256v1"),
        # As the TLS of Windows Server 2022, which sends a key for P-384 alone.
        ("HelloRetryRequest for P-256", ["-groups", "P-384:P-256", "-msg"], b"prime256v1"),
        ("no session id", ["-no_middlebox"], b"TLSv1.3"),
        ("a small record size", ["-max_send_frag", "512"], b"TLSv1.3"),
    ]:
        rc, out, err = run(base + args, get)
        check("openssl: " + name, rc == 0 and b"hello true" in out and want in out, (rc, out[-300:], err[-300:]))
        if name.startswith("HelloRetryRequest"):
            check("openssl: two hellos", out.count(b"ClientHello") >= 2, out.count(b"ClientHello"))
    for name, args, want in [
        ("AES-256 only", ["-ciphersuites", "TLS_AES_256_GCM_SHA384"], b"handshake failure"),
        ("P-384 only", ["-groups", "P-384"], b"handshake failure"),
        ("TLS 1.2", ["-tls1_2"], b"protocol version"),
        ("RSA signatures only", ["-sigalgs", "RSA-PSS+SHA256"], b"handshake failure"),
    ]:
        rc, out, err = run(base + args, get)
        check("openssl refused: " + name, rc != 0 and want in err, (rc, err[-300:]))
    ses = path("session")
    rc, out, err = run(base + ["-sess_out", ses], get)
    for args in ([], ["-groups", "P-256"], ["-groups", "P-384:X25519"], ["-groups", "P-384:P-256"]):
        rc, out, err = run(base + ["-sess_in", ses] + args, get)
        check("openssl: resumed %s" % args, b"Reused, TLSv1.3" in out and b"hello true" in out, (rc, out[-300:], err[-300:]))
    # K asks for new keys on both sides, then a request with them. Commands are read only while
    # -ign_eof is off, one line at a time.
    p = subprocess.Popen([x for x in base if x != "-ign_eof"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    # On Windows s_client looks at its input once a second.
    pause = 1.5 if NT else 0.3
    time.sleep(pause + 0.5)
    for line in (b"K\n", b"k\n", b"K\n"):
        p.stdin.write(line)
        p.stdin.flush()
        time.sleep(pause)
    p.stdin.write(request("GET", "/hello"))
    p.stdin.flush()
    time.sleep(pause + 0.5)
    p.kill()
    out = p.communicate()[0]
    check("openssl: KeyUpdate", out.count(b"KEYUPDATE") == 3 and b"hello true" in out, out[-300:])


def lychee_client():
    client = CLIENT
    env = dict(os.environ, SSL_CERT_FILE=path("cert.pem"))
    url = "https://localhost:%d" % PORT
    if NT:
        # SChannel trusts only the store of the system, which this test leaves alone.
        rc, out, err = run([client, url + "/hello", "1"], env=env)
        check("Lychee client: SChannel gets as far as the certificate", b"not from a trusted authority" in out + err, (rc, out, err))
        return
    rc, out, err = run([client, url + "/hello", "20"], env=env)
    check("Lychee client", rc == 0 and b"20 requests" in out, (rc, out, err))
    rc, out, err = run([client, url + "/big?%d" % (20 << 20), "2"], env=env)
    check("Lychee client: 20 MB", rc == 0 and b"%d bytes" % (40 << 20) in out, (rc, out, err))


# ---- the hostile side ----

def client_bytes(ctx, sock, rnd, change):
    """A handshake and a request of OpenSSL, whose bytes pass through change(stage, bytes)."""
    into, out = ssl.MemoryBIO(), ssl.MemoryBIO()
    c = ctx.wrap_bio(into, out, server_hostname="localhost")

    def push(stage):
        data = change(stage, out.read())
        while data:
            n = rnd.choice([len(data), len(data), 1 + rnd.randrange(100)])
            sock.sendall(data[:n])
            data = data[n:]

    def step(f, stage):
        while True:
            try:
                r = f()
                push(stage)
                return r
            except ssl.SSLWantReadError:
                push(stage)
                d = sock.recv(65536)
                if not d:
                    raise ConnectionError("closed")
                into.write(d)
    step(c.do_handshake, 0)
    c.write(request("POST", "/echo", b"x" * 3000))
    push(1)
    c.write(request("GET", "/hello"))
    push(2)
    got = b""
    while b"hello true" not in got:
        got += step(lambda: c.read(65536), 3)
    return got


def damage(rnd, b):
    if not b:
        return b
    at = rnd.randrange(len(b))
    kind = rnd.randrange(8)
    if kind == 0:
        return b[:at]
    if kind == 1:
        return b[:at] + bytes([b[at] ^ (1 << rnd.randrange(8))]) + b[at + 1:]
    if kind == 2:
        return b[:at] + os.urandom(1 + rnd.randrange(50)) + b[at:]
    if kind == 3:
        return b[:at] + b[at + 1 + rnd.randrange(50):]
    if kind == 4:
        return b + b
    if kind == 5:
        return os.urandom(len(b))
    recs = []
    while len(b) >= 5:
        n = 5 + b[3] * 256 + b[4]
        recs.append(b[:n])
        b = b[n:]
    if kind == 6:
        rnd.shuffle(recs)
    else:
        i = rnd.randrange(len(recs))
        n = rnd.choice([0, 1, 16, 17, 16384, 16385, 16641, 65535])
        recs[i] = recs[i][:3] + struct.pack(">H", n) + recs[i][5:]
    return b"".join(recs) + b


def damaged():
    p = SERVER
    rnd = random.Random(SEED)
    # Every second client exchanges keys on P-256.
    curves = [CTX, tls_wrap.context(DIR)]
    curves[1].set_ecdh_curve("prime256v1")
    before = rss(p)[0]
    whole = refused = 0
    for k in range(CASES):
        stage = rnd.randrange(3)
        s = tcp()
        # After a cut both sides wait for the other.
        s.settimeout(1 if CHECKING else 0.2)
        try:
            client_bytes(curves[k % 2], s, rnd, lambda n, b: damage(rnd, b) if n == stage else b)
            whole += 1
        except (OSError, ssl.SSLError):
            refused += 1
        s.close()
        if p.poll() is not None:
            check("alive in the middle of damaged connections", False, k)
            return
        if k % 50 == 0:
            alive("damaged %d" % k)
    # The checks of the harness itself: without damage it works.
    with tcp() as s:
        s.settimeout(10)
        check("undamaged", b"hello true" in client_bytes(CTX, s, rnd, lambda n, b: b))
    check("damage is noticed", refused > CASES * 3 // 4, (whole, refused))
    alive("damaged connections")
    # The checking mode keeps 64 MB of freed memory out of use, to notice who touches it.
    more = 40 + 120 * CHECKING
    check("memory after damaged connections", until(lambda: rss(p)[0] - before < more), (before, rss(p)[0]))


def garbage():
    rnd = random.Random(SEED + 1)
    for k in range(CASES):
        s = tcp()
        s.settimeout(0.5)
        try:
            data = os.urandom(rnd.randrange(1, 3000))
            if k % 2:
                data = b"".join(struct.pack(">BHH", rnd.choice([20, 21, 22, 23, 24]), 0x0303, n) + os.urandom(n) for n in (rnd.randrange(200) for _ in range(5)))
            s.sendall(data)
            if k % 3 == 0:
                s.recv(100)
        except OSError:
            pass
        s.close()
    alive("random bytes")
    # Floods that never become a request.
    for name, first, more in [
        ("change_cipher_spec", b"", b"\x14\x03\x03\x00\x01\x01" * 10000),
        ("a hello without end", b"\x16\x03\x01\x40\x00\x01\x00\xff\xff" + b"x" * 16380, b"\x16\x03\x01\x40\x00" + b"x" * 16384),
        ("empty records", b"", b"\x16\x03\x03\x00\x00" * 10000),
    ]:
        s = tcp()
        s.settimeout(5)
        try:
            s.sendall(first)
            for _ in range(50):
                s.sendall(more)
            while s.recv(1000):
                pass
            check("flood ends: " + name, True)
        except socket.timeout:
            check("flood ends: " + name, False)
        except OSError:
            pass
        s.close()
    alive("floods")


def crowd():
    """Many handshakes at once, many that stop half way, and no trace of them after."""
    p = SERVER
    before = rss(p)[0]
    hello = ssl.MemoryBIO()
    c = CTX.wrap_bio(ssl.MemoryBIO(), hello, server_hostname="localhost")
    try:
        c.do_handshake()
    except ssl.SSLWantReadError:
        pass
    hello = hello.read()
    half = []
    for i in range(300):
        s = tcp()
        s.sendall([b"", b"\x16", hello[:200], hello][i % 4])
        half.append(s)
    t = time.time()
    alive("300 clients that stop in the handshake")
    check("and soon", time.time() - t < 5, time.time() - t)
    got = []

    def many():
        for _ in range(25):
            got.append(ask("GET", "/hello")[1])
    ts = [threading.Thread(target=many) for _ in range(16)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    check("400 connections from 16 threads", got == [b"hello true"] * 400, len([g for g in got if g != b"hello true"]))
    [s.close() for s in half]
    # Clients that end with a reset.
    for i in range(200):
        s = tls() if i % 2 else tcp()
        if i % 2:
            s.sendall(request("GET", "/file"))
        else:
            s.sendall(hello)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\1\0\0\0" if NT else b"\1\0\0\0\0\0\0\0")
        s.close()
    alive("resets")
    check("memory after the crowd", until(lambda: rss(p)[0] - before < 60), (before, rss(p)[0]))


def slow():
    """A handshake may not take for ever, whether the client is silent or sends a byte a second."""
    got = {}

    def silent(name, first, byte):
        s = tcp()
        s.sendall(first)
        t = time.time()
        while time.time() - t < 60:
            s.settimeout(1)
            try:
                if not s.recv(1000):
                    break
            except socket.timeout:
                try:
                    s.sendall(byte)
                except OSError:
                    break
            except OSError:
                break
        got[name] = time.time() - t
        s.close()

    def after():
        s = tls()
        t = time.time()
        s.settimeout(60)
        s.recv(1000)
        got["idle after the handshake"] = time.time() - t
        s.close()
    ts = [threading.Thread(target=silent, args=a) for a in [("silent", b"", b""), ("one byte", b"\x16", b""), ("dripping", b"\x16\x03\x01\x02\x00\x01\x00\x01\xfc", b"x")]] + [threading.Thread(target=after)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    check("slow clients lose the connection", len(got) == 4 and all(28 < v < 45 for v in got.values()), got)


def renewed():
    """New files are used within seconds, half of a pair is not."""
    def serial():
        with tls(ANY) as s:
            return s.getpeercert(True) == ssl.PEM_cert_to_DER_cert(open(path("cert.pem")).read())
    keep = tls()
    cert, key = open(path("live.pem")).read(), open(path("live.key")).read()
    shutil.copy(path("cert384.pem"), path("live.pem"))
    time.sleep(6)
    check("a new certificate without its key is not used", serial())
    shutil.copy(path("key384.pem"), path("live.key"))
    t = time.time()
    check("a renewed certificate is used", until(lambda: not serial(), 10))
    keep.sendall(request("GET", "/hello"))
    check("open connections go on", answer(keep.makefile("rb"))[1] == b"hello true")
    keep.close()
    with open(path("live.pem"), "w") as f:
        f.write("nothing")
    time.sleep(6)
    check("a damaged file is not used", not serial())
    with open(path("live.key"), "w") as f:
        f.write(key)
    with open(path("live.pem"), "w") as f:
        f.write(cert)
    check("and back", until(serial, 10))
    log = open(path("err"), encoding="utf-8", errors="replace").read()
    check("why is in the log", log.count("the old certificate stays") >= 2 and "does not belong" in log, log[-500:])


def stop(p):
    s = tls()
    s.sendall(request("GET", "/slow"))
    idle = tls()
    half = tcp()
    ws = websocket()
    time.sleep(0.3)
    t = time.time()
    p.send_signal(signal.CTRL_BREAK_EVENT if NT else signal.SIGTERM)
    check("a request under way is answered", answer(s.makefile("rb"))[1] == b"slept")
    try:
        check("idle connections end with close_notify or not at all", idle.recv(10) == b"")
    except OSError:
        check("idle connections end", NT)
    check("the WebSocket is told", unframe(ws[1])[0] == 8)
    ws[0].close()
    half.close()
    out = p.communicate(timeout=20)[0]
    check("stop", b"stopped" in out and p.returncode == 0 and time.time() - t < 6, (out, p.returncode, time.time() - t))


def main():
    global PORT, PLAIN, DIR, CTX, ANY, SERVER, CLIENT, CASES, SEED, CHECKING
    a = argparse.ArgumentParser()
    a.add_argument("--server")
    a.add_argument("--client")
    a.add_argument("--slow", action="store_true")
    a.add_argument("--check", action="store_true")
    a.add_argument("--cases", type=int, default=400)
    a.add_argument("--seed", type=int, default=11)
    a.add_argument("--lychee")
    a.add_argument("--times", action="store_true", help="the time of each part")
    a.add_argument("--only", help="name of one part, such as curl")
    a = a.parse_args()
    CASES, SEED, CHECKING = a.cases, a.seed, a.check
    if CHECKING and not sys.platform.startswith("linux"):
        sys.exit("--check runs on Linux (or in WSL): elsewhere that mode has no network")
    exe = ".exe" if NT else ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        DIR = tmp
        lychee = os.path.abspath(a.lychee or os.path.join(ROOT, "target", "release", "lychee" + exe))
        programs = []
        for given, source in ((a.server, "tests/tools/tls_server.lych"), (a.client, "docs/bench/https_get.lych")):
            if CHECKING:
                programs.append(None)
                continue
            out = given and os.path.abspath(given)
            if not out:
                out = path(os.path.basename(source)[:-5] + exe)
                subprocess.run([lychee, "build", os.path.join(ROOT, source), "-o", out], check=True, stdout=subprocess.DEVNULL)
            programs.append(out)
        tls_wrap.fixtures(tmp)
        CTX = tls_wrap.context(tmp)
        ANY = tls_wrap.context(tmp)
        ANY.check_hostname = False
        shutil.copy(path("cert.pem"), path("live.pem"))
        shutil.copy(path("key.pem"), path("live.key"))
        with socket.socket() as s, socket.socket() as s2:
            s.bind(("127.0.0.1", 0))
            s2.bind(("127.0.0.1", 0))
            PORT, PLAIN = s.getsockname()[1], s2.getsockname()[1]
        flags = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) if NT else {}
        server, env = [programs[0]], dict(os.environ, LYCHEE_HOST="127.0.0.1")
        if CHECKING:
            server, env["LYCHEE_INTERP"] = [lychee, "run", os.path.join(ROOT, "tests", "tools", "tls_server.lych")], "check"
        p = subprocess.Popen(server + [str(PORT), str(PLAIN), "live.pem", "live.key", "cert384.pem", "key384.pem", "rsa2048_cert.pem", "rsa2048_key.pem"], cwd=tmp, env=env, stdout=subprocess.PIPE, stderr=open(path("err"), "ab"), **flags)
        SERVER, CLIENT = p, programs[1]
        try:
            check("the server starts", until(lambda: ask("GET", "/hello")[0] == 200, 10), ask("GET", "/hello"))
            parts = [python_client, resumed, names, versions, bodies, websockets, redirect, curl, openssl, schannel, lychee_client, damaged, garbage, crowd, renewed]
            if a.slow:
                parts.append(slow)
            if CHECKING:
                # What needs speed or much memory is left out, not what a stranger can send.
                parts = [python_client, resumed, names, versions, websockets, redirect, curl, openssl, damaged, garbage]
            for part in parts:
                name = getattr(part, "__name__", "")
                if a.only and a.only != name:
                    continue
                t = time.time()
                try:
                    part()
                except (OSError, ssl.SSLError) as e:
                    check("%s went to its end" % name, False, repr(e))
                    until(lambda: p.poll() is not None, 2)
                if a.times:
                    print("%s: %.1f s" % (name, time.time() - t), flush=True)
                if p.poll() is not None:
                    check("server alive", False, p.returncode)
                    break
            else:
                stop(p)
        finally:
            p.kill()
            p.wait()
        log = open(path("err"), encoding="utf-8", errors="replace").read()
        check("no wrong access to memory", "memory check" not in log, log[-1500:])
        check("no error of its own in the log", "https: error" not in log and log.count("http_serve:") <= 1, log[:1500])
    print("%d checks, %d failed" % (checks, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
