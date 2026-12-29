"""Programs without web_serve in which one thing fails at every step in turn: is each transaction there once?

    python3 tests/tools/db_twice.py [--shape NAME] [--mode N] [--jobs 3] [--std DIR]

The steps and modes are those of web_twice.py. Three threads write transactions, and each says how each one ended:
done has to be there once, an error without "closed" not at all, and one with it, or a runtime error, at most
once, whole. "close" closes the database meanwhile, "inside" within db_begin. "jobs" has jobs of std/jobs, whose
done writes a row: whatever failed, after enough starts of the program each has one. "http" is http_serve.
"compact" and "shut" make a database smaller whose free pages are all at its end, with db_compact and with db_close: a
commit that changes no page but the first. "nested" has transactions in others, some of them dropped. After the
error the same thread writes on, and the program ends without db_close.
"""
import argparse
import http.client
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import web_twice
from web_twice import EXE, LYCHEE, ROOT

SHAPES = {"threads": {}, "threads-checkpoint": {"LOG": 4000}, "threads-spill": {"DIRTY": 2, "LOG": 4000}, "close": {}, "close-checkpoint": {"LOG": 4000}, "inside": {}, "jobs": {}, "jobs-checkpoint": {"LOG": 4000}, "http": {"LOG": 20000}, "compact": {}, "shut": {}, "nested": {}, "nested-spill": {"DIRTY": 2}}

