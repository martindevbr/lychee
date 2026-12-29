"""A request that ends because the stack does, in the middle of its last commit: nothing of that commit may be seen,
neither at once nor later, when another request on the same thread commits.

    python3 tests/tools/web_left_over.py [--std DIR]

The library is not changed. The handler calls itself without end and writes one key at each level near the end.
"""
import argparse
import http.client
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from web_threads import free_port

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXE = ".exe" if os.name == "nt" else ""
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + EXE)

SITE = '''import "std/web"
import "std/db"

struct App { db Db }

fn down(db Db, id str, n int, from int, to int) !int {
	if n == to { return 0 }
	if n >= from { db_put(db, "deep-${id}", str(n))? }
	return down(db, id, n + 1, from, to)? + 1
}

fn handle(req Request, app App) !Response {
	p := split(req.path, "/")
	db := app.db
	if p[1] == "deep" { return Response{status: 200, body: str(down(db, p[2], 0, parse_int(p[3])?, parse_int(p[4])?)?)} }
	if p[1] == "add" { db_put(db, "a-${p[2]}", "1")? }
	return Response{status: 200, body: db_get(db, "deep-${p[2]}") or "none"}
}

fn main() ! {
	db := db_open("deep.db")?
	web_serve(parse_int(args()[0])?, handle, App{db: db})?
}
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--std")
    ap.add_argument("--rounds", type=int, default=6)
    a = ap.parse_args()
    tmp = tempfile.mkdtemp()
    env = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    if a.std:
        env["LYCHEE_STD"] = a.std
    src, exe = os.path.join(tmp, "deep.lych"), os.path.join(tmp, "deep" + EXE)
    open(src, "w", newline="\n").write(SITE)
    subprocess.run([LYCHEE, "build", src, "-o", exe], env=env, check=True, stdout=subprocess.DEVNULL)
    port = free_port(9000 + os.getpid() % 900)
    log = open(os.path.join(tmp, "log"), "w")
    p = subprocess.Popen([exe, str(port)], cwd=tmp, env=env, stdout=log, stderr=log)
    wrong = 0

    def ask(method, path):
        for _ in range(200):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
            try:
                c.request(method, path)
                r = c.getresponse()
                return r.status, r.read().decode()
            except OSError:
                if p.poll() is not None:
                    sys.exit("the server has ended: " + open(log.name).read())
                time.sleep(0.02)
            finally:
                c.close()
        return 0, ""
    try:
        ask("GET", "/get/x")
        low, high = 0, 1 << 24
        while high - low > 1:
            m = (low + high) // 2
            if ask("POST", "/deep/x/%d/%d" % (1 << 60, m))[0] == 200:
                low = m
            else:
                high = m
        for i in range(a.rounds):
            status = ask("POST", "/deep/d%d/%d/%d" % (i, low - 450, 1 << 60))[0]
            seen = {ask("GET", "/get/d%d" % i)[1] for _ in range(24)}
            ts = [threading.Thread(target=lambda k=k: [ask("POST", "/add/%d-%d-%d" % (i, k, j)) for j in range(5)]) for k in range(6)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            later = {ask("GET", "/get/d%d" % i)[1] for _ in range(24)}
            ok = status == 500 and len(seen | later) == 1
            wrong += not ok
            print("answered %d; the last level that is there: %s, and after other writes %s%s" % (status, sorted(seen), sorted(later), "" if ok else "  WRONG"), flush=True)
    finally:
        p.kill()
        p.wait()
        log.close()
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d rounds, %d wrong" % (a.rounds, wrong))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
