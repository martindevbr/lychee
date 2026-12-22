"""std/mail against false mail servers of our own, and its messages read back by Python's email.

    python tests/tools/mail_check.py                    about a minute
    python tests/tools/mail_check.py --client PATH      tests/tools/mail_client.lych built before
    python tests/tools/mail_check.py --check            the client in the interpreter that looks up
                                                        every access to memory; Linux
    python tests/tools/mail_check.py --only forms,cut   some of the parts
    python tests/tools/mail_check.py --seed 7 --cases 2000

Messages with random texts in many scripts, compared field by field; DKIM checked by a verifier
written here from the RFC; servers that are right, refuse, end after every byte, never end, send
more before TLS, show wrong certificates, or say the password back (mail_false.py). No mail leaves
this machine, and no real mail server is met. Exit status 1 when a check fails.
"""
import argparse
import base64
import email
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import minitls as M  # noqa: E402
import net_check as N  # noqa: E402
from mail_false import PLAIN, WORD, XOAUTH2, Server, addresses, b64, compare, envelope, message, split_person  # noqa: E402
from net_check import check  # noqa: E402

ROOT, EXE = N.ROOT, N.EXE
TMP = ""
SEED, CASES, SLOW = 1, 400, 1
MAIL = {"from": "Shop <shop@example.com>", "to": ["bob@example.org"], "cc": [], "bcc": [], "reply_to": "", "subject": "Hello", "text": "Hi", "html": "", "headers": {}}


