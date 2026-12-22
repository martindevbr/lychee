"""New https connections per second, on Windows or Linux, of the server of
tests/tools/tls_server.lych and of Node, from 6 processes of Python (OpenSSL), which take most
of the machine: the numbers compare the servers, they are not the most that each can do.

    python docs/bench/https/handshakes.py SERVER CERT.pem KEY.pem
"""
import multiprocessing
import os
import socket
import ssl
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def client(port, cert, resume, secs, out):
    ctx = ssl.create_default_context(cafile=cert)
    ctx.check_hostname = False
    n, session = 0, None
    end = time.time() + secs
    while time.time() < end:
        with ctx.wrap_socket(socket.create_connection(("127.0.0.1", port)), session=session) as s:
            s.sendall(b"GET /bench HTTP/1.1\r\nHost: localhost\r\n\r\n")
            if not s.recv(1000).endswith(b"hello"):
                s.recv(1000)
            if resume:
                session = s.session
        n += 1
    out.put(n)


def main():
    server, cert, key = (os.path.abspath(a) for a in sys.argv[1:4])
    for turn in range(3):
        for name, cmd in [("lychee", [server, "18446", "0", cert, key]), ("node", ["node", os.path.join(HERE, "node_server.js"), "18446", cert, key])]:
            p = subprocess.Popen(cmd, env=dict(os.environ, LYCHEE_HOST="127.0.0.1"), stdout=subprocess.DEVNULL)
            time.sleep(3)
            res = []
            for resume in (False, True):
                out = multiprocessing.Queue()
                ps = [multiprocessing.Process(target=client, args=(18446, cert, resume, 5, out)) for _ in range(6)]
                [x.start() for x in ps]
                [x.join() for x in ps]
                res.append(sum(out.get() for _ in ps) / 5)
            print("%s: %.0f full and %.0f resumed connections/s" % (name, *res), flush=True)
            p.kill()
            p.wait()
            time.sleep(1)


if __name__ == "__main__":
    main()
