"""std/db after a program was killed, a sync failed and the power went, several times in a row.

    python tests/tools/db_storm.py [--chains 100] [--first 1] [--threads 0] [--no-fails] [--break NAME]

What a program reads is what the system shows, and the disk may not have it yet: after a program that was
killed the system still writes it, and after a sync that failed it never does, but takes it for written and says at
the next sync that all is well, as Linux does. A database that is opened then must not build on that.

A chain is a row of programs on the same files, each with the std/ and the model of the disk of db_power.py. Each
one goes on from what it finds and makes about 20 commits, and to most of them one of these happens:
  - it is killed at some call of the system, often in the middle of opening
  - one or two syncs fail, often those of opening; the program goes on, and opens the database again when it is over
  - the power goes at some moment of its run: the next one starts with what the disk has then
At several moments of each run the files that a power failure would leave are checked too. A commit that has
returned has to be there and one that was refused must not; one that was under way may be there, whole, or not.
--break takes one of the protections out, to see that this finds it.
"""
import argparse
import glob
import os
import random
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db_power
from db_power import EXE, File

COMMON = '''import "std/db"

fn again(path str) !Db {
	for _ in 0..9 {
		return db_open(path) catch e { continue }
	}
	return db_open(path)?
}

fn change(db Db, n int) ! {
	db_put(db, "n", str(n))?
	for k in 0..(n * 7) % 5 + 1 { db_put(db, "k${n}-${k}", repeat("${n};", (n * 131) % 2500))? }
	if n > 12 { for k in 0..5 { db_delete(db, "k${n - 12}-${k}")? } }
	if n % 9 == 4 { db_put(db, "big", repeat("${n}.", 150000 - n % 2 * 100000))? }
	if n % 9 == 5 { db_delete(db, "big")? }
}
'''

ONE = COMMON + '''
fn one(db Db, n int) bool {
	return db_transaction(db, () => {
		change(db, n)?
		return true
	}) or false
}

fn main() ! {
	path := args()[0]
	db := again(path)?
	n := parse_int(db_get(db, "n") or "0")?
	println("START ${n}")
	flush()
	stop := n + 20
	while n < stop {
		db_begun(n + 1)
		ok := one(db, n + 1)
		if ok { db_mark(n + 1) } else { db_refused(n + 1) }
		if ok && !db_over(db) && n % 18 == 15 { db_compact(db) catch e { } }
		if db_over(db) || n % 7 == 6 {
			if !db_over(db) {
				if n % 2 == 0 { db_close(db) } else { db_leave(db) }
			}
			db = again(path)?
		}
		now := parse_int(db_get(db, "n") or "0")?
		if now != n + int(ok) {
			println("after ${n} a commit said ${ok}, and then there was ${now}")
			exit(1)
		}
		n = now
	}
}
'''

MANY = COMMON + '''
fn work(db Db) {
	for _ in 0..6 {
		if db_over(db) { return }
		mine := [0]
		ok := db_transaction(db, () => {
			n := parse_int(db_get(db, "n") or "0")? + 1
			mine[0] = n
			db_begun(n)
			change(db, n)?
			return true
		}) or false
		if ok { db_mark(mine[0]) } else { db_refused(mine[0]) }
		if db_over(db) { return }
		db_snapshot(db, () => { return len(db_scan(db, "", "", 0)) }) catch e { 0 }
	}
}

fn main() ! {
	path := args()[0]
	for round in 0..3 {
		db := again(path)?
		if round == 0 {
			println("START ${db_get(db, "n") or "0"}")
			flush()
		}
		ts := make([]int, 0)
		for _ in 0..parse_int(args()[1])? { append(ts, spawn(work, db)) }
		for t in ts { wait(t) }
		if !db_over(db) {
			if round % 2 == 0 { db_close(db) } else { db_leave(db) }
		}
	}
}
'''

