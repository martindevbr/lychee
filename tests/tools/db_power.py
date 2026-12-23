"""What std/db finds after a power failure, simulated.

Killing a program loses nothing that it wrote; a power failure loses, of everything written
since the last sync, any part. This script builds a database program with a copy of std/ whose
file functions also write down each call, runs it once, and then, for many moments of that
run, makes the files a disk could have at that moment: what was synced is there, and of the
later writes each 512-byte sector may be there or not, and the names of new or deleted files
too. Each time std/db as it is has to open the files and find every transaction that had been
committed, and the one under way whole or not at all. Run from the repository root:

    python tests/tools/db_power.py [--moments 400] [--seed 1] [--keep]

Needs target/release/lychee. Exit status 1 when a state is wrong.
"""
import argparse
import glob
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + EXE)

# Transactions of several sizes, a log that starts again many times, and closing and opening
# in between. Every ninth transaction writes a long value, which the next one deletes: much of the
# file is free then, and it shrinks, alone or, after a few more transactions, by db_compact. Most transactions are larger than the
# memory they may use, 3 pages here. The mark says that a commit has returned.
WRITER = '''import "std/db"

fn main() ! {
	path := args()[0]
	n := 0
	for round in 0..6 {
		db := db_open(path)?
		for i in 0..9 {
			n += 1
			db_begin(db)
			db_put(db, "n", str(n))?
			for k in 0..(n * 7) % 5 + 1 { db_put(db, "k${n}-${k}", repeat("${n};", (n * 131) % 2500))? }
			if n > 12 { for k in 0..5 { db_delete(db, "k${n - 12}-${k}")? } }
			if n % 9 == 4 { db_put(db, "big", repeat("${n}.", 150000 - n % 2 * 100000))? }
			if n % 9 == 5 { db_delete(db, "big")? }
			db_commit(db)?
			if __os_mark(n) { }
			if n % 18 == 15 { db_compact(db)? }
		}
		if round % 2 == 0 { db_close(db) } else { __os_leave(db.fd, db.wal) }
	}
}
'''

# The same transactions, written by several threads while others read (--threads). A commit may have
# been made whose mark is not there yet, at most one for each thread.
WRITER_THREADS = '''import "std/db"

struct Job {
	db Db
	upto int
	reads bool
}

fn write(db Db, upto int) !int {
	db_begin(db)
	n := parse_int(db_get(db, "n") or "0")? + 1
	if n > upto {
		db_rollback(db)
		return 0
	}
	db_put(db, "n", str(n))?
	for k in 0..(n * 7) % 5 + 1 { db_put(db, "k${n}-${k}", repeat("${n};", (n * 131) % 2500))? }
	if n > 12 { for k in 0..5 { db_delete(db, "k${n - 12}-${k}")? } }
	if n % 9 == 4 { db_put(db, "big", repeat("${n}.", 150000 - n % 2 * 100000))? }
	if n % 9 == 5 { db_delete(db, "big")? }
	db_commit(db)?
	if __os_mark(n) { }
	if n % 18 == 15 { db_compact(db)? }
	return n
}

fn work_all(j Job) ! {
	if !j.reads {
		while write(j.db, j.upto)? != 0 { }
		return
	}
	while true {
		n := db_snapshot(j.db, () => {
			n := parse_int(db_get(j.db, "n") or "0")?
			for k in 0..(n * 7) % 5 + 1 {
				if n > 0 && db_get(j.db, "k${n}-${k}") != repeat("${n};", (n * 131) % 2500) { fail "state ${n} is not whole" }
			}
			return n
		})?
		if n >= j.upto { break }
	}
}

fn work(j Job) {
	work_all(j) catch e {
		println(e)
		exit(1)
	}
}

fn main() ! {
	path := args()[0]
	threads := parse_int(args()[1])?
	for round in 0..6 {
		db := db_open(path)?
		ts := make([]int, 0)
		for i in 0..threads * 2 { append(ts, spawn(work, Job{db: db, upto: round * 9 + 9, reads: i % 2 == 1})) }
		for t in ts { wait(t) }
		if round % 2 == 0 { db_close(db) } else { __os_leave(db.fd, db.wal) }
	}
}
'''

