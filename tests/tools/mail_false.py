"""The parts of mail_check.py beside the checks: a mail server that can be told to be wrong, random
messages, and the comparison of a message with the fields that it was made from."""
import base64
import email
import email.policy
import re
import socket
import threading
import time
from email.header import decode_header, make_header
from email.utils import getaddresses

import net_check as N
from net_check import check

USER, WORD = "ann@example.com", "p+s/w:o%r d\u00e9"


def quote(s):
    return "".join(c if c.isalnum() and c.isascii() else "".join("%%%02X" % b for b in c.encode()) for c in s)


def b64(b):
    return base64.b64encode(b)


# What the client sends to sign in.
PLAIN = b64(b"\0" + USER.encode() + b"\0" + WORD.encode())
XOAUTH2 = b64(b"user=" + USER.encode() + b"\1auth=Bearer " + WORD.encode() + b"\1\1")


# ---- a server ----


class Gone(Exception):
    pass


class Smtp:
    """One conversation. The server's say(talk, place, answer) may change every answer, or end it
    with None."""

    def __init__(self, c, server):
        self.c, self.server, self.buf, self.secure = c, server, b"", server.first
        self.log = []

    def line(self):
        while b"\r\n" not in self.buf:
            b = self.c.recv(65536)
            if not b:
                raise Gone
            self.buf += b
        line, self.buf = self.buf.split(b"\r\n", 1)
        check("no bare line end in a command", b"\n" not in line and b"\r" not in line, line)
        self.log.append(line)
        return line

    def put(self, place, answer):
        answer = self.server.say(self, place, answer)
        if answer is None:
            raise Gone
        self.c.sendall(answer)
        return answer

    def run(self):
        s = self.server
        self.put("greeting", b"220 test\r\n")
        sender, to = None, []
        while True:
            line = self.line()
            word = line.split(b" ")[0].upper()
            if word == b"EHLO":
                can = list(s.offers)
                if s.tls and not self.secure:
                    can = ["STARTTLS"] + [x for x in can if not x.startswith("AUTH")]
                can = ["test greets you"] + can
                self.put("ehlo", b"".join(b"250%s%s\r\n" % (b" " if i == len(can) - 1 else b"-", x.encode()) for i, x in enumerate(can)))
            elif word == b"STARTTLS":
                self.put("starttls", b"220 go\r\n")
                self.c = s.context.wrap_socket(self.c, server_side=True)
                self.buf, self.secure = b"", True
            elif word == b"AUTH":
                ok = self.auth(line)
                s.signed += ok
                self.put("auth", b"235 yes\r\n" if ok else b"535 5.7.8 no\r\n")
            elif word == b"MAIL":
                assert sender is None, "MAIL twice"
                sender, to = line, []
                self.put("mail", b"250 ok\r\n")
            elif word == b"RCPT":
                to.append(line)
                self.put("rcpt", b"250 ok\r\n")
            elif word == b"DATA":
                if self.put("data", b"354 go\r\n")[:1] in (b"4", b"5"):
                    continue
                parts = [self.buf]
                while not b"".join(parts[-2:]).endswith(b"\r\n.\r\n"):
                    b = self.c.recv(1 << 20)
                    if not b:
                        raise Gone
                    parts.append(b if len(b) > 4 else parts.pop() + b)
                # Dots at the start of a line are doubled.
                data, self.buf = b"".join(parts)[:-3], b""
                check("a dot is doubled", not re.search(rb"(^|\r\n)\.[^.]", data), data[:200])
                s.got.append((sender, to, re.sub(rb"(^|\r\n)\.\.", rb"\1.", data)))
                s.last = self
                self.put("dot", b"250 kept\r\n")
                sender, to = None, []
            elif word == b"RSET":
                sender, to = None, []
                self.put("rset", b"250 ok\r\n")
            elif word == b"QUIT":
                s.quits += 1
                return
            else:
                self.put("other", b"500 what?\r\n")

    def auth(self, line):
        p = line.split(b" ")
        if p[1] == b"PLAIN":
            return p[2] == PLAIN
        if p[1] == b"LOGIN":
            self.put("user", b"334 VXNlcm5hbWU6\r\n")
            u = self.line()
            self.put("password", b"334 UGFzc3dvcmQ6\r\n")
            return self.line() == b64(WORD.encode()) and u == b64(USER.encode())
        if p[1] == b"XOAUTH2" and p[2] != XOAUTH2:
            self.c.sendall(b"334 eyJzdGF0dXMiOiI0MDEifQ==\r\n")
            check("XOAUTH2: an empty answer to the error", self.line() == b"")
            return False
        return p[1] == b"XOAUTH2"