# Protections, as (file, text, what is left without it).
BREAKS = {
    # The first page is written anew before a new log begins.
    "epoch": ("db_log", "			if !__os_pwrite(db.fd, b, 4096, 0) || !__os_sync(db.fd) { fail \"db: cannot write ${db.path}\" }\n", ""),
    # The records are on the disk before they are copied; and they are written anew for that, not only synced.
    "sure": ("db_log", "if ours && __db_replay(db, epoch == -1, true)? {", "if ours {"),
    "sure-anew": ("db_log", "if sure && !__os_pwrite(db.wal, b, m * 4104, off + 32 + done * 4104) {", "if false {"),
    # The cut that takes a refused commit out of the log is synced.
    "refuse": ("db_log", "	if db.open && !__os_sync(db.wal) { __db_shut(db) }\n", ""),
    # A commit that is in the log stands, also when the main file cannot be written.
    "stands": ("db_log", "		__db_checkpoint(db) catch e { }\n", "		__db_checkpoint(db)?\n"),
    # The main file is on the disk before the log begins again.
    "main": ("db_log", "fn __db_next_epoch(db Db) ! {\n	if !__os_sync(db.fd) {", "fn __db_next_epoch(db Db) ! {\n	if false {"),
    "closed": ("db_log", "	if !db.open { fail \"db: ${db.path} is closed\" }\n", ""),
    "names": ("db_log", "may have been killed before that.\n	__os_sync_dir(db.path)\n", "may have been killed before that.\n	if size == 0 { __os_sync_dir(db.path) }\n"),
}


KINDS = {1: "write", 2: "sync", 3: "length", 4: "open", 5: "delete", 6: "RETURNED", 7: "sync names", 8: "sync data", 9: "SYNC FAILS", 10: "begins", 11: "REFUSED"}


class Disk:
    """What the system shows and what the disk has, from the trace of the calls."""

    def __init__(self, rnd):
        self.rnd = rnd
        # name -> file; names whose making or deleting may not be on the disk yet.
        self.names, self.handles, self.unsure = {}, {}, {}
        # The last commit that has returned, and the last that has begun and was not refused.
        self.done, self.begun, self.last = 0, 0, 0

    def feed(self, op):
        kind, h, off, data = op
        if kind == 1:
            self.handles[h].write(off, data)
        elif kind == 2:
            self.handles[h].sync()
        elif kind == 8:
            self.handles[h].sync_data()
        elif kind == 9:
            self.handles[h].fail(self.rnd)
        elif kind == 3:
            self.handles[h].write(off, None)
        elif kind == 4:
            name = data.decode()
            if name not in self.names:
                self.unsure.setdefault(name, []).append(None)
                self.names[name] = File()
            self.handles[h] = self.names[name]
        elif kind == 5:
            name = data.decode()
            if name in self.names:
                self.unsure.setdefault(name, []).append(self.names.pop(name))
        elif kind == 7:
            self.unsure.clear()
        elif kind == 6:
            self.done, self.begun = max(self.done, off), max(self.begun, off)
        elif kind == 10:
            self.begun = off
        elif kind == 11:
            # When the sync that makes sure of it has failed as well, nobody can know.
            if self.begun == off and self.last != 9:
                self.begun = off - 1
        self.last = kind

    def power(self):
        """The files after a power failure now."""
        out = {}
        for name in ("p.db", "p.db-wal"):
            f = self.rnd.choice([self.names.get(name)] + self.unsure.get(name, []))
            out[name] = None if f is None else f.image(self.rnd)
        # Without a name the database is not there, and a commit cannot have been promised then.
        return out

    def right(self, n):
        return self.done <= n <= max(self.begun, self.done)


def put(tmp, name, files):
    for f, data in files.items():
        path = os.path.join(tmp, name + f[1:])
        if data is None:
            if os.path.exists(path):
                os.remove(path)
        else:
            open(path, "wb").write(data)


