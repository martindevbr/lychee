"""The rules of certificates (RFC 5280, RFC 6125) and of the TLS 1.3 client (RFC 8446), one by one.

    python3 tests/tools/tls_rules.py [--check] [--only text] [path to lychee]

Each case is a server that does one thing: most of them one thing wrong, which the client of
std/http has to refuse with the right message and, where the RFC names one, the right alert.
The rest are unusual and right, and have to work. The server and its certificates come from
minitls.py. On Windows, or with --trust, the client names the roots for each host with net_trust,
which is what brings it to Lychee's own TLS there. A socket that is closed with bytes nobody has read
takes the alert along on Windows, so one that did not arrive is no failure there; a wrong one is.
--check runs the client in the interpreter with every access to memory checked (Linux).
"""

import argparse
import os
import struct
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from minitls import *  # noqa: E402,F403

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

CLIENT = """import "std/http"
import "std/net"
import "std/fs"
fn main() {
	trust := env("TLS_RULES_TRUST") or ""
	for url in args() {
		// https://HOST:PORT/, where the host may be an address in brackets.
		if trust != "" {
			host := url[8..find_last(url, ":")]
			net_trust(host, read_file(trust) or "") catch e { println("error", e) }
		}
		r := http_get(url) catch e {
			println("error", e)
			flush_line()
			continue
		}
		println(r.status, r.body)
	}
}
fn flush_line() { }
"""

# ---- certificates ----

ROOT_KEY, MID_KEY, LEAF_KEY, OTHER_KEY = EcKey("root"), EcKey("mid"), EcKey("leaf"), EcKey("other")
ROOT_NAME, MID_NAME, LEAF_NAME = name("Test Root"), name("Test Intermediate", "Test"), name("localhost")
CA = [basic(), usage(0x06)]
GOOD = [basic(False), usage(0x80), ext_usage(SERVER_AUTH), san("localhost")]

ROOT_CERT = cert(ROOT_NAME, ROOT_NAME, ROOT_KEY, ROOT_KEY, CA)
OLD_ROOT = cert(name("Old Root"), name("Old Root"), OTHER_KEY, OTHER_KEY, CA, NOW - 90 * DAY, NOW - DAY)
# Same name and key as an expired root: the good one has to be found.
TWIN_OLD = cert(name("Twin"), name("Twin"), OTHER_KEY, OTHER_KEY, CA, NOW - 90 * DAY, NOW - DAY)
TWIN = cert(name("Twin"), name("Twin"), OTHER_KEY, OTHER_KEY, CA)
SMALL_RSA = RsaKey("small", 1024)
BIG_RSA = RsaKey("big", 2048)


def leaf(exts=GOOD, key=LEAF_KEY, issuer=ROOT_NAME, signer=ROOT_KEY, subject=LEAF_NAME, **kw):
    return cert(subject, issuer, key, signer, exts, **kw)


def mid(exts=CA, key=MID_KEY, issuer=ROOT_NAME, signer=ROOT_KEY, subject=MID_NAME, **kw):
    return cert(subject, issuer, key, signer, exts, **kw)


def under(ca_exts, leaf_exts=GOOD, subject=LEAF_NAME, **kw):
    """A chain of an intermediate with these extensions and a leaf."""
    return [leaf(leaf_exts, issuer=MID_NAME, signer=MID_KEY, subject=subject), mid(ca_exts, **kw)]


def named(*names, **kw):
    return [basic(False), san(*names, **kw)]


def broken_signature():
    c = bytearray(leaf())
    c[-1] ^= 1
    return bytes(c)


def long_chain(n):
    """n intermediates in a row."""
    out, issuer, signer = [], ROOT_NAME, ROOT_KEY
    for i in range(n):
        k, nm = EcKey("step%d" % i), name("Step %d" % i)
        out.insert(0, cert(nm, issuer, k, signer, CA))
        issuer, signer = nm, k
    return [leaf(issuer=issuer, signer=signer)] + out


def access(address):
    """The authority information access: an OCSP responder, then the address of the issuer."""
    return ext("1.3.6.1.5.5.7.1.1", seq(seq(oid("1.3.6.1.5.5.7.48.1"), tlv(0x86, b"http://ocsp.example")), seq(oid("1.3.6.1.5.5.7.48.2"), tlv(0x86, address))))


ACCESS = access(b"http://ca.example/mid.crt")
UNTRUSTED = "not from a trusted authority"
HOST = "for another host name"
EXPIRED = "expired or is not valid yet"
UNREADABLE = "certificate that cannot be read"
CRITICAL = "critical extension that is not supported"
SERVER = "not meant for a server"
ISSUE = "may not issue certificates"
NAMES = "may not issue certificates for this name"
KEY = "key that is not accepted"
INVALID = "invalid message"
OK = "200 hello"

UNKNOWN_EXT = "1.3.6.1.4.1.99999.1"
TWO_ALGS = seq(oid("1.2.840.10045.4.3.3"))
MIDDLE = [san("localhost"), basic(False)]

