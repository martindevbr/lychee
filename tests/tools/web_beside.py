"""Sites that the compiler must keep on one thread, and sites that it may not, under many clients at once.

    python tests/tools/web_beside.py [--requests 400] [--clients 16] [--force]

Each site counts its requests in a place of its own: a field of its state, a list that the handler
captured, a map, a file, a thread that is asked over a channel, a row of the database. It reads the count,
waits for a moment, and writes one more. Answered one after the other, the requests get every number
from 1 on once. The sites with a database alone must also be quick when they wait side by side.
--force puts all of them on many threads, whatever the compiler says: then the test has to fail
for each of the first kind. Needs target/release/lychee.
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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import children

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXE = ".exe" if os.name == "nt" else ""
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + EXE)

HEAD = '''import "std/web"
import "std/fs"

struct App {
	web Web
	db Db
	%s
}
%s
fn handle(req Request, app App) !Response {
	if req.path == "/wait" {
		sleep(50)
		return Response{status: 200, body: str(db_count(app.db, Query{table: "t"}))}
	}
	c := web(req, app.web)
%s
}

fn main() ! {
	db := db_open("${args()[1]}.db")?
	w := Web{key: bytes(repeat("k", 32))}
%s
}
'''


def site(field="", more="", body="", start="", state="App{web: w, db: db}", handler="handle"):
    return HEAD % (field, more, "\n".join("\t" + x for x in body.split("\n")), "\n".join("\t" + x for x in (start + "\nweb_serve(parse_int(args()[0])?, %s, %s)?" % (handler, state)).strip().split("\n")))


# Name: the program, and whether it may run beside itself.
SITES = {
    "a field of the state": (site("n int", "", "n := app.n\nsleep(1)\napp.n = n + 1\nreturn web_text(c, 200, str(n + 1))"), False),
    "a field, in another function": (site("box Box", "struct Box { n int }\n\nfn up(b Box) int {\n\tn := b.n\n\tsleep(1)\n\tb.n = n + 1\n\treturn n + 1\n}\n", "return web_text(c, 200, str(up(app.box)))", "", "App{web: w, db: db, box: Box{n: 0}}"), False),
    "a list": (site("seen []int", "", "n := len(app.seen)\nsleep(1)\nappend(app.seen, n)\nreturn web_text(c, 200, str(len(app.seen)))"), False),
    "a map": (site("seen map[str]int", "", "n := app.seen[\"n\"] or 0\nsleep(1)\napp.seen[\"n\"] = n + 1\nreturn web_text(c, 200, str(n + 1))", "", "App{web: w, db: db, seen: make(map[str]int)}"), False),
    "a captured list": (site("", "", "return web_text(c, 200, \"\")", "seen := [0]\nweb_serve(parse_int(args()[0])?, (req Request, app App) => {\n\tif req.path == \"/wait\" { return handle(req, app)? }\n\tc := web(req, app.web)\n\tn := seen[0]\n\tsleep(1)\n\tseen[0] = n + 1\n\treturn web_text(c, 200, str(n + 1))\n}, App{web: w, db: db})?\nif true { return }"), False),
    "a file": (site("", "", "n := parse_int(read_file(c.path[1..]) or \"0\") or 0\nsleep(1)\nwrite_file(c.path[1..], str(n + 1))?\nreturn web_text(c, 200, str(n + 1))"), False),
    "a thread that is asked": (site("asks chan int\n\ttold chan int", "// 0 asks for the number, anything else is the new one.\nfn owner(asks chan int, told chan int) {\n\tn := 0\n\tfor x in asks {\n\t\tif x == 0 { send(told, n) } else { n = x }\n\t}\n}\n", "send(app.asks, 0)\nn := recv(app.told)?\nsleep(1)\nsend(app.asks, n + 1)\nreturn web_text(c, 200, str(n + 1))", "asks := make(chan int)\ntold := make(chan int)\nspawn(owner, asks, told)", "App{web: w, db: db, asks: asks, told: told}"), False),
    "a row of the database": (site("", "", "n := parse_int(db_get(app.db, \"n\") or \"0\")?\nsleep(1)\ndb_put(app.db, \"n\", str(n + 1))?\nreturn web_text(c, 200, str(n + 1))"), True),
    "rows that are counted": (site("", "", "n := db_count(app.db, Query{table: \"t\"})\nsleep(1)\ndb_insert(app.db, \"t\", db_fields([\"a\", str(n)]))?\nreturn web_text(c, 200, str(n + 1))"), True),
}


def get(conn, path):
    conn.request("GET", path)
    r = conn.getresponse()
    return r.status, r.read().decode()


def clients(port, n, each, path):
    out, lock = [], threading.Lock()

    def one():
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        for _ in range(each):
            try:
                got = get(conn, path)
            except Exception as e:
                got = (0, repr(e))
                conn.close()
            with lock:
                out.append(got)
        conn.close()
    ts = [threading.Thread(target=one) for _ in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return out


def odd(got):
    """What is wrong with the answers: a number given twice is a fault of the site, one that is only missing beside an
    answer that did not come may be one of the network."""
    nums = [b for s, b in got if s == 200]
    twice = sorted(set(b for b in nums if nums.count(b) > 1))
    return "%d answers, given twice: %s, not 200: %s" % (len(got), twice[:5], [x for x in got if x[0] != 200][:5])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--requests", type=int, default=400)
    ap.add_argument("--clients", type=int, default=16)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    children.end_with_me()
    env = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    wrong = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        if a.force:
            shutil.copytree(os.path.join(ROOT, "std"), os.path.join(tmp, "std"))
            p = os.path.join(tmp, "std", "web.lych")
            s = open(p, encoding="utf-8").read()
            was = "fn __web_beside() bool { return false }"
            assert s.count(was) == 1
            open(p, "w", encoding="utf-8", newline="\n").write(s.replace(was, was.replace("false", "true")))
            env["LYCHEE_STD"] = os.path.join(tmp, "std")
        for k, (name, (src, may)) in enumerate(SITES.items()):
            path, exe = os.path.join(tmp, "s%d.lych" % k), os.path.join(tmp, "s%d" % k + EXE)
            open(path, "w", encoding="utf-8", newline="\n").write(src)
            r = subprocess.run([LYCHEE, "build", path, "-o", exe], env=env, capture_output=True, text=True)
            if r.returncode != 0:
                sys.exit("%s: %s" % (name, r.stdout + r.stderr))
            port = 21000 + (os.getpid() * 11 + k) % 9000
            log = open(os.path.join(tmp, "log"), "w+", encoding="utf-8", errors="replace")
            p = subprocess.Popen([exe, str(port), "s%d" % k], cwd=tmp, env=env, stdout=log, stderr=log, preexec_fn=children.WITH_ME)
            try:
                # A site that is forced with a captured value may never answer.
                end = time.time() + 10
                while time.time() < end:
                    try:
                        get(http.client.HTTPConnection("127.0.0.1", port, timeout=5), "/wait")
                        break
                    except OSError:
                        time.sleep(0.03)
                # One quick round shows that requests run beside each other; a busy machine may need more than one.
                for _ in range(3 if may else 1):
                    t = time.time()
                    waits = clients(port, a.clients, 2, "/wait")
                    took = time.time() - t
                    beside = took < a.clients * 2 * 0.05 / 2
                    if beside:
                        break
                got = clients(port, a.clients, a.requests // a.clients, "/count") if any(s == 200 for s, _ in waits) else []
            finally:
                p.kill()
                p.wait()
            good = sorted(int(b) for s, b in got if s == 200 and b.isdigit()) == list(range(1, a.requests // a.clients * a.clients + 1))
            ok = good and beside == may
            if a.force:
                # Only the rows of a database keep their numbers.
                ok = good == may
            wrong += not ok
            print("%-30s %s: %s, waits took %d ms%s" % (name, "ok" if ok else "WRONG", "every number once" if good else "numbers lost or given twice", took * 1000, "" if ok else "; " + odd(got)))
            sys.stdout.flush()
            log.close()
    print("%d sites, %d wrong" % (len(SITES), wrong))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
