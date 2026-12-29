"""A site of std/web in which one thing fails at every step in turn, and what its clients were told.

    python3 tests/tools/web_twice.py [--shape NAME] [--mode N] [--jobs 3] [--std DIR] [--plant NAME] [--pairs N]

Each case is a program of its own on a new database: four requests come at once, and at the n-th step behind the
start of their commit one thing goes wrong. A step is a call of the system in std/db, or (mode 8) any statement
of the functions below. Then the site has to come back by itself, and to take one more request. What it says of its
database is compared with what the clients were told, then it is killed, and the file is read by a new program:
it has to say the same.

  200: there, once.   503: not there.   500 or no answer: at most once, whole.

Two counts in the database, one row and two keys for each request show a part of one, or a second run.

modes: 1 fails and did nothing, 2 fails and did it, 3 a write in half, 4 as 1 and all after it for 150 ms, 5 as 2 and
all after it, 6 the program ends before the call, 7 behind it, 8 a runtime error.
"""
import argparse
import http.client
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from web_threads import free_port

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXE = ".exe" if os.name == "nt" else ""
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + EXE)

# name: (limits of std/db, path, extra)
SHAPES = {
    "group": ({}, "/add"),
    "checkpoint": ({"LOG": 4000}, "/add"),
    "spill": ({"DIRTY": 2}, "/big"),
    "spill-checkpoint": ({"DIRTY": 2, "LOG": 4000}, "/big"),
    "tidy": ({"LOG": 4000}, "/clear"),
    # Two databases, and changes without a transaction: these run alone.
    "two": ({}, "/two"),
    "raw": ({}, "/raw"),
    # On the threads of the workers, where they get in each other's way and start again.
    "worker": ({}, "/slow"),
    # Something is committed, and then another request changes what this one goes on with.
    "parts": ({}, "/parts"),
    "worker-checkpoint": ({"LOG": 4000}, "/slow"),
}

PLANTS = {
    "goes": ("db_log", "	if __db_fate == __DB_NOTHING { __db_fate = __DB_UNSURE }\n", ""),
    "refuse": ("db_log", "	if !db.open { return \"${why}; the database", "	__db_fate = __DB_NOTHING\n	if !db.open { return \"${why}; the database"),
    "early": ("db_log", "	if ok { __db_log_ahead(db, off) }\n", "	if ok { __db_log_ahead(db, off) }\n	__db_fate = __DB_STANDS\n"),
    "stands": ("db_spill", "	__db_fate = __DB_STANDS\n", ""),
    "worker": ("db_log", "	if __fx == 1 { __fx = 2 }\n", ""),
}

FUNCS = """__db_begin __db_end __db_commit __db_goes __db_write __db_commit_whole __db_commit_spilled __db_refuse
__db_cut_log __db_checkpoint __db_next_epoch __db_wal_header __db_log_ahead __db_publish __db_published __db_put_aside
__db_group_end __db_finish __db_drop __db_reset __db_tell __db_flush __db_apply __db_spill
__db_spill_page __db_unspill __db_tidy __db_shrink __db_move_all __db_shut __db_trim __db_share_commit
__db_first_write __db_sweep __db_ease __db_wal_header""".split()