class Server:
    def __init__(self, tls=True, first=False, offers=("SIZE 100000000", "AUTH PLAIN LOGIN XOAUTH2"), cert="good.pem", say=None, at_once=False):
        self.tls, self.first, self.offers, self.at_once = tls or first, first, offers, at_once
        self.context = N.context(cert) if self.tls else None
        self.say = say or (lambda talk, place, answer: answer)
        self.got, self.signed, self.quits, self.talks, self.errors, self.last = [], 0, 0, [], [], None
        self.s = socket.socket()
        self.s.bind(("127.0.0.1", 0))
        self.s.listen(64)
        self.port = self.s.getsockname()[1]
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                c = self.s.accept()[0]
            except OSError:
                return
            c.settimeout(60)
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            t = threading.Thread(target=self.one, args=(c,), daemon=True)
            t.start()
            if not self.at_once:
                t.join()

    def one(self, c):
        talk = None
        try:
            if self.first:
                c = self.context.wrap_socket(c, server_side=True)
            talk = Smtp(c, self)
            self.talks.append(talk)
            talk.run()
        except (Gone, OSError):
            pass
        except Exception as e:
            self.errors.append(repr(e))
        finally:
            (talk.c if talk else c).close()

    def url(self, more="", host="localhost", user=True):
        who = quote(USER) + ":" + quote(WORD) + "@" if user else ""
        query = [x for x in ("ca=root.pem" if self.tls else "tls=off", more) if x]
        return "%s://%s%s:%d?%s" % ("smtps" if self.first else "smtp", who, host, self.port, "&".join(query))

    def close(self):
        self.s.close()


# ---- random messages ----

SCRIPTS = [(0x20, 0x7E), (0x20, 0x7E), (0xA1, 0xFF), (0x100, 0x17F), (0x391, 0x3A1), (0x410, 0x44F), (0x5D0, 0x5EA), (0x627, 0x63A), (0x905, 0x939), (0xE01, 0xE30), (0x3041, 0x3096), (0x4E00, 0x9FA5), (0xAC00, 0xD7A3), (0x1F300, 0x1F5FF), (0x20000, 0x2A6D6)]


def text(rnd, n, more=""):
    """Words of one script or of several, with spaces."""
    pool = rnd.sample(SCRIPTS, rnd.choice([1, 1, 2, 4]))
    out = []
    while len(out) < n:
        for _ in range(rnd.randrange(1, 12)):
            out.append(rnd.choice(more) if more and rnd.random() < 0.15 else chr(rnd.randint(*rnd.choice(pool))))
        out.append(" ")
    return "".join(out[:n]).replace("\xad", "-")


def message(rnd):
    def person():
        a = "".join(rnd.choice("abcXYZ019.!#$%&'*+-/=?^_`{|}~") for _ in range(rnd.randrange(1, 20)))
        a = "%s@%s.example" % (re.sub(r"\.+", ".", a).strip(".") or "a", rnd.choice(["a", "x-y", "sub.dom", "1"]))
        n = text(rnd, rnd.randrange(1, 90), ",;:<>@()[]\\\".'").strip(" ") if rnd.random() < 0.7 else ""
        return "%s <%s>" % ("x" + n if n[0] == '"' else n, a) if n else a

    def body():
        if rnd.randrange(8) == 0:
            return rnd.choice([".", "\n", " ", ".\n.\n..", "From x\nFrom y", "a\r\nb\rc\nd", "=\n=3D", "x" * 5000, "\t\n \n", "--\nann", "\0\x01\x7f", "a \r\n.\r\nMAIL FROM:<x@y.z>\r\n"])
        return "\n".join(text(rnd, rnd.choice([0, 3, 30, 75, 76, 77, 200, 2000]), "=.\t") for _ in range(rnd.randrange(1, 12)))

    m = {"from": person(), "to": [person() for _ in range(rnd.randrange(0, 4))], "cc": [person() for _ in range(rnd.choice([0, 0, 1, 3]))], "bcc": ["secret%d@hidden.example" % i for i in range(rnd.choice([0, 1, 2]))]}
    if not m["to"] + m["cc"] + m["bcc"]:
        m["to"] = [person()]
    m["reply_to"] = person() if rnd.random() < 0.3 else ""
    m["subject"] = text(rnd, rnd.choice([0, 1, 10, 60, 70, 80, 300, 1500]), "=?_ ")
    kind = rnd.randrange(3)
    m["text"] = (body() or "x") if kind != 1 else ""
    m["html"] = "<p>%s</p>" % body() if kind != 0 else ""
    m["files"] = []
    for i in range(rnd.choice([0, 0, 1, 3])):
        f = {"name": text(rnd, rnd.choice([1, 8, 40, 70]), "\"\\/;'%*=").strip(" ") or "f", "data": rnd.randbytes(rnd.choice([0, 1, 56, 57, 58, 3000]))}
        if rnd.random() < 0.5:
            f["type"] = rnd.choice(["image/png", "application/x-thing", "text/csv; charset=utf-8"])
        if m["html"] and rnd.random() < 0.4:
            f["id"] = "pic.%d" % i
        m["files"].append(f)
    m["headers"] = {}
    if rnd.random() < 0.4:
        m["headers"] = {"X-Thing": text(rnd, rnd.choice([5, 100, 500])).strip(" ") or "x", "List-Unsubscribe": "<https://example.com/%s>, <mailto:x@example.com>" % ("u" * rnd.choice([5, 200]))}
    return m