CHECKER = '''import "std/db"

fn check(path str, moment int) !str {
	db := db_open(path)?
	n := parse_int(db_get(db, "n") or "0")?
	keys := 0
	for m in max(n - 11, 1)..n + 1 {
		for k in 0..(m * 7) % 5 + 1 {
			if db_get(db, "k${m}-${k}") != repeat("${m};", (m * 131) % 2500) { fail "n=${n}: k${m}-${k} is wrong" }
			keys += 1
		}
	}
	found := len(db_scan(db, "", "", 0))
	if n > 0 { found -= 1 }
	if n % 9 == 4 {
		found -= 1
		if db_get(db, "big") != repeat("${n}.", 150000 - n % 2 * 100000) { fail "n=${n}: the long value is wrong" }
	}
	if found != keys { fail "n=${n}: ${found} keys, not ${keys}" }
	// It goes on from here.
	db_put(db, "n", str(n + 1000))?
	if moment % 3 == 0 {
		db_compact(db)?
		if len(db_scan(db, "k", "l", 0)) != keys { fail "n=${n}: compacting lost keys" }
	}
	db_close(db)
	again := db_open(path)?
	if db_get(again, "n") != str(n + 1000) { fail "a write after the repair is lost" }
	db_close(again)
	return str(n)
}

fn main() {
	moment := 0
	while true {
		moment += 1
		path := read_line() or ""
		if path == "" { break }
		println(check(path, moment) catch e { "ERROR ${e}" })
		flush()
	}
}
'''

TRACE = '''
// ---- added by tests/tools/db_power.py ----
global __tr int
fn __note_op(kind int, h int, off int, p int, n int) {
	if __tr == 0 {
		name := env("DB_TRACE") or "trace"
		__tr = __os_open(name, 2)
	}
	// Threads write their lines one after the other.
	lock := __proc_block() + 3000
	__os_lock(lock)
	head := make([]int, 4)
	head[0] = kind
	head[1] = h
	head[2] = off
	head[3] = n
	__os_put(__tr, __buf(__addr(head)), 32)
	if n > 0 { __os_put(__tr, p, n) }
	__os_unlock(lock)
}
fn __os_mark(n int) bool {
	__note_op(6, 0, n, 0, 0)
	return true
}
fn __os_begin(n int) bool {
	__note_op(10, 0, n, 0, 0)
	return true
}
fn __os_refused(n int) bool {
	__note_op(11, 0, n, 0, 0)
	return true
}
// Counts the calls and the syncs, and is true for a sync that has to fail. The program is killed at call DB_DIE.
fn __bad_sync() bool {
	at := __proc_block() + 3008
	n := __ld(at) + 1
	__st(at, n)
	for x in split(env("DB_FAIL") or "", ",") {
		if x == str(n) {
			// DB_THEN: the program is killed so many calls after that.
			if t := env("DB_THEN") { __st(at + 16, __ld(at + 8) + (parse_int(t) or 0)) }
			return true
		}
	}
	return false
}
fn __die() {
	at := __proc_block() + 3016
	n := __ld(at) + 1
	__st(at, n)
	if env("DB_DIE") == str(n) || n == __ld(at + 8) { __os_exit(7) }
}
// The files of a program that ended without db_close.
fn __os_leave(a int, b int) {
	__os_close(a)
	__os_close(b)
}
fn __os_pwrite(h int, p int, n int, off int) bool {
	__die()
	__note_op(1, h, off, p, n)
	return __os_pwrite0(h, p, n, off)
}
fn __os_sync(h int) bool {
	__die()
	if __bad_sync() {
		__note_op(9, h, 0, 0, 0)
		return false
	}
	ok := __os_sync0(h)
	__note_op(2, h, 0, 0, 0)
	return ok
}
fn __os_sync_data(h int) bool {
	__die()
	if __bad_sync() {
		__note_op(9, h, 0, 0, 0)
		return false
	}
	ok := __os_sync_data0(h)
	__note_op(8, h, 0, 0, 0)
	return ok
}
fn __os_truncate(h int, size int) bool {
	__die()
	__note_op(3, h, size, 0, 0)
	return __os_truncate0(h, size)
}
fn __os_open_excl(path str) int {
	h := __os_open_excl0(path)
	__note_op(4, h, 0, __buf(__addr(path)), len(path))
	return h
}
fn __os_delete(path str) bool {
	__die()
	__note_op(5, 0, 0, __buf(__addr(path)), len(path))
	return __os_delete0(path)
}
fn __os_sync_dir(path str) {
	__os_sync_dir0(path)
	__note_op(7, 0, 0, 0, 0)
}
'''