HELP = '''
fn __jq_word(i int) int { return __proc_block() + 3400 + i * 8 }
// 0: 0 off, 1 from the next commit of a group on, 2 now. 1: steps so far. 2 to 5: mode and step, twice.
// 6: requests in the group. 7: until when all fails. 8: how many groups ended, and how.
fn jq_arm(on int, a int, n int, b int, m int, many int) {
	__st(__jq_word(1), 0)
	__st(__jq_word(2), a)
	__st(__jq_word(3), n)
	__st(__jq_word(4), b)
	__st(__jq_word(5), m)
	__st(__jq_word(6), many)
	__st(__jq_word(7), 0)
	__xchg(__jq_word(0), on)
}
fn jq_off() int {
	__xchg(__jq_word(0), 0)
	return __get_shared(__jq_word(1))
}
fn __jq_step(trap bool) int {
	if __get_shared(__jq_word(0)) != 2 { return 0 }
	first := __ld(__jq_word(2))
	if (first == 8) != trap { return 0 }
	k := __xadd(__jq_word(1), 1) + 1
	mode := 0
	if k == __ld(__jq_word(3)) { mode = first }
	if k == __ld(__jq_word(5)) { mode = __ld(__jq_word(4)) }
	if (mode == 4 || mode == 5) { __st(__jq_word(7), time_ms() + 150) }
	if mode == 0 && !trap && time_ms() < __ld(__jq_word(7)) { mode = first }
	return mode
}
fn __jq_t(at str) {
	if __grec == 0 || __db_locked != 0 { return }
	if __jq_step(true) == 8 { __trap("injected before ${at}", "") }
}
fn __jq_does(mode int) bool { return mode == 0 || mode == 2 || mode == 5 || mode == 7 }
fn __jq_said(mode int, ok bool) bool {
	if mode == 7 { __os_exit(9) }
	return ok && mode == 0
}
fn __jq_pwrite(h int, p int, n int, off int) bool {
	mode := __jq_step(false)
	if mode == 6 { __os_exit(9) }
	if mode == 3 { __os_pwrite(h, p, n / 2, off) }
	ok := true
	if __jq_does(mode) { ok = __os_pwrite(h, p, n, off) }
	return __jq_said(mode, ok)
}
fn __jq_truncate(h int, n int) bool {
	mode := __jq_step(false)
	if mode == 6 { __os_exit(9) }
	ok := true
	if __jq_does(mode) { ok = __os_truncate(h, n) }
	return __jq_said(mode, ok)
}
fn __jq_sync(h int) bool {
	mode := __jq_step(false)
	if mode == 6 { __os_exit(9) }
	return __jq_said(mode, true)
}
fn __jq_sync_data(h int) bool { return __jq_sync(h) }
fn __jq_pread(h int, p int, n int, off int) int {
	mode := __jq_step(false)
	if mode == 6 || mode == 7 { __os_exit(9) }
	if mode != 0 { return -1 }
	return __os_pread(h, p, n, off)
}
'''

