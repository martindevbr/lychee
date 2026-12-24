"""Several threads on one std/db, compared with a model under many random schedules.

    python tests/tools/db_threads.py [--seeds 20] [--first 1] [--commits 400] [--threads 6] [--break NAME]
    python tests/tools/db_threads.py --join [--break NAME]
    python tests/tools/db_threads.py --kill 250
    python tests/tools/db_threads.py --errors [--most 400]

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
--kill stops the program at random moments, so many times, on one database after the other: every commit that had
returned has to be there, whole, and the pages have to add up.
--errors goes through the ways out: in one short run after the other the n-th call of the system that std/db
makes fails (a write halfway), or five in a row, or a runtime error comes at the n-th of those moments or inside the n-th
stretch under the lock, for each n. The threads go on, a closed database is opened again, and
everything is compared as above. A commit that failed must not be seen by anybody.
Needs target/release/lychee.
"""
import argparse
import glob
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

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
// A thread that comes to close the files of a database that is over already, and is held in the middle of it.
fn db_late_closer(s int) {
	__cas(s + __DB_S_TURN, 0, 1)
	db_hold_at(1)
	__db_give_turn(s, "")
	db_hold_at(0)
	__set_shared(__proc_block() + 3000, 0)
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
// For --errors, in shared words: what is to fail (1 a call of the system, 2 five calls, 3 a runtime error at
// a moment, 4 one under the lock, 0 nothing), at which one, and how many there were.
fn db_fail_at(kind int, n int) {
	p := __proc_block() + 3200
	if __ld(p) != 0 { __st(p + 24, __ld(p + 16)) }
	__st(p + 8, n)
	__st(p + 16, 0)
	// 7: for n milliseconds from now on every call of the system fails.
	__st(p + 32, time_ms() + n)
	__xchg(p, kind)
}
fn db_stack_ends() bool { return __ld(__proc_block() + 3200) == 5 }
fn db_log_restarted(db Db, main str) bool { return __ld(__buf(__addr(main)) + 48) != db.salt }
fn db_calls_were() int { return __ld(__proc_block() + 3224) }
// What a thread of a site hears between two requests: 0 when it can go on with this database.
fn db_back(db Db) int { return __db_back(db_first(db)) }
fn db_first(db Db) Db { return db.main or db }
fn db_is_over(db Db) bool { return db_over(db_first(db)) }
fn db_over(db Db) bool { return !db.open || __get_shared(db.share + __DB_S_OPEN) == 0 || __ld(db.share + __DB_S_USE) != db.use }
fn __inject(kind int) bool {
	p := __proc_block() + 3200
	on := __ld(p)
	if on == 7 { return kind == 1 && time_ms() < __ld(p + 32) }
	if on != kind && !(on == 2 && kind == 1) { return false }
	k := __xadd(p + 16, 1) + 1 - __ld(p + 8)
	return k == 0 || (on == 2 && k >= 0 && k < 5)
}
global __in_undo bool
fn __jit_only() { if __ld(__proc_block() + 3200) != 3 { __jit() } }
fn __jit() {
	if __ld(__proc_block() + 3200) == 3 {
		if !__in_undo && __inject(3) { __trap("injected", "") }
		return
	}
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
// What a thread does that finds a damaged page.
fn db_end(db Db) { __db_shut(db_first(db)) }
// Runs f as a request of std/db_request that is free, and says how it ended.
fn db_as_request(f fn()) int { return db_as_request_with(false, f) }
fn db_as_request_with(firm bool, f fn()) int {
	__db_request(firm)
	broken := __try(__db_break_call, DbBreak{f: f})
	end := __db_request_end(false)
	if broken != "" && end < 4 { __eprint(broken) }
	return end
}
fn db_ask_to_stop() { __st(__stop_word(), 1) }
fn db_verify_now(db Db) str {
	db = __db_mine(db)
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
    "aside": ("db_pages", "if __threads != 0 && db.turns == 0 && __db_from_aside(db, p, a) { got = 4096 }", ""),
    "refresh": ("db_share", "__db_drop_page(db, __ld(ring + i % __DB_RING * 8))", "ring = ring"),
    "ring": ("db_share", "pos - db.pos > __DB_RING", "false"),
    "door": ("db_aside", "__xchg(s + __DB_S_DOOR, 1)\n\tmine", "mine"),
    "wait": ("db_aside", "if empty || time_ms() >= end { break }", "break"),
    "lost": ("db_aside", "if __ld(s + __DB_S_LOST) > db.seen { e = 0 }", ""),
    "sweep": ("db_aside", "v >= __ld(e + 24) && v < __ld(e + 16)", "false"),
    "recheck": ("db_share", "__get_shared(s + __DB_S_NOW) == db.seen && ", ""),
    "turn": ("db_share", "\tif !__db_take_turn(db.path, s, db.use) {", "\tif false {"),
    "undo": ("db_holds", "	while h != 0 && __ld(h) > 0 {\n		n := __ld(h) - 1\n", "	while h != h {\n		n := __ld(h) - 1\n"),
    "zero": ("db_share", "if db.seen != 0 && __cas", "if db.seen != -1 && __cas"),
    "alone": ("db_aside", "if !many { __st(s + __DB_S_ALONE, 1) }", ""),
    "late": ("db_share", "	if late {\n", "	if false {\n"),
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
	// Says each commit that has returned (--kill).
	tell bool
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
			if j.tell && k > 0 {
				println("${k}")
				flush()
			}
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
	tell := len(a) > 4
	if tell && a[4] == "look" {
		// After a kill: what is there has to be one state, and the pages have to add up.
		db := db_open(a[0])?
		m := new_model()
		same(db, m, seed, R{s: 1})?
		same(db, m, seed, R{s: 2})?
		why := db_verify_now(db)
		if why != "" { fail why }
		println("state ${m.n}")
		db_close(db)
		return
	}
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
		for i in 0..threads { append(ts, spawn(work, Job{db: db, seed: seed, me: i, upto: upto, round: round, back: make(chan Db, 1), said: said, tell: tell})) }
		// The thread that opened it works too.
		mine := work_all(Job{db: db, seed: seed, me: threads, upto: upto, round: round, back: make(chan Db, 1), said: said, tell: tell})?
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

# The calls of the system as std/db sees them, for --errors.
CALLS = '''
fn __os_pwrite(h int, p int, n int, off int) bool {
	if __inject(1) {
		// A few bytes go whole or not at all.
		if n > 64 { __os_pwrite0(h, p, n / 2, off) }
		return false
	}
	return __os_pwrite0(h, p, n, off)
}
fn __os_pread(h int, p int, n int, off int) int {
	if __inject(1) { return -1 }
	return __os_pread0(h, p, n, off)
}
fn __os_random(p int, n int) bool { return (__ld(__proc_block() + 3200) == 7 || !__inject(1)) && __os_random0(p, n) }
fn __os_sync(h int) bool { return !__inject(1) && __os_sync0(h) }
fn __os_sync_data(h int) bool { return !__inject(1) && __os_sync_data0(h) }
fn __os_truncate(h int, size int) bool { return !__inject(1) && __os_truncate0(h, size) }
fn __os_open_excl(path str) int {
	if __inject(1) { return -1 }
	return __os_open_excl0(path)
}
'''

ERRORS = '''
struct Try {
	db Db
	me int
	upto int
	seed int
	out chan str
	reads_first bool
}

// Texts of errors that may come: anything else is wrong.
fn expected(e str) bool {
	for x in ["injected", "stack overflow", "cannot write", "cannot sync", "cannot shorten", "cannot read", "no random bytes", "used after db_close", "closed in the middle", "may rest on old data", "changed too much", "cannot open"] {
		if find(e, x) >= 0 { return true }
	}
	return false
}

// Runs one thing; its error, or that of the system, comes back as a text.
fn attempt(f fn() !int) str {
	said := [""]
	why := db_broken(() => {
		f() catch e {
			said[0] = "E " + e
			0
		}
	})
	if why != "" { return why }
	return said[0]
}

fn try_all(j Try) {
	r := R{s: j.seed * 31 + j.me * 7907}
	m := new_model()
	db := j.db
	turn := 0
	wrong := ""
	while wrong == "" {
		turn += 1
		what := next(r, 100)
		if db_stack_ends() && next(r, 4) == 0 { what = 99 }
		if j.reads_first && turn == 1 { what = 70 }
		over := [false]
		ks := [0]
		me := "${j.me}-${turn}"
		why := ""
		if what < 50 {
			why = attempt(() => {
				return db_transaction(db, () => {
					k := number(db) + 1
					ks[0] = k
					if k > j.upto {
						over[0] = true
						return 0
					}
					reach(m, k - 1, j.seed)?
					db_put(db, "who", me)?
					change(k, j.seed, copy_of(m), db)?
					return k
				})?
			})
			if over[0] { break }
			if why == "" { println("C ${ks[0]}") } else if find(why, "E ") == 0 && !db_is_over(db) { println("F ${me}") }
		} else if what < 80 {
			why = attempt(() => {
				return db_snapshot(db, () => {
					same(db, m, j.seed, r)?
					println("S ${db_get(db, "who") or "none"}")
					return 1
				})?
			})
		} else if what < 86 {
			why = attempt(() => {
				db_begin(db)
				junk(db, r)?
				db_rollback(db)
				return 1
			})
		} else if what < 91 {
			why = attempt(() => {
				db_compact(db)?
				return 1
			})
		} else if what < 93 {
			why = misused(db, turn, make(chan Db, 1))
		} else if what < 96 {
			why = attempt(() => {
				return db_snapshot(db, () => {
					n := number(db)
					sleep(next(r, 2))
					db_put(db, "n", str(n))?
					return 1
				})?
			})
		} else if what < 98 || !db_stack_ends() {
			wait(spawn(leaves_open_quietly, db))
		} else {
			// Each call does something with the database and goes one deeper, until the stack ends in one of them.
			far := [0]
			kind := turn * 8 + j.me
			attempt(() => sink(db, kind, "", 0, 1 << 60, far))
			why = attempt(() => sink(db, kind, "", 0, far[0] - 150, far))
		}
		if why != "" && !expected(why) { wrong = why }
		if db_is_over(db) { break }
	}
	flush()
	send(j.out, wrong)
}

// far[0] is how deep it came, and from `from` on it does something.
fn sink(db Db, kind int, pad str, n int, from int, far []int) int {
	far[0] = n
	if n >= from {
		if n % 3 == kind % 3 {
			db_begin(db)
			if n % 2 == 0 { db_put(db, "k1", "never") catch e { } }
			db_rollback(db)
		} else { db_get(db, "k2") }
	}
	if kind % 4 == 0 { return sink(db, kind, pad, n + 1, from, far) + 1 }
	return max(sink(db, kind, pad, n + 1, from, far), len(pad) + n)
}

// What a program does wrong: each says no, and leaves nothing behind.
fn misused(db Db, kind int, c chan Db) str {
	long := repeat("k", 1000)
	k := kind % 8
	want := ""
	why := ""
	if k == 0 {
		want = "db_commit without db_begin"
		why = attempt(() => {
			db_commit(db)?
			return 1
		})
	} else if k == 1 {
		want = "do not match inside db_transaction"
		why = attempt(() => db_transaction(db, () => {
			db_begin(db)
			db_put(db, "k1", "never")?
			return 1
		})?)
	} else if k == 2 {
		want = "db_compact inside a transaction"
		why = attempt(() => db_transaction(db, () => {
			db_put(db, "k1", "never")?
			db_compact(db)?
			return 1
		})?)
	} else if k == 3 {
		want = "key longer than 999 bytes"
		why = attempt(() => db_transaction(db, () => {
			db_put(db, "k1", "never")?
			db_put(db, long, "never")?
			return 1
		})?)
		if db_get(db, long) != none { return "a key that cannot be" }
	} else if k == 4 {
		want = "do not match inside db_snapshot"
		why = attempt(() => db_snapshot(db, () => {
			db_begin(db)
			db_put(db, "k1", "never")?
			return 1
		})?)
	} else if k == 5 {
		// Another copy in the same thread, inside a transaction of the first: it is the same transaction.
		want = "both go back"
		send(c, db)
		why = attempt(() => {
			other := recv(c)?
			return db_transaction(db, () => {
				db_put(db, "k1", "never")?
				if db_get(other, "k1") != "never" { fail "the copy does not see it" }
				db_put(other, "k1", "never either")?
				if db_get(db, "k1") != "never either" { fail "the first does not see it" }
				fail "both go back"
			})?
		})
	} else {
		// A runtime error under a recover point inside a transaction: the transaction is still there, with what was
		// written before, and then it goes back.
		return attempt(() => {
			db_begin(db)
			before := db_get(db, "k1") or "none"
			db_put(db, "k1", "mine")?
			inner := db_broken(() => {
				db_snapshot(db, () => {
					zero := len(long) - 1000
					return zero / zero
				}) catch e { 0 }
			})
			if find(inner, "division") < 0 && !expected(inner) { fail "an inner error: ${inner}" }
			if db_get(db, "k1") != "mine" { fail "the transaction is gone with an inner error" }
			db_rollback(db)
			return 1
		})
	}
	if find(why, want) >= 0 { return "" }
	if why == "" { return "no error: ${want}" }
	return why
}

fn one_more(db Db, seed int, k int, m Model) ! {
	db_transaction(db, () => {
		change(k, seed, m, db)?
		return true
	})?
}

// How a program ends that is killed, for kind 6: the files closed as they are.
fn opening(path str, seed int, upto int, n int) ! {
	db := db_open(path)?
	db_index(db, "t", "group")?
	db_close(db)
	db = db_open(path)?
	// The file as it was, and the log with what came after: a crash before any page was written in its place.
	before := read_file(path)?
	m := new_model()
	k := 0
	while k < upto || db.walsize <= 32 {
		k += 1
		one_more(db, seed, k, m)?
		// The log has started again: the file has all until here.
		if db_log_restarted(db, before) { before = read_file(path)? }
		if db.walsize > 45000 { break }
	}
	db_leave(db)
	write_file(path, before)?
	log := read_file("${path}-wal")?
	// Opening it again and again while something fails, at every call in turn, and a new one too.
	calls := 0
	for file in [path, path + "2"] {
		for try in 0..2 {
			if file == path {
				write_file(path, before)?
				write_file("${path}-wal", log)?
			}
			db_fail_at(1, n + try)
			why := attempt(() => {
				d := db_open(file)?
				db_fail_at(0, 0)
				// It opened all the same: then nothing may be missing.
				if file == path { same(d, m, seed, R{s: try})? }
				db_leave(d)
				return 1
			})
			db_fail_at(0, 0)
			calls = max(calls, db_calls_were())
			if why != "" && !expected(why) { fail why }
			// And after an opening that failed all is there too.
			d := db_open(file)?
			if file == path { same(d, m, seed, R{s: try})? }
			db_leave(d)
		}
	}
	println("CALLS ${calls}")
	again := db_open(path)?
	same(again, m, seed, R{s: 1})?
	why := db_verify_now(again)
	if why != "" { fail why }
	println("N ${m.n}")
	db_close(again)
	new := db_open(path + "2")?
	if db_get(new, "a") != none { fail "a new database with a key" }
	db_put(new, "a", "1")?
	db_close(new)
	println("W${db_walked()}")
	println("ok")
}

fn leaves_open_quietly(db Db) {
	db_broken(() => {
		db_begin(db)
		db_put(db, "k1", "never") catch e { }
	})
}

fn copy_of(m Model) Model {
	out := Model{n: m.n, last: m.last, m: make(map[str]str), row: make(map[str]str)}
	for k, v in m.m { out.m[k] = v }
	for k, v in m.row { out.row[k] = v }
	return out
}

fn round(db Db, seed int, upto int, threads int, reads_first bool) ! {
	out := make(chan str)
	ts := make([]int, 0)
	for i in 0..threads { append(ts, spawn(try_all, Try{db: db, me: i + int(reads_first) * 100, upto: upto, seed: seed, out: out, reads_first: reads_first})) }
	bad := ""
	for i in 0..threads {
		s := recv(out)?
		if s != "" { bad = s }
	}
	for t in ts { wait(t) }
	db_fail_at(0, 0)
	if bad != "" { fail bad }
}

fn main() ! {
	a := args()
	path := a[0]
	seed := parse_int(a[1])?
	upto := parse_int(a[2])?
	threads := parse_int(a[3])?
	if a[4] == "6" {
		opening(path, seed, upto, parse_int(a[5])?)?
		return
	}
	db := db_open(path)?
	db_index(db, "t", "group")?
	db_fail_at(parse_int(a[4])?, parse_int(a[5])?)
	round(db, seed, upto, threads, false)?
	println("CALLS ${db_calls_were()}")
	// Now nothing fails. What was closed opens again in the same program: no file was left open.
	if db_is_over(db) {
		println("REOPENED")
		db = db_open(path)?
	}
	m := new_model()
	same(db, m, seed, R{s: 1})?
	why := db_verify_now(db)
	if why != "" { fail why }
	println("S ${db_get(db, "who") or "none"}")
	println("N ${m.n}")
	// Threads that only read at first, before anybody commits, and then all go on.
	round(db, seed, m.n + 6, threads, true)?
	last := new_model()
	same(db, last, seed, R{s: 2})?
	if last.n != m.n + 6 { fail "it does not go on: ${last.n} after ${m.n}" }
	why = db_verify_now(db)
	if why != "" { fail why }
	db_close(db)
	again := db_open(path)?
	same(again, last, seed, R{s: 3})?
	db_close(again)
	println("W${db_walked()}")
	println("ok")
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
	// One read by itself takes another way to its state than db_snapshot.
	db_get(j.db, "none")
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

// A thread that goes on reading one state while another closes the database: it reads to its end what it
// began to read, and then its going away closes the files.
fn reads_long(j Job) {
	db_hold_at(0)
	said := db_snapshot(j.db, () => {
		first := look(j.db, j.many)?
		db_set_word(0, 1)
		while db_word(1) == 0 { sleep(0) }
		sleep(j.at)
		for i in 0..3 { if look(j.db, j.many)? != first { fail "another state" } }
		return first
	}) catch e { "wrong: ${e}" }
	send(j.out, said)
}

fn closed_while_read(path str, late int) ! {
	db := db_open(path)?
	put_all(db, 0, 10)?
	for i in 0..4 { db_set_word(i, 0) }
	db_hold_at(0)
	out := make(chan str)
	t := spawn(reads_long, Job{db: db, many: 10, at: late, out: out})
	while db_word(0) == 0 { sleep(0) }
	put_all(db, 1, 10)?
	db_set_word(1, 1)
	db_close(db)
	said := recv(out)?
	wait(t)
	if said != "0" { fail "a reader ${late} ms beside db_close: ${said}" }
	again := db_open(path)?
	if look(again, 10)? != "1" { fail "after a long reader" }
	db_close(again)
}

// Another thread finds that the database is over, at each moment of a commit and of giving the turn back.
fn ends_it(j Job) {
	db_hold_at(0)
	look(j.db, j.many) catch e { "" }
	db_set_word(3, 1)
	while db_word(0) == 0 { sleep(0) }
	db_end(j.db)
	db_set_word(1, 1)
	send(j.out, "")
}

fn over(path str, many int, at int) !int {
	db := db_open(path)?
	put_all(db, 0, many)?
	for i in 0..4 { db_set_word(i, 0) }
	out := make(chan str)
	t := spawn(ends_it, Job{db: db, many: many, out: out})
	while db_word(3) == 0 { sleep(0) }
	db_hold_at(at)
	why := db_broken(() => { put_all(db, 1, many) catch e { } })
	passed := db_passed()
	db_set_word(0, 1)
	recv(out)?
	wait(t)
	db_hold_at(0)
	if why != "" && find(why, "closed") < 0 && find(why, "db_close") < 0 { fail "the database ends at ${at} of a commit: ${why}" }
	// Its files are closed, and it is whole.
	again := db_open(path)?
	said := look(again, many)?
	if said != "0" && said != "1" { fail "after the end at ${at}: ${said}" }
	why = db_verify_now(again)
	if why != "" { fail why }
	db_close(again)
	return passed
}

fn main() ! {
	runs := 0
	for late in [0, 20, 50, 55, 60, 65, 100, 200] {
		closed_while_read(args()[0], late)?
		runs += 1
	}
	for many in [1, 10] {
		k := 1
		while over(args()[0], many, k)? >= k {
			k += 1
			runs += 1
		}
	}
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
    ("db_spill", r"^(\t+)__db_published\(.*$|^\tif ok \{ __db_published.*$", True, True),
    ("db_aside", r"^(\t+)if __ldb\(a\) != 4 .*$", True, True),
    ("db_aside", r"^(\t+)if __xadd\(s \+ __DB_S_ASIDE, 0\) != 0 \{$", True, False),
    ("db_aside", r"^(\t+)if !many \{ return \}$", True, False),
    ("db_share", r"^(\t+)if db\.seen != -?\d && __cas\(slot, 0, db\.seen\) == 0 \{$", True, "__jit_only"),
    ("db_share", r"^(\t+)if !__db_take_turn\(db\.path, s, db\.use\) \{$", True, False),
    ("db_share", r"^(\t+)__set_shared\((?:db\.slot_at|slot), 0\)$", "__jit_only", True),
    ("db_share", r"^(\t+)__db_join_in\(db\)$", True, True),
    ("db_share", r"^(\t+)__st\(s \+ __DB_S_RING, __salloc.*$", True, True),
    ("db_share", r"^(\t+)over := __get_shared\(s \+ __DB_S_OPEN\) == 0$", False, True),
]


# With --tight: old states are lost after a few pages or a moment.
TIGHT = [("n <= 16384 || n <= __os_memory() / 65536", "n <= 12"), ("__db_empty(db, s, 10000)", "__db_empty(db, s, 2)"), ("max(n * 2, 256)", "max(n * 2, 10)")]


def change(std, name, a, b):
    p = os.path.join(std, name + ".lych")
    s = open(p, encoding="utf-8").read()
    assert s.count(a) == 1, a
    open(p, "w", encoding="utf-8", newline="\n").write(s.replace(a, b))


def threads_std(tmp, broken, tight, slots, errors=False, join=False, web=False):
    std = db_model.small_std(tmp)
    texts = {}
    for name in ("db", "db_share", "db_holds", "db_aside", "db_pages", "db_log", "db_spill"):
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
        # Where only an address lies between two steps no runtime error can come.
        def put(m):
            return ("\t%s()\n" % (before if isinstance(before, str) else "__jit") if before else "") + m.group(0) + ("\n\t%s()" % (after if isinstance(after, str) else "__jit") if after else "")
        texts[name], k = re.subn(pattern, put, texts[name], flags=re.M)
        assert k > 0 or broken, pattern
    texts["db"] += HELP
    if errors:
        # Under the lock, right after it was taken.
        a = "	__db_locked = s\n"
        assert texts["db_share"].count(a) == 1
        texts["db_share"] = texts["db_share"].replace(a, a + '	if !__in_undo && __inject(4) { __trap("injected", "") }\n')
        # Giving back begins with an empty stack, where nothing goes wrong any more.
        a = "fn __db_undo(from int) int {\n"
        assert texts["db_holds"].count(a) == 1
        texts["db_holds"] = texts["db_holds"].replace(a, """fn __db_undo(from int) int {
	__in_undo = true
	n := __db_undo0(from)
	__in_undo = false
	return n
}
fn __db_undo0(from int) int {
""")
        if web:
            # The server begins and ends a request at the bottom of the stack, where nothing goes wrong.
            p = os.path.join(std, "db_request.lych")
            s = open(p, encoding="utf-8").read()
            for name, args, use, back in (("__db_request", "firm bool", "firm", ""), ("__db_request_end", "keep bool", "keep", " int")):
                a = "fn %s(%s)%s {\n" % (name, args, back)
                assert s.count(a) == 1, a
                s = s.replace(a, "fn %s(%s)%s {\n	__in_undo = true\n	%s%s0(%s)\n	__in_undo = false\n%s}\nfn %s0(%s)%s {\n" % (name, args, back, "said := " if back else "", name, use, "	return said\n" if back else "", name, args, back))
            a = "		__db_give_turn(__ld(__proc_block() + __DB_SITE), \"\")\n"
            assert s.count(a) == 1
            s = s.replace(a, "		quiet := __in_undo\n		__in_undo = true\n" + a + "		__in_undo = quiet\n")
            a = "fn __db_group_end(ok bool) bool {\n"
            assert s.count(a) == 1
            s = s.replace(a, "fn __db_group_end(ok bool) bool {\n	__in_undo = !ok\n	ok = __db_group_end0(ok)\n	__in_undo = false\n	return ok\n}\nfn __db_group_end0(ok bool) bool {\n")
            open(p, "w", encoding="utf-8", newline="\n").write(s)
            # So does the look at the databases before it.
            change(std, "db_again", "fn __db_back(db Db) int {\n", "fn __db_back(db Db) int {\n	__in_undo = true\n	r := __db_back0(db)\n	__in_undo = false\n	return r\n}\nfn __db_back0(db Db) int {\n")
        # After __db_deep there is room for the calls that give back.
        for a in ("	__db_give_turn(db.share, wipe)\n", "	if db.turns == 0 { __db_close_if_free(s) }\n"):
            name = "db_share" if a in texts["db_share"] else "db_aside"
            assert texts[name].count(a) == 1
            texts[name] = texts[name].replace(a, "	quiet := __in_undo\n	__in_undo = true\n" + a + "	__in_undo = quiet\n")
        names = ("pwrite", "pread", "sync", "sync_data", "truncate", "open_excl", "random")
        for system in ("os_windows", "os_linux"):
            for p in sorted(glob.glob(os.path.join(std, system + "*.lych"))):
                s = open(p, encoding="utf-8").read()
                for f in names:
                    s = re.sub(r"^fn __os_%s\(" % f, "fn __os_%s0(" % f, s, flags=re.M)
                s = s.replace("	__os_sync(fd)\n", "	__os_sync0(fd)\n").replace("	return __os_sync(h)\n", "	return __os_sync0(h)\n")
                if os.path.basename(p) == system + ".lych":
                    s += CALLS
                open(p, "w", encoding="utf-8", newline="\n").write(s)
    for name, s in texts.items():
        open(os.path.join(std, name + ".lych"), "w", encoding="utf-8", newline="\n").write(s)
    if errors:
        # Nobody reads for ten seconds in these runs: who waits so long waits for itself.
        change(std, "db_aside", "		__st(s + __DB_S_KEPT, 1)\n", "		__st(s + __DB_S_KEPT, 1)\n		if end != 0 { __eprint(\"waited 10 s for a reader\\n\") }\n")
        mark_ways(std, None, ("db_request", "db_again", "web_many") if web else ())
    if join:
        change(std, "db_aside", "	end := time_ms() + 10000\n	// Somebody", "	end := time_ms() + 60\n	// Somebody")
    return std


def kills(cmd, tmp, env, a):
    """Kills one run after the other; each goes on from what the one before left."""
    rnd = random.Random(a.first)
    wrong, longest, refused = 0, 0, 0
    done = seed = 0
    for k in range(a.kill):
        if k % 10 == 0:
            for f in ("m.db", "m.db-wal"):
                if os.path.exists(os.path.join(tmp, f)):
                    os.remove(os.path.join(tmp, f))
            done, seed = 0, a.first + k // 10
        p = subprocess.Popen(cmd + ["m.db", str(seed), "1000000", str(a.threads), "tell"], cwd=tmp, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        timer = threading.Timer(rnd.uniform(0.05, 1.2), p.kill)
        timer.start()
        out, err = p.communicate()
        # The last line may be cut.
        told = [int(x) for x in out.split("\n")[:-1] if x.isdigit()]
        done = max([done] + told)
        r = subprocess.run(cmd + ["m.db", str(seed), "0", "1", "look"], cwd=tmp, env=env, capture_output=True, text=True)
        m = re.match(r"state (\d+)", r.stdout)
        if err.strip() or not m or int(m.group(1)) < done:
            wrong += 1
            print("kill %d, seed %d: %d commits had returned; the run said: %s; then: %s" % (k, seed, done, err.strip()[-400:] or "nothing", (r.stdout + r.stderr).strip()[-600:]))
            for f in ("m.db", "m.db-wal"):
                if os.path.exists(os.path.join(tmp, f)):
                    os.remove(os.path.join(tmp, f))
            done = 0
        else:
            done = int(m.group(1))
            longest = max(longest, done)
        sys.stdout.flush()
    print("%d kills of %d threads, up to %d commits in one database, %d wrong" % (a.kill, a.threads + 1, longest, wrong))
    return wrong


BUSY = '''import "std/db"

fn main() ! {
	for i in 0..200 {
		db := db_open("m.db")?
		if (db_get(db, "n") or "0") != str(i) { fail "${i}" }
		db_put(db, "n", str(i + 1))?
		db_close(db)
	}
	println("ok")
}
'''


def busy(exe, tmp):
    """Windows: another program has the files open now and then, and lets nobody write meanwhile."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    held, rnd = 0, random.Random(1)
    # A quick machine is through before the file was held often: again, then.
    for _ in range(20):
        for name in ("m.db", "m.db-wal"):
            if os.path.exists(os.path.join(tmp, name)):
                os.remove(os.path.join(tmp, name))
        p = subprocess.Popen([exe], cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        while p.poll() is None:
            name = os.path.join(tmp, rnd.choice(["m.db", "m.db-wal"]))
            # GENERIC_READ, FILE_SHARE_READ and for the log also FILE_SHARE_DELETE, OPEN_EXISTING
            h = k.CreateFileW(name, 0x80000000, 1 | (4 if name.endswith("wal") else 0), None, 3, 0, None)
            if h not in (None, wintypes.HANDLE(-1).value):
                held += 1
                time.sleep(rnd.uniform(0.001, 0.03))
                k.CloseHandle(wintypes.HANDLE(h))
            time.sleep(rnd.uniform(0, 0.004))
        out, err = p.communicate()
        print("busy: another program held a file %d times; %s" % (held, (out + err).strip()[-300:]))
        if out.strip() != "ok" or held > 5:
            break
    return 0 if out.strip() == "ok" and held > 5 else 1


KINDS = {1: "a call of the system fails", 2: "five calls fail", 3: "a runtime error at a moment", 4: "a runtime error under the lock", 5: "the stack ends", 6: "opening after a crash, a call of the system fails"}


WAYS = {}


def suite_ways(tmp):
    """The ways out that the suites of std/db walk, in a library without any other change."""
    ours, WAYS_WERE = {}, dict(WAYS)
    WAYS.clear()
    std = os.path.join(tmp, "std-suites")
    shutil.copytree(os.environ.get("LYCHEE_STD") or os.path.join(ROOT, "std"), std)
    note = os.path.join(tmp, "walked").replace("\\", "/")
    mark_ways(std, """
fn __walk(k int) {
	at := __proc_block() + 16384 + k
	if __ldb(at) != 0 { return }
	__stb(at, 1)
	h := __os_open("%s", 2)
	line := "${k}\\n"
	__os_put(h, __buf(__addr(line)), len(line))
	__os_close(h)
}
""" % note)
    ours = dict(WAYS)
    WAYS.clear()
    WAYS.update(WAYS_WERE)
    for suite in ("db", "db_file", "db_join", "db_threads"):
        r = subprocess.run([LYCHEE, "test", "tests/%s.lych" % suite], cwd=ROOT, env=dict(os.environ, LYCHEE_STD=std), capture_output=True, text=True)
        print("suite %s: %s" % (suite, r.stdout.strip().split("\n")[-1]))
    return {ours[int(x)] for x in open(note).read().split()}


def mark_ways(std, walk=None, more=()):
    """Before every way out of the functions that hold something: a note that it was walked."""
    seen = {}
    for name in ("db", "db_share", "db_holds", "db_aside", "db_log", "db_spill", "db_compact") + more:
        p = os.path.join(std, name + ".lych")
        lines, out, where = open(p, encoding="utf-8").read().split("\n"), [], "?"
        for line in lines:
            m = re.match(r"fn (\w+)", line)
            if m:
                where = m.group(1)
            leaves = r"(?:fail\b|__trap\(|__db_die\(|return\b|break\b)"
            one = re.match(r"^(\t+)((?:\} else )?if .*|\} else) \{ (%s.*) \}$" % leaves, line)
            two = re.match(r"^(\t+)(%s.*)$" % leaves, line)
            # What was added for the test is no way out of the library.
            if where.startswith(("db_verify", "__verify", "__jit", "__inject", "db_fail", "db_hold", "db_word", "db_state", "db_broken", "db_calls", "db_is_over", "db_stack", "db_passed", "__db_break", "db_file_pages", "db_spilled", "db_set_word")) or not (one or two):
                out.append(line)
                continue
            k = len(WAYS)
            what = "%s %s: %s" % (name, where, (one.group(3) if one else two.group(2))[:90])
            seen[what] = seen.get(what, 0) + 1
            WAYS[k] = what + (" (number %d)" % seen[what] if seen[what] > 1 else "")
            if one:
                t = one.group(1)
                out += ["%s%s {" % (t, one.group(2)), "%s\t__walk(%d)" % (t, k), "%s\t%s" % (t, one.group(3)), t + "}"]
            else:
                out += ["%s__walk(%d)" % (two.group(1), k), line]
        s = "\n".join(out)
        if name == "db" and walk:
            s += walk
        elif name == "db":
            s += "\nfn __walk(k int) { __stb(__proc_block() + 16384 + k, 1) }\nfn db_walked() str {\n	out := make([]byte, 0)\n	for k in 0..1000 { if __ldb(__proc_block() + 16384 + k) != 0 { push(out, \" ${k}\") } }\n	return str(out)\n}\n"
        open(p, "w", encoding="utf-8", newline="\n").write(s)


def errors(cmd, tmp, env, a):
    wrong, walked = 0, set()

    def one(kind, n):
        d = tempfile.mkdtemp(dir=tmp)
        try:
            r = subprocess.run(cmd + ["m.db", str(a.first + n % 7), str(a.commits), str(a.threads), str(kind), str(n)], cwd=d, env=env, capture_output=True, text=True, timeout=40)
            out, err, code = r.stdout, r.stderr, r.returncode
        except subprocess.TimeoutExpired as e:
            text = [x.decode("utf-8", "replace") if isinstance(x, bytes) else x or "" for x in (e.stdout, e.stderr)]
            out, err, code = text[0], "no end after 40 s " + text[1], 1
        shutil.rmtree(d, ignore_errors=True)
        words = [x.split() for x in out.split("\n") if x]
        for w in words:
            if w[0] == "W":
                walked.update(int(x) for x in w[1:])
        failed = {w[1] for w in words if w[0] == "F"}
        seen = {w[1] for w in words if w[0] == "S"}
        done = max([int(w[1]) for w in words[:next((i for i, w in enumerate(words) if w[0] == "N"), 0)] if w[0] == "C"] + [0])
        n_after = [int(w[1]) for w in words if w[0] == "N"]
        why = ""
        if code != 0 or not out.endswith("ok\n") or "waited 10 s" in err:
            why = "exit %d %s" % (code, err.strip()[-500:])
        elif failed & seen:
            why = "commits that failed are there: %s" % (failed & seen)
        elif n_after[0] < done:
            why = "commit %d had returned, and there are %d" % (done, n_after[0])
        calls = [int(w[1]) for w in words if w[0] == "CALLS"]
        return why, (calls or [0])[0], ["REOPENED"] in words, len(failed)

    from concurrent.futures import ThreadPoolExecutor
    for kind, name in KINDS.items():
        total = max(one(kind, 10 ** 9)[1] for _ in range(3))
        # More than there usually are: threads do not always do the same.
        steps = list(range(1, total + total // 10))
        if kind == 5:
            total, steps = a.most, list(range(1, a.most + 1))
        if len(steps) > a.most:
            steps = sorted({1 + i * len(steps) // a.most for i in range(a.most)})
        with ThreadPoolExecutor(max(os.cpu_count() // 3, 1)) as pool:
            got = list(pool.map(lambda n: (n,) + one(kind, n), steps))
        bad = [g for g in got if g[1]]
        for g in bad[:5]:
            print("%s, number %d: %s" % (name, g[0], g[1]))
        print("%s: %d of some %d, database closed and opened again %d times, commits that said no %d, %d wrong" % (name, len(steps), total, sum(g[3] for g in got), sum(g[4] for g in got), len(bad)))
        sys.stdout.flush()
        wrong += len(bad)
    if a.ways:
        suites = suite_ways(tmp)
        left = [x for k, x in WAYS.items() if k not in walked]
        print("walked %d of %d ways out here, and %d more by the suites:" % (len(walked), len(WAYS), len([x for x in left if x in suites])))
        for x in left:
            print("  %s %s" % ("suites" if x in suites else "NOBODY", x))
    return wrong


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--commits", type=int, default=400)
    ap.add_argument("--threads", type=int, default=6)
    ap.add_argument("--break", dest="broken", choices=sorted(BREAKS))
    ap.add_argument("--tight", action="store_true", help="readers often lose their state")
    ap.add_argument("--join", action="store_true", help="a first use held at each step of a commit, and the other way round")
    ap.add_argument("--kill", type=int, default=0, help="stops the program so many times")
    ap.add_argument("--errors", action="store_true", help="an error at every place where one can come")
    ap.add_argument("--busy", action="store_true", help="Windows: another program has the files open now and then")
    ap.add_argument("--ways", action="store_true", help="with --errors: which ways out of the library no run has walked")
    ap.add_argument("--most", type=int, default=400, help="with --errors: at most so many places of each kind")
    ap.add_argument("--keep", action="store_true", help="keeps the directory")
    a = ap.parse_args()
    tmp = tempfile.mkdtemp()
    if a.busy:
        if os.name != "nt":
            return 0
        open(os.path.join(tmp, "busy.lych"), "w", newline="\n").write(BUSY)
        subprocess.run([LYCHEE, "build", os.path.join(tmp, "busy.lych"), "-o", os.path.join(tmp, "busy.exe")], check=True, stdout=subprocess.DEVNULL)
        bad = busy(os.path.join(tmp, "busy.exe"), tmp)
        shutil.rmtree(tmp, ignore_errors=True)
        return bad
    env = dict(os.environ, LYCHEE_STD=threads_std(tmp, a.broken, a.tight, 1 if a.join else 3, a.errors, a.join))
    src = os.path.join(tmp, "threads.lych")
    open(src, "w", newline="\n").write(JOIN if a.join else PROGRAM[:PROGRAM.index("fn main() ! {")].replace('import "std/db"\n', 'import "std/db"\nimport "std/fs"\n') + ERRORS if a.errors else PROGRAM)
    exe = os.path.join(tmp, "threads" + EXE)
    check = env.get("LYCHEE_INTERP")
    if not check:
        subprocess.run([LYCHEE, "build", src, "-o", exe], env=env, check=True, stdout=subprocess.DEVNULL)
    bad = 0
    if a.errors:
        a.commits, a.threads = min(a.commits, 14), min(a.threads, 3)
        bad = errors([LYCHEE, "run", src] if check else [exe], tmp, env, a)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1 if bad else 0
    if a.kill:
        bad = kills([LYCHEE, "run", src] if check else [exe], tmp, env, a)
        shutil.rmtree(tmp, ignore_errors=True)
        return 1 if bad else 0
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
