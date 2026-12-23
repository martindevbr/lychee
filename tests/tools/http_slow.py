"""Do the connections of http_serve keep their order and their bytes while slow handlers hand
their places from thread to thread? Linux, where the event loops are (std/http_seats).

    python3 tests/tools/http_slow.py [--secs 20] [--seed N] [--conns 60] [--tls] [--silent]

Connections ask in random ways: fast and slow requests, several in one piece, half a request
with a pause in it, uploads, large answers read late, ends in the middle, WebSockets, handlers
that fail. Every answer has to be the one asked for. Afterwards the threads and descriptors
must be gone, and SIGTERM must let slow requests end. --silent adds the test that silent
connections are closed after 30 seconds, whoever had them.
"""
import argparse
import base64
import hashlib
import os
import random
import signal
import socket
import subprocess
import tempfile
import threading
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
threading.stack_size(262144)
bad = []


def connect(port):
    return socket.create_connection(("127.0.0.1", port), timeout=30)


class Conn:
    def __init__(self, port):
        self.s = connect(port)
        self.data = b""

    def send(self, b):
        self.s.sendall(b)

    def more(self):
        k = self.s.recv(65536)
        if not k:
            raise EOFError
        self.data += k

    def answer(self):
        while b"\r\n\r\n" not in self.data:
            self.more()
        head, self.data = self.data.split(b"\r\n\r\n", 1)
        n = int(next(x for x in head.lower().split(b"\r\n") if x.startswith(b"content-length:")).split(b":")[1])
        while len(self.data) < n:
            self.more()
        body, self.data = self.data[:n], self.data[n:]
        return int(head.split()[1]), body


def get(path):
    return b"GET %s HTTP/1.1\r\nHost: x\r\n\r\n" % path.encode()


def client(port, rng, end, count):
    number = 0
    while time.time() < end:
        try:
            c = Conn(port)
        except OSError as e:
            bad.append(("connect", repr(e)))
            return
        try:
            for _ in range(rng.randrange(1, 40)):
                if time.time() > end:
                    break
                number += 1
                count[0] += 1
                kind = rng.randrange(14)
                ms = rng.choice([0, 0, 0, 1, 4, 6, 12, 30, 80])
                path = "/a%d?%d,%d" % (number, ms, rng.getrandbits(40))
                want = path.replace("?", " ").encode()
                if kind < 7:
                    c.send(get(path))
                    got = [c.answer()]
                    wants = [(200, want)]
                elif kind == 7:
                    paths = ["/p%d?%d,%d" % (number, rng.choice([0, 0, 0, 7, 15]), i) for i in range(rng.randrange(2, 8))]
                    c.send(b"".join(get(p) for p in paths))
                    got = [c.answer() for _ in paths]
                    wants = [(200, p.replace("?", " ").encode()) for p in paths]
                elif kind == 8:
                    b = get(path)
                    cut = rng.randrange(1, len(b))
                    c.send(b[:cut])
                    time.sleep(rng.choice([0.001, 0.02, 0.05]))
                    c.send(b[cut:])
                    got = [c.answer()]
                    wants = [(200, want)]
                elif kind == 9:
                    body = rng.randbytes(rng.choice([10, 5000, 300000]))
                    c.send(b"POST /post?%d HTTP/1.1\r\nHost: x\r\nContent-Length: %d\r\n\r\n" % (ms, len(body)))
                    for i in range(0, len(body), 50000):
                        c.send(body[i:i + 50000])
                        time.sleep(rng.choice([0, 0, 0.01]))
                    got = [c.answer()]
                    wants = [(200, b"%d %s" % (len(body), hashlib.sha256(body).hexdigest().encode()))]
                elif kind == 10:
                    n = rng.choice([100, 200000])
                    body = b"--B\r\nContent-Disposition: form-data; name=\"f\"; filename=\"x\"\r\n\r\n" + b"y" * n + b"\r\n--B--\r\n"
                    c.send(b"POST /up?%d HTTP/1.1\r\nHost: x\r\nContent-Type: multipart/form-data; boundary=B\r\nContent-Length: %d\r\n\r\n" % (ms, len(body)))
                    for i in range(0, len(body), 60000):
                        c.send(body[i:i + 60000])
                        time.sleep(rng.choice([0, 0.01]))
                    got = [c.answer()]
                    wants = [(200, b"%d" % n)]
                elif kind == 11:
                    c.send(get("/big?%d" % ms) + get(path))
                    time.sleep(rng.choice([0, 0.03]))
                    got = [c.answer(), c.answer()]
                    wants = [(200, b"0123456789" * 100000), (200, want)]
                elif kind == 12:
                    c.send(get("/crash?%d" % ms))
                    got = [c.answer()]
                    wants = [(500, b"internal server error\n")]
                else:
                    c.send(get(path)[: rng.choice([5, 1000])])
                    if rng.randrange(2):
                        time.sleep(0.01)
                    break
                if got != wants:
                    bad.append((path, kind, str(got)[:200]))
                    return
                time.sleep(rng.choice([0, 0, 0, 0.002, 0.03]))
            else:
                if rng.randrange(3) == 0:
                    websocket(port, rng, count)
        except (OSError, EOFError) as e:
            bad.append(("connection %d" % number, repr(e)))
            return
        finally:
            c.s.close()