SITE = '''import "std/web"
import "std/db"
import "std/json"

struct App { db Db  other Db }

fn row(db Db, id str) !int {
	n := parse_int(db_get(db, "count") or "0")? + 1
	db_insert(db, "log", db_fields(["op", id, "at", str(n)]))?
	db_put(db, "count", str(n))?
	db_put(db, "p-${id}", id)?
	return n
}

fn state(app App) !str {
	db := app.db
	return db_snapshot(db, () => {
		ops := map(db_select(db, Query{table: "log"}), r => "${r["op"]}:${r["at"]}")
		ps := map(db_prefix(db, "p-", 0), i => i.value)
		big := len(db_prefix(db, "b-", 0))
		return json_encode([db_get(db, "count") or "0", str(big), join(ops, " "), join(ps, " "), join(map(db_prefix(app.other, "o-", 0), i => i.value), " ")])
	})?
}

fn writes(app App) { db_put(app.db, "handed", "1") catch e { eprintln("handed: ${e}") } }

// What a handler may do besides, before its own row or after it.
fn odd(app App, kind str, id str, after bool) !str {
	db := app.db
	if starts_with(kind, "after-") != after { return "" }
	k := replace(kind, "after-", "")
	if k == "close" { db_close(db) }
	if k == "close-other" { db_close(app.other) }
	if k == "commit" {
		db_begin(db)
		db_put(db, "hand-${id}", "1")?
		db_commit(db)?
		return db_get(db, "hand-${id}") or "lost"
	}
	if k == "rollback" {
		db_begin(db)
		db_put(db, "hand-${id}", "1")?
		db_rollback(db)
		return db_get(db, "hand-${id}") or "1"
	}
	if k == "stray-rollback" { db_rollback(db) }
	if k == "stray-commit" {
		db_commit(db) catch e { return "1" }
		return "a commit without begin"
	}
	if k == "leaves-open" {
		db_begin(db)
		db_put(db, "never", "1")?
	}
	if k == "open-again" {
		db_open("site.db") catch e { return "1" }
		return "opened twice"
	}
	if k == "open-third" || k == "open-read" {
		// A database that this request alone opens and closes.
		third := db_open("third.db") catch e { return "third: ${e}" }
		if k == "open-third" { db_put(third, id, "1")? } else { db_get(third, id) }
		db_close(third)
	}
	if k == "index" { db_index(db, "log", "op")? }
	if k == "snapshot" { return db_snapshot(db, () => { return db_get(db, "count") or "" })?[..0] + "1" }
	if k == "snapshot-write" {
		db_snapshot(db, () => {
			db_get(db, "count")
			db_put(db, "hand-${id}", "1")?
			return 1
		})?
	}
	if k == "compact" { db_compact(db) catch e { return "compact: ${e}" } }
	if k == "check" { return join(db_check(db), ";") + "1" }
	if k == "handed" { wait(spawn(writes, app)) }
	if k == "done" { db_done(db) }
	return "1"
}

fn handle(req Request, app App) !Response {
	db := app.db
	p := split(req.path, "/")
	if p[1] == "arm" {
		jq_arm(parse_int(p[2])?, parse_int(p[3])?, parse_int(p[4])?, parse_int(p[5])?, parse_int(p[6])?, parse_int(p[7])?)
		return Response{status: 200, body: "ok"}
	}
	if p[1] == "off" { return Response{status: 200, body: str(jq_off())} }
	if p[1] == "state" { return Response{status: 200, body: state(app)?} }
	c := web(req, Web{key: bytes(repeat("k", 32)), no_csrf: ["/"]})
	if r := c.stop { return r }
	if route(c, "POST", "/add/:id") {
		id := c.params["id"]
		return Response{status: 200, body: str(db_transaction(db, () => { return row(db, id)? })?)}
	}
	if route(c, "POST", "/big/:id") {
		id := c.params["id"]
		return Response{status: 200, body: str(db_transaction(db, () => {
			for i in 0..12 { db_put(db, "b-${id}-${i}", repeat(id, 300))? }
			return row(db, id)?
		})?)}
	}
	if route(c, "POST", "/clear/:id") {
		id := c.params["id"]
		return Response{status: 200, body: str(db_transaction(db, () => {
			k := id[len(id) - 1..]
			// Only those of the group, so that their commit is the one that makes the file smaller.
			if id[0] != 'g' { return row(db, id)? }
			for it in db_prefix(db, "x-${k}", 0) { db_delete(db, it.key)? }
			return row(db, id)?
		})?)}
	}
	if route(c, "POST", "/two/:id") {
		id := c.params["id"]
		n := db_transaction(db, () => { return row(db, id)? })?
		db_put(app.other, "o-${id}", id)?
		return Response{status: 200, body: str(n)}
	}
	if route(c, "POST", "/raw/:id") { return Response{status: 200, body: str(row(db, c.params["id"])?)} }
	if route(c, "POST", "/parts/:id") {
		id := c.params["id"]
		n := db_transaction(db, () => { return row(db, id)? })?
		db_done(db)
		db_get(db, "second")
		sleep(4)
		db_put(db, "second", id)?
		return Response{status: 200, body: str(n)}
	}
	if route(c, "POST", "/slow/:id") {
		id := c.params["id"]
		was := db_get(db, "count") or "0"
		sleep(4)
		return Response{status: 200, body: str(db_transaction(db, () => {
			if (db_get(db, "count") or "0") != was { fail "another request came between" }
			return row(db, id)?
		})?)}
	}
	if route(c, "POST", "/odd/:kind/:id") {
		id := c.params["id"]
		kind := c.params["kind"]
		said := odd(app, kind, id, false)?
		n := db_transaction(db, () => { return row(db, id)? })?
		return Response{status: 200, body: "${n} ${said}${odd(app, kind, id, true)?}"}
	}
	return Response{status: 404, body: "no"}
}

fn main() ! {
	a := args()
	app := App{db: db_open("site.db")?, other: db_open("other.db")?}
	if a[0] == "new" {
		db_begin(app.db)
		for i in 0..200 { db_put(app.db, "x-${i % 4}-${i}", repeat("x", 3000))? }
		db_commit(app.db)?
		db_close(app.db)
		db_close(app.other)
		return
	}
	if a[0] == "state" {
		println(state(app)?)
		for d in [app.db, app.other] {
			for w in db_check(d) { println("DAMAGED ${w}") }
		}
		return
	}
	web_serve(parse_int(a[0])?, handle, app)?
}
'''


