"""What a new user does first, against the given compiler.

    python tests/tools/try_projects.py [--lychee PATH] site api cli worker    `lychee new` of each
                                                  template, which then checks and passes its tests
    python tests/tools/try_projects.py [--lychee PATH] server    examples/api.lych, asked over HTTP
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
os.environ["LYCHEE_HOST"] = "127.0.0.1"


def template(lychee, name, d):
    place = os.path.join(d, "new-" + name)
    for args, cwd in ((["new", name, place], d), (["check", "main.lych"], place), (["test", "main.lych"], place)):
        r = subprocess.run([lychee, *args], cwd=cwd, timeout=300)
        if r.returncode:
            sys.exit("FAIL %s: lychee %s ended with %d" % (name, " ".join(args), r.returncode))


def server(lychee, d):
    exe = os.path.join(d, "api" + EXE)
    subprocess.run([lychee, "build", "examples/api.lych", "-o", exe], cwd=ROOT, check=True, timeout=300)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([exe, str(port)], cwd=d)
    try:
        url = "http://127.0.0.1:%d/tasks" % port
        for k in range(100):
            try:
                urllib.request.urlopen(url, timeout=10).read()
                break
            except OSError:
                time.sleep(0.1)
        urllib.request.urlopen(url, data=json.dumps({"title": "from here"}).encode(), timeout=10).read()
        got = urllib.request.urlopen(url, timeout=10).read().decode()
        if '"from here"' not in got:
            sys.exit("FAIL the server does not have the task that it was given: " + got[:300])
    finally:
        p.kill()
        p.wait()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee" + EXE))
    ap.add_argument("what", nargs="+", choices=["site", "api", "cli", "worker", "server"])
    a = ap.parse_args()
    lychee = os.path.abspath(a.lychee)
    with tempfile.TemporaryDirectory() as d:
        for name in a.what:
            if name == "server":
                server(lychee, d)
            else:
                template(lychee, name, d)
            print("ok   " + name, flush=True)


if __name__ == "__main__":
    main()
