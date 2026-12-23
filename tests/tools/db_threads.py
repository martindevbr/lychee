"""Several threads on one std/db, compared with a model under many random schedules.

    python tests/tools/db_threads.py [--seeds 20] [--first 1] [--commits 400] [--threads 6] [--break NAME]
    python tests/tools/db_threads.py --join [--break NAME]

Transaction number k writes changes that only k decides, whichever thread it falls to, and k itself
under the key "n". So a reader that finds n = k in one state of the database knows everything
else that has to be there. Each thread keeps a map of its own, brings it to k and compares: all
keys, all rows and what the index finds. Between them there are rolled back transactions,
runtime errors in the middle of one, threads that end inside one, copies of the Db sent through
channels, compactions, and closing and opening.

It runs on a copy of std/ whose limits are tiny (as db_model.py), and which stops for random
moments between the steps that threads could disturb: before and after each page read or written,
each word shared. --break takes one of these protections out, to see that the test finds it.
--join leaves nothing to chance: one thread commits and another uses its copy of the Db for the first time.
At the first of those moments one of them is held until the other is through or waits for it, then
in another run at the second, and so on, for both.
Needs target/release/lychee.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db_model

EXE, LYCHEE, ROOT = db_model.EXE, db_model.LYCHEE, db_model.ROOT

LIMITS = {
    "db": {"__DB_FRAMES": 12, "__DB_NODES": 6, "__DB_LOG_LIMIT": 90000, "__DB_DIRTY": 8, "__DB_PENDING": 20},
    "db_share": {"__DB_FRAMES_COPY": 9, "__DB_RING": 60, "__DB_ASIDE": 14, "__DB_SLOTS": 3},
}

HELP = '''
// ---- added by tests/tools/db_threads.py ----
global __jit_s int
// For --join: how many of those moments this thread has passed, at which it is held (0: at none).
global __jit_n int
global __jit_at int
fn db_hold_at(n int) {
	__jit_n = 0
	__jit_at = n
	__set_shared(__proc_block() + 3000, 1)
}
fn db_word(i int) int { return __get_shared(__proc_block() + 3008 + i * 8) }
fn db_set_word(i int, v int) { __set_shared(__proc_block() + 3008 + i * 8, v) }
fn db_passed() int { return __jit_n }
fn __jit_step() {
	__jit_n += 1
	if __jit_n != __jit_at { return }
	// The other thread begins, and this one goes on when it is done or has waited for a while.
	db_set_word(0, 1)
	end := time_ms() + 40
	while db_word(1) == 0 && time_ms() < end { __os_sleep(1) }
}
fn __jit() {
	if __ld(__proc_block() + 3000) != 0 {
		__jit_step()
		return
	}
	__jit_s = __wadd(__wmul(__jit_s, 6364136223846793005), 1442695040888963407 + __me)
	n := (__jit_s >> 33) & 255
	if n < 2 { __os_sleep(1) } else if n < 12 { __os_sleep(0) } else if n < 40 {
		for i in 0..n * 20 { __pause() }
	}
}

fn __db_break_call(j DbBreak) int {
	f := j.f
	f()
	return 0
}

struct DbBreak { f fn() }

// Runs f, which ends in a runtime error.
fn db_broken(f fn()) str { return __try(__db_break_call, DbBreak{f: f}) }
fn db_state(db Db) str {
	s := db.share
	return "depth ${db.depth} pins ${db.pins} seen ${db.seen} now ${__ld(s + __DB_S_NOW)} lost ${__ld(s + __DB_S_LOST)} aside ${__ld(s + __DB_S_ASIDE)} root ${db.root} of ${db.npages}, ${__ld(s + __DB_S_META)} of ${__ld(s + __DB_S_META + 8)}"
}
fn db_verify_now(db Db) str {
	db_begin(db)
	db.depth -= 1
	__db_flush(db)
	why := db_verify(db)
	db.depth += 1
	db_rollback(db)
	return why
}
'''

# Protections, as (file, text, what is left without it).
BREAKS = {
    "aside": ("db_pages", "if db.turns == 0 && __db_from_aside(db, p, a) { got = 4096 }", ""),
    "refresh": ("db_share", "__db_drop_page(db, __ld(ring + i % __DB_RING * 8))", "ring = ring"),
    "ring": ("db_share", "pos - db.pos > __DB_RING", "false"),
    "door": ("db_aside", "__xchg(s + __DB_S_DOOR, 1)\n\tmine", "mine"),
    "wait": ("db_aside", "if empty || time_ms() >= end { break }", "break"),
    "lost": ("db_aside", "if __ld(s + __DB_S_LOST) > db.seen { e = 0 }", ""),
    "sweep": ("db_aside", "v >= __ld(e + 24) && v < __ld(e + 16)", "false"),
    "recheck": ("db_share", "__get_shared(s + __DB_S_NOW) != now || ", ""),
    "turn": ("db_share", "\t__db_take_turn(db, s)\n", ""),
    "undo": ("db_share", "\tif h == 0 { return }\n\twhile", "\tif h != 0 { return }\n\twhile"),
    "zero": ("db_share", "if now != 0 && __cas", "if now != -1 && __cas"),
    "alone": ("db_aside", "if !many { __st(s + __DB_S_ALONE, 1) }", ""),
    "alone-wait": ("db_share", "if __ld(s + __DB_S_ALONE) != 0 {", "if false {"),
}

PROGRAM = '''import "std/db"

struct R { s int }

fn next(r R, n int) int {
	r.s = wrapping_add(wrapping_mul(r.s, 6364136223846793005), 1442695040888963407)
	return ((r.s >> 33) & 0x3FFFFFFF) % n
}

fn key(r R) str {
	n := next(r, 200)
	if n % 9 == 0 { return "k${n}-${repeat("long", 60 + n % 170)}" }
	return "k${n}"
}

fn value(r R, k int) str {
	x := next(r, 20)
	if x == 0 { return repeat("${k}.", 300 + next(r, 4000)) }
	return repeat("${k},", next(r, 60))
}

struct Model {
	n int
	m map[str]str
	row map[str]str
	last int
}

fn new_model() Model { return Model{m: make(map[str]str), row: make(map[str]str)} }

// The changes of transaction k, to the model and, when there is one, to the database.
fn change(k int, seed int, m Model, to ?Db) ! {
	r := R{s: wrapping_add(k * 7919, seed * 104729)}
	many := 1 + next(r, 12)
	if next(r, 12) == 0 { many = 60 + next(r, 120) }
	shrink := (k / 60) % 2 == 1
	for i in 0..many {
		what := next(r, 100)
		if what < 55 {
			x := key(r)
			v := value(r, k)
			if shrink && next(r, 5) > 0 {
				if db := to {
					if db_delete(db, x)? != has(m.m, x) { fail "transaction ${k}: delete ${x}" }
				}
				if has(m.m, x) { delete(m.m, x) }
			} else {
				if db := to { db_put(db, x, v)? }
				m.m[x] = v
			}
		} else if what < 80 && !shrink {
			g := "g${next(r, 5)}"
			v := value(r, k)
			m.last += 1
			if db := to {
				id := db_insert(db, "t", db_fields(["group", g, "text", v]))?
				if id != m.last { fail "transaction ${k}: row ${id}, not ${m.last}" }
			}
			m.row[str(m.last)] = "${g} ${v}"
		} else if len(m.row) > 0 {
			ids := keys(m.row)
			sort_strs(ids)
			id := ids[next(r, len(ids))]
			if next(r, 3) == 0 {
				if db := to { db_update(db, "t", parse_int(id)?, db_fields(["group", "g4"]))? }
				m.row[id] = "g4${m.row[id][2..]}"
			} else {
				if db := to {
					if !db_remove(db, "t", parse_int(id)?)? { fail "transaction ${k}: remove" }
				}
				delete(m.row, id)
			}
		}
	}
	m.n = k
	if db := to { db_put(db, "n", str(k))? }
}

// Brings the model to transaction k.
fn reach(m Model, k int, seed int) ! {
	if k < m.n { fail "the database went back from ${m.n} to ${k}" }
	while m.n < k { change(m.n + 1, seed, m, none)? }
}

fn number(db Db) int { return parse_int(db_get(db, "n") or "0") or -1 }

fn same(db Db, m Model, seed int, r R) ! {
	k := number(db)
	reach(m, k, seed)?
	// In any order, so that pages come at different moments.
	for part in 0..3 {
		if part == next(r, 3) { continue }
		if part == 0 {
			items := db_prefix(db, "k", 0)
			if len(items) != len(m.m) {
				more := make([]str, 0)
				for it in items { if !has(m.m, it.key) { append(more, it.key[..min(len(it.key), 9)]) } }
				again := len(db_prefix(db, "k", 0))
				fail "state ${k}: ${len(items)} keys, not ${len(m.m)}, too many are ${join(more, " ")}; read again ${again}; ${db_state(db)}"
			}
			for it in items {
				if (m.m[it.key] or "?") != it.value { fail "state ${k}: another value for ${it.key[..min(len(it.key), 9)]}" }
			}
		} else if part == 1 {
			rows := db_select(db, Query{table: "t"})
			if len(rows) != len(m.row) { fail "state ${k}: ${len(rows)} rows, not ${len(m.row)}" }
			for x in rows {
				if (m.row[x["id"]] or "") != "${x["group"]} ${x["text"]}" { fail "state ${k}: another row ${x["id"]}" }
			}
		} else {
			g := "g${next(r, 5)}"
			want := 0
			for id, v in m.row { if starts_with(v, g) { want += 1 } }
			got := db_select(db, Query{table: "t", where: "group", eq: g})
			if len(got) != want { fail "state ${k}: the index finds ${len(got)} rows of ${g}, not ${want}" }
			for x in got {
				if (m.row[x["id"]] or "") != "${g} ${x["text"]}" { fail "state ${k}: a wrong row in the index" }
			}
		}
	}
	x := key(r)
	if (db_get(db, x) or "none") != (m.m[x] or "none") { fail "state ${k}: ${x[..min(len(x), 9)]} reads as another" }
	if number(db) != k { fail "state ${k} changed while it was held" }
}

struct Job {
	db Db
	seed int
	me int
	upto int
	round int
	back chan Db
	said chan str
}

fn junk(db Db, r R) ! {
	for i in 0..1 + next(r, 60) { db_put(db, key(r), "junk${repeat("junk", next(r, 300))}")? }
	db_insert(db, "t", db_fields(["group", "junk"]))?
}

fn leaves_open(db Db) {
	db_begin(db)
	db_put(db, "k1", "never") catch e { }
}

fn work(j Job) {
	n := work_all(j) catch e {
		send(j.said, "thread ${j.me}: ${e}")
		return
	}
	send(j.said, "ok ${n}")
}

fn work_all(j Job) !int {
	seed := j.seed
	r := R{s: j.seed * 1000003 + j.me * 7907 + j.round * 31}
	m := new_model()
	states := 0
	while true {
		db := j.db
		what := next(r, 100)
		if what < 40 {
			k := db_transaction(db, () => {
				k := number(db) + 1
				reach(m, k - 1, seed)?
				if k > j.upto { return 0 }
				change(k, seed, m, db)?
				return k
			})?
			if k == 0 { break }
		} else if what < 75 {
			got := [""]
			why := db_broken(() => {
				db_snapshot(db, () => {
					same(db, m, seed, r)?
					return true
				}) catch e {
					got[0] = e
					false
				}
			})
			// With --tight a reader may lose its state, but never see another one.
			if why != "" && find(why, "changed too much") < 0 { fail why }
			if got[0] != "" { fail got[0] }
			if why == "" { states += 1 }
		} else if what < 80 {
			db_transaction(db, () => {
				same(db, m, seed, r)?
				return true
			})?
		} else if what < 84 {
			db_begin(db)
			junk(db, r)?
			db_rollback(db)
		} else if what < 87 {
			zero := next(r, 1)
			// A runtime error inside a transaction, and one inside of a snapshot.
			why := db_broken(() => {
				if next(r, 2) == 0 {
					db_begin(db)
					junk(db, r) catch e { }
				}
				db_snapshot(db, () => {
					a := number(db)
					return a / zero
				}) catch e { 0 }
			})
			if find(why, "division") < 0 && find(why, "changed too much") < 0 { fail "not the error it should be: ${why}" }
		} else if what < 89 {
			wait(spawn(leaves_open, db))
		} else if what < 91 {
			// Another copy in the same thread.
			send(j.back, db)
			j.db = recv(j.back)?
		} else if what < 92 {
			// A write that rests on an old state is refused, and leaves nothing behind.
			k := [0]
			why := db_broken(() => {
				db_snapshot(db, () => {
					k[0] = number(db)
					sleep(next(r, 3))
					db_put(db, "n", str(k[0])) catch e { }
					return true
				}) catch e { false }
			})
			if why != "" && find(why, "may rest on old data") < 0 && find(why, "changed too much") < 0 { fail why }
		} else if what < 93 {
			db_compact(db)?
		} else if what < 94 {
			why := db_verify_now(db)
			if why != "" { fail why }
		} else {
			// One read at a time: right when nothing was written meanwhile.
			x := key(r)
			at := [0, 0]
			read := ["none"]
			why := db_broken(() => {
				at[0] = number(db)
				read[0] = db_get(db, x) or "none"
				at[1] = number(db)
			})
			if why != "" && find(why, "changed too much") < 0 { fail why }
			k := at[0]
			v := read[0]
			if why == "" && at[1] == k {
				reach(m, k, seed)?
				if v != (m.m[x] or "none") { fail "state ${k}: one read of ${x[..min(len(x), 9)]} finds another value" }
			}
		}
	}
	return states
}

fn main() ! {
	a := args()
	seed := parse_int(a[1])?
	commits := parse_int(a[2])?
	threads := parse_int(a[3])?
	m := new_model()
	r := R{s: seed}
	states := 0
	for round in 0..4 {
		db := db_open(a[0])?
		db_index(db, "t", "group")?
		same(db, m, seed, r)?
		said := make(chan str)
		upto := commits * (round + 1) / 4
		ts := make([]int, 0)
		for i in 0..threads { append(ts, spawn(work, Job{db: db, seed: seed, me: i, upto: upto, round: round, back: make(chan Db, 1), said: said})) }
		// The thread that opened it works too.
		mine := work_all(Job{db: db, seed: seed, me: threads, upto: upto, round: round, back: make(chan Db, 1), said: said})?
		states += mine
		for t in ts {
			s := recv(said)?
			if !starts_with(s, "ok ") { fail s }
			states += parse_int(s[3..])?
		}
		for t in ts { wait(t) }
		why := db_verify_now(db)
		if why != "" { fail why }
		same(db, m, seed, r)?
		if m.n != upto { fail "${m.n} commits, not ${upto}" }
		db_close(db)
	}
	println("ok, ${states} states compared")
}
'''

# One thread commits, another joins. The changed keys lie in pages apart, so that a commit writes
# them one after the other.
JOIN = '''import "std/db"

const KEYS = 400

struct Job {
	db Db
	many int
	// Whether this one is held, and at which moment.
	at int
	out chan str
}

fn put_all(db Db, v int, many int) ! {
	db_begin(db)
	for i in 0..KEYS {
		if v == 0 || (i % 40 < 3 && i / 40 < many) { db_put(db, "k${pad_left(str(i), 4)}", repeat("${v},", 100))? }
	}
	db_commit(db)?
}

fn look(db Db, many int) !str {
	return db_snapshot(db, () => {
		seen := ""
		for i in 0..KEYS {
			v := db_get(db, "k${pad_left(str(i), 4)}") or "none"
			if i % 40 < 3 && i / 40 < many {
				if seen == "" { seen = v }
				if v != seen { fail "key ${i} is of another state" }
			} else if v != repeat("0,", 100) { fail "key ${i} is damaged" }
		}
		return seen[..find(seen, ",")]
	})?
}

fn joins(j Job) {
	if j.at > 0 { db_hold_at(j.at) } else {
		db_hold_at(0)
		while db_word(0) == 0 { sleep(0) }
	}
	said := look(j.db, j.many) catch e { "wrong: ${e}" }
	// Again: now the last state, whatever it held before.
	db_set_word(1, 1)
	while db_word(2) == 0 { sleep(0) }
	last := look(j.db, j.many) catch e { "wrong: ${e}" }
	send(j.out, "${said} ${last} ${db_passed()}")
}

// One run: the moments that the thread which is held has passed.
fn once(path str, many int, commit_held bool, at int) !int {
	db := db_open(path)?
	put_all(db, 0, many)?
	for i in 0..3 { db_set_word(i, 0) }
	out := make(chan str)
	j := Job{db: db, many: many, out: out}
	if !commit_held { j.at = at }
	t := spawn(joins, j)
	if commit_held { db_hold_at(at) } else {
		db_hold_at(0)
		while db_word(0) == 0 && db_word(1) == 0 { sleep(0) }
	}
	put_all(db, 1, many)?
	passed := db_passed()
	db_set_word(0, 1)
	if !commit_held { db_set_word(1, 1) }
	db_set_word(2, 1)
	said := split(recv(out)?, " ")
	wait(t)
	if len(said) != 3 || (said[0] != "0" && said[0] != "1") || said[1] != "1" { fail "${many} pages, commit held ${commit_held}, at ${at}: ${join(said, " ")}" }
	why := db_verify_now(db)
	if why != "" { fail why }
	db_close(db)
	if commit_held { return passed }
	return parse_int(said[2])?
}

// A thread that has read before: it takes a state while the first use of another copy is held, and
// reads on when that one is through and two commits have come.
fn reads_on(j Job) {
	db_hold_at(0)
	n := look(j.db, j.many) catch e { "wrong: ${e}" }
	db_set_word(3, 1)
	while db_word(0) == 0 { sleep(0) }
	said := db_snapshot(j.db, () => {
		first := db_get(j.db, "k${pad_left("0", 4)}") or "none"
		db_set_word(1, 1)
		while db_word(2) == 0 { sleep(0) }
		later := look(j.db, j.many)?
		if later != "0" || !starts_with(first, "0") { fail "its state has changed from ${n} ${first[..1]} to ${later}" }
		return n
	}) catch e { "wrong: ${e}" }
	send(j.out, said)
}

fn uses_first(j Job) {
	db_hold_at(j.at)
	said := look(j.db, j.many) catch e { "wrong: ${e}" }
	passed := db_passed()
	db_set_word(0, 1)
	send(j.out, "${said} ${passed}")
}

fn beside(path str, at int) !int {
	db := db_open(path)?
	put_all(db, 0, 10)?
	for i in 0..4 { db_set_word(i, 0) }
	a := make(chan str)
	b := make(chan str)
	t := spawn(reads_on, Job{db: db, many: 10, out: a})
	while db_word(3) == 0 { sleep(0) }
	u := spawn(uses_first, Job{db: db, many: 10, at: at, out: b})
	said := split(recv(b)?, " ")
	while db_word(1) == 0 { sleep(0) }
	db_hold_at(0)
	put_all(db, 1, 4)?
	put_all(db, 2, 10)?
	db_set_word(2, 1)
	other := recv(a)?
	wait(t)
	wait(u)
	if len(said) != 2 || said[0] != "0" || other != "0" { fail "a reader beside a first use held at ${at}: ${join(said, " ")}, ${other}" }
	db_close(db)
	return parse_int(said[1])?
}

fn main() ! {
	runs := 0
	at := 1
	while beside(args()[0], at)? >= at {
		at += 1
		runs += 1
	}
	for many in [1, 4, 10] {
		for commit_held in [true, false] {
			at := 1
			while true {
				passed := once(args()[0], many, commit_held, at)?
				runs += 1
				if passed < at { break }
				at += 1
			}
		}
	}
	println("ok, ${runs} moments")
}
'''

JITTER = [
    ("db_pages", r"^(\t+)got = __os_pread\(db\.fd.*$", True, True),
    ("db_log", r"^(\t+)if !__os_pwrite\(db\.fd, b.*$", True, True),
    ("db_log", r"^(\t+)__db_published\(.*$|^\tif ok \{ __db_published.*$", True, True),
    ("db_spill", r"^(\t+)\} else if !ok \|\| !__os_pwrite.*$", False, True),
    ("db_spill", r"^(\t+)__db_published\(.*$", True, True),
    ("db_aside", r"^(\t+)if __ldb\(a\) != 4 .*$", True, True),
    ("db_aside", r"^(\t+)if __xadd\(s \+ __DB_S_ASIDE, 0\) != 0 \{$", True, False),
    ("db_aside", r"^(\t+)if !many \{ return \}$", True, False),
    ("db_share", r"^(\t+)if now != -?\d && __cas\(slot, 0, now\) == 0 \{$", True, True),
    ("db_share", r"^(\t+)__db_take_turn\(db, s\)$", True, True),
    ("db_share", r"^(\t+)__set_shared\(db\.slot_at, 0\)$", True, True),
    ("db_share", r"^(\t+)if db\.open \{ __db_join_in\(db\) \}$", True, True),
    ("db_share", r"^(\t+)__st\(s \+ __DB_S_RING, __salloc.*$", True, True),
]


# With --tight: old states are lost after a few pages or a moment.
TIGHT = [("n <= 16384 || n <= __os_memory() / 65536", "n <= 12"), ("__db_empty(db, s, 10000)", "__db_empty(db, s, 2)"), ("max(n * 2, 256)", "max(n * 2, 10)")]


def threads_std(tmp, broken, tight, slots):
    std = db_model.small_std(tmp)
    texts = {}
    for name in ("db", "db_share", "db_aside", "db_pages", "db_log", "db_spill"):
        texts[name] = open(os.path.join(std, name + ".lych"), encoding="utf-8").read()
    for name, limits in LIMITS.items():
        for c, n in limits.items():
            texts[name], k = re.subn(r"const %s = \d+" % c, "const %s = %d" % (c, n), texts[name])
            assert k == 1, c
    texts["db_share"] = texts["db_share"].replace("const __DB_SLOTS = 3", "const __DB_SLOTS = %d" % slots)
    for a, b in TIGHT if tight else []:
        assert texts["db_aside"].count(a) == 1, a
        texts["db_aside"] = texts["db_aside"].replace(a, b)
    if broken:
        name, a, b = BREAKS[broken]
        assert texts[name].count(a) == 1, (broken, texts[name].count(a))
        texts[name] = texts[name].replace(a, b)
    for name, pattern, before, after in JITTER:
        def put(m):
            return ("\t__jit()\n" if before else "") + m.group(0) + ("\n\t__jit()" if after else "")
        texts[name], k = re.subn(pattern, put, texts[name], flags=re.M)
        assert k > 0 or broken, pattern
    texts["db"] += HELP
    for name, s in texts.items():
        open(os.path.join(std, name + ".lych"), "w", encoding="utf-8", newline="\n").write(s)
    return std


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--commits", type=int, default=400)
    ap.add_argument("--threads", type=int, default=6)
    ap.add_argument("--break", dest="broken", choices=sorted(BREAKS))
    ap.add_argument("--tight", action="store_true", help="readers often lose their state")
    ap.add_argument("--join", action="store_true", help="a first use held at each step of a commit, and the other way round")
    ap.add_argument("--keep", action="store_true", help="keeps the directory")
    a = ap.parse_args()
    tmp = tempfile.mkdtemp()
    env = dict(os.environ, LYCHEE_STD=threads_std(tmp, a.broken, a.tight, 1 if a.join else 3))
    src = os.path.join(tmp, "threads.lych")
    open(src, "w", newline="\n").write(JOIN if a.join else PROGRAM)
    exe = os.path.join(tmp, "threads" + EXE)
    check = env.get("LYCHEE_INTERP")
    if not check:
        subprocess.run([LYCHEE, "build", src, "-o", exe], env=env, check=True, stdout=subprocess.DEVNULL)
    bad = 0
    if a.join:
        a.seeds, a.commits, a.threads = 1, 2, 1
    for seed in range(a.first, a.first + a.seeds):
        for f in ("m.db", "m.db-wal"):
            if os.path.exists(os.path.join(tmp, f)):
                os.remove(os.path.join(tmp, f))
        try:
            r = subprocess.run(([LYCHEE, "run", src] if check else [exe]) + ["m.db", str(seed), str(a.commits), str(a.threads)], cwd=tmp, env=env, capture_output=True, text=True, timeout=300)
            said, code = (r.stdout + r.stderr).strip(), r.returncode
        except subprocess.TimeoutExpired as e:
            said, code = "no end after 300 s: %s" % ((e.stderr or b"")[-500:],), 1
        if code != 0 or not said.startswith("ok"):
            bad += 1
            print("seed %d: exit %d %s" % (seed, code, said[-1500:]))
            if a.broken:
                break
        elif seed == a.first:
            print("seed %d: %s" % (seed, said))
        sys.stdout.flush()
    if a.keep:
        print(tmp)
    else:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d seeds of %d commits by %d threads, %d wrong" % (a.seeds, a.commits, a.threads + 1, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