class Client:
    def __init__(self):
        self.p = subprocess.Popen(N.CLIENT, cwd=TMP, env=N.ENV, stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def do(self, op, **kw):
        self.p.stdin.write(json.dumps(dict(kw, op=op)).encode() + b"\n")
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            check("the client goes on after %s" % op, False, (self.p.wait(9), kw))
            raise SystemExit("the client is gone")
        return json.loads(line)

    def open(self, url):
        return self.do("open", url=url).get("error")

    def send(self, m=None, **kw):
        m = dict(dict(MAIL, **kw) if m is None else m)
        files = m.get("files", [])
        m["files"] = [dict({"data": "", "type": "", "id": ""}, **{k: v for k, v in f.items() if k != "data"}) for f in files]
        return self.do("send", mail=m, data=[b64(f["data"]).decode() for f in files])

    def end(self):
        self.p.stdin.close()
        code = self.p.wait(60)
        check("the client ends well", code == 0, code)


def read(*path):
    with open(os.path.join(TMP, *path), "rb") as f:
        return f.read()


def forms():
    """Random messages into a directory, read back by Python."""
    c = Client()
    box = os.path.join(TMP, "box")
    check("dir: opens", c.open("dir:box") is None)
    for i in range(max(20, CASES // SLOW)):
        m = message(random.Random(SEED * 1000003 + i))
        r = c.send(m)
        names = sorted(os.listdir(box))
        check("message %d is sent" % i, "id" in r and [n.split(".")[-1] for n in names] == ["eml", "json"], (r, names))
        if len(names) != 2:
            return
        data, kept = read("box", names[0]), json.loads(read("box", names[1]))
        compare("message %d" % i, m, data)
        check("its Message-ID", ("Message-ID: " + r["id"]).encode() in data, r)
        check("message %d in JSON" % i, all(kept[k] == m[k] for k in ("from", "to", "cc", "bcc", "reply_to", "subject", "text", "html", "headers")), kept)
        for n in names:
            os.remove(os.path.join(box, n))
    for i in range(20):
        c.send(subject=str(i))
    order = [json.loads(read("box", n))["subject"] for n in sorted(os.listdir(box)) if n.endswith(".json")]
    check("names sort in the order of sending", order == [str(i) for i in range(20)], order)
    c.end()


def wrong():
    """What is refused before anything is sent."""
    c = Client()
    c.open("dir:none")
    cases = []
    for x in ["\r\nBcc: x@evil.example", "\nX: y", "\r", "\0", "\x7f", "\x1b[2J"]:
        cases += [("subject", "a" + x), ("from", "Ann" + x + " <a@b.example>"), ("from", "a@b.example" + x), ("to", ["ok@b.example", "Bob" + x + "<b@b.example>"]), ("cc", ["b@b.example" + x]), ("bcc", ["b" + x + "@b.example"]),
                  ("reply_to", "x" + x + "<b@b.example>"), ("headers", {"X-A": "b" + x}), ("headers", {"X" + x: "b"}), ("files", [{"name": "a" + x, "data": b""}]), ("files", [{"name": "a", "type": "text/plain" + x, "data": b""}])]
    cases += [("to", [a]) for a in ["", "ann", "@b.example", "ann@", "ann@b", "ann@b..example", ".a@b.example", "a.@b.example", "a..b@b.example", "a b@b.example", "a@b.example, c@d.example", "a@b_c.example", "a@-b.example", "a@b.example>", "<a@b.example", "a@b@c.example",
                                    "\"a b\"@b.example", "a@[1.2.3.4]", "x" * 65 + "@b.example", "a@" + "b" * 64 + ".example", "\u00e9@b.example", "a@\u00e9.example", "a@b.example SIZE=1", "<a@b.example> x"]]
    cases += [("to", []), ("from", ""), ("text", "")] + [("headers", h) for h in [{"Bcc": "x@y.example"}, {"content-type": "text/html"}, {"Subject": "x"}, {"X:Y": "z"}, {"": "z"}, {"X": " "}, {"Message-ID": "abc"}, {"Message-ID": "<a@b> <c@d>"}, {"Date": "today"}]]
    cases += [("files", [dict({"data": b""}, **f)]) for f in [{"name": ""}, {"name": "x", "id": "a"}, {"name": "x", "type": "multipart/mixed"}, {"name": "x", "type": "png"}, {"name": "x" * 256}]]
    for k, v in cases:
        r = c.send(**{k: v})
        check("refused: %s %r" % (k, v), r.get("again") == "false" and r["error"].startswith("mail: "), r)
        check("one line in the error for %r" % (v,), all(ord(x) >= 32 for x in r.get("error", "")), r)
    check("nothing was written", not os.path.exists(os.path.join(TMP, "none")))
    c.open("dir:names")
    for name in ["Lee, Ann", "a> <x@evil.example", "\"", "\\", "a@b.example", "=?UTF-8?Q?x?=", "\u202ex", "I <3 mail", "a  b", "a" * 200, "\u00e9" * 200]:
        r = c.send(to=["%s <ann@b.example>" % name])
        check("a strange name goes", "id" in r, (name, r))
        last = sorted(x for x in os.listdir(os.path.join(TMP, "names")) if x.endswith(".eml"))[-1]
        got = addresses(email.message_from_bytes(read("names", last)), "To")
        check("one address for the name %r" % name, got == [(name, "ann@b.example")], got)
    s = "s3cret"
    for url in ["", "smtp:", "http://u:%s@h.example", "smtp://u:%s", "smtp://u:%s/x@h.example", "smtp://u:%s?x@h.example", "smtp://u:%s#x@h.example", "smtp://u:%s@h.example/path", "smtp://:%s@h.example", "smtp://u@h.example", "smtp://u:%s@h.example?tls=off",
                "smtps://u:%s@localhost?tls=off", "smtp://u:%s@h.example?tls=no", "smtp://u:%s@h.example?tls=", "smtp://u:%s@h.example?auth=x", "smtp://u:%s@h.example?ca=missing.pem", "smtp://u:%s@h.example?timeout=x", "smtp://u:%s@h.example?timeout=0",
                "smtp://u:%s@h.example?name=a%%0D%%0Ab", "smtp://u:%s%%00@h.example", "smtp://u:%s@h.example:99999", "smtp://u:%s@h.example?dkim=missing.pem&selector=a", "smtp://u:%s@h.example?selector=a", "smtp://u:%s@127.0.0.1.evil.example?tls=off", "dir:", "dir:x?ca=y"]:
        if "%s" in url:
            url = url % s
        e = c.open(url)
        check("a bad URL: %s" % url, e and e.startswith("mail: bad address") and s not in e, e)
    c.end()


def right():
    """Servers that do what they should: each way in, and the message as it arrives."""
    c = Client()
    for name, server, more in [("STARTTLS", {}, ""), ("TLS from the start", {"first": True}, ""), ("LOGIN", {"offers": ["AUTH LOGIN"]}, ""), ("LOGIN by the URL", {}, "auth=login"), ("XOAUTH2", {}, "auth=xoauth2"), ("clear, on this machine", {"tls": False}, "")]:
        s = Server(**server)
        check(name + ": opens", c.open(s.url(more)) is None)
        sent = []
        for i in range(12):
            m = message(random.Random(SEED * 77 + i))
            r = c.send(m)
            check(name + ": is sent", "id" in r, (r, s.errors))
            sent.append(m)
        check(name + ": one connection, signed in once", len(s.talks) == 1 and s.signed == 1, (len(s.talks), s.signed))
        for m, (sender, to, data) in zip(sent, s.got):
            compare(name + ": the message", m, data)
            check(name + ": sender", sender.split(b" SIZE=")[0] == b"MAIL FROM:<%s>" % split_person(m["from"])[1].encode(), sender)
            check(name + ": recipients", to == [b"RCPT TO:<%s>" % a.encode() for a in envelope(m)], to)
            if b"SIZE" in sender:
                check(name + ": size", int(sender.split(b"SIZE=")[1]) == len(data), (sender, len(data)))
        c.do("close")
        time.sleep(0.1 * SLOW)
        check(name + ": QUIT", s.quits == 1 and not s.errors, s.errors)
        s.close()
    s = Server(offers=[])
    c.open(s.url(user=False))
    big = dict(MAIL, files=[{"name": "big.bin", "data": random.randbytes((20 << 20) // SLOW ** 2)}])
    r = c.send(big)
    check("a big file arrives", "id" in r and len(s.got) == 1, r)
    compare("the big file is right", big, s.got[0][2])
    c.do("close")
    s.close()
    # Threads share the connections.
    s = Server(at_once=True)
    c.open(s.url())
    each = max(2, 25 // SLOW)
    r = c.do("many", threads=8, each=each, mail=dict(MAIL, files=[]))
    found = {re.search(rb"Subject: (.*)\r\n", d).group(1) for _, _, d in s.got}
    check("8 threads: every message once", r.get("id") == "" and len(s.got) == len(found) == 8 * each and not s.errors, (r, len(s.got), s.errors))
    check("8 threads: 8 connections at most", len(s.talks) <= 8, len(s.talks))
    s.close()
    c.end()


def answers():
    """Refusals at every step: the text, whether to try again, and the next message."""
    c = Client()
    turn = {}
    s = Server(say=lambda talk, place, answer: turn.pop(place, answer))
    c.open(s.url())
    for place, answer, again, want in [
            ("greeting", b"421 busy\r\n", True, "takes no mail now: 421"), ("greeting", b"554 no\r\n", False, "554"), ("ehlo", b"500 no\r\n", False, "refused EHLO"), ("ehlo", b"250 test\r\n", False, "does not offer TLS"), ("starttls", b"454 not now\r\n", True, "refused STARTTLS: 454"),
            ("auth", b"535 5.7.8 bad\r\n", False, "535 5.7.8 bad"), ("auth", b"454 later\r\n", True, "454 later"), ("mail", b"550 not you\r\n", False, "refused the sender shop@example.com: 550 not you"), ("mail", b"451 wait\r\n", True, "451 wait"),
            ("rcpt", b"550-no\r\n550 such user\r\n", False, "refused bob@example.org: 550 no such user"), ("rcpt", b"452 full\r\n", True, "bob@example.org: 452 full"), ("rcpt", b"421 bye\r\n", True, "421 bye"),
            ("data", b"554 no\r\n", False, "refused the message: 554 no"), ("data", b"451 no\r\n", True, "451"), ("data", b"250 ok\r\n", True, "out of turn"), ("dot", b"552 too big\r\n", False, "552 too big"), ("dot", b"451 later\r\n", True, "451 later"), ("dot", b"354 more\r\n", True, "354"),
            ("mail", b"hello\r\n", True, "does not speak SMTP"), ("mail", b"\r\n", True, "does not speak SMTP"), ("mail", b"250-a\r\n550 b\r\n", True, "two answers in one"), ("mail", b"999 x\r\n", True, "does not speak"), ("mail", b"250-x\r\n" * 5000, True, "does not end its answer"),
            ("mail", b"250 " + b"x" * 100000 + b"\r\n", True, "longer than"), ("mail", b"250 " + b"x" * 3000 + b"\r\n", True, "does not speak"), ("mail", b"550 \x1b[2J\0\x07a\r\n", False, "550 [2J  a"), ("mail", b"550 \xff\xfe\r\n", False, "\ufffd")]:
        # Those before the first message come only on a new connection.
        c.do("close")
        turn[place] = answer
        r = c.send()
        name = "%s %r" % (place, answer[:30])
        check(name, r.get("again") == str(again).lower() and want in r["error"], r)
        check(name + ": no control characters", all(ord(x) >= 32 for x in r.get("error", "")), r)
        turn.clear()
        r = c.send()
        check(name + ": the next message goes", "id" in r, r)
    # Some of many recipients.
    before = len(s.got)
    s.say = lambda talk, place, answer: b"450 busy\r\n" if place == "rcpt" and b"b@" in talk.log[-1] else b"550 none\r\n" if place == "rcpt" and b"c@" in talk.log[-1] else answer
    r = c.send(to=["a@x.example", "b@x.example"], bcc=["d@x.example"])
    check("one of three later", r.get("again") == "true" and "refused b@x.example: 450 busy; the message was sent to nobody" in r["error"], r)
    r = c.send(to=["a@x.example", "b@x.example", "c@x.example"])
    check("one never", r.get("again") == "false" and "b@x.example: 450 busy; c@x.example: 550 none; the message" in r["error"], r)
    check("nothing was sent", len(s.got) == before)
    c.do("close")
    s.close()
    # Bytes slipped in between STARTTLS and the handshake, a server without TLS, one without AUTH.
    no_way = "does not offer the way of signing in"
    for name, kw, want in [
            ("words before TLS", {"say": lambda t, p, a: a + b"250-x\r\n250 AUTH PLAIN\r\n" if p == "starttls" else a}, "more before the TLS handshake"),
            ("no TLS offered", {"say": lambda t, p, a: a.replace(b"STARTTLS", b"XTARTTLS") if p == "ehlo" else a}, "does not offer TLS"),
            ("no AUTH", {"offers": ["SIZE"]}, no_way),
            ("AUTH only before TLS", {"offers": ["HELP"], "say": lambda t, p, a: a.replace(b"250-STARTTLS", b"250-AUTH PLAIN\r\n250-STARTTLS")}, no_way)]:
        s = Server(**kw)
        c.open(s.url())
        r = c.send()
        check(name, want in r.get("error", "") and s.signed == 0 and not s.got, r)
        said = b" ".join(x for t in s.talks for x in t.log)
        check(name + ": no password on the way", b"AUTH" not in said and b64(WORD.encode()) not in said, said)
        s.close()
    s = Server(offers=["SIZE 100", "AUTH PLAIN"])
    c.open(s.url())
    r = c.send()
    check("too large by SIZE", r.get("again") == "false" and "100 at most" in r["error"], r)
    c.do("close")
    s.close()
    c.end()


def secrets():
    """The password is in no error, also when the server says it back."""
    c = Client()
    word = WORD.encode()
    for way, proof in (("plain", PLAIN), ("login", b64(word)), ("xoauth2", XOAUTH2)):
        for back in (word, b64(word), proof):
            for place in ("auth", "mail", "rcpt", "dot"):
                s = Server(say=lambda t, p, a: b"535 bad: " + back + b"\r\n" if p == place else a)
                c.open(s.url("auth=" + way))
                r = c.send()
                check("%s at %s" % (way, place), r.get("again") == "false" and "535" in r["error"] and back.decode() not in r["error"], r)
                c.do("close")
                s.close()
    c.end()


def cut():
    """A server that ends after every byte that it sends; and connections that end while they rest."""
    c = Client()
    for first in (False, True) if SLOW == 1 else (False,):
        left = [10 ** 9]

        def say(talk, place, answer):
            if len(answer) > left[0]:
                talk.c.sendall(answer[:left[0]])
                left[0] = 0
                return None
            left[0] -= len(answer)
            return answer
        s = Server(tls=first, first=first, say=say, offers=["SIZE", "AUTH PLAIN"])
        c.open(s.url())
        c.send()
        c.do("close")
        size = 10 ** 9 - left[0]
        for n in range(size + 1):
            left[0], before = n, len(s.got)
            r = c.send()
            check("cut after %d of %d bytes" % (n, size), ("id" in r) == (n == size) and r.get("again", "true") == "true", r)
            check("cut after %d: it says that the message may have been sent" % n, len(s.got) == before or "may have been sent" in r.get("error", "") or "id" in r, r)
            left[0] = 10 ** 9
            c.do("close")
        s.close()
    s = Server(at_once=True)
    right_ = s.say
    c.open(s.url())
    for i in range(6):
        r = c.send()
        check("a message after the server ended the connection", "id" in r, (i, r))
        s.say = right_
        t = s.talks[-1]
        if i % 3 == 0:
            t.c.sendall(b"421 idle too long\r\n")
        if i % 3 == 2:
            s.say = lambda talk, place, answer, t=t: b"421 bye\r\n" if talk is t and place == "mail" else answer
        else:
            t.c.shutdown(2)
        time.sleep(0.05)
    check("six messages, once each", len(s.got) == 6 and len(s.talks) == 6, (len(s.got), len(s.talks)))
    s.close()
    c.end()


def slow():
    """Servers that say nothing, or never end: the time limit holds."""
    c = Client()
    stop = threading.Event()

    def often(piece, pause):
        def say(talk):
            for _ in range(90):
                talk.c.sendall(piece)
                if stop.wait(pause):
                    return
        return say
    for name, say in [("silent", often(b"", 1)), ("a byte now and then", often(b"2", 0.1)), ("a line now and then", often(b"250-x\r\n", 0.3))]:
        for place in ("greeting", "mail"):
            stop.clear()
            s = Server(tls=False, say=lambda t, p, a: say(t) if p == place else a)
            c.open(s.url("timeout=1"))
            r = c.send()
            check("%s at %s" % (name, place), r.get("again") == "true" and ("timed out" in r["error"] or "longer than" in r["error"]) and int(r["ms"]) < 2500 * SLOW, r)
            stop.set()
            s.close()
    c.end()


def certificates():
    """Certificates that are wrong in one thing each, both ways to TLS."""
    c = Client()
    for cert, host, ok in [("good.pem", "localhost", True), ("chain.pem", "localhost", True), ("nomid.pem", "localhost", False), ("name.pem", "localhost", False), ("expired.pem", "localhost", False), ("early.pem", "localhost", False), ("foreign.pem", "localhost", False), ("forged.pem", "localhost", False), ("good.pem", "127.0.0.1", False)]:
        for first in (False, True):
            s = Server(first=first, cert=cert)
            c.open(s.url(host=host))
            r = c.send()
            check("%s for %s, %s" % (cert, host, "smtps" if first else "STARTTLS"), ("id" in r) == ok and len(s.got) == int(ok) and s.signed == int(ok) and r.get("again", "true") == "true", r)
            c.do("close")
            s.close()
    c.end()
    # In a program that never named this authority for the host.
    c = Client()
    s = Server()
    c.open(s.url().replace("ca=root.pem", "timeout=30"))
    r = c.send()
    check("an authority nobody knows", "ca=FILE" in r.get("error", "") and not s.got and not s.signed, r)
    s.close()
    c.end()


def dkim_verify(data, key):
    """RFC 6376 for one signature, from the text of the RFC: "" or what is wrong."""
    head, body = data.split(b"\r\n\r\n", 1)
    fields = re.findall(rb"[^\r\n]+(?:\r\n[ \t][^\r\n]*)*", head)
    sig = [f for f in fields if f.lower().startswith(b"dkim-signature:")]
    if len(sig) != 1:
        return "%d signatures" % len(sig)
    tags = dict(t.split(b"=", 1) for t in sig[0].split(b":", 1)[1].split(b";") if t.strip())
    tags = {k.strip(): re.sub(rb"\s", b"", v) for k, v in tags.items()}
    if [tags[k] for k in (b"v", b"a", b"c", b"d", b"s")] != [b"1", b"rsa-sha256", b"relaxed/relaxed", b"example.com", b"mail"]:
        return "tags %r" % tags

    def relaxed(f):
        n, v = f.split(b":", 1)
        return n.lower().strip() + b":" + re.sub(rb"[ \t]+", b" ", v.replace(b"\r\n", b"")).strip()
    lines = [re.sub(rb"[ \t]+", b" ", x).rstrip(b" ") for x in body.split(b"\r\n")]
    while lines and lines[-1] == b"":
        lines.pop()
    if b64(hashlib.sha256(b"".join(x + b"\r\n" for x in lines)).digest()) != tags[b"bh"]:
        return "the hash of the body"
    names = tags[b"h"].lower().split(b":")
    if not {b"from", b"to", b"subject", b"date", b"message-id", b"content-type"} <= set(names) or names.count(b"from") != 2:
        return "signed headers %r" % names
    rest = [f for f in fields if f not in sig]
    signed = b""
    for n in names:
        # The last one of a name that is not used yet; one that is missing counts as nothing.
        for f in reversed(rest):
            if f.split(b":")[0].lower() == n:
                signed += relaxed(f) + b"\r\n"
                rest.remove(f)
                break
    signed += re.sub(rb"(;\s*b=)[^;]*$", rb"\1", relaxed(sig[0]))
    want = b"\0\1" + b"\xff" * (256 - 3 - 51) + b"\0" + bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(signed).digest()
    if pow(int.from_bytes(base64.b64decode(tags[b"b"]), "big"), key.e, key.n) != int.from_bytes(want, "big"):
        return "the signature"
    return ""


def dkim():
    key = M.RsaKey("dkim")
    numbers = [0, key.n, key.e, key.d, key.p, key.q, key.d % (key.p - 1), key.d % (key.q - 1), pow(key.q, -1, key.p)]
    der = M.seq(*[M.integer(x) for x in numbers])
    N.write("dkim.pem", "-----BEGIN RSA PRIVATE KEY-----\n%s-----END RSA PRIVATE KEY-----\n" % base64.encodebytes(der).decode())
    c = Client()
    e = c.open("dir:signed?dkim=dkim.pem&selector=mail")
    check("dkim: opens", e is None, e)
    box = os.path.join(TMP, "signed")
    for i in range(max(10, CASES // 4 // SLOW)):
        m = message(random.Random(SEED * 31 + i))
        m["from"] = "Shop <shop@Example.com>" if i % 2 else "shop@example.com"
        r = c.send(m)
        check("dkim: message %d is sent" % i, "id" in r, r)
        for n in os.listdir(box):
            if n.endswith(".eml"):
                data = read("signed", n)
                check("dkim: message %d" % i, dkim_verify(data, key) == "", (dkim_verify(data, key), data[:1500]))
                compare("dkim: message %d is the same" % i, m, data)
                check("dkim: a changed body", dkim_verify(data[:-3] + b"x\r\n", key) != "")
                check("dkim: a second From", dkim_verify(b"From: x@y.example\r\n" + data, key) != "")
            os.remove(os.path.join(box, n))
    c.end()


def damaged():
    """Answers with random changes: an error or a message, never a crash or a hang."""
    c = Client()
    rnd = random.Random(SEED)

    def say(talk, place, answer):
        if rnd.random() > 0.15:
            return answer
        b = bytearray(answer)
        for _ in range(rnd.randrange(1, 4)):
            at = rnd.randrange(len(b) + 1)
            k = rnd.randrange(5)
            if k == 0:
                b[at:at + 1] = rnd.randbytes(1)
            elif k == 1:
                del b[at:at + rnd.randrange(8)]
            elif k == 2:
                b[at:at] = rnd.choice([b"\r\n", b"\n", b"-", b"250 ", b"550 x\r\n", b"421 \r\n", b"\0", b"354 \r\n", b"SIZE 1\r\n"])
            elif k == 3:
                b[at:at] = rnd.randbytes(rnd.randrange(20))
            else:
                b += answer
        return bytes(b)
    s = Server(tls=False, say=say, at_once=True)
    c.open(s.url("timeout=1"))
    good = 0
    for i in range(max(30, CASES // SLOW)):
        r = c.send(subject="number %d" % i)
        good += "id" in r
        check("damaged %d: an error of ours" % i, "id" in r or r["error"].startswith("mail: ") and r["error"].endswith(("(try again)", "(do not try again)")) and WORD not in r["error"], r)
        check("damaged %d: in time" % i, int(r["ms"]) < 9000 * SLOW, r)
    check("damaged: some got through", good > 0)
    for _, _, data in s.got:
        check("damaged: what arrived is whole", re.search(rb"Subject: number \d+\r\n", data) and data.endswith(b"\r\n\r\nHi\r\n"), data)
    s.close()
    c.end()


PARTS = {f.__name__: f for f in (forms, wrong, right, answers, secrets, cut, slow, certificates, dkim, damaged)}


def main():
    global TMP, SEED, CASES, SLOW
    p = argparse.ArgumentParser()
    p.add_argument("--client")
    p.add_argument("--check", action="store_true")
    p.add_argument("--only", default=",".join(PARTS))
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--cases", type=int, default=400)
    p.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee" + EXE))
    a = p.parse_args()
    SEED, CASES = a.seed, a.cases
    N.ENV = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    source = os.path.join(ROOT, "tests", "tools", "mail_client.lych")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as TMP:
        N.TMP = TMP
        if a.check:
            N.ENV["LYCHEE_INTERP"] = "check"
            N.CLIENT = [os.path.abspath(a.lychee), "run", source]
            SLOW = 10
        else:
            client = a.client and os.path.abspath(a.client)
            if not client:
                client = os.path.join(TMP, "mail_client" + EXE)
                subprocess.run([os.path.abspath(a.lychee), "build", source, "-o", client], check=True, stdout=subprocess.DEVNULL)
            N.CLIENT = [client]
        N.certificates()
        for name in a.only.split(","):
            t = time.time()
            PARTS[name]()
            print("%s: %.1f s" % (name, time.time() - t), flush=True)
    print("%d checks, %d failed" % (N.checks, N.failures))
    return 1 if N.failures else 0


if __name__ == "__main__":
    sys.exit(main())
