"""The parts of pg_check.py with a false PostgreSQL server: cut short, damaged, and one that lies
in SCRAM. The server speaks just enough of the protocol for tests/tools/pg_client.lych."""
import base64
import hashlib
import hmac
import random
import socket
import struct
import subprocess
import threading
import time


class T:
    """What the parts share: how the client is started, and the counts."""
    client, env, slow = [], {}, False
    checks = failures = 0


def check(what, ok, more=""):
    T.checks += 1
    if not ok:
        T.failures += 1
        print("FAIL %s: %s" % (what, str(more)[:700]), flush=True)


def client(*args, text="", timeout=300):
    p = subprocess.run(T.client + [str(a) for a in args], input=text.encode(), env=T.env, capture_output=True, timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace").splitlines(), p.stderr.decode("utf-8", "replace")


# ---- the server ----


def msg(kind, body=b""):
    return kind + struct.pack(">I", len(body) + 4) + body


READY = msg(b"Z", b"I")
OK = msg(b"R", struct.pack(">I", 0))
GREETING = msg(b"S", b"server_version\x0017.6\0") + msg(b"K", b"\0\0\0\1\0\0\0\2") + READY
SET = msg(b"C", b"SET\0") * 7 + READY


def column(name, oid=25):
    return name + b"\0" + struct.pack(">IHIhiH", 0, 0, oid, -1, -1, 0)


def row(*values):
    return msg(b"D", struct.pack(">H", len(values)) + b"".join(struct.pack(">I", len(v)) + v for v in values))


def answer(mine):
    return msg(b"1") + msg(b"2") + msg(b"T", b"\0\2" + column(b"mine") + column(b"b")) + row(mine, b"two") + msg(b"C", b"SELECT 1\0") + READY


class Gone(Exception):
    pass


class False_:
    """Runs talk(conversation, number) for each connection, one after the other or at once."""

    def __init__(self, talk, at_once=False):
        self.at_once = at_once
        self.s = socket.socket()
        self.s.bind(("127.0.0.1", 0))
        self.s.listen(64)
        self.port = self.s.getsockname()[1]
        self.talk = talk
        self.errors = []
        self.url = "postgres://u:pencil@127.0.0.1:%d/d" % self.port
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        i = 0
        while True:
            try:
                c = self.s.accept()[0]
            except OSError:
                return
            c.settimeout(20)
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if self.at_once:
                threading.Thread(target=self.one, args=(c, i), daemon=True).start()
            else:
                self.one(c, i)
            i += 1

    def one(self, c, i):
        try:
            self.talk(Talk(c), i)
        except (Gone, OSError):
            pass
        except Exception as e:
            self.errors.append(repr(e))
        c.close()

    def close(self):
        self.s.close()


class Talk:
    def __init__(self, c):
        self.c = c
        # How many bytes may still be sent, and what is done to them.
        self.left = None
        self.damage = None
        # The answer to the settings that came last: one end for each of them.
        self.done = b""

    def recv(self, n):
        out = b""
        while len(out) < n:
            b = self.c.recv(n - len(out))
            if not b:
                raise Gone()
            out += b
        return out

    def startup(self):
        return self.recv(struct.unpack(">I", self.recv(4))[0] - 4)

    def read(self):
        kind = self.recv(1)
        return kind, self.recv(struct.unpack(">I", self.recv(4))[0] - 4)

    def until(self, *kinds):
        """Reads messages up to one of the kinds. Returns it, and the values of the last Bind."""
        args = []
        while True:
            k, body = self.read()
            if k == b"B":
                at, args = 6, []
                for _ in range(struct.unpack(">H", body[4:6])[0]):
                    n = struct.unpack(">i", body[at:at + 4])[0]
                    args.append(body[at + 4:at + 4 + max(n, 0)])
                    at += 4 + max(n, 0)
            if k == b"Q":
                self.done = msg(b"C", b"SET\0") * (body.count(b";") + 1) + READY
            if k == b"X":
                raise Gone()
            if k in kinds:
                return k, args

    def send(self, data):
        if self.damage:
            data = self.damage(data)
        if self.left is not None:
            over = len(data) > self.left
            data = data[:self.left]
            self.left -= len(data)
            self.c.sendall(data)
            if over:
                raise Gone()
            return
        self.c.sendall(data)

    def serve(self):
        """Settings, and each question answered with its own number."""
        while True:
            k, args = self.until(b"Q", b"S")
            self.send(self.done if k == b"Q" else answer(args[0] if args else b"?"))


def right(i, k):
    return "mine=%s,b=74776f" % ("%d.%d" % (i, k)).encode().hex()


# ---- the parts ----


def cut(_):
    whole = len(OK + GREETING + SET) + 2 * len(answer(b"100.0"))
    step = 5 if T.slow else 1

    def talk(t, i):
        t.left = i * step
        t.startup()
        t.send(OK + GREETING)
        t.serve()
    s = False_(talk)
    # The pool opens another connection when the first one breaks, so the numbers of the client
    # and the server drift apart: the client asks for more than enough.
    n = whole // step + 2
    code, out, err = client("twice", n, s.url, 1500)
    full, strange = 0, []
    for i, line in enumerate(out):
        line = line.rsplit(" @", 1)[0]
        if line.startswith("open "):
            if "(08006)" not in line:
                strange.append(line)
            continue
        parts = line[len("asked "):].split(" | ")
        full += parts == [right(i, 0), right(i, 1)]
        strange += [x for k, x in enumerate(parts) if x != right(i, k) and not x.startswith("error: postgres: ")]
    check("cut after every byte: an error or the right answer", code == 0 and len(out) == n and not strange and full >= 1, (full, strange[:3], out[-2:], err))
    print("the false server: cut after each of %d bytes, %d conversations whole" % (whole, full))
    s.close()


def fuzz(_, wait=1):
    # A machine that is busy with other tests may take longer than `wait` seconds for a connection. Then few of them
    # open, which says nothing about the client: once more with more time, and that counts.
    n = 60 if T.slow else 600
    # Most of the time is waiting: several clients at once.
    clients = 2 if T.slow else 20
    rnd = random.Random(11)
    extra = [READY, OK, msg(b"G", b"\0\0\0"), msg(b"H", b"\0\0\0"), msg(b"E", b"SERROR\0C23505\0Mno\0\0"), row(b"stolen", b"x"), msg(b"C", b"SELECT 9\0"), msg(b"T", b"\0\0"), msg(b"I"), msg(b"N", b"\0"), b"D\x7f\xff\xff\xff", b"D\0\0\0\0", answer(b"stolen")]

    def damage(b):
        b = bytearray(b)
        for _ in range(rnd.choice([1, 1, 1, 2, 5])):
            k, at = rnd.randrange(6), rnd.randrange(len(b) + 1)
            if k == 0:
                b[at:at + 1] = rnd.randbytes(1)
            elif k == 1:
                b[at:at + 1] = bytes([rnd.choice([0, 1, 127, 128, 255])])
            elif k == 2:
                del b[at:at + rnd.randrange(1, 12)]
            elif k == 3:
                b[at:at] = rnd.randbytes(rnd.randrange(1, 12))
            elif k == 4:
                b[at:at] = b[at:at + rnd.randrange(1, 60)]
            else:
                b[at:at] = rnd.choice(extra)
        return bytes(b)

    def talk(t, i):
        t.startup()
        t.damage = damage if i % 4 == 0 else None
        t.send(OK + GREETING)
        t.until(b"Q")
        t.damage = damage if i % 4 == 1 else None
        t.send(SET)
        t.damage = None
        k, args = t.until(b"Q", b"S")
        while k == b"Q":
            t.send(t.done)
            k, args = t.until(b"Q", b"S")
        # A client whose first answer was right may still open another connection for its second question, since
        # something was wrong behind that answer. The second is compared, so nothing happens to it.
        t.damage = damage if args[0].endswith(b".0") else None
        t.send(answer(args[0]))
        t.damage = None
        t.serve()
    s = False_(talk, True)
    got = []
    threads = [threading.Thread(target=lambda: got.append(client("twice", n // clients, s.url + "?connect_timeout=%d" % wait, 3000 if T.slow else 200, timeout=1200))) for _ in range(clients)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for code, out, err in got:
        check("damaged answers: the program goes on", code == 0 and len(out) == n // clients and not err, (len(out), out[-2:], err))
    out = [x for _, o, _ in got for x in o]
    late = [x for x in out if int(x.rsplit("@", 1)[1]) > (40000 if T.slow else 6000 * wait)]
    # Behind a damaged answer the next question gets its own answer or an error. One that is
    # damaged itself may of course say anything.
    asked = [(i, x.rsplit(" @", 1)[0][6:].split(" | ")) for _, o, _ in got for i, x in enumerate(o) if x.startswith("asked ")]
    left = [(i, p) for i, p in asked if not p[0].startswith("error: ") and not p[1].startswith("error: ") and p[1] != right(i, 1)]
    check("damaged answers: the next one is its own", not left, left[:4])
    good = sum(p[1] == right(i, 1) for i, p in asked)
    if (good <= n // 30 or late) and wait == 1:
        print("the false server: %d opened, %d late; once more with 5 s for a connection" % (len(asked), len(late)))
        s.close()
        return fuzz(_, 5)
    check("damaged answers: in time", not late, late[:3])
    check("damaged answers: some go on", good > n // 30, good)
    print("the false server: %d damaged conversations, %d opened, %d right after the damage" % (n, len(asked), good))
    s.close()


def scram(t, seen, salt=b"salt salt salt 1", rounds=4096, more=b"more", sign=True, final=True, early=False, mech=b"SCRAM-SHA-256\0\0", hello=None):
    """The server's side of SCRAM, with something wrong in it."""
    t.startup()
    t.send(msg(b"R", struct.pack(">I", 10) + mech))
    if early:
        t.send(OK + GREETING)
    k, body = t.read()
    first = body[body.index(b"\0") + 5:]
    bare = first.split(b",", 2)[2]
    said = hello or b"r=%s,s=%s,i=%d" % (bare.split(b"r=")[1] + more, base64.b64encode(salt), rounds)
    t.send(msg(b"R", struct.pack(">I", 11) + said))
    k, body = t.read()
    if k != b"p":
        raise Gone()
    last, proof = body.rsplit(b",p=", 1)
    salted = hashlib.pbkdf2_hmac("sha256", b"pencil", salt, rounds)
    everything = bare + b"," + said + b"," + last
    key = hmac.digest(salted, b"Client Key", "sha256")
    want = bytes(a ^ b for a, b in zip(key, hmac.digest(hashlib.sha256(key).digest(), everything, "sha256")))
    seen.append(base64.b64decode(proof) == want)
    sig = hmac.digest(hmac.digest(salted, b"Server Key", "sha256"), everything, "sha256") if sign else bytes(32)
    if final:
        t.send(msg(b"R", struct.pack(">I", 12) + b"v=" + base64.b64encode(sig)))
    t.send(OK + GREETING)
    t.serve()


def lies(_):
    """A server that does not know the password, or bends the rules before we are in."""
    def bent(**kw):
        return lambda t, i: scram(t, seen, **kw)

    def first(*parts):
        def talk(t, i):
            t.startup()
            t.send(b"".join(parts))
            t.serve()
        return talk
    wrong = "part of SCRAM is wrong"
    cases = [
        ("the right proof", bent(), "", None),
        ("a server that does not know the password", bent(sign=False), "", "did not show that it knows"),
        ("no proof of the server", bent(final=False), "", "an unexpected message"),
        ("yes before the proof", bent(early=True), "", "an unexpected message"),
        ("a number of its own", bent(hello=b"r=abc,s=c2FsdA==,i=4096"), "", wrong),
        ("our number and nothing more", bent(more=b""), "", wrong),
        ("one round", bent(rounds=1), "", "asks for 1 rounds"),
        ("rounds without end", bent(rounds=2000000000), "", "asks for 2000000000 rounds"),
        ("no salt", bent(salt=b""), "", wrong),
        ("text that is no SCRAM", bent(hello=b"hello"), "", wrong),
        ("only a way we do not know", bent(mech=b"SCRAM-SHA-512\0\0"), "", "no way of signing in"),
        ("binding offered without TLS", bent(mech=b"SCRAM-SHA-256-PLUS\0\0"), "", "no way of signing in"),
        ("GSS", first(msg(b"R", struct.pack(">I", 7))), "", "(number 7)"),
        ("MD5", first(msg(b"R", struct.pack(">I", 5) + b"salt")), "", "as an MD5 sum"),
        ("clear", first(msg(b"R", struct.pack(">I", 3))), "", "in the clear"),
        ("no TLS after all", first(b"N"), "?sslmode=require", "does not offer TLS"),
        ("an error in place of TLS", first(msg(b"E", b"Mread this\0\0")), "?sslmode=require", "does not offer TLS"),
        ("words behind the yes to TLS", first(b"S" + OK + GREETING), "?sslmode=require", "before the TLS handshake"),
        ("a message that announces 2 GB", first(b"R\x7f\xff\xff\xff"), "", "wrong length"),
        ("a message shorter than itself", first(b"R\0\0\0\3"), "", "wrong length"),
        ("lines and colours in an error", first(msg(b"E", b"SFATAL\0C28000\0Mline one\nline two\x1b[31m\0\0")), "", "line one line two [31m (28000)"),
    ]
    for name, talk, more, want in cases:
        seen = []
        s = False_(talk)
        code, out, err = client("twice", 1, s.url + more, 1500)
        line = out[0].rsplit(" @", 1)[0] if out else ""
        if want is None:
            check(name, line == "asked %s | %s" % (right(0, 0), right(0, 1)) and seen == [True], (out, err, seen, s.errors))
        else:
            check(name, line.startswith("open postgres: ") and want in line and "pencil" not in line, (out, err, s.errors))
        s.close()


def shifted(_):
    """One ReadyForQuery too many, and what follows it a little later: every answer would then be
    taken for the next question's. The wait makes sure that nothing else shows it."""
    def late(greeting, settings=None, first=None):
        def talk(t, i):
            t.startup()
            t.send(OK + greeting)
            while True:
                k, args = t.until(b"Q", b"S")
                time.sleep(0.15)
                if k == b"Q":
                    t.send(settings or t.done)
                    continue
                mine = args[0]
                if first and mine.endswith(b".0"):
                    for part in first(mine):
                        t.send(part)
                        time.sleep(0.15)
                else:
                    t.send(answer(mine))
        return talk
    whole = answer(b"0.0")
    after = lambda *parts: (lambda mine: parts)
    cases = [
        ("ready twice after signing in", late(GREETING + READY)),
        ("ready before the settings are done", late(GREETING, READY)),
        ("ready between the settings", late(GREETING, msg(b"C", b"SET\0") + READY)),
        ("ready before the answer", late(GREETING, first=after(READY, whole))),
        ("an end without a beginning", late(GREETING, first=after(msg(b"C", b"SELECT 0\0") + READY, whole))),
        ("ready before the end", late(GREETING, first=after(msg(b"1") + msg(b"2") + READY, whole))),
        ("an answer to a statement without values", late(GREETING, first=after(SET, whole))),
    ]
    for name, talk in cases:
        s = False_(talk, True)
        code, out, err = client("twice", 2, s.url, 1500)
        good = code == 0 and len(out) == 2
        for i, line in enumerate(out):
            line = line.rsplit(" @", 1)[0]
            if line.startswith("asked "):
                for k, x in enumerate(line[len("asked "):].split(" | ")):
                    good = good and (x == right(i, k) or x.startswith("error: postgres: "))
            else:
                good = good and line.startswith("open postgres: ")
        check(name, good, (out, err))
        s.close()


def slow(_):
    """A byte now and then: no longer than the time of the call."""
    if T.slow:
        return

    def drip(t, i):
        t.startup()
        for b in (OK + GREETING) * 100:
            t.send(bytes([b]))
            time.sleep(0.1)
    s = False_(drip)
    code, out, err = client("twice", 1, s.url + "?connect_timeout=2", 1500)
    ms = int(out[0].rsplit("@", 1)[1]) if out else 0
    check("a byte now and then", "timed out" in str(out) and ms < 4000, (out, err))
    s.close()

    def stuck(t, i):
        t.startup()
        t.send(OK + GREETING)
        t.until(b"Q")
        t.send(SET)
        if i % 2:
            t.serve()
        time.sleep(4)
    s = False_(stuck)
    code, out, err = client("twice", 1, s.url, 1500)
    ms = int(out[0].rsplit("@", 1)[1]) if out else 0
    check("no answer at all, and the next one on a new connection", "timed out" in str(out) and ms < 9000, (out, err))
    s.close()


PARTS = {"cut": cut, "fuzz": fuzz, "lies": lies, "shifted": shifted, "slow": slow}
