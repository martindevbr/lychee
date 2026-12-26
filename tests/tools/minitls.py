"""A certificate authority and a TLS 1.3 server that can be told to break the rules.

For tls_rules.py and fuzz_tls.py. Python's own library is enough: the arithmetic of X25519,
P-256, RSA and ChaCha20-Poly1305 is here, slow and simple. The private keys are made from fixed
seeds. Never use any of this for anything but tests.
"""

import calendar
import hashlib
import hmac
import os
import random
import socket
import struct
import time

# ---- P-256 ----

P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296, 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def ec_add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0]:
        if (a[1] + b[1]) % P == 0:
            return None
        m = (3 * a[0] * a[0] - 3) * pow(2 * a[1], -1, P) % P
    else:
        m = (b[1] - a[1]) * pow(b[0] - a[0], -1, P) % P
    x = (m * m - a[0] - b[0]) % P
    return x, (m * (a[0] - x) - a[1]) % P


def ec_mul(k, p):
    r = None
    while k:
        if k & 1:
            r = ec_add(r, p)
        p = ec_add(p, p)
        k >>= 1
    return r


class EcKey:
    def __init__(self, seed):
        self.d = int.from_bytes(hashlib.sha256(b"key" + str(seed).encode()).digest(), "big") % (N - 1) + 1
        self.q = ec_mul(self.d, G)

    def spki(self):
        point = b"\x04" + self.q[0].to_bytes(32, "big") + self.q[1].to_bytes(32, "big")
        return seq(seq(oid("1.2.840.10045.2.1"), oid("1.2.840.10045.3.1.7")), bits(point))

    alg = property(lambda self: seq(oid("1.2.840.10045.4.3.2")))
    scheme = 0x0403

    def sign(self, data, pss=False):
        e = int.from_bytes(hashlib.sha256(data).digest(), "big")
        k = int.from_bytes(hashlib.sha256(data + self.d.to_bytes(32, "big")).digest(), "big") % (N - 1) + 1
        r = ec_mul(k, G)[0] % N
        return seq(integer(r), integer(pow(k, -1, N) * (e + r * self.d) % N))


# ---- RSA ----