# ---- a message against its fields ----


def split_person(s):
    m = re.match(r"^(.*?)\s*<([^<>]*)>$", s, re.S)
    return (m.group(1), m.group(2)) if m else ("", s)


def envelope(m):
    return list(dict.fromkeys(split_person(x)[1] for x in m["to"] + m["cc"] + m["bcc"]))


def ends(s):
    return s.replace("\r\n", "\n").replace("\r", "\n")


def addresses(old, header):
    """Names and addresses. The new interface of Python puts spaces between the encoded words of a
    name, against RFC 2047, so this takes the old one."""
    return [(str(make_header(decode_header(n))), a) for n, a in getaddresses(old.get_all(header, [])) if a]


def compare(what, m, data):
    bad = []

    def same(name, a, b):
        if a != b:
            bad.append("%s: got %r, not %r" % (name, a, b))

    same("only CR LF ends lines", re.search(rb"(?<!\r)\n|\r(?!\n)", data), None)
    same("ASCII", max(data) < 128, True)
    same("the longest line is one that may be", max(map(len, data.split(b"\r\n"))) <= 998, True)
    head = data.split(b"\r\n\r\n", 1)[0]
    for line in head.split(b"\r\n"):
        if len(line) > 78 and b" " in line.strip() and b"uuuuu" not in line:
            bad.append("a header line of %d bytes: %r" % (len(line), line))
        if not line.strip():
            bad.append("an empty header line")
    p = email.message_from_bytes(data, policy=email.policy.default)
    old = email.message_from_bytes(data)
    for part in p.walk():
        same("no defects", part.defects, [])

    def people(header, given):
        got = addresses(old, header)
        same(header + ": addresses", [a.addr_spec for h in p.get_all(header, []) for a in h.addresses], [a for _, a in got])
        same(header, got, [split_person(x) for x in given])
    people("From", [m["from"]])
    people("To", m["to"])
    people("Cc", m["cc"])
    people("Reply-To", [m["reply_to"]] if m["reply_to"] else [])
    same("Subject", str(p["Subject"]), m["subject"].strip(" "))
    for k, v in m["headers"].items():
        same(k, str(p[k]), v)
    for one in ("From", "To" if m["to"] or not m["cc"] else "Cc", "Subject", "Date", "Message-ID", "MIME-Version", "Content-Type"):
        same(one + " is there", len(p.get_all(one, [])), 1)
    same("bcc is visible", b"hidden.example" in data or bool(re.search(rb"(?im)^bcc:", head)), False)
    if not -5 < time.time() - p["Date"].datetime.timestamp() < 600:
        bad.append("Date: %s" % p["Date"])
    found = [x for x in p.walk() if not x.is_multipart()]
    want = [(k, ends(v)) for k, v in (("text/plain", m["text"]), ("text/html", m["html"])) if v]
    got = []
    for x in found:
        if x.get_content_disposition() is None:
            t = ends(x.get_payload(decode=True).decode("utf-8", "strict"))
            # A message of one part ends with a line end in any case.
            if len(found) == 1 and t.endswith("\n") and not want[0][1].endswith("\n"):
                t = t[:-1]
            got.append((x.get_content_type(), t))
    same("texts", got, want)
    files = [x for x in found if x.get_content_disposition() is not None]
    # Pictures stand next to the html, before the other files.
    order = [f for f in m["files"] if f.get("id")] + [f for f in m["files"] if not f.get("id")]
    same("files", [(x.get_filename(), x.get_payload(decode=True), x["Content-ID"], x.get_content_disposition()) for x in files],
         [(f["name"], f["data"], "<%s>" % f["id"] if f.get("id") else None, "inline" if f.get("id") else "attachment") for f in order])
    for x, f in zip(files, order):
        if f.get("type"):
            same("type", x.get_content_type(), f["type"].split(";")[0])
    check(what, not bad, "; ".join(bad))