# name, chain, what the client says, alert (None: not looked at), url host, key of the server
CERTS = [
    ("a plain chain", lambda: [leaf()], OK),
    ("a chain with an intermediate", lambda: under(CA), OK),
    ("intermediates out of order, with one that does not belong", lambda: [long_chain(3)[0], OLD_ROOT] + long_chain(3)[:0:-1], OK),
    ("the root sent too", lambda: [leaf(), ROOT_CERT], OK),
    ("RSA leaf, PSS signature", lambda: [leaf(key=BIG_RSA)], OK, None, "localhost", BIG_RSA),
    ("RSA authority", lambda: [leaf(issuer=name("RSA Root"), signer=BIG_RSA)], OK),
    ("two roots of one name, the first expired", lambda: [leaf(issuer=name("Twin"), signer=OTHER_KEY)], OK),
    # Signatures and issuers (RFC 5280, 6.1.3 a)
    ("broken signature", lambda: [broken_signature()], UNTRUSTED, 46),
    ("signed by a stranger with the name of the root", lambda: [leaf(signer=OTHER_KEY)], UNTRUSTED, 46),
    ("self-signed", lambda: [cert(LEAF_NAME, LEAF_NAME, LEAF_KEY, LEAF_KEY, GOOD)], UNTRUSTED),
    ("the intermediate is missing", lambda: under(CA)[:1], 'the certificate of "Test Intermediate" is missing, neither sent by the server nor among the trusted ones', 46),
    ("the intermediate is missing, with its address", lambda: [leaf(GOOD + [ACCESS], issuer=MID_NAME, signer=MID_KEY)], "the trusted ones; it says to be at http://ca.example/mid.crt", 46),
    ("the second intermediate is missing", lambda: long_chain(2)[:2], 'the certificate of "Step 0" is missing'),
    ("a name of a missing one with an escape in it", lambda: [leaf(issuer=name("a\x1b[2Jb\nc"), signer=MID_KEY)], 'the certificate of "a?[2Jb?c" is missing'),
    ("an address of a missing one that is no web address", lambda: [leaf(GOOD + [access(b"file:///etc/x")], issuer=MID_NAME, signer=MID_KEY)], "trusted ones"),
    ("an authority information access that cannot be read", lambda: [leaf(GOOD + [ext("1.3.6.1.5.5.7.1.1", b"\x30\x50ab")])], OK),
    ("the same without its authority", lambda: [leaf(GOOD + [ext("1.3.6.1.5.5.7.1.1", b"\x30\x50ab")], issuer=MID_NAME, signer=MID_KEY)], "trusted ones"),
    ("two different signature algorithms (4.1.1.2)", lambda: [leaf(inner_alg=TWO_ALGS)], UNREADABLE, 42),
    ("an RSA key of 1024 bits in the leaf", lambda: [leaf(key=SMALL_RSA)], KEY, None, "localhost", SMALL_RSA),
    ("an RSA key of 1024 bits in an authority", lambda: [leaf(issuer=MID_NAME, signer=SMALL_RSA), mid(key=SMALL_RSA)], KEY),
    # Validity (4.1.2.5, 6.1.3 a 2)
    ("expired", lambda: [leaf(nb=NOW - 9 * DAY, na=NOW - DAY)], EXPIRED),
    ("not valid yet", lambda: [leaf(nb=NOW + DAY)], EXPIRED),
    ("expired intermediate", lambda: under(CA, nb=NOW - 9 * DAY, na=NOW - DAY), "intermediate certificate has expired"),
    ("expired root", lambda: [leaf(issuer=name("Old Root"), signer=OTHER_KEY)], "root certificate has expired"),
    ("a time with a sign in it", lambda: [leaf(raw_validity=seq(tlv(0x17, b"-10101000000Z"), when(NOW + DAY)))], UNREADABLE),
    ("a time not in Z form", lambda: [leaf(raw_validity=seq(tlv(0x17, b"2001010000+0100"[:13]), when(NOW + DAY)))], UNREADABLE),
    ("a generalized time", lambda: [leaf(raw_validity=seq(tlv(0x18, b"20200101000000Z"), tlv(0x18, b"20991231235959Z")))], OK),
    # Names (RFC 6125, 6.4; RFC 5280, 4.2.1.6)
    ("another host", lambda: [leaf(named("example.com"))], HOST),
    ("only the common name says localhost", lambda: [leaf([basic(False)])], HOST),
    ("capital letters", lambda: [leaf(named("LocalHost"))], OK),
    ("a zero byte in the name", lambda: [leaf(named("localhost\x00.example.com"))], HOST),
    ("a wildcard for one label", lambda: [leaf(named("*.sub.localhost"))], OK, None, "a.sub.localhost"),
    ("a wildcard does not cover two labels", lambda: [leaf(named("*.sub.localhost"))], HOST, None, "a.b.sub.localhost"),
    ("a wildcard does not cover the name itself", lambda: [leaf(named("*.sub.localhost"))], HOST, None, "sub.localhost"),
    ("a wildcard right under the top", lambda: [leaf(named("*.localhost"))], HOST, None, "a.localhost"),
    ("a wildcard alone", lambda: [leaf(named("*"))], HOST),
    ("a wildcard inside a label", lambda: [leaf(named("a*.sub.localhost"))], HOST, None, "ab.sub.localhost"),
    ("a wildcard that is not the first label", lambda: [leaf(named("a.*.localhost"))], HOST, None, "a.sub.localhost"),
    ("an address", lambda: [leaf(named(ips=[(127, 0, 0, 1)]))], OK, None, "127.0.0.1"),
    ("another address", lambda: [leaf(named(ips=[(127, 0, 0, 2)]))], HOST, None, "127.0.0.1"),
    ("an address written as a DNS name", lambda: [leaf(named("127.0.0.1"))], HOST, None, "127.0.0.1"),
    # Basic constraints and path length (4.2.1.9, 6.1.4 k to m)
    ("an intermediate that is no authority", lambda: under([basic(False), usage(0x06)]), ISSUE),
    ("an intermediate without basic constraints", lambda: under([usage(0x06)]), ISSUE),
    ("a leaf that issues", lambda: [leaf(issuer=LEAF_NAME, signer=OTHER_KEY, subject=name("x")), leaf(key=OTHER_KEY)], ISSUE),
    ("path length 0 with a leaf below", lambda: under([basic(True, 0), usage(0x06)]), OK),
    ("path length 0 with an intermediate below", lambda: [leaf(issuer=name("Low"), signer=OTHER_KEY), cert(name("Low"), MID_NAME, OTHER_KEY, MID_KEY, CA), mid([basic(True, 0), usage(0x06)])], "longer than an authority allows"),
    ("path length 1 with an intermediate below", lambda: [leaf(issuer=name("Low"), signer=OTHER_KEY), cert(name("Low"), MID_NAME, OTHER_KEY, MID_KEY, CA), mid([basic(True, 1), usage(0x06)])], OK),
    ("a chain of nine", lambda: long_chain(7), OK),
    ("a chain of twelve", lambda: long_chain(10), "chain is too long"),
    # Key usage (4.2.1.3, 6.1.4 n) and extended key usage (4.2.1.12)
    ("an authority that may not sign certificates", lambda: under([basic(), usage(0x80)]), ISSUE),
    ("a leaf that may not sign (RFC 8446, 4.4.2.2)", lambda: [leaf([basic(False), usage(0x20), san("localhost")])], SERVER),
    ("a leaf for clients only", lambda: [leaf([ext_usage(CLIENT_AUTH), san("localhost")])], SERVER),
    ("a leaf for any use", lambda: [leaf([ext_usage("2.5.29.37.0"), san("localhost")])], OK),
    ("an intermediate for clients only", lambda: under(CA + [ext_usage(CLIENT_AUTH)]), ISSUE),
    # Critical extensions (4.2)
    ("an unknown critical extension in the leaf", lambda: [leaf(GOOD + [ext(UNKNOWN_EXT, b"\x05\x00", True)])], CRITICAL),
    ("an unknown extension that is not critical", lambda: [leaf(GOOD + [ext(UNKNOWN_EXT, b"\x05\x00")])], OK),
    ("an unknown critical extension in an intermediate", lambda: under(CA + [ext(UNKNOWN_EXT, b"\x05\x00", True)]), CRITICAL),
    ("policy constraints, critical", lambda: under(CA + [ext("2.5.29.36", seq(tlv(0x80, b"\x00")), True)]), CRITICAL),
    ("certificate policies, critical", lambda: [leaf(GOOD + [ext("2.5.29.32", seq(seq(oid("2.23.140.1.2.1"))), True)])], OK),
    ("the same extension twice", lambda: [leaf(GOOD + [san("example.com")])], UNREADABLE),
    ("extensions in version 1", lambda: [leaf(version=0)], UNREADABLE),
    # Name constraints (4.2.1.10)
    ("a permitted name", lambda: under(CA + [constraints([dns_tree("localhost")])]), OK),
    ("a name that is not permitted", lambda: under(CA + [constraints([dns_tree("example.com")])]), NAMES),
    ("an excluded name", lambda: under(CA + [constraints(excluded=[dns_tree("localhost")])]), NAMES),
    ("constraints that are not critical hold too", lambda: under(CA + [constraints(excluded=[dns_tree("localhost")], critical=False)]), NAMES),
    ("a name below an excluded one", lambda: under(CA + [constraints(excluded=[dns_tree("localhost")])], named("a.sub.localhost")), NAMES, None, "a.sub.localhost"),
    ("a name that only ends like a permitted one", lambda: under(CA + [constraints([dns_tree("host")])]), NAMES),
    ("a wildcard over an excluded name", lambda: under(CA + [constraints(excluded=[dns_tree("b.sub.localhost")])], named("*.sub.localhost")), NAMES, None, "a.sub.localhost"),
    ("an address outside the permitted ones", lambda: under(CA + [constraints([tlv(0x87, bytes([10, 0, 0, 0, 255, 0, 0, 0]))])], named(ips=[(127, 0, 0, 1)])), NAMES, None, "127.0.0.1"),
    ("an address inside the permitted ones", lambda: under(CA + [constraints([tlv(0x87, bytes([127, 0, 0, 0, 255, 0, 0, 0]))])], named(ips=[(127, 0, 0, 1)])), OK, None, "127.0.0.1"),
    ("a subject outside the permitted names", lambda: under(CA + [constraints([tlv(0xA4, name("x", "Other")[:0] + seq(tlv(0x31, seq(oid("2.5.4.10"), tlv(12, b"Other")))))])]), NAMES),
    ("a subject inside the permitted names", lambda: under(CA + [constraints([tlv(0xA4, seq(tlv(0x31, seq(oid("2.5.4.10"), tlv(12, b"Good")))))])], subject=name("localhost", "Good")), OK),
    ("a kind of name that cannot be compared, constrained", lambda: under(CA + [constraints([tlv(0x81, b"example.com")])], [san("localhost", others=[tlv(0x81, b"a@example.com")])]), NAMES),
    # Encoding (4.1, X.690 10.1)
    ("bytes after the certificate", lambda: [leaf(tail=b"\x00")], UNREADABLE),
    ("not a certificate", lambda: [b"\x30\x03\x02\x01\x00"], UNREADABLE),
    ("an empty certificate", lambda: [b""], UNREADABLE),
    ("a length in more bytes than needed", lambda: [leaf(spki=b"\x30\x81" + LEAF_KEY.spki()[1:])], UNREADABLE),
    ("a key that is not on its curve", lambda: [leaf(spki=LEAF_KEY.spki()[:-1] + bytes([LEAF_KEY.spki()[-1] ^ 1]))], "signature does not match"),
    ("no certificate at all", lambda: [], "no certificate"),
]