def is_prime(n, rnd):
    if n % 2 == 0 or any(n % p == 0 for p in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)):
        return False
    d, s = n - 1, 0
    while d % 2 == 0:
        d, s = d // 2, s + 1
    for _ in range(12):
        x = pow(rnd.randrange(2, n - 1), d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


class RsaKey:
    def __init__(self, seed, size=2048, e=65537):
        rnd = random.Random("rsa%s" % seed)

        def prime():
            while True:
                p = rnd.getrandbits(size // 2) | 1 | 3 << (size // 2 - 2)
                if p % e != 1 and is_prime(p, rnd):
                    return p
        self.p, self.q = p, q = prime(), prime()
        self.n, self.e, self.size = p * q, e, size // 8
        self.d = pow(e, -1, (p - 1) * (q - 1))

    def spki(self):
        return seq(seq(oid("1.2.840.113549.1.1.1"), b"\x05\x00"), bits(seq(integer(self.n), integer(self.e))))

    alg = property(lambda self: seq(oid("1.2.840.113549.1.1.11"), b"\x05\x00"))
    scheme = 0x0804

    def raw(self, em):
        return pow(int.from_bytes(em, "big"), self.d, self.n).to_bytes(self.size, "big")

    def sign(self, data, pss=False):
        h = hashlib.sha256(data).digest()
        if not pss:
            info = bytes.fromhex("3031300d060960864801650304020105000420") + h
            return self.raw(b"\x00\x01" + b"\xff" * (self.size - len(info) - 3) + b"\x00" + info)
        salt = hashlib.sha256(b"salt").digest()
        m = hashlib.sha256(bytes(8) + h + salt).digest()
        db = bytes(self.size - 66) + b"\x01" + salt
        mask = b"".join(hashlib.sha256(m + struct.pack(">I", i)).digest() for i in range(len(db) // 32 + 1))
        db = bytes(a ^ b for a, b in zip(db, mask))
        return self.raw(bytes([db[0] & 127]) + db[1:] + m + b"\xbc")


# ---- DER ----


def tlv(tag, *parts):
    body = b"".join(parts)
    n = len(body)
    if n < 128:
        return bytes([tag, n]) + body
    size = (n.bit_length() + 7) // 8
    return bytes([tag, 128 + size]) + n.to_bytes(size, "big") + body


def seq(*parts):
    return tlv(0x30, *parts)


def integer(n):
    return tlv(2, n.to_bytes(n.bit_length() // 8 + 1, "big"))


def bits(b, unused=0):
    return tlv(3, bytes([unused]), b)


def oid(text):
    a = [int(x) for x in text.split(".")]
    out = bytes([a[0] * 40 + a[1]])
    for v in a[2:]:
        b = [v & 127]
        while v > 127:
            v >>= 7
            b.append(v & 127 | 128)
        out += bytes(reversed(b))
    return tlv(6, out)


def name(cn, org=None):
    parts = [tlv(0x31, seq(oid("2.5.4.10"), tlv(12, org.encode())))] if org else []
    return seq(*parts, tlv(0x31, seq(oid("2.5.4.3"), tlv(12, cn.encode()))))


def when(t):
    return tlv(0x17, time.strftime("%y%m%d%H%M%SZ", time.gmtime(t)).encode())


NOW = int(time.time())
DAY = 86400


def ext(number, value, critical=False):
    return seq(oid(number), tlv(1, b"\xff") if critical else b"", tlv(4, value))


def san(*names, ips=(), others=()):
    return ext("2.5.29.17", seq(*[tlv(0x82, n.encode()) for n in names], *[tlv(0x87, bytes(i)) for i in ips], *others))


def basic(ca=True, path=None):
    return ext("2.5.29.19", seq(tlv(1, b"\xff") if ca else b"", integer(path) if path is not None else b""), True)


def usage(first, critical=True):
    return ext("2.5.29.15", tlv(3, b"\x00" + bytes([first])), critical)


def ext_usage(*oids):
    return ext("2.5.29.37", seq(*[oid(o) for o in oids]))


SERVER_AUTH = "1.3.6.1.5.5.7.3.1"
CLIENT_AUTH = "1.3.6.1.5.5.7.3.2"


def constraints(permitted=(), excluded=(), critical=True):
    def trees(tag, xs):
        return tlv(tag, *[seq(x) for x in xs]) if xs else b""
    return ext("2.5.29.30", seq(trees(0xA0, permitted), trees(0xA1, excluded)), critical)


def dns_tree(n):
    return tlv(0x82, n.encode())


def cert(subject, issuer, key, signer, exts=(), nb=None, na=None, version=2, inner_alg=None, serial=7, raw_validity=None, tail=b"", spki=None):
    """A certificate for key, signed by signer. exts are DER extensions."""
    alg = signer.alg
    validity = raw_validity or seq(when(NOW - DAY if nb is None else nb), when(NOW + 30 * DAY if na is None else na))
    tbs = seq(tlv(0xA0, integer(version)) if version else b"", integer(serial), inner_alg or alg, issuer, validity, subject, spki or key.spki(), tlv(0xA3, seq(*exts)) if exts else b"")
    return seq(tbs, alg, bits(signer.sign(tbs))) + tail


def pem(der):
    import base64
    b = base64.b64encode(der).decode()
    return "-----BEGIN CERTIFICATE-----\n" + "\n".join(b[i:i + 64] for i in range(0, len(b), 64)) + "\n-----END CERTIFICATE-----\n"


# ---- X25519, ChaCha20-Poly1305, HKDF ----

Q = 2**255 - 19


def x25519(k, u):
    k = bytearray(k)
    k[0] &= 248
    k[31] = k[31] & 127 | 64
    k = int.from_bytes(k, "little")
    x1 = int.from_bytes(u, "little") & (1 << 255) - 1
    x2, z2, x3, z3 = 1, 0, x1, 1
    for t in reversed(range(255)):
        if k >> t & 1:
            x2, z2, x3, z3 = x3, z3, x2, z2
        a, b, c, d = x2 + z2, x2 - z2, x3 + z3, x3 - z3
        da, cb = d * a, c * b
        x3, z3 = (da + cb) ** 2 % Q, x1 * (da - cb) ** 2 % Q
        aa, bb = a * a, b * b
        e = aa - bb
        x2, z2 = aa * bb % Q, e * (aa + 121665 * e) % Q
        if k >> t & 1:
            x2, z2, x3, z3 = x3, z3, x2, z2
    return (x2 * pow(z2, Q - 2, Q) % Q).to_bytes(32, "little")


def chacha_block(key, counter, nonce):
    m = 0xFFFFFFFF
    s = list(struct.unpack("<16I", b"expand 32-byte k" + key + struct.pack("<I", counter) + nonce))
    x = s[:]
    for _ in range(10):
        for a, b, c, d in ((0, 4, 8, 12), (1, 5, 9, 13), (2, 6, 10, 14), (3, 7, 11, 15), (0, 5, 10, 15), (1, 6, 11, 12), (2, 7, 8, 13), (3, 4, 9, 14)):
            for r1, r2 in ((16, 12), (8, 7)):
                x[a] = x[a] + x[b] & m
                v = x[d] ^ x[a]
                x[d] = (v << r1 | v >> 32 - r1) & m
                x[c] = x[c] + x[d] & m
                v = x[b] ^ x[c]
                x[b] = (v << r2 | v >> 32 - r2) & m
    return struct.pack("<16I", *[(a + b) & m for a, b in zip(x, s)])


def chacha_xor(key, nonce, data):
    out = bytearray()
    for i in range(0, len(data), 64):
        ks = chacha_block(key, i // 64 + 1, nonce)
        out += bytes(a ^ b for a, b in zip(data[i:i + 64], ks))
    return bytes(out)


def tag_of(key, nonce, aad, c):
    k = chacha_block(key, 0, nonce)
    r = int.from_bytes(k[:16], "little") & 0x0FFFFFFC0FFFFFFC0FFFFFFC0FFFFFFF
    msg = aad + bytes(-len(aad) % 16) + c + bytes(-len(c) % 16) + struct.pack("<QQ", len(aad), len(c))
    a = 0
    for i in range(0, len(msg), 16):
        a = (a + int.from_bytes(msg[i:i + 16] + b"\x01", "little")) * r % (2**130 - 5)
    return (a + int.from_bytes(k[16:32], "little") & (1 << 128) - 1).to_bytes(16, "little")


def extract(salt, ikm):
    return hmac.new(salt, ikm, hashlib.sha256).digest()


def label(secret, text, ctx, n):
    info = struct.pack(">H", n) + bytes([6 + len(text)]) + b"tls13 " + text.encode() + bytes([len(ctx)]) + ctx
    return hmac.new(secret, info + b"\x01", hashlib.sha256).digest()[:n]


def sha(data):
    return hashlib.sha256(data).digest()


class Keys:
    """One direction of traffic."""

    def __init__(self, secret):
        self.secret = secret
        self.key, self.iv, self.seq = label(secret, "key", b"", 32), label(secret, "iv", b"", 12), 0

    def nonce(self):
        n = (int.from_bytes(self.iv, "big") ^ self.seq).to_bytes(12, "big")
        self.seq += 1
        return n

    def seal(self, kind, data, pad=0):
        plain = data + bytes([kind]) + bytes(pad)
        head = struct.pack(">BHH", 23, 0x0303, len(plain) + 16)
        nonce = self.nonce()
        c = chacha_xor(self.key, nonce, plain)
        return head + c + tag_of(self.key, nonce, head, c)

    def open(self, head, body):
        nonce = self.nonce()
        if tag_of(self.key, nonce, head, body[:-16]) != body[-16:]:
            raise ValueError("bad record from the client")
        plain = chacha_xor(self.key, nonce, body[:-16]).rstrip(b"\x00")
        return plain[-1], plain[:-1]

    def update(self):
        return Keys(label(self.secret, "traffic upd", b"", 32))


# ---- the server ----


def message(kind, body):
    return bytes([kind]) + len(body).to_bytes(3, "big") + body


def record(kind, data, version=0x0303):
    return struct.pack(">BHH", kind, version, len(data)) + data


def extension(kind, body):
    return struct.pack(">HH", kind, len(body)) + body


# The random of a HelloRetryRequest, and one that asks for P-256.
RETRY = bytes.fromhex("cf21ad74e59a6111be1d8c021e65b891c2a211167abb8c5e079e09e2c8a8339c")
RETRY_P256 = [extension(43, b"\x03\x04"), extension(51, b"\x00\x17")]


class Closed(Exception):
    pass


class Server:
    """One connection. case overrides steps: see handshake()."""

    def __init__(self, sock, chain, key, case):
        self.sock, self.chain, self.key, self.case = sock, chain, key, case
        self.alert = None
        self.reader = self.writer = self.next_reader = None
        self.transcript = b""

    def recv(self, n):
        out = b""
        while len(out) < n:
            b = self.sock.recv(n - len(out))
            if not b:
                raise Closed()
            out += b
        return out

    def read(self):
        """The next record that is no change_cipher_spec, as (type, content), opened."""
        while True:
            head = self.recv(5)
            body = self.recv(struct.unpack(">H", head[3:])[0])
            kind = head[0]
            if kind == 20:
                continue
            if kind == 23 and self.reader:
                kind, body = self.reader.open(head, body)
            if kind == 21:
                self.alert = tuple(body)
                raise Closed()
            return kind, body

    def send(self, kind, data):
        self.sock.sendall(self.writer.seal(kind, data) if self.writer else record(kind, data))

    def get(self, what, default):
        v = self.case.get(what, default)
        return v(self) if callable(v) else v

    # The messages, each from the transcript so far.

    def hello_extensions(self):
        share = self.get("share", self.pub)
        return [extension(43, b"\x03\x04"), extension(51, struct.pack(">HH", self.get("group", self.group), len(share)) + share)]

    def server_hello(self):
        exts = b"".join(self.get("sh_exts", self.hello_extensions()))
        body = self.get("sh_version", b"\x03\x03") + self.get("sh_random", sha(b"server random")) + bytes([len(self.get("sh_sid", self.sid))]) + self.get("sh_sid", self.sid)
        body += self.get("sh_suite", b"\x13\x03") + self.get("sh_compression", b"\x00") + struct.pack(">H", len(exts)) + exts
        return message(2, body)

    def m_ee(self):
        exts = b"".join(self.get("ee_exts", [extension(16, b"\x00\x09\x08http/1.1")]))
        return message(8, struct.pack(">H", len(exts)) + exts)

    def m_request(self):
        exts = extension(13, b"\x00\x02\x04\x03")
        return message(13, self.get("request_context", b"\x00") + struct.pack(">H", len(exts)) + exts)

    def m_cert(self):
        exts = self.get("cert_exts", b"")
        entries = b"".join(len(c).to_bytes(3, "big") + c + struct.pack(">H", len(exts)) + exts for c in self.chain)
        return message(11, self.get("cert_context", b"\x00") + len(entries).to_bytes(3, "big") + entries)

    def m_cv(self):
        content = b" " * 64 + self.get("cv_text", b"TLS 1.3, server CertificateVerify") + b"\x00" + sha(self.get("cv_transcript", self.transcript))
        key = self.get("cv_key", self.key)
        scheme = self.get("cv_scheme", key.scheme)
        sig = self.get("cv_sig", key.sign(content, scheme == 0x0804))
        return message(15, struct.pack(">HH", scheme, len(sig)) + sig)

    def m_fin(self):
        return message(20, self.get("fin", hmac.new(label(self.ss, "finished", b"", 32), sha(self.transcript), hashlib.sha256).digest()))

    def read_hello(self):
        """The next ClientHello, with its extensions in self.offered."""
        kind, hello = self.read()
        n = 4 + int.from_bytes(hello[1:4], "big")
        while len(hello) < n:
            hello += self.read()[1]
        self.hello = hello
        self.sid = hello[39:39 + hello[38]]
        at = 39 + len(self.sid)
        at += 2 + struct.unpack(">H", hello[at:at + 2])[0]
        at += 1 + hello[at] + 2
        self.offered = {}
        while at < len(hello):
            k, m = struct.unpack(">HH", hello[at:at + 4])
            self.offered[k] = hello[at + 4:at + 4 + m]
            at += 4 + m
        return hello

    def retry(self, hello):
        """Sends a HelloRetryRequest and reads the second hello. Returns the transcript up to it,
        and the hello."""
        exts = b"".join(self.get("retry", None))
        m = message(2, b"\x03\x03" + RETRY + bytes([len(self.sid)]) + self.sid + b"\x13\x03\x00" + struct.pack(">H", len(exts)) + exts)
        if "edit_retry" in self.case:
            m = self.case["edit_retry"](self, m)
        first = {k: v for k, v in self.offered.items() if k != 51}
        self.sock.sendall(record(22, m) * self.case.get("retries", 1) + record(20, b"\x01"))
        second = self.read_hello()
        cookie = self.offered.pop(44, None)
        if second[:39 + len(self.sid)][4:] != hello[:39 + len(self.sid)][4:] or {k: v for k, v in self.offered.items() if k != 51} != first:
            raise ValueError("the second hello differs from the first")
        if "edit_retry" not in self.case and cookie != next((e[4:] for e in self.get("retry", None) if e[:2] == b"\x00\x2c"), None):
            raise ValueError("the cookie did not come back: %r" % cookie)
        return message(254, sha(hello)) + m, second

    def start(self):
        """Reads the ClientHello and makes the handshake keys. Returns the ServerHello."""
        hello = self.read_hello()
        before = b""
        if "retry" in self.case:
            before, hello = self.retry(hello)
        # The client sends one key.
        self.group, n = struct.unpack(">HH", self.offered[51][2:6])
        share = self.offered[51][6:]
        if len(share) != n:
            raise ValueError("more than one key")
        priv = sha(b"server key")
        if self.group == 0x17:
            d = int.from_bytes(priv, "big") % N
            both = lambda p: p[0].to_bytes(32, "big") + p[1].to_bytes(32, "big")
            self.pub = b"\x04" + both(ec_mul(d, G))
            shared = both(ec_mul(d, (int.from_bytes(share[1:33], "big"), int.from_bytes(share[33:], "big"))))[:32]
        else:
            self.pub = x25519(priv, b"\x09" + bytes(31))
            shared = x25519(priv, share)
        sh = self.server_hello()
        self.transcript = before + hello + sh
        zero = bytes(32)
        hs = extract(label(extract(zero, zero), "derived", sha(b""), 32), shared)
        self.cs = label(hs, "c hs traffic", sha(self.transcript), 32)
        self.ss = label(hs, "s hs traffic", sha(self.transcript), 32)
        self.master = extract(label(hs, "derived", sha(b""), 32), zero)
        return sh

    def handshake(self):
        sh = self.start()
        self.reader = Keys(self.cs)
        self.sock.sendall(self.get("hello_records", record(22, sh)))
        self.sock.sendall(self.get("after_hello", record(20, b"\x01")))
        self.writer = Keys(self.ss)
        pieces = []
        for what in self.case.get("order", ["ee", "cert", "cv", "fin"]):
            m = getattr(self, "m_" + what)()
            edit = self.case.get("edit_" + what)
            if edit:
                m = edit(self, m)
            pieces.append(m)
            self.transcript += m
        c = self.case
        if "flight" in c:
            c["flight"](self, pieces)
        else:
            for m in pieces:
                self.send(22, m)
        after = sha(self.transcript)
        self.writer = Keys(label(self.master, "s ap traffic", after, 32))
        app = Keys(label(self.master, "c ap traffic", after, 32))
        data = b""
        while True:
            kind, body = self.read()
            if kind != 22:
                raise ValueError("the client sent record type %d instead of Finished" % kind)
            data += body
            if data[0] == 11:
                n = 4 + int.from_bytes(data[1:4], "big")
                self.transcript += data[:n]
                self.client_cert = data[:n]
                data = data[n:]
            if len(data) >= 36:
                break
        want = hmac.new(label(self.cs, "finished", b"", 32), sha(self.transcript), hashlib.sha256).digest()
        if data != message(20, want):
            raise ValueError("the client's Finished is wrong")
        self.reader = app

    def request(self):
        data = b""
        while b"\r\n\r\n" not in data:
            kind, body = self.read()
            if kind == 23:
                data += body
        return data

    def run(self):
        self.sock.settimeout(self.case.get("timeout", 20))
        try:
            self.handshake()
            self.request()
            if "app" in self.case:
                self.case["app"](self)
            else:
                self.send(23, answer("hello"))
                self.send(21, b"\x01\x00")
        except Closed:
            pass
        except ConnectionError:
            pass
        try:
            # What the client says to it, up to the end of the connection: an alert that came
            # before the client closed is still there to read.
            if self.alert is None:
                try:
                    self.sock.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
                while True:
                    self.read()
        except (Closed, ConnectionError):
            pass
        finally:
            self.sock.close()


def prf(secret, text, seed, n):
    """The PRF of TLS 1.2 with SHA-256 (RFC 5246, section 5)."""
    seed = text.encode() + seed
    out, a = b"", seed
    while len(out) < n:
        a = hmac.new(secret, a, hashlib.sha256).digest()
        out += hmac.new(secret, a + seed, hashlib.sha256).digest()
    return out[:n]


class Keys12:
    """One direction of traffic of TLS 1.2 with ChaCha20-Poly1305 (RFC 7905)."""

    def __init__(self, key, iv):
        self.key, self.iv, self.seq = key, iv, 0

    def step(self, kind, n):
        nonce = (int.from_bytes(self.iv, "big") ^ self.seq).to_bytes(12, "big")
        aad = struct.pack(">QBHH", self.seq, kind, 0x0303, n)
        self.seq += 1
        return nonce, aad

    def seal(self, kind, data):
        nonce, aad = self.step(kind, len(data))
        c = chacha_xor(self.key, nonce, data)
        return record(kind, c + tag_of(self.key, nonce, aad, c))

    def open(self, head, body):
        nonce, aad = self.step(head[0], len(body) - 16)
        if tag_of(self.key, nonce, aad, body[:-16]) != body[-16:]:
            raise ValueError("bad record from the client")
        return head[0], chacha_xor(self.key, nonce, body[:-16])


# The two extensions of a good ServerHello of TLS 1.2: secure renegotiation, extended master secret.
RENEGOTIATION, EXTENDED = extension(0xFF01, b"\x00"), extension(23, b"")


class Server12(Server):
    """The same for TLS 1.2, with ECDHE and ChaCha20-Poly1305."""

    def read(self):
        while True:
            head = self.recv(5)
            body = self.recv(struct.unpack(">H", head[3:])[0])
            kind = head[0]
            if kind == 20:
                self.reader = self.next_reader
                continue
            if self.reader:
                kind, body = self.reader.open(head, body)
            if kind == 21:
                self.alert = tuple(body)
                raise Closed()
            return kind, body

    def server_hello(self):
        exts = b"".join(self.get("sh_exts", [RENEGOTIATION, EXTENDED]))
        body = self.get("sh_version", b"\x03\x03") + self.random + bytes([len(self.get("sh_sid", b""))]) + self.get("sh_sid", b"")
        body += self.get("sh_suite", b"\xcc\xa9" if self.key.scheme == 0x0403 else b"\xcc\xa8") + self.get("sh_compression", b"\x00")
        return message(2, body + (struct.pack(">H", len(exts)) + exts if exts else b""))

    def m_cert(self):
        entries = b"".join(len(c).to_bytes(3, "big") + c for c in self.chain)
        return message(11, len(entries).to_bytes(3, "big") + entries)

    def m_key(self):
        share = self.get("share", self.pub)
        params = self.get("params", b"\x03" + struct.pack(">HB", self.group, len(share)) + share)
        key = self.get("cv_key", self.key)
        scheme = self.get("cv_scheme", key.scheme)
        sig = key.sign(self.get("signed", self.hello[6:38] + self.random + params), scheme == 0x0804)
        return message(12, params + struct.pack(">HH", scheme, len(sig)) + sig)

    def m_request(self):
        return message(13, b"\x01\x40\x00\x02\x04\x03\x00\x00")

    def m_done(self):
        return message(14, self.get("done", b""))

    def m_ticket(self):
        return message(4, bytes(4) + b"\x00\x03abc")

    def m_status(self):
        return message(22, b"\x01\x00\x00\x01a")

    def handshake(self):
        hello = self.read_hello()
        if b"\x03\x03" not in self.offered[43] or 23 not in self.offered or self.offered[0xFF01] != b"\x00":
            raise ValueError("the hello does not offer TLS 1.2")
        self.random = self.get("sh_random", sha(b"server random"))
        self.group = self.case.get("group", 0x1D)
        priv = sha(b"server key")
        d = int.from_bytes(priv, "big") % N
        both = lambda p: p[0].to_bytes(32, "big") + p[1].to_bytes(32, "big")  # noqa: E731
        self.pub = x25519(priv, b"\x09" + bytes(31)) if self.group == 0x1D else b"\x04" + both(ec_mul(d, G))
        self.transcript = hello
        pieces = []
        for what in ["hello"] + self.case.get("order", ["cert", "key", "done"]):
            m = self.server_hello() if what == "hello" else getattr(self, "m_" + what)()
            if "edit_" + what in self.case:
                m = self.case["edit_" + what](self, m)
            pieces.append(m)
            self.transcript += m
        if "flight" in self.case:
            self.case["flight"](self, pieces)
        else:
            self.sock.sendall(self.get("before", b"") + b"".join(record(22, m) for m in pieces))
        # An empty certificate when one was asked for, then the key.
        data = b""
        while True:
            data += self.read()[1]
            if data[:1] == b"\x0b" and len(data) >= 7:
                self.client_cert, data = data[:7], data[7:]
                self.transcript += self.client_cert
            if len(data) >= 5 and len(data) >= 5 + data[4]:
                break
        self.transcript += data
        share = data[5:]
        if self.group == 0x1D:
            shared = x25519(priv, share)
        else:
            shared = both(ec_mul(d, (int.from_bytes(share[1:33], "big"), int.from_bytes(share[33:], "big"))))[:32]
        if EXTENDED in self.get("sh_exts", [RENEGOTIATION, EXTENDED]):
            master = prf(shared, "extended master secret", sha(self.transcript), 48)
        else:
            master = prf(shared, "master secret", hello[6:38] + self.random, 48)
        block = prf(master, "key expansion", self.random + hello[6:38], 88)
        self.next_reader = Keys12(block[:32], block[64:76])
        kind, fin = self.read()
        if fin != message(20, prf(master, "client finished", sha(self.transcript), 12)):
            raise ValueError("the client's Finished is wrong")
        self.transcript += fin
        self.sock.sendall(self.get("change", record(20, b"\x01")))
        self.writer = Keys12(block[32:64], block[76:])
        good = message(20, prf(master, "server finished", sha(self.transcript), 12))
        self.sock.sendall(self.get("last", lambda s: s.writer.seal(22, s.get("fin", good))))


def answer(body, length=True, close=True):
    head = "HTTP/1.1 200 OK\r\n" + ("Content-Length: %d\r\n" % len(body) if length else "") + ("Connection: close\r\n" if close else "")
    return (head + "\r\n" + body).encode()


def listen():
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", 0))
    s.listen(16)
    return s, s.getsockname()[1]
