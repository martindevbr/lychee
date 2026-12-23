"""How long do fast requests take beside slow ones?

    python slow.py SERVER ... [--slow 8] [--path /slow] [--fast 32] [--secs 5]

Each SERVER is started with a port: slow.lych built, or another program with the same paths.
Some connections ask for the slow path without a pause, while others ask for / every few
milliseconds, all kept open. Prints the times of the fast answers and how many slow ones came,
without slow requests first and then beside them. The clients are threads of Python, so a time
of less than a millisecond says little; what a slow handler does to others is far above it.
"""
import argparse
import os
import random
import socket
import subprocess
import threading
import time


def ask(s, path):
    s.sendall(b"GET %s HTTP/1.1\r\nHost: x\r\n\r\n" % path.encode())
    data = b""
    while not data.endswith(b"hello"):
        k = s.recv(4096)
        if not k:
            raise SystemExit("the server closed a connection")
        data += k


threading.stack_size(262144)


def run(port, slow, path, fast, secs):
    times, done = [], [0]
    end = time.perf_counter() + secs
    conns = [socket.create_connection(("127.0.0.1", port)) for _ in range(slow + fast)]
    # In any order, as clients come.
    random.Random(5).shuffle(conns)

    def slow_one(s):
        while time.perf_counter() < end:
            ask(s, path)
            done[0] += 1

    def fast_one(s):
        while time.perf_counter() < end:
            t = time.perf_counter()
            ask(s, "/")
            times.append((time.perf_counter() - t) * 1000)
            time.sleep(random.uniform(0.002, 0.008))
    threads = [threading.Thread(target=slow_one if i < slow else fast_one, args=(s,)) for i, s in enumerate(conns)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for s in conns:
        s.close()
    times.sort()
    at = lambda p: times[min(int(len(times) * p), len(times) - 1)]
    return "%6d fast: median %6.1f ms, 90%% %6.1f, 99%% %6.1f, worst %6.1f; %4d slow" % (len(times), at(0.5), at(0.9), at(0.99), times[-1], done[0])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("servers", nargs="+")
    ap.add_argument("--slow", type=int, default=8)
    ap.add_argument("--path", default="/slow")
    ap.add_argument("--fast", type=int, default=32)
    ap.add_argument("--secs", type=float, default=5)
    a = ap.parse_args()
    for server in a.servers:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([os.path.abspath(server), str(port)], env=dict(os.environ, LYCHEE_HOST="127.0.0.1"))
        try:
            time.sleep(0.7)
            for slow in (0, a.slow):
                print("%-10s %2d slow connections: %s" % (os.path.basename(server), slow, run(port, slow, a.path, a.fast, a.secs)), flush=True)
        finally:
            p.kill()
            p.wait()


if __name__ == "__main__":
    main()