# ---- the handshake ----


def pieces(sizes):
    """Sends the flight in records of these sizes, over and over."""
    def go(s, ms):
        data, i = b"".join(ms), 0
        while data:
            n = sizes[i % len(sizes)]
            s.send(22, data[:n])
            data, i = data[n:], i + 1
    return go


def with_between(kind, data):
    """The flight, with something between two pieces of a message."""
    def go(s, ms):
        flight = b"".join(ms)
        s.send(22, flight[:50])
        s.send(kind, data)
        s.send(22, flight[50:])
    return go


def raw_between(data):
    def go(s, ms):
        s.send(22, ms[0])
        s.sock.sendall(data)
        for m in ms[1:]:
            s.send(22, m)
    return go


def app(*steps):
    def go(s):
        for step in steps:
            step(s)
    return go


def data(body):
    return lambda s: s.send(23, body)


def key_update(asks, body=None, more=b""):
    def go(s):
        s.send(22, message(24, bytes([asks]) if body is None else body) + more)
        s.writer = s.writer.update()
    return go


def expect_update(s):
    # The client answers a KeyUpdate that asks with one of its own, then changes keys.
    kind, body = s.read()
    if (kind, body) != (22, message(24, b"\x00")):
        raise ValueError("no KeyUpdate from the client: %r" % ((kind, body),))
    s.reader = s.reader.update()


def close_notify(s):
    s.send(21, b"\x01\x00")


def raw(b):
    return lambda s: s.sock.sendall(b)


def flipped(s, ms):
    r = bytearray(s.writer.seal(22, ms[0]))
    r[-1] ^= 1
    s.sock.sendall(bytes(r))