def chain(tmp, seed, a):
    rnd = random.Random(seed)
    disk, story, moments = Disk(rnd), [], 0
    for f in glob.glob(os.path.join(tmp, "p.db*")):
        os.remove(f)
    checks = []
    for stage in range(rnd.randrange(3, 7)):
        env = dict(os.environ, DB_TRACE="trace")
        what = rnd.choice(["killed", "well"] if a.no_fails else ["killed", "fails", "fails", "killed", "both", "well"])
        if what in ("killed", "both"):
            # The calls of opening are the first ones.
            env["DB_DIE"] = str(rnd.choice([rnd.randrange(1, 12), rnd.randrange(1, 40), rnd.randrange(1, 400)]))
        if what in ("fails", "both"):
            k = rnd.choice([rnd.randrange(1, 6), rnd.randrange(1, 40)])
            if what == "fails" and rnd.random() < 0.3:
                env["DB_THEN"] = str(rnd.randrange(1, 5))
            env["DB_FAIL"] = ",".join(str(k + i) for i in range(rnd.choice([1, 1, 2, 3])))
        trace = os.path.join(tmp, "trace")
        if os.path.exists(trace):
            os.remove(trace)
        r = subprocess.run([os.path.join(tmp, "writer" + EXE), "p.db", str(a.threads)], cwd=tmp, env=env, capture_output=True, text=True, timeout=120)
        out = r.stdout.strip()
        story.append("%s %s/%s%s" % (what, env.get("DB_DIE", "-"), env.get("DB_FAIL", "-"), " then killed " + env["DB_THEN"] if "DB_THEN" in env else ""))
        # A thread that comes to a database which another one has just closed ends the program.
        if r.returncode not in (0, 7) and not (a.threads and "database used after db_close" in r.stderr):
            return "the program: %s %s" % (out[-200:], r.stderr.strip()[-300:]), story, moments
        if out.startswith("START"):
            n = int(out.split()[1])
            if not disk.right(n):
                return "it began with %d; %d had returned, %d begun" % (n, disk.done, disk.begun), story, moments
        ops = db_power.read_trace(trace) if os.path.exists(trace) else []
        at = {rnd.randrange(len(ops) + 1) for _ in range(4)} | {rnd.randrange(min(len(ops), 25) + 1) for _ in range(2)}
        goes = rnd.random() < 0.4
        end = rnd.choice([rnd.randrange(len(ops) + 1), rnd.randrange(min(len(ops), 30) + 1)]) if goes else len(ops)
        for i in range(end + 1):
            if i in at:
                checks.append((disk.power(), disk.done, max(disk.begun, disk.done), "%s, then the power at %d of %d" % (story[-1], i, len(ops))))
            if i < end:
                if a.verbose:
                    kind, h, off, data = ops[i]
                    print("  %d.%d %s %s %d +%d" % (stage, i, KINDS[kind], next((n[1:] for n, f in disk.names.items() if f is disk.handles.get(h)), ""), off, len(data)))
                disk.feed(ops[i])
        if goes:
            story.append("power at %d of %d" % (end, len(ops)))
            files = disk.power()
            put(tmp, "p", files)
            done, begun = disk.done, max(disk.begun, disk.done)
            disk = Disk(rnd)
            disk.done, disk.begun = done, begun
            for name, data in files.items():
                if data is not None:
                    f = disk.names[name] = File()
                    f.sure, f.shown = data, bytearray(data)
    checker = subprocess.Popen([os.path.join(tmp, "checker" + EXE)], cwd=tmp, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    wrong = ""
    for files, done, begun, when in checks:
        moments += 1
        put(tmp, "s", files)
        checker.stdin.write("s.db\n")
        checker.stdin.flush()
        said = checker.stdout.readline().strip()
        if not said:
            said = "nothing; the checker ended with %s" % checker.wait()
        if not said.isdigit() or not done <= int(said) <= begun:
            wrong = "%s: %d had returned, %d begun, found: %s" % (when, done, begun, said[:200])
            break
    checker.stdin.close()
    checker.stdout.read()
    checker.wait()
    return wrong, story, moments


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", type=int, default=100)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--threads", type=int, default=0, help="so many threads write in each program")
    ap.add_argument("--no-fails", action="store_true", help="every sync works: only kills and power failures")
    ap.add_argument("--verbose", action="store_true", help="every call of every program")
    ap.add_argument("--break", dest="broken", choices=sorted(BREAKS))
    a = ap.parse_args()
    tmp = tempfile.mkdtemp()
    bad = moments = 0
    try:
        db_power.build(tmp, a.threads, MANY if a.threads else ONE, BREAKS[a.broken] if a.broken else None)
        for seed in range(a.first, a.first + a.chains):
            wrong, story, n = chain(tmp, seed, a)
            moments += n
            if wrong:
                bad += 1
                print("chain %d: %s | %s" % (seed, wrong, "; ".join(story)))
                sys.stdout.flush()
                if a.broken:
                    break
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d chains, %d more moments, %d wrong" % (a.chains, moments, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