def build(tmp, threads, writer=None, broken=None):
    """The writer with the traced std, and the checker with the real one. broken: (file, text, what is left of it)."""
    # The compiler reads std/ from the directory in LYCHEE_STD.
    lyc = os.path.join(tmp, "lyc" + EXE)
    subprocess.run([LYCHEE, "build", "compiler/lyc.lych", "-o", lyc], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    shutil.copytree(os.path.join(ROOT, "std"), os.path.join(tmp, "std"))
    if broken:
        p = os.path.join(tmp, "std", broken[0] + ".lych")
        s = open(p, encoding="utf-8").read()
        assert s.count(broken[1]) == 1, broken
        open(p, "w", encoding="utf-8", newline="\n").write(s.replace(broken[1], broken[2]))
    for osname in ("os_windows", "os_linux"):
        # The system layer is one file or several.
        found = []
        for p in sorted(glob.glob(os.path.join(tmp, "std", osname + "*.lych"))):
            s = open(p, encoding="utf-8").read()
            for f in ("pwrite", "sync", "sync_data", "truncate", "open_excl", "delete", "sync_dir"):
                s, k = re.subn(r"^fn __os_%s\(" % f, "fn __os_%s0(" % f, s, flags=re.M)
                found += [f] * k
            # Calls inside of the layer are not calls of std/db.
            s = s.replace("	__os_sync(fd)\n", "	__os_sync0(fd)\n").replace("	return __os_sync(h)\n", "	return __os_sync0(h)\n")
            if os.path.basename(p) == osname + ".lych":
                s += TRACE
            open(p, "w", encoding="utf-8", newline="\n").write(s)
        assert sorted(found) == ["delete", "open_excl", "pwrite", "sync", "sync_data", "sync_dir", "truncate"], found
    p = os.path.join(tmp, "std", "db.lych")
    s = open(p, encoding="utf-8").read()
    for name, n in (("LOG_LIMIT", 90000), ("DIRTY", 3), ("PENDING", 3)):
        s, k = re.subn(r"const __DB_%s = \d+" % name, "const __DB_%s = %d" % (name, n), s)
        assert k == 1, name
    # The memory of this machine does not count.
    assert "__os_memory() / 98304" in s
    s = s.replace("__os_memory() / 98304", "0")
    # Test functions of the traced system layer, under names a program may use.
    s += '\nfn db_mark(n int) { __os_mark(n) }\nfn db_leave(db Db) { __os_leave(db.fd, db.wal) }\nfn db_begun(n int) { __os_begin(n) }\nfn db_refused(n int) { __os_refused(n) }\nfn db_over(db Db) bool { return __ld(db.share + __DB_S_OPEN) == 0 || !db.open }\n'
    open(p, "w", encoding="utf-8", newline="\n").write(s)
    writer = (writer or (WRITER_THREADS if threads else WRITER)).replace("if __os_mark(n) { }", "db_mark(n)").replace("__os_leave(db.fd, db.wal)", "db_leave(db)")
    open(os.path.join(tmp, "writer.lych"), "w", newline="\n").write(writer)
    open(os.path.join(tmp, "checker.lych"), "w", newline="\n").write(CHECKER)
    subprocess.run([lyc, "build", "writer.lych", "-o", "writer" + EXE], cwd=tmp, env=dict(os.environ, LYCHEE_STD=os.path.join(tmp, "std")), check=True, stdout=subprocess.DEVNULL)
    subprocess.run([LYCHEE, "build", "checker.lych", "-o", "checker" + EXE], cwd=tmp, check=True, stdout=subprocess.DEVNULL)


def read_trace(path):
    data = open(path, "rb").read()
    at, ops = 0, []
    while at < len(data):
        kind, h, off, n = struct.unpack("<4q", data[at:at + 32])
        ops.append((kind, h, off, data[at + 32:at + 32 + n]))
        at += 32 + n
    return ops


class File:
    """A file: its bytes on the disk for sure, and what happened to it since the last sync."""

    def __init__(self):
        self.sure = b""
        # The same without the cuts since the last whole sync, when there were any.
        self.uncut = None
        self.later = []
        # What the system shows, and which pages of it the disk will never get by themselves.
        self.shown = bytearray()
        self.lost = set()

    def write(self, off, data):
        """data none: the length."""
        b = self.shown
        if data is None:
            del b[off:]
            b.extend(bytes(off - len(b)))
            self.later.append((off, None))
            return
        b.extend(bytes(max(off + len(data) - len(b), 0)))
        b[off:off + len(data)] = data
        pages = [p for p in range(off // 4096, (off + len(data) - 1) // 4096 + 1) if p in self.lost]
        # The system writes whole pages: with them goes what it had not written before.
        for p in pages:
            self.lost.discard(p)
            self.later.append((p * 4096, bytes(b[p * 4096:p * 4096 + 4096])))
        self.later.append((off, data))

    def fail(self, rnd):
        """A sync that failed: a part is on the disk, the rest is taken for written."""
        for off, data in self.later:
            if data is not None:
                self.lost.update(range(off // 4096, (off + len(data) - 1) // 4096 + 1))
        self.sure = self.image(rnd)
        self.uncut = None
        self.later = []

    def sync(self):
        self.sure = self.image(None)
        self.uncut = None
        self.later = []

    def sync_data(self):
        """fdatasync: what was written is there, and the file is as long as that needs. A cut before
        it may still be lost: stricter than ext4, but the standard does not promise more."""
        cuts = any(data is None and off < len(self.sure) for off, data in self.later)
        if cuts or self.uncut is not None:
            b = bytearray(self.sure if self.uncut is None else self.uncut)
            for off, data in self.later:
                if data is not None:
                    b.extend(bytes(max(off + len(data) - len(b), 0)))
                    b[off:off + len(data)] = data
            self.uncut = bytes(b)
        self.sure = self.image(None)
        self.later = []

    def image(self, rnd):
        """The bytes with all later writes, or with those that chance let through."""
        b = bytearray(self.sure)
        if rnd is not None and self.uncut is not None and rnd.random() < 0.5:
            b = bytearray(self.uncut)
        lose = 0 if rnd is None else rnd.choice([0, 0.1, 0.5, 0.9, 1])
        for off, data in self.later:
            if data is None:
                if rnd is None or rnd.random() >= lose:
                    del b[off:]
                    b.extend(bytes(off - len(b)))
                continue
            if len(b) < off + len(data) and (rnd is None or rnd.random() >= lose):
                b.extend(bytes(off + len(data) - len(b)))
            for i in range(0, len(data), 512):
                piece = data[i:i + 512]
                if off + i + len(piece) <= len(b) and (rnd is None or rnd.random() >= lose):
                    b[off + i:off + i + len(piece)] = piece
        return bytes(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--moments", type=int, default=400)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--threads", type=int, default=0, help="so many threads write, and as many read")
    ap.add_argument("--keep", action="store_true", help="keeps the directory of a wrong state")
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    tmp = tempfile.mkdtemp()
    build(tmp, a.threads)
    subprocess.run([os.path.join(tmp, "writer" + EXE), "p.db", str(a.threads)], cwd=tmp, check=True, env=dict(os.environ, DB_TRACE="trace"))
    ops = read_trace(os.path.join(tmp, "trace"))
    commits = [i for i, o in enumerate(ops) if o[0] == 6]
    logs = sum(1 for o in ops if o[0] == 3)
    # Moments near the ends of a log and the opening of the files are the hard ones.
    hard = [i for i, o in enumerate(ops) if o[0] in (3, 4, 5, 7)]
    moments = sorted([rnd.randrange(len(ops) + 1) for _ in range(a.moments // 2)] + [min(max(rnd.choice(hard) + rnd.randrange(-6, 7), 0), len(ops)) for _ in range(a.moments - a.moments // 2)])
    def start():
        return subprocess.Popen([os.path.join(tmp, "checker" + EXE)], cwd=tmp, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    checker = start()
    # name -> file; names whose making or deleting may not be on the disk yet.
    names, handles, unsure, done, wrong, at = {}, {}, {}, 0, 0, 0
    for turn, moment in enumerate(moments):
        while at < moment:
            kind, h, off, data = ops[at]
            at += 1
            if kind == 1:
                handles[h].write(off, data)
            elif kind == 2:
                handles[h].sync()
            elif kind == 8:
                handles[h].sync_data()
            elif kind == 3:
                handles[h].write(off, None)
            elif kind == 4:
                name = data.decode()
                if name not in names:
                    unsure.setdefault(name, []).append(names.get(name))
                    names[name] = File()
                handles[h] = names[name]
            elif kind == 5:
                name = data.decode()
                if name in names:
                    unsure.setdefault(name, []).append(names.pop(name))
            elif kind == 6:
                done = max(done, off)
            else:
                unsure.clear()
        for name in ("p.db", "p.db-wal"):
            states = [names.get(name)] + unsure.get(name, [])
            # Windows and the usual file systems of Linux keep the order of names and syncs,
            # but a deleted log may be there again.
            f = states[0] if name == "p.db" else rnd.choice(states)
            path = os.path.join(tmp, "s" + name[1:])
            if f is None:
                if os.path.exists(path):
                    os.remove(path)
            else:
                with open(path, "wb") as out:
                    out.write(f.image(rnd))
        if a.keep:
            for name in ("s.db", "s.db-wal"):
                if os.path.exists(os.path.join(tmp, name)):
                    shutil.copyfile(os.path.join(tmp, name), os.path.join(tmp, "last-" + name))
        checker.stdin.write("s.db\n")
        checker.stdin.flush()
        said = checker.stdout.readline().strip()
        if said not in [str(done + i) for i in range(max(a.threads, 1) + 1)]:
            wrong += 1
            print("moment %d of %d, %d commits done: %s" % (moment, len(ops), done, said))
            # A database that did not open well is still open there.
            checker.stdin.close()
            checker.wait()
            if a.keep:
                break
            checker = start()
    checker.stdin.close()
    checker.wait()
    if a.keep and wrong:
        print("the files are last-s.db and last-s.db-wal in " + tmp)
    else:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d moments of a run with %d commits and %d logs, %d wrong" % (len(moments), len(commits), logs, wrong))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