TICKET = message(4, bytes(8) + b"\x01a" + b"\x00\x03xyz" + b"\x00\x00")
HALF = len(answer("hello")) - 3
WEAKER = "asked the server for an older TLS version"
CLOSED = "connection closed"

HANDSHAKE = [
    # name, what the server does otherwise, what the client says, alert
    # Records (5.1, 5.2, 5.4)
    ("the flight in one record", {"flight": pieces([16384])}, OK),
    ("the flight in tiny records", {"flight": pieces([1, 2, 3, 100])}, OK),
    ("padding", {"flight": lambda s, ms: [s.sock.sendall(s.writer.seal(22, m, 300)) for m in ms]}, OK),
    ("a record that does not authenticate", {"flight": flipped}, INVALID, 20),
    ("a record of padding only", {"flight": lambda s, ms: s.sock.sendall(s.writer.seal(0, b"", 20))}, INVALID, 10),
    ("an empty piece of a handshake message", {"flight": lambda s, ms: s.send(22, b"")}, INVALID, 10),
    ("a record longer than 2^14 + 256", {"flight": lambda s, ms: s.sock.sendall(record(23, bytes(16641)))}, INVALID, 22),
    ("a content longer than 2^14", {"flight": lambda s, ms: s.send(22, message(8, bytes(16381)))}, INVALID, 22),
    ("a record of no known type", {"flight": lambda s, ms: s.sock.sendall(record(99, b"x"))}, INVALID, 10),
    ("a plain record after the keys", {"flight": lambda s, ms: s.sock.sendall(record(22, ms[0]))}, INVALID, 10),
    ("application data during the handshake", {"flight": lambda s, ms: s.send(23, b"x")}, INVALID, 10),
    ("another record between the pieces of a message", {"flight": with_between(23, b"x")}, INVALID, 10),
    ("an answer in plain HTTP", {"hello_records": b"HTTP/1.1 400 Bad Request\r\n\r\n"}, INVALID, 10),
    # change_cipher_spec (5, D.4)
    ("no change_cipher_spec", {"after_hello": b""}, OK),
    ("change_cipher_spec in the middle", {"flight": raw_between(record(20, b"\x01"))}, OK),
    ("change_cipher_spec with another content", {"after_hello": record(20, b"\x02")}, INVALID, 10),
    ("change_cipher_spec of two bytes", {"after_hello": record(20, b"\x01\x01")}, INVALID, 10),
    ("change_cipher_spec inside an encrypted record", {"flight": lambda s, ms: s.send(20, b"\x01")}, INVALID, 10),
    # ServerHello (4.1.3, 4.2)
    ("another legacy version", {"sh_version": b"\x03\x04"}, INVALID, 47),
    ("another session id", {"sh_sid": bytes(32)}, INVALID, 47),
    ("no session id", {"sh_sid": b""}, INVALID, 47),
    ("a compression method", {"sh_compression": b"\x01"}, INVALID, 47),
    ("a cipher that was not offered", {"sh_suite": b"\x13\x02"}, "cipher in common", 47),
    ("an old server: no supported_versions (downgrade)", {"sh_exts": lambda s: s.hello_extensions()[1:]}, INVALID, 47),
    ("an old server with the mark of a downgrade", {"sh_exts": [], "sh_random": bytes(24) + b"DOWNGRD\x01"}, WEAKER, 47),
    ("TLS 1.2 in supported_versions", {"sh_exts": lambda s: [extension(43, b"\x03\x03"), s.hello_extensions()[1]]}, "went on without it", 47),
    ("no key share", {"sh_exts": lambda s: s.hello_extensions()[:1]}, "no key exchange", 109),
    ("a key share of another group", {"sh_exts": lambda s: [s.hello_extensions()[0], extension(51, b"\x00\x17\x00\x20" + s.pub)]}, "no key exchange", 47),
    ("a key share of a wrong length", {"sh_exts": lambda s: [s.hello_extensions()[0], extension(51, b"\x00\x1d\x00\x1f" + s.pub[:31])]}, "no key exchange", 47),
    ("a key share of zeros (7.4.2)", {"share": bytes(32)}, "invalid key", 47),
    ("an extension that was not asked for", {"sh_exts": lambda s: s.hello_extensions() + [extension(41, b"\x00\x00")]}, INVALID, 110),
    ("an extension twice", {"sh_exts": lambda s: s.hello_extensions() + s.hello_extensions()[:1]}, INVALID, 47),
    ("an extension that goes past the message", {"sh_exts": lambda s: s.hello_extensions() + [b"\x00\x33\x00\x90abc"]}, INVALID, 50),
    # HelloRetryRequest and P-256 (4.1.4, 4.2.2, 4.2.8)
    ("a server that wants P-256", {"retry": RETRY_P256}, OK),
    ("a server that wants P-256, with a cookie", {"retry": RETRY_P256 + [extension(44, b"\x00\x05hello")]}, OK),
    ("a server that only wants its cookie back", {"retry": RETRY_P256[:1] + [extension(44, b"\x00\x05hello")]}, OK),
    ("a hello without a version after a request", {"retry": RETRY_P256, "sh_exts": lambda s: s.hello_extensions()[1:]}, "went on without it", 70),
    ("a request for P-521, which was not offered", {"retry": [RETRY_P256[0], extension(51, b"\x00\x19")]}, "asks for another group", 47),
    ("a request for X25519, which has its key", {"retry": [RETRY_P256[0], extension(51, b"\x00\x1d")]}, "asks for another group", 47),
    ("a request that changes nothing", {"retry": RETRY_P256[:1]}, INVALID, 47),
    ("a request with a key in it", {"retry": [RETRY_P256[0], extension(51, b"\x00\x17\x00\x01x")]}, INVALID, 50),
    ("a request with an empty cookie", {"retry": RETRY_P256 + [extension(44, b"\x00\x00")]}, INVALID, 50),
    ("a request with a cookie of another length", {"retry": RETRY_P256 + [extension(44, b"\x00\x09hello")]}, INVALID, 50),
    ("a request with an extension that was not asked for", {"retry": RETRY_P256 + [extension(41, b"\x00\x00")]}, INVALID, 110),
    ("two requests", {"retry": RETRY_P256, "retries": 2}, "unexpected message", 10),
    ("a second cipher after the request", {"retry": RETRY_P256, "sh_suite": b"\x13\x01"}, INVALID, 47),
    ("another group than the one asked for", {"retry": RETRY_P256, "group": 0x1D, "share": bytes(range(32))}, "no key exchange", 47),
    ("a point that is not on the curve (4.2.8.2)", {"retry": RETRY_P256, "share": lambda s: s.pub[:64] + bytes([s.pub[64] ^ 1])}, "invalid key", 47),
    ("the point 0, 0", {"retry": RETRY_P256, "share": b"\x04" + bytes(64)}, "invalid key", 47),
    ("a point in another form", {"retry": RETRY_P256, "share": lambda s: b"\x06" + s.pub[1:]}, "invalid key", 47),
    ("a compressed point", {"retry": RETRY_P256, "share": lambda s: b"\x02" + s.pub[1:33]}, "no key exchange", 47),
    ("the point at infinity", {"retry": RETRY_P256, "share": b"\x00"}, "no key exchange", 47),
    ("a session id longer than the message", {"hello_records": lambda s: record(22, message(2, b"\x03\x03" + bytes(32) + b"\xff" + bytes(20)))}, INVALID, 50),
    ("a ServerHello cut short", {"hello_records": lambda s: record(22, message(2, b"\x03\x03"))}, INVALID, 50),
    ("another message first", {"hello_records": record(22, message(8, bytes(60)))}, INVALID, 10),
    ("more bytes with the ServerHello (5.1)", {"hello_records": lambda s: record(22, s.server_hello() + message(8, b"\x00\x00"))}, INVALID, 10),
    ("a message of 16 MB announced", {"hello_records": record(22, b"\x02\xff\xff\xff" + bytes(100))}, "too long", 47),
    # Alerts (6)
    ("the server refuses", {"hello_records": record(21, b"\x02\x28")}, "no TLS version or cipher in common"),
    ("the server fails", {"flight": lambda s, ms: s.send(21, b"\x02\x50")}, "sent alert 80"),
    ("the connection ends in the handshake", {"flight": lambda s, ms: s.sock.shutdown(1)}, CLOSED),
    # EncryptedExtensions (4.3.1)
    ("empty EncryptedExtensions", {"ee_exts": []}, OK),
    ("server_name and supported_groups", {"ee_exts": [extension(0, b""), extension(10, b"\x00\x02\x00\x1d")]}, OK),
    ("a protocol that was not offered (RFC 7301)", {"ee_exts": [extension(16, b"\x00\x03\x02h2")]}, INVALID, 47),
    ("two protocols", {"ee_exts": [extension(16, b"\x00\x0c\x02h2\x08http/1.1")]}, INVALID, 47),
    ("key_share in EncryptedExtensions", {"ee_exts": [extension(51, b"\x00\x00")]}, INVALID, 110),
    ("EncryptedExtensions with a wrong length", {"edit_ee": lambda s, m: message(8, b"\x00\x09\x00")}, INVALID, 50),
    # The order of messages (4, 4.4)
    ("a request for a client certificate", {"order": ["ee", "request", "cert", "cv", "fin"]}, OK),
    ("a request with a context", {"order": ["ee", "request", "cert", "cv", "fin"], "request_context": b"\x01a"}, INVALID, 50),
    ("no EncryptedExtensions", {"order": ["cert", "cv", "fin"]}, "unexpected message", 10),
    ("no certificate", {"order": ["ee", "fin"]}, "unexpected message", 10),
    ("no CertificateVerify", {"order": ["ee", "cert", "fin"]}, "unexpected message", 10),
    ("CertificateVerify before the certificate", {"order": ["ee", "cv", "cert", "fin"]}, "unexpected message", 10),
    ("two certificates messages", {"order": ["ee", "cert", "cert", "cv", "fin"]}, "unexpected message", 10),
    ("a request after the certificate", {"order": ["ee", "cert", "request", "cv", "fin"]}, "unexpected message", 10),
    ("a message with no meaning here", {"edit_ee": lambda s, m: message(1, bytes(40))}, "unexpected message", 10),
    # Certificate and CertificateVerify (4.4.2, 4.4.3)
    ("a certificate with a context", {"cert_context": b"\x01a"}, INVALID, 50),
    ("an extension of a certificate not asked for", {"cert_exts": extension(5, b"\x01\x00\x00\x00")}, INVALID, 110),
    ("a certificate longer than its message", {"edit_cert": lambda s, m: message(11, b"\x00\x00\x00\x08\x00\x01\x00abcde")}, INVALID, 50),
    ("a list of certificates longer than its message", {"edit_cert": lambda s, m: message(11, b"\x00\xff\xff\xff")}, INVALID, 50),
    ("an empty Certificate message", {"edit_cert": lambda s, m: message(11, b"")}, INVALID, 50),
    ("the signature of another key", {"cv_key": OTHER_KEY}, "signature does not match", 51),
    ("a signature over another transcript", {"cv_transcript": lambda s: s.transcript + b"x"}, "signature does not match", 51),
    ("the signature of a client", {"cv_text": b"TLS 1.3, client CertificateVerify"}, "signature does not match", 51),
    ("the scheme of another key", {"cv_scheme": 0x0804}, "signature does not match", 51),
    ("a scheme that was not offered (SHA-1)", {"cv_scheme": 0x0203}, "signature does not match", 51),
    ("a signature cut short", {"edit_cv": lambda s, m: message(15, m[4:-5])}, INVALID, 50),
    ("a CertificateVerify of two bytes", {"edit_cv": lambda s, m: message(15, b"\x04\x03")}, INVALID, 50),
    # Finished and the transcript (4.4.1, 4.4.4)
    ("a wrong Finished", {"fin": bytes(32)}, "Finished message is wrong", 51),
    ("a short Finished", {"fin": lambda s: hmac.new(label(s.ss, "finished", b"", 32), sha(s.transcript), hashlib.sha256).digest()[:16]}, "Finished message is wrong", 51),
    ("another hello in the transcript", {"fin": lambda s: hmac.new(label(s.ss, "finished", b"", 32), sha(s.transcript[1:]), hashlib.sha256).digest()}, "Finished message is wrong", 51),
    ("more bytes after Finished in its record", {"flight": lambda s, ms: s.send(22, b"".join(ms) + TICKET)}, INVALID, 10),
    # After the handshake (4.6, 5, 6.1)
    ("a ticket before the answer", {"app": app(lambda s: s.send(22, TICKET), data(answer("hello")), close_notify)}, OK),
    ("a ticket in two records", {"app": app(lambda s: s.send(22, TICKET[:5]), lambda s: s.send(22, TICKET[5:]), data(answer("hello")), close_notify)}, OK),
    ("empty application data", {"app": app(data(b""), data(answer("hello")), close_notify)}, OK),
    ("the server changes its keys", {"app": app(data(answer("hello")[:20]), key_update(0), data(answer("hello")[20:]), close_notify)}, OK),
    ("the server asks for new keys", {"app": app(key_update(1), data(answer("hello")), expect_update, close_notify)}, OK),
    ("a KeyUpdate of 2", {"app": app(key_update(2), data(answer("hello")))}, CLOSED, 47),
    ("a KeyUpdate of two bytes", {"app": app(key_update(0, b"\x00\x00"), data(answer("hello")))}, CLOSED, 47),
    ("more bytes after a KeyUpdate", {"app": app(key_update(0, None, TICKET), data(answer("hello")))}, CLOSED, 10),
    ("a request for a certificate after the handshake", {"app": app(lambda s: s.send(22, message(13, b"\x00\x00\x00")), data(answer("hello")))}, CLOSED, 10),
    ("a ClientHello from the server", {"app": app(lambda s: s.send(22, message(1, bytes(40))), data(answer("hello")))}, CLOSED, 10),
    ("data inside a handshake message", {"app": app(lambda s: s.send(22, TICKET[:5]), data(answer("hello")))}, CLOSED, 10),
    ("change_cipher_spec after the handshake", {"app": app(raw(record(20, b"\x01")), data(answer("hello")))}, CLOSED, 10),
    ("a changed record", {"app": app(raw(record(23, bytes(40))), data(answer("hello")))}, CLOSED, 20),
    ("user_canceled, then close_notify", {"app": app(data(answer("hello", False)), lambda s: s.send(21, b"\x01\x5a"), close_notify)}, OK),
    # Truncation (6.1)
    ("a body that ends with close_notify", {"app": app(data(answer("hello", False)), close_notify)}, OK),
    ("a body that ends with the connection", {"app": app(data(answer("hello", False)))}, CLOSED),
    ("a body that ends with an alert", {"app": app(data(answer("hello", False)), lambda s: s.send(21, b"\x02\x50"))}, CLOSED),
    ("a body shorter than its length", {"app": app(data(answer("hello")[:HALF]), close_notify)}, CLOSED),
]