def edit(std, name, pairs):
    p = os.path.join(std, name + ".lych")
    s = open(p, encoding="utf-8").read()
    for a, b in pairs:
        assert s.count(a) == 1, (name, a, s.count(a))
        s = s.replace(a, b)
    open(p, "w", encoding="utf-8", newline="\n").write(s)


def patched(source, to, limits, plant, traps):
    shutil.copytree(source, to)
    if plant:
        name, a, b = PLANTS[plant]
        edit(to, name, [(a, b)])
    for f in sorted(os.listdir(to)):
        if not re.match(r"db.*\.lych$", f):
            continue
        p = os.path.join(to, f)
        s = open(p, encoding="utf-8").read()
        s = re.sub(r"\b__os_(pwrite|pread|sync|sync_data|truncate)\(", r"__jq_\1(", s)
        if traps:
            out, on = [], False
            for k, x in enumerate(s.split("\n")):
                m = re.match(r"fn (\w+)", x)
                if m:
                    on = m.group(1) in FUNCS and not x.endswith("}")
                elif x == "}":
                    on = False
                elif on and re.match(r"\t+[^\s/}]", x):
                    out.append(re.match(r"\t+", x).group(0) + "__jq_t(\"%s:%d\")" % (f[:-5], k + 1))
                out.append(x)
            s = "\n".join(out)
        open(p, "w", encoding="utf-8", newline="\n").write(s)
    db = [("room: max(__os_memory() / 98304, __DB_DIRTY)", "room: %s" % (limits["DIRTY"] if "DIRTY" in limits else "max(__os_memory() / 98304, __DB_DIRTY)"))]
    edit(to, "db", db)
    p = os.path.join(to, "db.lych")
    s = open(p, encoding="utf-8").read()
    if "LOG" in limits:
        s, n = re.subn(r"const __DB_LOG_LIMIT = \d+", "const __DB_LOG_LIMIT = %d" % limits["LOG"], s)
        assert n == 1
    open(p, "w", encoding="utf-8", newline="\n").write(s + HELP)
    edit(to, "web", [("fn __web_beside() bool { return false }", "fn __web_beside() bool { return true }")])
    edit(to, "db_again", [("const __DB_BACK_LEAST = 1000", "const __DB_BACK_LEAST = 20"), ("const __DB_BACK_MOST = 60000", "const __DB_BACK_MOST = 40")])
    edit(to, "web_many", [
        ("if ok && __ld(first) != 0 && len(group)", "if ok && __jq_more(first, len(group)) && len(group)"),
        ("fn __web_commit(ok bool) int {\n", """fn __jq_more(first int, have int) bool {
	end := time_ms() + 400
	while __get_shared(__jq_word(0)) == 1 && have < __ld(__jq_word(6)) && time_ms() < end {
		if __get_shared(first) != 0 { return true }
		__os_sleep(1)
	}
	return __ld(first) != 0
}
fn __web_commit(ok bool) int {
	__cas(__jq_word(0), 1, 2)
	end := __web_commit0(ok)
	__eprint("end ${end}\\n")
	return end
}
fn __web_commit0(ok bool) int {
""")])