PROGRAM = '''import "std/db"
import "std/jobs"
import "std/http"

struct T { db Db  me int  what str }

fn say(s str) {
	println(s)
	flush()
}

fn row(db Db, id str) !int {
	n := parse_int(db_get(db, "count") or "0")? + 1
	for i in 0..3 { db_put(db, "p-${id}-${i}", repeat(id, 200))? }
	db_insert(db, "log", db_fields(["op", id, "at", str(n)]))?
	db_put(db, "count", str(n))?
	return n
}

fn writer(t T) {
	for i in 0..6 {
		id := "t${t.me}-${i}"
		why := db_broken(() => {
			if i % 2 == 0 {
				db_transaction(t.db, () => { return row(t.db, id)? }) catch e {
					say("error ${id} ${e}")
					return
				}
			} else {
				db_begin(t.db)
				row(t.db, id) catch e {
					db_rollback(t.db)
					say("error ${id} ${e}")
					return
				}
				if t.what == "inside" && t.me == 1 && i == 3 {
					db_close(t.db)
					say("dropped ${id}")
					return
				}
				db_commit(t.db) catch e {
					say("error ${id} ${e}")
					return
				}
			}
			say("done ${id}")
		})
		if why != "" { say("trap ${id} ${split(why, "\\n")[0]}") }
		if starts_with(t.what, "close") && t.me == 1 && i == 2 {
			db_broken(() => { db_close(t.db) })
			say("closed")
		}
	}
}

// Writes on with the same Db, or with a new one when the error has closed it.
fn add(db Db, id str) str {
	return db_broken(() => { db_transaction(db, () => { return row(db, id)? }) catch e { say("WRONG ${id}: ${e}") } })
}

fn writes_on(first Db) ! {
	db := first
	for i in 0..4 {
		id := "after-${i}"
		why := add(db, id)
		if find(why, "used after db_close") >= 0 {
			db = db_open("plain.db")?
			why = add(db, id)
		}
		if why == "" { say("done ${id}") } else { say("WRONG ${id}: ${split(why, "\\n")[0]}") }
	}
	if len(db_prefix(db, "z-", 0)) != 0 { say("WRONG rows that were removed are there") }
}

fn shrinks(what str) ! {
	db := db_open("plain.db")?
	db_transaction(db, () => {
		row(db, "first")?
		for i in 0..1500 { db_put(db, "z-${1000 + i}", repeat("z", 300))? }
		return 1
	})?
	db_transaction(db, () => {
		for i in 0..1500 { db_delete(db, "z-${1000 + i}")? }
		return 1
	})?
	jq_arm(2, parse_int(args()[1])?, parse_int(args()[2])?, 0, 0, 0)
	refused := [false]
	why := db_broken(() => { if what == "shut" { db_close(db) } else { db_compact(db) catch e { refused[0] = true } } })
	println("STEPS ${jq_off()}")
	if why == "" && what == "compact" && !refused[0] && !db_over_now(db) && db_pages(db) > 100 { say("WRONG it is as large as before") }
	writes_on(db)?
}

fn nests() ! {
	db := db_open("plain.db")?
	db_index(db, "log", "op")?
	db_transaction(db, () => { return row(db, "first")? })?
	jq_arm(2, parse_int(args()[1])?, parse_int(args()[2])?, 0, 0, 0)
	for i in 0..4 {
		id := "nest-${i}"
		why := db_broken(() => {
			db_begin(db)
			db_begin(db)
			row(db, id) catch e { 0 }
			// More tables and pages than one, and changes that wait in memory.
			for k in 0..30 { db_put(db, "n-${id}-${k}", repeat("n", 300)) catch e { } }
			db_insert(db, "t${i % 2}", db_fields(["of", id])) catch e { 0 }
			if i % 2 == 0 {
				db_rollback(db)
				say("dropped ${id}")
				return
			}
			db_commit(db) catch e { }
			db_commit(db) catch e {
				say("error ${id} ${e}")
				return
			}
			say("done ${id}")
		})
		if why != "" { say("trap ${id} ${split(why, "\\n")[0]}") }
	}
	println("STEPS ${jq_off()}")
	writes_on(db)?
}

fn reader(t T) {
	for i in 0..20 {
		db_broken(() => {
			db_snapshot(t.db, () => {
				a := db_get(t.db, "count") or "0"
				sleep(1)
				n := db_count(t.db, Query{table: "log"})
				if a != str(n) { say("WRONG a reader sees ${n} rows and the count ${a}") }
				return 1
			}) catch e { 0 }
		})
	}
}

fn work(job Job) !str { return "out" }
fn done(db Db, job Job, out str) ! { row(db, job.data)? }

fn state(db Db) {
	println("COUNT ${db_get(db, "count") or "0"}")
	for r in db_select(db, Query{table: "log"}) {
		println("ROW ${r["op"]} ${r["at"]}")
		// The number of a row that was dropped is given again.
		if r["id"] != r["at"] { println("DAMAGED row ${r["op"]} has the number ${r["id"]}, not ${r["at"]}") }
	}
	println("PARTS ${len(db_prefix(db, "p-", 0))}")
	// Each table counts its rows without a gap, and what a transaction wrote beside its row came with it.
	for t in ["t0", "t1"] {
		rows := db_select(db, Query{table: t})
		for i, r in rows {
			if r["id"] != str(i + 1) || len(db_prefix(db, "n-${r["of"]}-", 0)) != 30 || db_count(db, Query{table: "log", where: "op", eq: r["of"]}) != 1 { println("DAMAGED a row of ${t}: ${r["id"]} ${r["of"]}") }
		}
	}
	println("JOBS ${db_count(db, Query{table: "jobs"})}")
	for w in db_check(db) { println("DAMAGED ${w}") }
}

fn handle(req Request, db Db) !Response {
	p := split(req.path, "/")
	if p[1] == "off" { return Response{status: 200, body: str(jq_off())} }
	return Response{status: 200, body: str(db_transaction(db, () => { return row(db, p[2])? })?)}
}

fn main() ! {
	a := args()
	if a[0] == "compact" || a[0] == "shut" {
		shrinks(a[0])?
		return
	}
	if starts_with(a[0], "nested") {
		nests()?
		return
	}
	db := db_open("plain.db")?
	if a[0] == "state" {
		state(db)
		return
	}
	mode := parse_int(a[1])?
	n := parse_int(a[2])?
	if a[0] == "http" {
		jq_arm(2, mode, n, 0, 0, 0)
		http_serve(parse_int(a[3])?, handle, db)?
		return
	}
	if starts_with(a[0], "jobs") {
		j := jobs_new(db, work, done)?
		j.pause = 0
		if mode >= 0 {
			for i in 0..5 { job_add(db, "k", i)? }
			jq_arm(2, mode, n, 0, 0, 0)
		}
		end := time_ms() + 6000
		while db_count(db, Query{table: "jobs"}) > 0 && time_ms() < end {
			jobs_step(j)?
			sleep(1)
		}
		println("STEPS ${jq_off()}")
		db_close(db)
		return
	}
	db_transaction(db, () => { return row(db, "first")? })?
	jq_arm(2, mode, n, 0, 0, 0)
	ts := make([]int, 0)
	for i in 0..3 { append(ts, spawn(writer, T{db: db, me: i, what: a[0]})) }
	r := spawn(reader, T{db: db})
	for t in ts { wait(t) }
	wait(r)
	println("STEPS ${jq_off()}")
}
'''