def ext12(*more):
    return {"sh_exts": [RENEGOTIATION, EXTENDED] + list(more)}


UNEXPECTED = "unexpected message"
SIGNATURE = "signature does not match"
REQUEST12 = message(0, b"")

# The same for a server of TLS 1.2 (RFC 5246).
HANDSHAKE12 = [
    ("a plain handshake", {}, OK),
    ("the flight in one record", {"flight": lambda s, ms: s.sock.sendall(record(22, b"".join(ms)))}, OK),
    ("the flight in tiny records", {"flight": lambda s, ms: [s.sock.sendall(record(22, b"".join(ms)[i:i + 7])) for i in range(0, len(b"".join(ms)), 7)]}, OK),
    ("P-256", {"group": 0x17}, OK),
    ("a request for a client certificate", {"order": ["cert", "key", "request", "done"]}, OK),
    ("a warning that the name is not known (RFC 6066)", {"before": record(21, b"\x01\x70")}, OK),
    ("the same warning twice", {"before": record(21, b"\x01\x70") * 2}, "sent alert 112"),
    ("the same warning after the ServerHello", {"flight": lambda s, ms: s.sock.sendall(record(22, ms[0]) + record(21, b"\x01\x70") + record(22, b"".join(ms[1:])))}, "sent alert 112"),
    ("the same warning inside a message", {"flight": lambda s, ms: s.sock.sendall(record(22, ms[0][:9]) + record(21, b"\x01\x70") + record(22, b"".join(ms)[9:]))}, "sent alert 112"),
    ("a request for a certificate with nothing in it", {"order": ["cert", "key", "request", "done"], "edit_request": lambda s, m: message(13, b"")}, INVALID, 50),
    ("a request for a certificate without schemes", {"order": ["cert", "key", "request", "done"], "edit_request": lambda s, m: message(13, b"\x01\x40\x00\x00\x00\x00")}, INVALID, 50),
    ("a request for a certificate that is too short", {"order": ["cert", "key", "request", "done"], "edit_request": lambda s, m: message(13, m[4:-1])}, INVALID, 50),
    ("a server that insists on a certificate of the client", {"order": ["cert", "key", "request", "done"], "change": record(21, b"\x02\x28")}, "wants a certificate of the client"),
    ("alert 40 after the ServerHello", {"change": record(21, b"\x02\x28")}, "sent alert 40"),
    # ServerHello (7.4.1.3), versions (RFC 8446, 4.1.3)
    ("without the extended master secret (RFC 7627)", {"sh_exts": [RENEGOTIATION]}, OK),
    ("point formats, server name and protocol", ext12(extension(11, b"\x03\x00\x01\x02"), extension(0, b""), extension(16, b"\x00\x09\x08http/1.1")), OK),
    ("no secure renegotiation (RFC 5746)", {"sh_exts": [EXTENDED]}, "secure renegotiation", 40),
    ("no extensions at all", {"sh_exts": []}, "secure renegotiation", 40),
    ("renegotiation info of a second handshake", {"sh_exts": [extension(0xFF01, b"\x0c" + bytes(12)), EXTENDED]}, INVALID, 40),
    ("the mark of a downgrade from 1.3", {"sh_random": bytes(24) + b"DOWNGRD\x01"}, WEAKER, 47),
    ("the mark of a downgrade from 1.2", {"sh_random": bytes(24) + b"DOWNGRD\x00"}, WEAKER, 47),
    ("TLS 1.1", {"sh_version": b"\x03\x02"}, "only TLS 1.1 or older", 70),
    ("SSL 3", {"sh_version": b"\x03\x00"}, "only TLS 1.1 or older", 70),
    ("our session id, as if to resume", {"sh_sid": lambda s: s.sid}, INVALID, 47),
    ("a session id of its own", {"sh_sid": bytes(32)}, OK),
    ("a session id of 33 bytes", {"sh_sid": bytes(33)}, INVALID, 50),
    ("a compression method", {"sh_compression": b"\x01"}, INVALID, 47),
    ("CBC", {"sh_suite": b"\xc0\x23"}, "cipher in common", 47),
    ("RSA key exchange", {"sh_suite": b"\x00\x9c"}, "cipher in common", 47),
    ("no cipher at all", {"sh_suite": b"\x00\x00"}, "cipher in common", 47),
    ("a cipher of TLS 1.3", {"sh_suite": b"\x13\x03"}, "cipher in common", 47),
    ("a session ticket that was not asked for", ext12(extension(35, b"")), INVALID, 110),
    ("an extension twice", ext12(EXTENDED), INVALID, 47),
    ("an extended master secret with something in it", {"sh_exts": [RENEGOTIATION, extension(23, b"a")]}, INVALID, 50),
    ("point formats without the plain one", ext12(extension(11, b"\x01\x01")), INVALID, 47),
    ("point formats of a wrong length", ext12(extension(11, b"\x05\x00")), INVALID, 50),
    ("a protocol that was not offered", ext12(extension(16, b"\x00\x03\x02h2")), INVALID, 47),
    # Certificate and ServerKeyExchange (RFC 8422, 5.4)
    ("a cipher for the other kind of key", {"sh_suite": b"\xcc\xa8"}, "does not fit the cipher", 47),
    ("an empty list of certificates", {"edit_cert": lambda s, m: message(11, bytes(3))}, "no certificate", 46),
    ("a certificate longer than its message", {"edit_cert": lambda s, m: message(11, b"\x00\x00\x05\x00\x01\x00ab")}, INVALID, 50),
    ("the signature of another key", {"cv_key": OTHER_KEY}, SIGNATURE, 51),
    ("a signature over other randoms", {"signed": lambda s: bytes(64) + b"\x03\x00\x1d\x20" + s.pub}, SIGNATURE, 51),
    ("a scheme that was not offered (SHA-1)", {"cv_scheme": 0x0203}, SIGNATURE, 51),
    ("the scheme of another key", {"cv_scheme": 0x0401}, SIGNATURE, 51),
    ("a curve that was not offered (P-521)", {"params": b"\x03\x00\x19\x85" + bytes(133)}, "no key exchange in common", 47),
    ("a curve written out", {"params": b"\x01" + bytes(60)}, "no key exchange in common", 47),
    ("a key of a wrong length", {"params": lambda s: b"\x03\x00\x1d\x1f" + s.pub[:31]}, INVALID, 50),
    ("a key of zeros", {"share": bytes(32)}, "invalid key", 47),
    ("a point that is not on the curve", {"group": 0x17, "share": lambda s: s.pub[:64] + bytes([s.pub[64] ^ 1])}, "invalid key", 47),
    ("bytes after the signature", {"edit_key": lambda s, m: message(12, m[4:] + b"a")}, INVALID, 50),
    ("a ServerKeyExchange of one byte", {"edit_key": lambda s, m: message(12, b"\x03")}, INVALID, 50),
    # The order of messages, and change_cipher_spec (7.1; CVE-2014-0224)
    ("no certificate", {"order": ["key", "done"]}, UNEXPECTED, 10),
    ("no key", {"order": ["cert", "done"]}, UNEXPECTED, 10),
    ("the key first", {"order": ["key", "cert", "done"]}, UNEXPECTED, 10),
    ("two certificates messages", {"order": ["cert", "cert", "key", "done"]}, UNEXPECTED, 10),
    ("a request before the key", {"order": ["cert", "request", "key", "done"]}, UNEXPECTED, 10),
    ("a certificate status that was not asked for", {"order": ["cert", "status", "key", "done"]}, UNEXPECTED, 10),
    ("a ServerHelloDone with something in it", {"done": b"a"}, INVALID, 50),
    ("a message after ServerHelloDone", {"flight": lambda s, ms: s.sock.sendall(record(22, b"".join(ms) + REQUEST12))}, INVALID, 50),
    ("change_cipher_spec before the hello", {"before": record(20, b"\x01")}, UNEXPECTED, 10),
    ("change_cipher_spec before the key", {"flight": lambda s, ms: s.sock.sendall(record(22, ms[0]) + record(20, b"\x01") + record(22, b"".join(ms[1:])))}, UNEXPECTED, 10),
    ("no change_cipher_spec", {"change": b""}, UNEXPECTED, 10),
    ("no change_cipher_spec, Finished in plain", {"change": b"", "last": lambda s: record(22, message(20, bytes(12)))}, UNEXPECTED, 10),
    ("two of them", {"change": record(20, b"\x01") * 2}, INVALID, 10),
    ("another content of it", {"change": record(20, b"\x02")}, INVALID, 10),
    ("a ticket that was not asked for", {"change": lambda s: record(22, s.m_ticket()) + record(20, b"\x01")}, UNEXPECTED, 10),
    ("a wrong Finished", {"fin": message(20, bytes(12))}, "Finished message is wrong", 51),
    ("a short Finished", {"fin": message(20, b"")}, "Finished message is wrong", 51),
    ("data before Finished", {"last": lambda s: s.writer.seal(23, b"a")}, INVALID, 10),
    ("Finished in plain after the change", {"last": record(22, message(20, bytes(12)))}, INVALID, 20),
    # Records (6.2.1, 6.2.3) and what comes later
    ("a record of another version", {"change": record(20, b"\x01", 0x0302)}, INVALID, 70),
    ("application data in plain", {"flight": lambda s, ms: s.sock.sendall(record(22, ms[0]) + record(23, b"a"))}, INVALID, 10),
    ("the answer in two records, one of them empty", {"app": app(data(b""), data(answer("hello")[:9]), data(answer("hello")[9:]), close_notify)}, OK),
    ("a changed record", {"app": app(raw(record(23, bytes(40))), data(answer("hello")))}, CLOSED, 20),
    ("a record too short for its tag", {"app": app(raw(record(23, bytes(15))), data(answer("hello")))}, CLOSED, 20),
    ("a content longer than 2^14", {"app": app(data(bytes(16385)))}, CLOSED, 22),
    ("empty records and warnings, 32", {"app": app(*[data(b"")] * 30, *[lambda s: s.send(21, b"\x01\x5a")] * 2, data(answer("hello")), close_notify)}, OK),
    ("33 of them", {"app": app(*[data(b"")] * 30, *[lambda s: s.send(21, b"\x01\x5a")] * 3, data(answer("hello")), close_notify)}, CLOSED, 10),
    ("a request for a second handshake", {"app": app(lambda s: s.send(22, REQUEST12), data(answer("hello")))}, CLOSED, 100),
    ("a KeyUpdate, which only TLS 1.3 has", {"app": app(lambda s: s.send(22, message(24, b"\x00")), data(answer("hello")))}, CLOSED, 10),
    ("a second change_cipher_spec", {"app": app(raw(record(20, b"\x01")), data(answer("hello")))}, CLOSED, 10),
    ("a body that ends with close_notify", {"app": app(data(answer("hello", False)), close_notify)}, OK),
    ("a body that ends with the connection", {"app": app(data(answer("hello", False)))}, CLOSED),
]