class Case:
    def __init__(self, exe, new, tmp, port, path, arm):
        self.exe, self.new, self.tmp, self.port, self.path, self.arm = exe, new, tmp, port, path, arm
        self.told, self.wrong, self.steps = {}, [], 0

    def ask(self, method, path, secs=20):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=secs)
        try:
            c.request(method, path)
            r = c.getresponse()
            return r.status, r.read().decode()
        finally:
            c.close()

    def post(self, op):
        try:
            self.told[op] = self.ask("POST", self.path + "/" + op)
        except TimeoutError:
            self.told[op] = (0, "")
            self.wrong.append("%s waits for ever" % op)
        except (OSError, http.client.HTTPException):
            self.told[op] = (0, "")

    def until(self, method, path, secs=8):
        end = time.time() + secs
        while True:
            try:
                r = self.ask(method, path)
            except (OSError, http.client.HTTPException) as e:
                r = (0, repr(e))
            if r[0] == 200 or time.time() > end or self.p.poll() is not None:
                return r
            time.sleep(0.005)

    def check(self, what, text):
        """The state as one of these programs says it, against what the clients were told."""
        try:
            count, big, ops, ps, others = json.loads(text.split("\n")[0])
        except ValueError:
            self.wrong.append("%s: %s" % (what, text[:300]))
            return
        ops = [x.split(":") for x in ops.split()]
        names = [x[0] for x in ops]
        for x in set(names):
            if names.count(x) > 1:
                self.wrong.append("%s: %s is there %d times, and was answered %s" % (what, x, names.count(x), self.told.get(x)))
        if self.path != "/raw":
            if [int(x[1]) for x in ops] != list(range(1, len(ops) + 1)) or int(count) != len(ops) or sorted(ps.split()) != sorted(names):
                self.wrong.append("%s: only a part of something: count %s, %s, %s" % (what, count, ops, ps))
            if self.path == "/big" and int(big) != 12 * len(ops):
                self.wrong.append("%s: %s long values for %d rows" % (what, big, len(ops)))
        for op, (status, body) in self.told.items():
            if status == 200 and op not in names:
                self.wrong.append("%s: %s was answered 200 and is lost" % (what, op))
            if status == 200 and self.path == "/two" and op not in others.split():
                self.wrong.append("%s: %s was answered 200 and the second database has nothing" % (what, op))
            if status == 503 and op in names:
                self.wrong.append("%s: %s was answered 503 and is there" % (what, op))
            if status == 200 and self.path != "/raw" and op in names and body != dict(map(tuple, ops))[op]:
                self.wrong.append("%s: %s was told %s" % (what, op, body))

    def run(self):
        for f in os.listdir(self.new):
            shutil.copyfile(os.path.join(self.new, f), os.path.join(self.tmp, f))
        env = dict(os.environ, LYCHEE_HOST="127.0.0.1")
        with open(os.path.join(self.tmp, "log"), "w+", encoding="utf-8", errors="replace") as log:
            self.p = subprocess.Popen([self.exe, str(self.port)], cwd=self.tmp, env=env, stdout=log, stderr=log)
            try:
                self.until("GET", "/state")
                for i in range(6):
                    self.post("w%d" % i)
                group = self.path not in ("/slow", "/parts")
                many = 1 if self.path in ("/two", "/raw") else 4
                # /two runs alone, so there is no commit of a group that it could begin with.
                on = 1 if group and many == 4 else 2
                self.until("GET", "/arm/%d/%d/%d/%d/%d/%d" % ((on,) + tuple(self.arm) + (many,)))
                ts = [threading.Thread(target=self.post, args=("g%d" % i,)) for i in range(4)]
                [t.start() for t in ts]
                [t.join() for t in ts]
                self.group = [self.told["g%d" % i][0] for i in range(4)]
                killed = self.arm[0] in (6, 7) or self.arm[2] in (6, 7)
                time.sleep(0.02 if killed else 0)
                self.steps = -1
                if self.p.poll() is None:
                    r = self.until("GET", "/off")
                    if r[0] == 200:
                        self.steps = int(r[1])
                    r = self.until("POST", self.path + "/after")
                    self.told["after"] = r
                    if r[0] != 200:
                        self.wrong.append("the site does not come back: %s" % (r,))
                    r = self.until("GET", "/state")
                    self.check("in memory", r[1])
                    live = r[1].strip()
                elif not killed:
                    self.wrong.append("the program ended with %s" % self.p.returncode)
                    live = None
                else:
                    live = None
            finally:
                self.p.kill()
                self.p.wait()
            log.seek(0)
            self.said = log.read()
        r = subprocess.run([self.exe, "state"], cwd=self.tmp, env=env, capture_output=True, text=True)
        self.check("after a restart", r.stdout + r.stderr)
        if "DAMAGED" in r.stdout or r.returncode != 0:
            self.wrong.append("after a restart: " + (r.stdout[-300:] + r.stderr[-300:]))
        if live is not None and r.stdout.split("\n")[0].strip() != live:
            self.wrong.append("memory and disk differ: %s, %s" % (live[-200:], r.stdout[-200:]))
        self.ends = re.findall(r"^end (\d)", self.said, re.M)
        return self