def websocket(port, rng, count):
    c = Conn(port)
    key = base64.b64encode(rng.randbytes(16))
    # On a connection that has just been slow, too.
    c.send(get("/x?%d" % rng.choice([0, 12])))
    c.answer()
    c.send(b"GET /ws?%d HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: %s\r\n\r\n" % (rng.choice([0, 12]), key))
    while b"\r\n\r\n" not in c.data:
        c.more()
    if b" 101 " not in c.data[:20]:
        bad.append(("websocket", c.data[:200]))
    c.data = c.data.split(b"\r\n\r\n", 1)[1]
    for _ in range(5):
        text = rng.randbytes(8).hex().encode()
        c.send(bytes([0x81, 0x80 | len(text), 0, 0, 0, 0]) + text)
        while len(c.data) < 2 + len(text):
            c.more()
        if c.data[:2 + len(text)] != bytes([0x81, len(text)]) + text:
            bad.append(("websocket message", c.data[:100]))
        c.data = c.data[2 + len(text):]
        count[0] += 1
    c.s.close()


def state(pid):
    text = open("/proc/%d/status" % pid).read()
    return int(text.split("Threads:")[1].split()[0]), len(os.listdir("/proc/%d/fd" % pid)), int(text.split("VmRSS:")[1].split()[0])