EXTRA = '''
fn __jq_call(j JqCall) int {
	f := j.f
	f()
	return 0
}
struct JqCall { f fn() }
fn db_over_now(db Db) bool { return __db_is_over(db) }
fn db_pages(db Db) int { return db.npages }
fn db_broken(f fn()) str { return __try(__jq_call, JqCall{f: f}) }
'''


def case(exe, shape, tmp, mode, n, port):
    env = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    wrong, told, steps, err = [], {}, -1, ""

    def start(*args, secs=40):
        try:
            r = subprocess.run([exe] + [str(x) for x in args], cwd=tmp, env=env, capture_output=True, text=True, timeout=secs)
            return r.stdout, r.stderr
        except subprocess.TimeoutExpired as e:
            wrong.append("it does not end")
            return (e.stdout or b"").decode(), (e.stderr or b"").decode()
    if shape == "http":
        with open(os.path.join(tmp, "log"), "w") as log:
            p = subprocess.Popen([exe, "http", str(mode), str(n), str(port)], cwd=tmp, env=env, stdout=log, stderr=log)
            try:
                def ask(path, first=False):
                    end = time.time() + 5
                    while True:
                        # Windows sends a lost packet to itself again for 19 s before it gives the connection up (docs/TESTING.md).
                        c = http.client.HTTPConnection("127.0.0.1", port, timeout=60 if os.name == "nt" else 15)
                        try:
                            c.connect()
                        except OSError:
                            if first and time.time() < end and p.poll() is None:
                                time.sleep(0.01)
                                continue
                            return 0, ""
                        try:
                            c.request("POST", path)
                            r = c.getresponse()
                            return r.status, r.read().decode()
                        except TimeoutError:
                            wrong.append("%s waits for ever" % path)
                            return 0, ""
                        except (OSError, http.client.HTTPException):
                            return 0, ""
                        finally:
                            c.close()

                def client(me):
                    for i in range(4):
                        op = "h%d-%d" % (me, i)
                        told[op] = {200: "done"}.get(ask("/add/" + op, True)[0], "trap")
                ts = [threading.Thread(target=client, args=(i,)) for i in range(4)]
                [t.start() for t in ts]
                [t.join() for t in ts]
                r = ask("/off")
                if r[0] == 200:
                    steps = int(r[1])
            finally:
                p.kill()
                p.wait()
    else:
        out, err = start(shape, mode, n)
        for x in out.split("\n"):
            m = re.match(r"(done|error|trap|dropped) (\S+)(.*)", x)
            if m:
                told[m.group(2)] = m.group(1) if "closed" not in m.group(3) or m.group(1) == "done" else "trap"
            if x.startswith("STEPS"):
                steps = int(x.split()[1])
            if x.startswith("WRONG"):
                wrong.append(x)
        if shape.startswith("jobs"):
            for _ in range(4):
                start(shape, -1, 0)
    if shape not in ("http", "jobs", "jobs-checkpoint") and "error: " in err:
        wrong.append(err[-300:])
    out, err = start("state")
    rows = re.findall(r"^ROW (\S+) (\d+)$", out, re.M)
    names = [x[0] for x in rows]
    m = re.search(r"COUNT (\d+)", out)
    if not m or "DAMAGED" in out:
        return wrong + [out[-300:] + err[-300:]], steps, told
    if int(m.group(1)) != len(rows) or [int(x[1]) for x in rows] != list(range(1, len(rows) + 1)) or "PARTS %d\n" % (3 * len(rows)) not in out:
        wrong.append("only a part of something: " + out[:300])
    for x in set(names):
        if names.count(x) > 1:
            wrong.append("%s is there %d times" % (x, names.count(x)))
    for op, how in told.items():
        if how == "done" and op not in names:
            wrong.append("%s is lost" % op)
        if how in ("error", "dropped") and op in names:
            wrong.append("%s ended with an error (%s) and is there" % (op, how))
    if shape.startswith("jobs") and sorted(names) != list("01234"):
        wrong.append("jobs that wrote: %s; %s" % (sorted(names), err[-300:]))
    return wrong, steps, told


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shape", choices=sorted(SHAPES), action="append")
    ap.add_argument("--mode", type=int, action="append")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--std", default=os.path.join(ROOT, "std"))
    ap.add_argument("--every", type=int, default=1, help="only each so many-th step")
    a = ap.parse_args()
    top = tempfile.mkdtemp()
    total = bad = 0
    ports = []
    for i in range(a.jobs):
        ports.append(web_twice.free_port(ports[-1] + 1 if ports else 26000 + os.getpid() % 700 * 8))
    try:
        for shape in a.shape or SHAPES:
            exes = {}
            for traps in (False, True):
                std = os.path.join(top, "std-%s-%d" % (shape, traps))
                web_twice.patched(a.std, std, SHAPES[shape], None, traps)
                with open(os.path.join(std, "db.lych"), "a", newline="\n") as f:
                    f.write(EXTRA)
                src = os.path.join(top, "plain.lych")
                open(src, "w", newline="\n").write(PROGRAM)
                exes[traps] = os.path.join(top, "plain-%s-%d%s" % (shape, traps, EXE))
                subprocess.run([LYCHEE, "build", src, "-o", exes[traps]], env=dict(os.environ, LYCHEE_STD=std), check=True, stdout=subprocess.DEVNULL)
            free, lock = list(ports), threading.Lock()

            def one(arm):
                with lock:
                    port = free.pop()
                tmp = tempfile.mkdtemp(dir=top)
                try:
                    return arm, case(exes[arm[0] == 8], shape, tmp, arm[0], arm[1], port)
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
                    with lock:
                        free.append(port)
            with ThreadPoolExecutor(a.jobs) as pool:
                for mode in a.mode or range(1, 9):
                    done, n = [], 1
                    while n < 8000:
                        part = list(pool.map(one, [(mode, n + k * a.every) for k in range(12)]))
                        done += part
                        n += 12 * a.every
                        if any(0 <= r[1] < arm[1] for arm, r in part):
                            break
                    wrong = [x for x in done if x[1][0]]
                    how = {}
                    for _, r in done:
                        for x in r[2].values():
                            how[x] = how.get(x, 0) + 1
                    total += len(done)
                    bad += len(wrong)
                    print("%-18s mode %d: %4d cases, %d wrong; %s" % (shape, mode, len(done), len(wrong), sorted(how.items())))
                    for arm, r in wrong[:3]:
                        print("    %s: %s" % (arm, "; ".join(r[0][:3])[:700]))
                    sys.stdout.flush()
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print("%d cases, %d wrong" % (total, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
