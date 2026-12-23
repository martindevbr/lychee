"""Many uploads at once, each compared by its hash with what the server has on disk.

    python tests/tools/upload_load.py [--tls] [--uploads N] [--at-once N] [--cpus N] [--busy N]

The server is tests/tools/upload_server.lych, whose path /up/hash answers with the SHA-256 of the
file that arrived. Each upload has its own random content, with whole and cut boundaries, line
breaks and dashes in it, a random length up to --kb, and is sent in pieces of random sizes, some
on a connection that has been used before. --cpus holds the server and this program to so many
processors, --busy adds as many processes that only compute. Exit status 1 when a hash, a
size or a status is wrong, or a connection ends early.
"""
import argparse
import collections
import hashlib
import multiprocessing
import os
import random
import socket
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tls_wrap  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NT = os.name == "nt"
B = b"----b0undary"
HEAD = b"--" + B + b'\r\nContent-Disposition: form-data; name="f"; filename="x"\r\n\r\n'
TAIL = b"\r\n--" + B + b"--\r\n"
# Never the whole mark "\r\n--boundary", whatever comes behind it.
NEAR = [b"\r\n--" + B[:-1] + b"Y", b"\r\n", b"\r", b"--", b"\r\n--", b"\r\r\n--" + B[:5] + b"\n", b"\n--" + B, b"\0" * 40]


def content(rnd, most):
    n = rnd.choice([rnd.randrange(2000), rnd.randrange(most), rnd.randrange(most)])
    out = bytearray(rnd.randbytes(n))
    for _ in range(rnd.randrange(12)):
        at = rnd.randrange(n + 1)
        out[at:at] = rnd.choice(NEAR)
    # What the random bytes may have made whole.
    return bytes(out).replace(b"\r\n--" + B, b"\r\n--" + B[:-1] + b"X")


def answer(f):
    status = f.readline()
    if not status:
        raise ConnectionError("the server closed the connection without an answer")
    size = 0
    while True:
        line = f.readline()
        if line in (b"\r\n", b""):
            break
        if line.lower().startswith(b"content-length:"):
            size = int(line.split(b":")[1])
    return int(status.split()[1]), f.read(size).decode()


def client(port, jobs, seed, most, bad, done):
    rnd = random.Random(seed)
    s = f = None
    while True:
        with done["lock"]:
            if done["left"] == 0:
                return
            done["left"] -= 1
            number = done["left"]
        data = content(rnd, most)
        body = HEAD + data + TAIL
        sent = 0
        old = s is not None
        try:
            if s is None:
                s = tls_wrap.wrap(socket.create_connection(("127.0.0.1", port), 60))
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                f = s.makefile("rb")
            s.sendall(b"POST /up/hash HTTP/1.1\r\nHost: localhost\r\nContent-Type: multipart/form-data; boundary=%s\r\nContent-Length: %d\r\n\r\n" % (B, len(body)))
            while sent < len(body):
                k = rnd.choice([1, rnd.randrange(1, 200), rnd.randrange(1, 70000), len(body)])
                s.sendall(body[sent:sent + k])
                sent += k
            got = answer(f)
            want = (200, "%d %s" % (len(data), hashlib.sha256(data).hexdigest()))
            if got != want:
                bad.append("upload %d of %d bytes: %s, not %s" % (number, len(data), got, want))
        except Exception as e:
            bad.append("upload %d of %d bytes, %d sent, connection %s: %r" % (number, len(body), min(sent, len(body)), "used before" if old else "new", e))
            s = None
        if s is not None and rnd.randrange(4) == 0:
            f.close()
            s.close()
            s = None


def compute():
    while True:
        sum(range(100000))


def hold(pid, cpus):
    """The first so many processors for a process."""
    if NT:
        import ctypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        h = ctypes.c_void_p(k.OpenProcess(0x0200, False, pid))
        k.SetProcessAffinityMask(h, ctypes.c_size_t((1 << cpus) - 1))
        k.CloseHandle(h)
    else:
        os.sched_setaffinity(pid, range(cpus))


def watch(proc, peak):
    """The most address space and memory that the server has had, in MB, as Linux counts them."""
    while proc.poll() is None:
        try:
            with open("/proc/%d/status" % proc.pid) as f:
                for line in f:
                    if line.startswith(("VmPeak", "VmHWM", "Threads")):
                        k, v = line.split()[:2]
                        peak[k] = max(peak.get(k, 0), int(v) // (1 if k == "Threads:" else 1024))
        except (OSError, ValueError):
            return
        time.sleep(0.02)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--server")
    p.add_argument("--tls", action="store_true")
    p.add_argument("--uploads", type=int, default=500)
    p.add_argument("--at-once", type=int, default=16)
    p.add_argument("--kb", type=int, default=3000)
    p.add_argument("--cpus", type=int, default=0)
    p.add_argument("--busy", type=int, default=0)
    p.add_argument("--addresses", type=int, default=0, help="Linux: the server may have so many MB of addresses")
    p.add_argument("--seed", type=int, default=int(time.time()))
    a = p.parse_args()
    exe = ".exe" if NT else ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        server = a.server and os.path.abspath(a.server)
        if not server:
            server = os.path.join(tmp, "server" + exe)
            subprocess.run([os.path.join(ROOT, "target", "release", "lychee" + exe), "build", os.path.join(ROOT, "tests", "tools", "upload_server.lych"), "-o", server], check=True, stdout=subprocess.DEVNULL)
        extra = tls_wrap.use_tls(tmp) if a.tls else {}
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        said = os.path.join(tmp, "err")
        limit = ["sh", "-c", 'ulimit -v %d; exec "$@"' % (a.addresses * 1024), "sh"] if a.addresses else []
        with open(said, "wb") as err:
            proc = subprocess.Popen(limit + [server, str(port), "0"], cwd=tmp, env=dict(os.environ, LYCHEE_HOST="127.0.0.1", **extra), stdout=subprocess.DEVNULL, stderr=err)
        others = [multiprocessing.Process(target=compute, daemon=True) for _ in range(a.busy)]
        for o in others:
            o.start()
        if a.cpus:
            for pid in [proc.pid, os.getpid()] + [o.pid for o in others]:
                hold(pid, a.cpus)
        bad, peak = [], {}
        threading.Thread(target=watch, args=(proc, peak), daemon=True).start()
        try:
            for _ in range(100):
                try:
                    socket.create_connection(("127.0.0.1", port), 5).close()
                    break
                except OSError:
                    time.sleep(0.05)
            t = time.time()
            done = {"lock": threading.Lock(), "left": a.uploads}
            ts = [threading.Thread(target=client, args=(port, None, a.seed * 1000 + i, a.kb * 1024, bad, done)) for i in range(a.at_once)]
            for x in ts:
                x.start()
            for x in ts:
                x.join()
            if proc.poll() is not None:
                # Below zero on Linux: the signal.
                bad.insert(0, "the server has ended with %s" % proc.returncode)
            print("%d uploads%s, %d at once, %s processors, %d busy, seed %d: %d wrong, %.0f s" % (a.uploads, " over TLS" if a.tls else "", a.at_once, a.cpus or "all", a.busy, a.seed, len(bad), time.time() - t), peak or "")
        finally:
            for o in others:
                o.kill()
            proc.kill()
            proc.wait()
        for kind, n in collections.Counter(b.split(": ", 1)[-1][:60] for b in bad).most_common(5):
            print("%5d %s" % (n, kind))
        for b in bad[:5]:
            print("FAIL " + b[:400])
        with open(said, "rb") as f:
            text = f.read().decode("utf-8", "replace")
        if text:
            print("the server says:\n" + text[-1500:])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