def other_servers(a, tmp, server):
    """Those whose threads keep their places end as well: web_serve, and the port that sends to https."""
    ports = []
    for _ in range(2):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            ports.append(s.getsockname()[1])
    ways = {"web_serve": ["web"]}
    if a.tls:
        ways = {"http_to_https": [tmp + "/c.pem", tmp + "/k.pem", str(ports[1])]}
    for name, more in ways.items():
        p = subprocess.Popen([server, str(ports[0])] + more, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=dict(os.environ, LYCHEE_HOST="127.0.0.1"))
        time.sleep(0.5)
        s = socket.create_connection(("127.0.0.1", ports[len(more) // 3]), timeout=10)
        s.sendall(get("/w?300"))
        time.sleep(0.1)
        p.send_signal(signal.SIGTERM)
        got = s.recv(1000)
        out = p.communicate(timeout=20)[0]
        print("%s ended with %d" % (name, p.returncode))
        if p.returncode != 0 or out.strip() != b"bye" or not (b"/w 300" in got or b" 308 " in got):
            bad.append((name, got, out))
            print("  ", got, out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--secs", type=float, default=20)
    ap.add_argument("--seed", type=int, default=random.randrange(1 << 30))
    ap.add_argument("--conns", type=int, default=60)
    ap.add_argument("--tls", action="store_true")
    ap.add_argument("--silent", action="store_true")
    ap.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee"))
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        server = os.path.join(tmp, "server")
        subprocess.run([a.lychee, "build", os.path.join(ROOT, "tests", "tools", "slow_server.lych"), "-o", server], check=True, stdout=subprocess.DEVNULL)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cmd = [server, str(port)]
        if a.tls:
            subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", tmp + "/k.pem", "-out", tmp + "/c.pem", "-days", "2", "-subj", "/CN=localhost"], check=True, capture_output=True)
            cmd += [tmp + "/c.pem", tmp + "/k.pem"]
            import ssl
            ctx = ssl._create_unverified_context()
            plain = connect
            globals()["connect"] = lambda port: ctx.wrap_socket(plain(port))
        err = open(tmp + "/err", "w+b")
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, env=dict(os.environ, LYCHEE_HOST="127.0.0.1"))
        time.sleep(0.5)
        before = state(p.pid)
        count = [0]
        end = time.time() + a.secs
        ts = [threading.Thread(target=client, args=(port, random.Random(a.seed * 1000 + i), end, count)) for i in range(a.conns)]
        for t in ts:
            t.start()
        most = 0
        while any(t.is_alive() for t in ts):
            time.sleep(0.2)
            try:
                now = state(p.pid)
                most = max(most, now[0])
                if now[2] > 1500000:
                    p.kill()
                    raise SystemExit("the server has %d MB" % (now[2] // 1000))
            except (OSError, IndexError):
                break
        for t in ts:
            t.join()
        time.sleep(0.2)
        if p.poll() is not None:
            err.seek(0)
            raise SystemExit("the server ended with %d: %s" % (p.returncode, err.read()[-900:].decode("utf-8", "replace")))
        print("%d requests, seed %d, up to %d threads, %d wrong" % (count[0], a.seed, most, len(bad)))
        for b in bad[:5]:
            print("  ", b)
        # Free threads wait ten seconds for work, and connections go back after one.
        t = time.time()
        after = state(p.pid)
        while time.time() - t < 40 and (after[0] > before[0] or after[1] > before[1] + 2):
            time.sleep(0.5)
            after = state(p.pid)
        print("threads, descriptors and memory in KB: %s before, %s after %.0f s" % (before, after, time.time() - t))
        if time.time() - t > 20:
            bad.append("left behind")
            for x in os.listdir("/proc/%d/task" % p.pid):
                print("   thread", x, open("/proc/%d/task/%s/syscall" % (p.pid, x)).read().strip())
        if a.silent:
            conns = [Conn(port) for _ in range(40)]
            for i, c in enumerate(conns):
                c.send(get("/s?%d" % (20 if i % 4 == 0 else 0)))
                c.answer()
            t = time.time()
            for c in conns:
                c.s.settimeout(40)
                if c.s.recv(10) != b"":
                    bad.append("a silent connection got something")
            print("40 silent connections closed after %.1f s" % (time.time() - t))
            if not 28 < time.time() - t < 36:
                bad.append("silent connections")
        # A stop: slow requests get their answers.
        slow = [Conn(port) for _ in range(10)]
        idle = [Conn(port) for _ in range(10)]
        for c in idle:
            c.send(get("/i"))
            c.answer()
        for c in slow:
            c.send(get("/z?700"))
        time.sleep(0.2)
        t = time.time()
        p.send_signal(signal.SIGTERM)
        for c in slow:
            if c.answer() != (200, b"/z 700"):
                bad.append("the answer after SIGTERM")
        out = p.communicate(timeout=20)[0]
        print("stopped after %.1f s with code %d" % (time.time() - t, p.returncode))
        if b"bye" not in out or p.returncode != 0 or time.time() - t > 3:
            bad.append("the stop")
        err.seek(0)
        log = [x for x in err.read().decode("utf-8", "replace").split("\n") if x and "/crash" not in x and "slow_server.lych" not in x and "websocket" not in x and "std/" not in x]
        if log:
            print("log:", log[:5])
        other_servers(a, tmp, server)
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