ODD = ["none", "close", "close-other", "commit", "rollback", "stray-rollback", "stray-commit", "leaves-open", "open-again",
       "open-third", "open-read", "index", "snapshot", "snapshot-write", "compact", "check", "handed", "done"]


class Odd(Case):
    """Nothing fails: one request of a group, at each place in it, does something of its own with the database."""

    def run(self):
        kind, at = self.arm
        for f in os.listdir(self.new):
            shutil.copyfile(os.path.join(self.new, f), os.path.join(self.tmp, f))
        env = dict(os.environ, LYCHEE_HOST="127.0.0.1")
        self.path = "/odd/none"
        with open(os.path.join(self.tmp, "log"), "w+", encoding="utf-8", errors="replace") as log:
            self.p = subprocess.Popen([self.exe, str(self.port)], cwd=self.tmp, env=env, stdout=log, stderr=log)
            try:
                self.until("GET", "/state")
                for i in range(6):
                    self.post("w%d" % i)
                self.until("GET", "/arm/1/0/0/0/0/4")

                def one(i):
                    time.sleep(0.03 * i)
                    c = self
                    if i == at:
                        c = Case(self.exe, self.new, self.tmp, self.port, "/odd/" + kind, self.arm)
                        c.told, c.wrong = self.told, self.wrong
                    c.post("g%d" % i)
                ts = [threading.Thread(target=one, args=(i,)) for i in range(4)]
                [t.start() for t in ts]
                [t.join() for t in ts]
                for i in range(3):
                    self.post("after%d" % i)
                self.p2 = self.p.poll()
            finally:
                self.p.kill()
                self.p.wait()
            log.seek(0)
            self.said = log.read()
        self.group = [self.told["g%d" % i][0] for i in range(4)]
        words = self.told["g%d" % at][1]
        closes = "close" in kind and "other" not in kind
        fails = closes or kind.endswith("leaves-open")
        for op, (status, body) in self.told.items():
            if status == 200:
                self.told[op] = (200, body.split(" ")[0])
                if body.split(" ", 1)[1] != "1":
                    self.wrong.append("%s: %s" % (op, body))
            elif not (fails and op == "g%d" % at) and not (closes and op >= "g%d" % at) and not (closes and op.startswith("after")):
                self.wrong.append("%s was answered %d %s" % (op, status, body[:200]))
        r = subprocess.run([self.exe, "state"], cwd=self.tmp, env=env, capture_output=True, text=True)
        self.check("after a restart", r.stdout + r.stderr)
        if "DAMAGED" in r.stdout or r.returncode != 0:
            self.wrong.append("after a restart: " + (r.stdout[-300:] + r.stderr[-300:]))
        self.ends = re.findall(r"^end (\d)", self.said, re.M)
        return self


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shape", choices=sorted(SHAPES), action="append")
    ap.add_argument("--mode", type=int, action="append")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--std", default=os.path.join(ROOT, "std"))
    ap.add_argument("--plant", choices=sorted(PLANTS))
    ap.add_argument("--pairs", type=int, default=0, help="instead: so many cases for each shape with two errors at random steps")
    ap.add_argument("--odd", action="store_true", help="instead: a request of a group closes the database, compacts it, and so on")
    ap.add_argument("--most", type=int, default=2000)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--every", type=int, default=1, help="only each so many-th step")
    a = ap.parse_args()
    top = tempfile.mkdtemp()
    total = bad = 0
    ports = []
    for i in range(a.jobs):
        ports.append(free_port(ports[-1] + 1 if ports else 10000 + os.getpid() % 2000 * 8))
    try:
        for shape in a.shape or SHAPES:
            limits, path = SHAPES[shape]
            exes = {}
            for traps in (False, True):
                std = os.path.join(top, "std-%s-%d" % (shape, traps))
                patched(a.std, std, limits, a.plant, traps)
                src = os.path.join(top, "site.lych")
                open(src, "w", newline="\n").write(SITE)
                exes[traps] = os.path.join(top, "site-%s-%d%s" % (shape, traps, EXE))
                subprocess.run([LYCHEE, "build", src, "-o", exes[traps]], env=dict(os.environ, LYCHEE_STD=std), check=True, stdout=subprocess.DEVNULL)
            new = os.path.join(top, "new-" + shape)
            os.mkdir(new)
            subprocess.run([exes[False], "new"], cwd=new, check=True)
            free, lock = list(ports), threading.Lock()

            def case(arm):
                with lock:
                    port = free.pop()
                tmp = tempfile.mkdtemp(dir=top)
                try:
                    return Case(exes[8 in (arm[0], arm[2])], new, tmp, port, path, arm).run()
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
                    with lock:
                        free.append(port)

            def report(mode, done):
                nonlocal total, bad
                ends, codes = {}, {}
                for c in done:
                    for e in c.ends:
                        ends[e] = ends.get(e, 0) + 1
                    for s in c.group:
                        codes[s] = codes.get(s, 0) + 1
                wrong = [c for c in done if c.wrong]
                total += len(done)
                bad += len(wrong)
                print("%-18s mode %s: %4d cases, %d wrong; answers %s, ends %s" % (shape, mode, len(done), len(wrong), sorted(codes.items()), sorted(ends.items())))
                for c in wrong[:3]:
                    print("    %s: %s" % (c.arm, "; ".join(c.wrong[:3])[:600]))
                    print("      server: " + c.said[-700:].replace("\n", " | "))
                sys.stdout.flush()

            if a.odd:
                def odd(arm):
                    with lock:
                        port = free.pop()
                    tmp = tempfile.mkdtemp(dir=top)
                    try:
                        return Odd(exes[False], new, tmp, port, path, arm).run()
                    finally:
                        shutil.rmtree(tmp, ignore_errors=True)
                        with lock:
                            free.append(port)
                with ThreadPoolExecutor(a.jobs) as pool:
                    for k in ODD:
                        for kind in (k, "after-" + k):
                            report(kind, list(pool.map(odd, [(kind, at) for at in range(4)])))
                break

            with ThreadPoolExecutor(a.jobs) as pool:
                if a.pairs:
                    rnd = random.Random(a.first)
                    arms = []
                    for _ in range(a.pairs):
                        # Runtime errors and errors of the system are counted apart, so both are of one kind.
                        one = rnd.randrange(1, 40)
                        arms.append((rnd.choice([1, 2, 3, 4, 5]), one, rnd.choice([1, 2, 3, 4, 5, 6, 7]), one + rnd.randrange(1, 40)))
                    report("pairs", list(pool.map(case, arms)))
                    arms = []
                    for _ in range(a.pairs):
                        one = rnd.randrange(1, 300)
                        arms.append((8, one, 8, one + rnd.randrange(1, 300)))
                    report("8 + 8", list(pool.map(case, arms)))
                    continue
                for mode in a.mode or range(1, 9):
                    done, n = [], 1
                    while n < a.most:
                        part = list(pool.map(case, [(mode, n + k * a.every, 0, 0) for k in range(12)]))
                        done += part
                        n += 12 * a.every
                        # Until one had fewer steps than that.
                        if any(0 <= c.steps < c.arm[1] for c in part):
                            break
                    report(mode, done)
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print("%d cases, %d wrong" % (total, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