def run_client(cases, lychee, check, trust=False):
    """Runs the client once against a server per case: (name, chain, key, overrides, host, ...).
    Returns its lines, its exit code, its errors, and the alert and the error of each server."""
    sock, port = listen()
    said = []

    def serve():
        for c in cases:
            try:
                conn, _ = sock.accept()
            except OSError:
                return
            s = (Server12 if c[3].get("old") else Server)(conn, c[1], c[2], c[3])
            err = None
            try:
                s.run()
            except Exception as e:  # a server that could not go on is a failure of the case
                err = "%s: %s" % (type(e).__name__, e)
            said.append((s.alert, err))

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    with tempfile.TemporaryDirectory() as d:
        roots = os.path.join(d, "roots.pem")
        with open(roots, "w") as f:
            f.write("".join(pem(c) for c in (OLD_ROOT, TWIN_OLD, TWIN, ROOT_CERT, cert(name("RSA Root"), name("RSA Root"), BIG_RSA, BIG_RSA, CA))))
        src, exe = os.path.join(d, "client.lych"), os.path.join(d, "client.exe" if os.name == "nt" else "client")
        with open(src, "w", newline="\n") as f:
            f.write(CLIENT.replace("\t\t\tflush_line()\n", "").replace("fn flush_line() { }\n", ""))
        env = dict(os.environ, **{"TLS_RULES_TRUST" if trust else "SSL_CERT_FILE": roots})
        if check:
            env["LYCHEE_INTERP"] = "check"
            cmd = [lychee, "run", src]
        else:
            subprocess.run([lychee, "build", src, "-o", exe], check=True, stdout=subprocess.DEVNULL)
            cmd = [exe]
        r = subprocess.run(cmd + ["https://%s:%d/" % (c[4], port) for c in cases], env=env, capture_output=True, text=True, errors="replace", timeout=1200)
    if r.returncode == 0:
        t.join(30)
    sock.close()
    return r.stdout.splitlines(), r.returncode, r.stderr, said


