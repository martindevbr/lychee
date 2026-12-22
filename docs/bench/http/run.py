"""Runs the HTTP benchmark on Windows with the server and the load generator on separate cores.

    python run.py load.exe name=command ... [--conns 64] [--secs 10] [--server-cpus 0-3] [--load-cpus 4-11]

Each command is started as the server (with the port 8080 appended), pinned to the server
cores; the load generator runs pinned to the other cores; then the server is stopped.
Example:
    python run.py load.exe lychee=server.exe rust=rserver.exe "python=python server.py"
"""
import ctypes
import os
import shlex
import subprocess
import sys
import time

# Servers that a test starts listen on this machine only: on every interface, Windows asks
# its user for permission for each new program.
os.environ["LYCHEE_HOST"] = "127.0.0.1"
kernel32 = ctypes.windll.kernel32


def mask(spec):
    lo, _, hi = spec.partition("-")
    lo, hi = int(lo), int(hi or lo)
    return sum(1 << i for i in range(lo, hi + 1))


def pin(p, m):
    kernel32.SetProcessAffinityMask(int(p._handle), m)


def main():
    args = sys.argv[1:]
    opts = {"--conns": "64", "--secs": "10", "--server-cpus": "0-3", "--load-cpus": "4-11", "--path": "/", "--port": "8080"}
    rest = []
    i = 0
    while i < len(args):
        if args[i] in opts:
            opts[args[i]] = args[i + 1]
            i += 2
        else:
            rest.append(args[i])
            i += 1
    load, servers = rest[0], rest[1:]
    for spec in servers:
        name, _, cmd = spec.partition("=")
        argv = shlex.split(cmd, posix=False)
        if os.path.exists(argv[0]):
            argv[0] = os.path.abspath(argv[0])
        srv = subprocess.Popen(argv + [opts["--port"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pin(srv, mask(opts["--server-cpus"]))
        time.sleep(1.5)
        cl = subprocess.Popen([os.path.abspath(load), "127.0.0.1:" + opts["--port"], opts["--conns"], opts["--secs"], opts["--path"]], stdout=subprocess.PIPE, text=True)
        pin(cl, mask(opts["--load-cpus"]))
        out, _ = cl.communicate()
        srv.kill()
        srv.wait()
        print(f"{name:10} {out.strip()}", flush=True)
        time.sleep(1)


main()