def run_cases(cases, lychee, check, trust=False):
    """cases: (name, chain, key, overrides, host, want, alert). Returns the number that failed."""
    lines, code, err, said = run_client(cases, lychee, check, trust)
    failed = 0
    if code != 0:
        failed += 1
        print("FAIL the client ended with %d after %d cases\n%s" % (code, len(lines), err[-3000:]))
    for i, c in enumerate(cases):
        got = lines[i] if i < len(lines) else "(nothing)"
        alert, err = said[i] if i < len(said) else (None, "no connection")
        good = c[5] in got and (c[6] is None or alert == (2, c[6]) or (alert is None and os.name == "nt")) and (err is None or c[5] != OK)
        if not good:
            failed += 1
            print("FAIL %s: wanted %r and alert %s, got %r and alert %s%s" % (c[0], c[5], c[6], got, alert, "; server: " + err if err else ""))
    return failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--trust", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("lychee", nargs="?", default=os.path.join(ROOT, "target", "release", "lychee"))
    a = ap.parse_args()
    cases = []
    for c in CERTS:
        c = c + (None,) * (6 - len(c))
        cases.append((c[0], c[1], c[5] or LEAF_KEY, {}, c[4] or "localhost", c[2], c[3]))
    for c in HANDSHAKE:
        cases.append((c[0], lambda: [leaf()], LEAF_KEY, c[1], "localhost", c[2], c[3] if len(c) > 3 else None))
    for c in HANDSHAKE12:
        cases.append(("1.2: " + c[0], lambda: [leaf()], LEAF_KEY, dict(c[1], old=True), "localhost", c[2], c[3] if len(c) > 3 else None))
    for scheme in (0x0401, 0x0804):
        cases.append(("1.2: RSA, scheme %04x" % scheme, lambda: [leaf(key=BIG_RSA)], BIG_RSA, {"old": True, "cv_scheme": scheme}, "localhost", OK, None))
    for c in CERTS:
        # The checks of certificates are the same code: a few, to see that they are reached.
        if c[0] in ("a chain with an intermediate", "broken signature", "expired", "another host", "the intermediate is missing", "no certificate at all"):
            cases.append(("1.2: " + c[0], c[1], LEAF_KEY, {"old": True}, "localhost", c[2], c[3] if len(c) > 3 else None))
    cases = [(n, chain(), k, o, h, w, al) for n, chain, k, o, h, w, al in cases if a.only in n]
    if os.name == "nt":
        # Windows gives no address to the names below localhost.
        cases = [c for c in cases if not c[4].endswith(".localhost")]
    failed = run_cases(cases, os.path.abspath(a.lychee), a.check, a.trust or os.name == "nt")
    print("tls rules: %d cases, %d failed" % (len(cases), failed))
    sys.exit(failed > 0)


if __name__ == "__main__":
    main()
