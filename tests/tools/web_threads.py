"""A site of std/web whose handler runs on many threads, checked against a model.

    python tests/tools/web_threads.py [--seeds 5] [--first 1] [--ops 300] [--clients 12] [--break NAME]

Clients send random requests. Each one that writes says what it had read before its first write
and what it wrote, in a row of the table "log", so the rows are the order in which the requests took
effect. Afterwards they are run again one by one on a map: every request must have read what the map
holds at its place, every page must show one state of the map, and each request must be there once
when it was answered with 200 and not at all when it was answered with 503. One that had done something before it
met a conflict gets 500, and what it had done stays. Some requests send a message to another
thread first (a payment): never twice. Others end in runtime errors, or leave a transaction open.

It runs on a copy of std/ in which web_serve always answers on all threads, with small
limits and random pauses as in db_threads.py. --break takes one part of the rule out, to see that
the test finds it.
Needs target/release/lychee.
"""
import argparse
import http.client
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import children
import db_model
import db_threads

EXE, LYCHEE = db_model.EXE, db_model.LYCHEE

BREAKS = {
    "clash": ("db_request", "if p < len(db.marks) && db.marks[p] == __db_reqs { ok = false }", ""),
    "note": ("db_tree", "	for depth in 0..__DB_DEPTH {\n		if db.track { __db_note(db, p) }\n", "	for depth in 0..__DB_DEPTH {\n"),
    "note-rows": ("db_tables", "	if db.track { __db_note(db, p) }\n", ""),
    "ring": ("db_request", "ok := pos - db.pos <= __DB_RING", "ok := true"),
    "others": ("db_request", "		db.clash = !over\n", ""),
    "again": ("web_many", "if end & 7 == 4 {", "if false {"),
    "effect": ("prelude_channels", "fn __chan_send(w int, v int, d str, defs str, where str) {\n	if __fx != 0 { __outside() }\n", "fn __chan_send(w int, v int, d str, defs str, where str) {\n"),
    "written": ("db_log", "	if __fx == 1 { __fx = 2 }\n", ""),
    "keep": ("db_request", "	// Held until the end of the request.\n	__db_pin(db)\n", "	if __db_run == 1 { return }\n"),
    "open": ("db_request", "{ said = said | 8 }", "{ }"),
    "group": ("web_many", "ok := broken == \"\" && run.failed == \"\" && __db_group_next()", "ok := true"),
    "group-out": ("prelude_trace", "	if __fx >= 3 {\n", "	if __fx >= 4 {\n"),
    "group-end": ("web_many", "	if end == __DB_STANDS { return", "	if job.again { return"),
    "order": ("db_request", "		__db_take_site(db.path)\n		if __db_took", "		if __db_took"),
    "count": ("web", "1 - __db_again", "1"),
    "aside": ("prelude_channels", "			__call2(__gundo, -1, 0)\n", ""),
    # Those of a database that comes back are for --errors, or have a case of their own in RULES. What __db_undo gives
    # back is not here: __db_request_end gives the same back a second time, so only db_threads.py misses it.
    "last-reader": ("db_holds", "			if __get_shared(s + __DB_S_OPEN) == 0 { __db_close_if_free(s) }\n", ""),
    "cross": ("db_aside", " || __db_run != 0 || __db_holds_more(s)", ""),
    "next-use": ("db_share", "	if __ld(s + __DB_S_USE) != use {\n", "	if false {\n"),
    "over": ("db_share", "	if !quiet && __ld(s + __DB_S_OPEN) != 0 { over = false }\n", ""),
    "let-go": ("web_many", "fn __web_not_now() Response {\n	__db_group_end(false)\n", "fn __web_not_now() Response {\n"),
    "one-wait": ("db_again", "	if before != 0 {\n", "	if false {\n"),
    "follow": ("db_share", "	while db.main == none && __db_follow(db) { db.main = __db_main_of(db) }\n", ""),
    "unsure": ("web_many", "	if end == __DB_UNSURE {", "	if false {"),
    # For --errors 1 --group.
    "fate": ("db_log", "	__db_fate = __DB_STANDS\n", "	__db_fate = __DB_NOTHING\n"),
}

# For RULES, behind std/db_again.
CLOCK = '''
// A clock of the test for the waits of std/db_again: what it was set to, or the real one when that is 0.
fn db_set_clock(ms int) { __set_shared(__proc_block() + 3272, ms) }
fn __db_clock() int {
	set := __get_shared(__proc_block() + 3272)
	if set != 0 { return set }
	return time_ms()
}
fn db_back_least() int { return __DB_BACK_LEAST }
// How often a thread that closes a database gave up waiting for a reader, after 10 s.
fn db_gave_up() int { return __get_shared(__proc_block() + 3280) }
'''

# For --group: the thread that writes waits until so many requests are in the group, and then something fails at the
# n-th place of its commit, and nowhere else. In shared words behind those of db_fail_at: the kind, n, how many
# requests, and how many such places the commit had.
GROUP = '''
fn db_arm(kind int, n int, many int) {
	p := __proc_block() + 3240
	__st(p + 8, n)
	__st(p + 16, many)
	__st(p + 24, 0)
	__xchg(p, kind)
}
fn db_armed() bool { return __get_shared(__proc_block() + 3240) != 0 }
fn db_places() int { return __get_shared(__proc_block() + 3264) }
fn __db_more_come(first int, have int) bool {
	end := time_ms() + 300
	while db_armed() && have < __ld(__proc_block() + 3256) && time_ms() < end {
		if __get_shared(first) != 0 { return true }
		__os_sleep(1)
	}
	return false
}
fn __web_commit(ok bool) int {
	p := __proc_block() + 3240
	kind := __xchg(p, 0)
	if kind == 0 { return __web_commit0(ok) }
	db_fail_at(kind, __ld(p + 8))
	end := __web_commit0(ok)
	db_fail_at(0, 0)
	__eprint("the group ends with ${end}\\n")
	__set_shared(p + 24, max(db_calls_were(), 1))
	return end
}
'''

SITE = '''import "std/web"
import "std/db"
import "std/json"

struct App {
	web Web
	db Db
	other Db
	paid chan str
	count chan int
	mails chan str
}

struct Said {
	log int
	got map[str]str
	n int
}

fn read_all(app App, ks []str) map[str]str {
	out := make(map[str]str)
	for k in ks {
		if k == "" { continue }
		if k[0] == 'o' { out[k] = db_get(app.other, k) or "" } else if k[0] == 's' {
			// All rows with one value of an indexed field.
			out[k] = join(map(db_select(app.db, Query{table: "part", where: "of", eq: k}), r => r["v"]), ",")
		} else { out[k] = db_get(app.db, k) or "" }
	}
	return out
}

fn handle(req Request, app App) !Response {
	// What the test itself asks for needs neither a session nor a database.
	if starts_with(req.path, "/fail/") {
		// The next call of the system fails, or a runtime error comes, see db_threads.py.
		p := split(req.path, "/")
		db_fail_at(parse_int(p[2])?, parse_int(p[3])?)
		return Response{status: 200, body: str(db_calls_were())}
	}
	if starts_with(req.path, "/arm/") {
		p := split(req.path, "/")
		db_arm(parse_int(p[2])?, parse_int(p[3])?, parse_int(p[4])?)
		return Response{status: 200, body: "ok"}
	}
	if req.path == "/places" { return Response{status: 200, body: str(db_places())} }
	if req.path == "/walked" {
		println("W${db_walked()}")
		flush()
		return Response{status: 200, body: "ok"}
	}
	if req.path == "/end" {
		// What an error of the disk does to each of the two.
		db_end(app.db)
		db_end(app.other)
		return Response{status: 200, body: "ok"}
	}
	if req.path == "/stop" {
		db_ask_to_stop()
		return Response{status: 200, body: "ok"}
	}
	c := web(req, app.web)
	if r := c.stop { return r }
	if c.path == "/alive" {
		db_put(app.other, "o-alive", "1")?
		db_put(app.db, "alive", "1")?
		return web_text(c, 200, "true")
	}
	if c.path == "/deep" { return web_text(c, 200, str(deep(app.db, 0, 1 << 60, [0]))) }
	if c.path == "/deep-near" {
		far := [0]
		db_broken(() => { deep(app.db, 0, 1 << 60, far) })
		return web_text(c, 200, str(deep(app.db, 0, far[0] - 200, far)))
	}
	n := parse_int(c.session["n"] or "0")? + 1
	if route(c, "GET", "/see") {
		got := read_all(app, split(c.query["keys"] or "", ","))
		last := db_select(app.db, Query{table: "log", desc: true, limit: 1})
		at := 0
		if len(last) > 0 { at = parse_int(last[0]["id"])? }
		return web_json(c, 200, json_encode(Said{log: at, got: got}))
	}
	kind := ""
	// A route for each, so that one that waits for its turn at the start does not slow the others.
	for k in ["plain", "pay", "limited", "slow", "twice", "undo", "crash", "crash-early", "fail", "open", "mail"] {
		if route(c, "POST", "/do/${k}") { kind = k }
	}
	if kind == "" { return web_text(c, 404, "no") }
	id := c.form["id"] or ""
	if kind == "limited" {
		if web_limit(c, "limited-${id}", 1, 600) { return web_text(c, 429, "counted twice") }
	}
	if (c.form["close"] or "") == "1" {
		db_close(app.db)
		return Response{status: 200, body: "closed"}
	}
	got := read_all(app, split(c.form["read"] or "", ","))
	if kind == "pay" { send(app.paid, id) }
	if kind == "crash-early" {
		zero := len(got) - len(got)
		return web_text(c, 200, str(1 / zero))
	}
	writes := split(c.form["write"] or "", ",")
	if kind == "open" {
		db_begin(app.db)
		db_put(app.db, writes[0], "never") catch e { }
		return web_text(c, 200, "forgot")
	}
	if kind == "undo" {
		// It changes its mind, and goes on.
		db_begin(app.db)
		db_put(app.db, writes[0], "never") catch e { }
		db_rollback(app.db)
	}
	log := db_transaction(app.db, () => {
		for k, v in read_all(app, split(c.form["later"] or "", ",")) { got[k] = v }
		wrote := make(map[str]str)
		for k in writes {
			wrote[k] = "${id}:${len(got[k] or "")}"
			if k[0] == 's' {
				wrote[k] = "${id}"
				db_insert(app.db, "part", db_fields(["of", k, "v", id]))?
			} else if k[0] != 'o' { db_put(app.db, k, wrote[k] + repeat(".", len(id) * 37 % 900))? }
			if kind == "crash" && k == writes[len(writes) - 1] {
				zero := len(k) - len(k)
				db_put(app.db, k, str(1 / zero))?
			}
			if kind == "fail" { fail "as planned" }
		}
		return db_insert(app.db, "log", db_fields(["op", id, "read", json_encode(got), "wrote", json_encode(wrote)]))?
	})?
	for k in writes {
		if k[0] == 'o' { db_put(app.other, k, "${id}:${len(got[k] or "")}")? }
	}
	if kind == "mail" {
		// The channel is full most of the time, and who empties it writes too.
		send(app.mails, id)
		for k in writes {
			if k[0] == 'k' && db_get(app.db, k) != wrote_as(id, got[k] or "") { fail "another request came between" }
		}
	}
	if kind == "slow" {
		db_done(app.db)
		sleep(3)
	}
	if kind == "twice" {
		// A second part of its own: what it reads now may be old when it writes again.
		db_done(app.db)
		m := parse_int(db_get(app.db, "again") or "0")?
		sleep(m % 3)
		db_put(app.db, "again", str(m + 1))?
	}
	c.session["n"] = str(n)
	return web_json(c, 200, json_encode(Said{log: log, got: got, n: n}))
}

// Reads and writes near the end of the stack.
fn deep(db Db, n int, from int, far []int) int {
	far[0] = n
	if n >= from {
		if n % 3 == 0 { db_put(db, "deep", "x") catch e { } } else { db_get(db, "k1") }
	}
	return deep(db, n + 1, from, far) + 1
}

fn wrote_as(id str, was str) str { return "${id}:${len(was)}" + repeat(".", len(id) * 37 % 900) }

fn postman(app App) {
	for id in app.mails {
		sleep(15)
		db_broken(() => { db_put(app.db, "mailed", id) catch e { } })
	}
}

// Counts the payments: which came twice, on stdout.
fn cashier(app App) {
	seen := make(map[str]bool)
	for id in app.paid {
		if has(seen, id) { println("TWICE ${id}") }
		seen[id] = true
	}
	send(app.count, len(seen))
}

fn main() ! {
	a := args()
	db := db_open("site.db")?
	other := db_open("other.db")?
	if a[0] == "dump" {
		for r in db_select(db, Query{table: "log"}) { println(json_encode(r)) }
		println(json_encode(read_all(App{web: Web{}, db: db, other: other, paid: make(chan str), count: make(chan int), mails: make(chan str)}, split(a[1] + ",again", ","))))
		why := db_verify_now(db)
		if why != "" { println("DAMAGED ${why}") }
		return
	}
	db_index(db, "part", "of")?
	w := Web{key: bytes(repeat("k", 32)), no_csrf: ["/"], store: db}
	app := App{web: w, db: db, other: other, paid: make(chan str), count: make(chan int), mails: make(chan str, 1)}
	t := spawn(cashier, app)
	post := spawn(postman, app)
	web_serve(parse_int(a[0])?, handle, app)?
	close(app.paid)
	println("PAID ${recv(app.count)?}")
	wait(t)
	close(app.mails)
	wait(post)
	db_close(db)
	db_close(other)
}
'''


# What a request reads, what another thread then changes, and whether the request has to start again
# when it writes after that: each kind of read for itself.
RULES = '''import "std/db"

struct Pair {
	db Db
	other Db
	name str
}

fn look(p Pair) str {
	db := p.db
	n := p.name
	if n == "a missing key" { return db_get(db, "k0100x") or "none" }
	if n == "a long value" { return db_get(db, "long") or "" }
	if n == "a prefix" { return str(len(db_prefix(db, "k010", 0))) }
	if n == "a scan" { return str(len(db_scan(db, "k0100", "k0110", 0))) }
	if n == "a row" { return (db_row(db, "t", 100) or db_fields(["of", ""]))["of"] }
	if n == "rows by an index" { return str(len(db_select(db, Query{table: "t", where: "of", eq: "g1"}))) }
	if n == "no rows by an index" { return str(len(db_select(db, Query{table: "t", where: "of", eq: "g77"}))) }
	if n == "a count" { return str(db_count(db, Query{table: "t", where: "of", eq: "g1"})) }
	if n == "all rows" { return str(len(db_select(db, Query{table: "t"}))) }
	if n == "the last row" { return db_select(db, Query{table: "t", desc: true, limit: 1})[0]["id"] }
	if n == "a sum" { return db_select(db, Query{table: "t", sum: "n"})[0]["sum"] }
	if n == "a join" { return str(len(db_select(db, Query{table: "u", join: "t", on: "id", to: "of"}))) }
	if n == "another database" { return db_get(p.other, "k") or "none" }
	return db_get(db, "k0100") or "none"
}

// What the other thread writes, and what look says after it.
fn change(p Pair) ! {
	db := p.db
	n := p.name
	if n == "a missing key" { db_put(db, "k0100x", "there")? }
	if n == "a long value" { db_put(db, "long", repeat("b", 9000))? }
	if n == "a prefix" || n == "a scan" { db_put(db, "k0105x", "new")? }
	if n == "a row" { db_update(db, "t", 100, db_fields(["of", "g88"]))? }
	if n == "rows by an index" || n == "a count" || n == "all rows" || n == "the last row" || n == "a sum" { db_insert(db, "t", db_fields(["of", "g1", "n", "5"]))? }
	if n == "no rows by an index" { db_insert(db, "t", db_fields(["of", "g77", "n", "5"]))? }
	if n == "a join" { db_insert(db, "t", db_fields(["of", "1", "n", "0"]))? }
	if n == "another database" { db_put(p.other, "k", "new")? }
	if n == "a key" || n == "what it read after its first part" { db_put(db, "k0100", "new")? }
	if n == "nothing of it" { db_put(db, "k0900", "new")? }
	if n == "nothing of it, but too much" {
		for i in 0..100 { db_put(db, "k0900", "new ${i}")? }
	}
}

fn changer(p Pair) {
	while db_word(0) == 0 { sleep(0) }
	change(p) catch e { println("FAILED ${e}") }
	db_set_word(1, 1)
}

fn main() ! {
	path := args()[0]
	bad := 0
	for name in ["a key", "a missing key", "a long value", "a prefix", "a scan", "a row", "rows by an index", "no rows by an index", "a count", "all rows", "the last row", "a sum", "a join", "another database", "nothing of it", "nothing of it, but too much", "what it read after its first part"] {
		db := db_open("${path}-${replace(name, " ", "_")}")?
		other := db_open("${path}-other-${replace(name, " ", "_")}")?
		db_index(db, "t", "of")?
		db_begin(db)
		for i in 0..1000 { db_put(db, "k${pad(i)}", "old ${repeat(".", 100)}")? }
		for i in 0..600 { db_insert(db, "t", db_fields(["of", "g${i % 50}", "n", "1", "text", repeat("t", 100)]))? }
		for i in 0..3 { db_insert(db, "u", db_fields(["name", "u${i}"]))? }
		db_put(db, "long", repeat("a", 9000))?
		db_commit(db)?
		p := Pair{db: db, other: other, name: name}
		db_set_word(0, 0)
		db_set_word(1, 0)
		t := spawn(changer, p)
		said := ["", "", ""]
		end := db_as_request(() => {
			if name == "what it read after its first part" {
				db_put(db, "first", "1") catch e { }
				db_done(db)
			}
			said[0] = look(p)
			db_set_word(0, 1)
			while db_word(1) == 0 { sleep(0) }
			// Still the same state.
			said[1] = look(p)
			db_put(db, "k0500", "mine") catch e { said[2] = "refused" }
		})
		wait(t)
		want := 4
		if name == "nothing of it" { want = 2 }
		if name == "what it read after its first part" { want = 5 }
		mine := db_get(db, "k0500") == "mine"
		if said[0] != said[1] || end != want || (said[2] == "refused") != (want >= 4) || mine != (want < 4) {
			println("WRONG ${name}: ended with ${end}, not ${want}; ${said[0] == said[1]} ${said[2]} ${mine}")
			bad += 1
		}
		db_close(db)
		db_close(other)
	}
	db := db_open("${path}-order")?
	p := Pair{db: db, other: db_open("${path}-order-other")?, name: ""}
	for i in 0..4 { db_set_word(i, 0) }
	spawn(after_done, p)
	spawn(two_at_once, p)
	from := time_ms()
	while (db_word(2) == 0 || db_word(3) == 0) && time_ms() - from < 60000 { sleep(5) }
	if db_word(2) != 4 || db_word(3) != 4 {
		println("WRONG two databases in two orders: ${db_word(2)} ${db_word(3)}\nrules, 1 wrong")
		exit(1)
	}
	for i in 0..4 { db_set_word(i, 0) }
	from = time_ms()
	gave_up := db_gave_up()
	spawn(ends_one, p.db, p.other, 0)
	spawn(ends_one, p.other, p.db, 1)
	while (db_word(2) == 0 || db_word(3) == 0) && time_ms() - from < 60000 { sleep(5) }
	// Each thread reads what the other one closes: who waits for the other waits in vain.
	if db_word(2) == 0 || db_word(3) == 0 || db_gave_up() != gave_up {
		println("WRONG two databases that end at once: ${db_word(2)} ${db_word(3)}, ${db_gave_up() - gave_up} waited in vain")
		bad += 1
	}
	for i in 0..4 { db_set_word(i, 0) }
	last := db_open("${path}-last")?
	spawn(reads_and_breaks, last)
	while db_word(0) == 0 { sleep(0) }
	db_as_request(() => { db_end(last) })
	db_set_word(1, 1)
	while db_word(2) == 0 { sleep(1) }
	db_open("${path}-last") catch e {
		println("WRONG the last reader ended with an error: ${e}")
		bad += 1
		last
	}
	for i in 0..4 { db_set_word(i, 0) }
	again := db_open("${path}-again")?
	block := again.share
	db_end(again)
	spawn(opens, path)
	db_late_closer(block)
	from = time_ms()
	while db_word(2) == 0 && time_ms() - from < 30000 { sleep(1) }
	if db_word(2) == 0 {
		println("WRONG db_open waits for the turn of a database that is over")
		bad += 1
	}
	// The disk closes two databases, three times: each comes back at once, twice, and then waits, whatever the
	// other one does. The clock stands still meanwhile, for a busy machine takes longer than such a wait.
	one := db_open("${path}-one")?
	two := db_open("${path}-two")?
	db_get(one, "a")
	db_get(two, "a")
	now := time_ms()
	db_set_clock(now)
	came := ""
	for i in 0..3 {
		db_end(one)
		db_end(two)
		came = "${came}${db_back(one)}${db_back(two)}"
	}
	// Until the last ms of the wait, and not longer.
	db_set_clock(now + db_back_least() - 1)
	came = "${came} ${db_back(one)}${db_back(two)}"
	db_set_clock(now + db_back_least())
	came = "${came} ${db_back(one)}${db_back(two)}"
	db_set_clock(0)
	if came != "000011 11 00" {
		println("WRONG two databases that come back: ${came}")
		bad += 1
	}
	println("rules, ${bad} wrong")
}

fn opens(path str) {
	while db_word(0) == 0 { sleep(0) }
	db_open("${path}-next") catch e {
		println("WRONG ${e}")
		return
	}
	db_set_word(2, 1)
}

fn reads_and_breaks(db Db) {
	db_as_request(() => {
		db_get(db, "a")
		db_set_word(0, 1)
		while db_word(1) == 0 { sleep(0) }
		zero := db_word(1) - 1
		db_set_word(3, 1 / zero)
	})
	db_set_word(2, 1)
}

// Reads both databases, and then the disk fails for the first, while another request does the same the other way round.
fn ends_one(mine Db, other Db, me int) {
	db_as_request(() => {
		db_get(mine, "a")
		db_get(other, "a")
		db_set_word(me, 1)
		while db_word(1 - me) == 0 { sleep(0) }
		db_end(mine)
	})
	db_set_word(2 + me, 1)
}

// Reads one database again after db_done, then writes another.
fn after_done(p Pair) {
	end := db_as_request_with(true, () => {
		db_put(p.db, "a", "1") catch e { println("FAILED ${e}") }
		db_done(p.db)
		db_get(p.db, "a")
		db_set_word(0, 1)
		from := time_ms()
		while db_word(1) == 0 && time_ms() - from < 300 { sleep(1) }
		db_put(p.other, "a", "1") catch e { println("FAILED ${e}") }
	})
	db_set_word(2, 4 + int(end >= 4))
}

// Writes the same two in the other order.
fn two_at_once(p Pair) {
	while db_word(0) == 0 { sleep(0) }
	end := db_as_request(() => {
		db_put(p.other, "b", "1") catch e { println("FAILED ${e}") }
		db_set_word(1, 1)
		db_put(p.db, "b", "1") catch e { println("FAILED ${e}") }
	})
	db_set_word(3, 4 + int(end >= 4))
}

fn pad(n int) str {
	s := str(n)
	while len(s) < 4 { s = "0" + s }
	return s
}
'''


def many_std(tmp, broken, tight=False, errors=False):
    std = db_threads.threads_std(tmp, None, tight, 3, bool(errors), False, bool(errors))
    db_threads.change(std, "web", "fn __web_beside() bool { return false }", "fn __web_beside() bool { return true }")
    if errors:
        # So many errors as here do not come in a year: the site does not wait for long between them.
        if errors != "refuse":
            db_threads.change(std, "db_again", "const __DB_BACK_LEAST = 1000", "const __DB_BACK_LEAST = 20")
            db_threads.change(std, "db_again", "const __DB_BACK_MOST = 60000", "const __DB_BACK_MOST = 40")
    if not errors:
        db_threads.change(std, "db", "fn db_ask_to_stop()", "fn db_walked() str { return \"\" }\nfn db_ask_to_stop()")
    db_threads.change(std, "db_again", "	now := time_ms()\n", "	now := __db_clock()\n")
    db_threads.change(std, "db_again", "max(time_ms(), 1)", "max(__db_clock(), 1)")
    with open(os.path.join(std, "db_again.lych"), "a", encoding="utf-8", newline="\n") as f:
        f.write(CLOCK)
    db_threads.change(std, "db_aside", "		__st(s + __DB_S_KEPT, 1)\n", "		__st(s + __DB_S_KEPT, 1)\n		if end != 0 { __xadd(__proc_block() + 3280, 1) }\n")
    db_threads.change(std, "web_many", "fn __web_commit(ok bool) int {\n", "fn __web_commit0(ok bool) int {\n")
    db_threads.change(std, "web_many", "if ok && __ld(first) != 0 && len(group)", "if ok && (__ld(first) != 0 || __db_more_come(first, len(group))) && len(group)")
    # The thread that writes gives over to a new one after a few runtime errors.
    db_threads.change(std, "http_seats", "	return __cyc_worn(100000)\n", "	return __cyc_worn(2000)\n")
    db_threads.change(std, "web_many", "	while worn {\n", "	while worn {\n		__eprint(\"another thread writes\\n\")\n")
    # Some threads run handlers themselves, the others ask the pool.
    db_threads.change(std, "web_many", "fn __web_room() int { return max(2 * cpus(), 16) }", "fn __web_room() int { return 5 }")
    # The pauses do not count as slow work, and chance decides too who runs a request.
    p = os.path.join(std, "web_many.lych")
    t = open(p, encoding="utf-8").read()
    for a, b in (("const __WEB_SLOW = 2\n", "const __WEB_SLOW = 100\n"), ("	kind := __web_known(j.req)\n", "	kind := __web_known(j.req)\n	if kind < __WEB_LONELY && !db_armed() && random(3) == 0 { kind = 0 }\n")):
        assert t.count(a) == 1, a
        t = t.replace(a, b)
    open(p, "w", encoding="utf-8", newline="\n").write(t + GROUP)
    if broken:
        name, a, b = BREAKS[broken]
        p = os.path.join(std, name + ".lych")
        t = open(p, encoding="utf-8").read()
        assert t.count(a) == 1, (broken, t.count(a))
        open(p, "w", encoding="utf-8", newline="\n").write(t.replace(a, b))
    return std


KEYS = ["k%d" % i for i in range(60)]
OTHER = ["o%d" % i for i in range(8)]
SETS = ["s%d" % i for i in range(6)]


class Conn(http.client.HTTPConnection):
    """On Windows a connection to this machine may fail after seconds, in plain Python too (docs/TESTING.md): nothing
    was sent then, so it is tried again, and counted. So are those that are reset later, in long runs: nobody
    knows then whether the request was answered."""
    again = 0
    reset = 0

    def connect(self):
        for k in range(5):
            try:
                return super().connect()
            except TimeoutError:
                if os.name != "nt" or k == 4:
                    raise
                Conn.again += 1


def free_port(port):
    """This port or one after it. On Linux two sites may listen on the same one and then share the connections, so
    two runs of this test side by side would each get requests of the other. Windows keeps hundreds of ports for itself
    (netsh int ipv4 show excludedportrange tcp), other ones after each start of the machine."""
    while True:
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                port += 1


class Run:
    def __init__(self, port, seed, ops, clients):
        self.port, self.seed, self.ops, self.clients = port, seed, ops, clients
        self.lock = threading.Lock()
        self.sent, self.seen, self.wrong = {}, [], []
        self.codes = {}
        # The request that each client is at, and since when.
        self.at = {}
        # For a run in parts: which one, and the cookies of the clients.
        self.part, self.cookies = None, None

    def alone(self):
        """Payments one after the other: nobody disturbs them, so the thread that writes gets them,
        and finds that they do something outside before they write."""
        for i in range(16):
            conn = Conn("127.0.0.1", self.port, timeout=60)
            op = "a%s-%d" % ("" if self.part is None else self.part, i)
            conn.request("POST", "/do/pay", urllib.parse.urlencode({"id": op, "read": KEYS[i], "write": KEYS[i], "later": ""}), {"Content-Type": "application/x-www-form-urlencoded"})
            r = conn.getresponse()
            self.sent[op] = ("pay", r.status, r.read().decode())
            conn.close()

    def client(self, me):
        rnd = random.Random(self.seed * 1000 + me + 100000 * (self.part or 0))
        conn = Conn("127.0.0.1", self.port, timeout=60)
        cookie, n = "", 0

        def some(keys, most):
            return rnd.sample(keys, rnd.randrange(most + 1))
        for i in range(self.ops):
            self.at[me] = (i, time.time())
            head = {"Cookie": cookie} if cookie else {}
            if rnd.random() < 0.4:
                keys = some(KEYS, 12) + some(SETS, 2)
                try:
                    conn.request("GET", "/see?keys=" + ",".join(keys), headers=head)
                    r = conn.getresponse()
                    body = r.read().decode()
                except ConnectionResetError:
                    if os.name != "nt" or self.part is None:
                        raise
                    Conn.reset += 1
                    conn.close()
                    continue
                if r.status in (500, 503) and self.part is not None:
                    continue
                if r.status != 200:
                    self.wrong.append("GET answered %d %s" % (r.status, body))
                    continue
                said = json.loads(body)
                with self.lock:
                    self.seen.append(said)
            else:
                kind = rnd.choice(["plain"] * 6 + ["pay", "pay", "limited", "slow", "twice", "undo", "crash", "crash-early", "fail", "open", "mail"])
                op = "c%d-%s%d" % (me, "" if self.part is None else "%d-" % self.part, i)
                read = some(KEYS, 4) + some(OTHER, 2) + some(SETS, 1)
                write = rnd.sample(KEYS, 1 + rnd.randrange(3)) + some(SETS, 1) + some(OTHER, 1)
                if rnd.random() < 0.5:
                    # What it writes rests on what it read.
                    read = list(dict.fromkeys(read + write))
                form = urllib.parse.urlencode({"id": op, "read": ",".join(read), "write": ",".join(write), "later": ",".join(some(KEYS, 2))})
                try:
                    conn.request("POST", "/do/" + kind, form, dict(head, **{"Content-Type": "application/x-www-form-urlencoded"}))
                    r = conn.getresponse()
                    body = r.read().decode()
                except ConnectionResetError:
                    if os.name != "nt" or self.part is None:
                        raise
                    Conn.reset += 1
                    conn.close()
                    with self.lock:
                        # As after an error in the middle: it may be there, but once.
                        self.sent[op] = (kind, 500, "")
                    continue
                if r.status == 500 and r.getheader("Retry-After"):
                    self.wrong.append("%s: 500 that asks to be repeated" % op)
                with self.lock:
                    self.sent[op] = (kind, r.status, body)
                    self.codes[(kind, r.status)] = self.codes.get((kind, r.status), 0) + 1
                if r.status == 200 and kind != "open" and self.part is None:
                    said = json.loads(body)
                    if said["n"] != n + 1:
                        self.wrong.append("%s: the session counts %d after %d" % (op, said["n"], n))
                    n = said["n"]
            for h, v in r.getheaders():
                if h.lower() == "set-cookie" and "session=" in v:
                    cookie = v.split(";")[0]
        conn.close()

    def go(self, alone=True):
        if callable(alone):
            alone()
        elif alone:
            self.alone()
        ts = [threading.Thread(target=self.guard, args=(i,)) for i in range(self.clients)]
        [t.start() for t in ts]
        [t.join() for t in ts]

    def guard(self, me):
        try:
            self.alone() if me is None else self.client(me)
        except Exception as e:
            i, since = self.at.get(me, (0, time.time()))
            self.wrong.append("client %s, request %d, after %.1f s, %s: %r" % (me, i, time.time() - since, time.strftime("%H:%M:%S"), e))


def model(run, rows, final, paid_twice, paid, again, injected=False):
    wrong = list(run.wrong)
    state, states, ops = {}, [], {}
    states.append({})
    for i, r in enumerate(rows):
        if int(r["id"]) != i + 1:
            wrong.append("row %s at place %d" % (r["id"], i + 1))
        op = r["op"]
        if op in ops:
            wrong.append("%s wrote twice" % op)
        ops[op] = i
        for k, v in json.loads(r["read"]).items():
            # Two databases have a commit each: an error can come between them.
            if state.get(k, "") != v and not (injected and k[0] == "o"):
                wrong.append("%s at %d had read %s = %r, but it was %r" % (op, i + 1, k, v[:40], state.get(k, "")[:40]))
        for k, v in json.loads(r["wrote"]).items():
            if k[0] == "s":
                state[k] = (state[k] + "," if state.get(k) else "") + v
            elif k[0] == "o":
                state[k] = v
            else:
                state[k] = v + "." * (len(op) * 37 % 900)
        states.append(dict(state))
    for s in run.seen:
        for k, v in s["got"].items():
            if states[s["log"]].get(k, "") != v:
                wrong.append("a page of state %d shows %s = %r, not %r" % (s["log"], k, v[:40], states[s["log"]].get(k, "")[:40]))
    for k, v in final.items():
        if state.get(k, "") != v and not (injected and k[0] == "o"):
            wrong.append("at the end %s = %r, not %r" % (k, v[:40], state.get(k, "")[:40]))
    pays, twos = 0, 0
    for op, (kind, status, body) in run.sent.items():
        pays += kind == "pay"
        if injected and status == 500:
            # An error of the system: it may have written or not, but not in part, and never twice.
            continue
        if injected and status == 503 and "not now" in body:
            # Its database was over when it came.
            if op in ops:
                wrong.append("%s: 503 at once, but it wrote" % op)
            continue
        want = {"crash": 500, "crash-early": 500, "fail": 500, "open": 500}.get(kind, 200)
        if status == 503 and op in ops:
            wrong.append("%s: 503, but it wrote" % op)
        # Whether each of these comes from a conflict, one() sees from what the server said.
        if status == 500 and kind == "twice":
            if op not in ops:
                wrong.append("%s: 500 after a conflict, and its first part is lost" % op)
            continue
        if status == 500 and kind == "pay":
            if op in ops:
                wrong.append("%s: 500 after a conflict, but it wrote" % op)
        elif status != want:
            wrong.append("%s (%s): %d %s" % (op, kind, status, body[:80]))
        if (op in ops) != (status == 200):
            wrong.append("%s (%s): answered %d, in the log: %s" % (op, kind, status, op in ops))
        if kind == "twice":
            twos += 1
        if status == 200 and kind != "open" and json.loads(body)["log"] != ops.get(op, -2) + 1:
            wrong.append("%s: told another place" % op)
    if injected:
        if paid_twice:
            wrong.append("paid twice: %s" % paid_twice[:5])
        return wrong
    if int(again or 0) != twos:
        wrong.append("%s second parts for %d requests" % (again, twos))
    if paid_twice or paid != pays:
        wrong.append("%d payments for %d requests, twice: %s" % (paid, pays, paid_twice))
    return wrong


def after_kill(run, exe, tmp, env):
    wrong = list(run.wrong)
    # As the kill left them, for a look when something is wrong.
    for f in ("site.db", "site.db-wal"):
        if os.path.exists(os.path.join(tmp, f)):
            shutil.copyfile(os.path.join(tmp, f), os.path.join(tmp, "left-" + f))
    d = subprocess.run([exe, "dump", ",".join(KEYS + SETS)], cwd=tmp, env=env, capture_output=True, text=True)
    lines = d.stdout.strip().split("\n")
    if d.returncode != 0 or lines[-1].startswith("DAMAGED"):
        return wrong + [(d.stderr + lines[-1])[-600:]]
    rows = [json.loads(x) for x in lines[:-1]]
    state, ops = {}, {}
    for i, r in enumerate(rows):
        if int(r["id"]) != i + 1 or r["op"] in ops:
            wrong.append("row %s of %s at place %d" % (r["id"], r["op"], i + 1))
        ops[r["op"]] = i
        for k, v in json.loads(r["read"]).items():
            # The other database has commits of its own.
            if k[0] != "o" and state.get(k, "") != v:
                wrong.append("%s at %d had read %s = %r, but it was %r" % (r["op"], i + 1, k, v[:40], state.get(k, "")[:40]))
        for k, v in json.loads(r["wrote"]).items():
            if k[0] == "s":
                v = (state[k] + "," if state.get(k) else "") + v
            elif k[0] != "o":
                v += "." * (len(r["op"]) * 37 % 900)
            state[k] = v
    for k, v in json.loads(lines[-1]).items():
        if k not in ("", "again") and state.get(k, "") != v:
            wrong.append("after the kill %s = %r, not %r" % (k, v[:40], state.get(k, "")[:40]))
    for op, (kind, status, body) in run.sent.items():
        if status == 200 and kind != "open" and op not in ops:
            wrong.append("%s was answered 200 and is lost" % op)
        if status == 503 and op in ops:
            wrong.append("%s: 503, but it wrote" % op)
    return wrong


def one(tmp, exe, seed, ops, clients, kill=False):
    for f in ("site.db", "site.db-wal", "other.db", "other.db-wal"):
        if os.path.exists(os.path.join(tmp, f)):
            os.remove(os.path.join(tmp, f))
    port = free_port(20000 + (os.getpid() * 97 + seed) % 9000)
    env = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    errors = open(os.path.join(tmp, "errors.txt"), "w+", encoding="utf-8", errors="replace")
    p = subprocess.Popen([exe, str(port)], cwd=tmp, env=env, stdout=subprocess.PIPE, stderr=errors, text=True, preexec_fn=children.WITH_ME)
    run = Run(port, seed, ops, clients)
    try:
        for _ in range(100):
            try:
                c = Conn("127.0.0.1", port, timeout=5)
                c.request("GET", "/see")
                c.getresponse().read()
                break
            except OSError:
                time.sleep(0.05)
        if kill:
            # In the middle of the work. What was answered with 200 has to be there.
            timer = threading.Timer(random.Random(seed).uniform(*((0.8, 3.5) if os.name == "nt" else (0.1, 2.5))), p.kill)
            timer.start()
            run.go(lambda: run.guard(None))
            timer.cancel()
            p.kill()
            p.communicate()
            run.wrong = [x for x in run.wrong if not x.startswith("client ")]
            return run, after_kill(run, exe, tmp, env), ""
        run.go()
        c = Conn("127.0.0.1", port, timeout=20)
        c.request("GET", "/stop")
        c.getresponse().read()
        out = p.communicate(timeout=30)[0]
    except Exception as e:
        p.kill()
        out = p.communicate()[0]
        run.wrong.append("the server: %r" % e)
    if p.returncode != 0:
        run.wrong.append("the server ended with %s" % p.returncode)
    errors.seek(0)
    said = errors.read()
    # A request that ends with a conflict: one line, which names its route.
    conflicts = len(re.findall(r"^web_serve: POST /do/(?:pay|twice): another request changed .* answered 500", said, re.M))
    ended = sum(kind in ("pay", "twice") and status == 500 for kind, status, _ in run.sent.values())
    if conflicts != ended:
        run.wrong.append("%d requests ended with 500, and the server names %d conflicts" % (ended, conflicts))
    twice = re.findall(r"^TWICE (.*)$", out, re.M)
    paid = re.findall(r"^PAID (\d+)$", out, re.M)
    d = subprocess.run([exe, "dump", ",".join(KEYS + OTHER + SETS)], cwd=tmp, env=env, capture_output=True, text=True)
    lines = d.stdout.strip().split("\n")
    if d.returncode != 0 or lines[-1].startswith("DAMAGED"):
        run.wrong.append((d.stderr + lines[-1])[-600:])
        return run, run.wrong, said
    rows = [json.loads(x) for x in lines[:-1]]
    final = json.loads(lines[-1])
    again = final.pop("again")
    return run, model(run, rows, final, twice, int(paid[0]) if paid else -1, again), said


# ---- the example sites ----

DUMP = '''import "std/db"
import "std/json"

fn main() ! {
	db := db_open(args()[0])?
	for t in split(args()[1], ",") { println(json_encode(db_select(db, Query{table: t}))) }
	db_close(db)
}
'''


class Visitor:
    """A browser with one session, which sends the token of the page it saw last."""

    def __init__(self, port):
        self.conn = Conn("127.0.0.1", port, timeout=60)
        self.cookie, self.token, self.at = "", "", ""

    def ask(self, method, path, **fields):
        head = {"Cookie": self.cookie} if self.cookie else {}
        body = None
        if method == "POST":
            head["Content-Type"] = "application/x-www-form-urlencoded"
            body = urllib.parse.urlencode(dict(fields, csrf=self.token))
        self.conn.request(method, path, body, head)
        r = self.conn.getresponse()
        text = r.read().decode("utf-8", "replace")
        for h, v in r.getheaders():
            if h.lower() == "set-cookie" and "session=" in v:
                self.cookie = v.split(";")[0]
        m = re.search(r'name="csrf" value="([^"]+)"', text)
        if m:
            self.token = m.group(1)
        self.at = r.getheader("Location") or path
        if r.status == 303:
            self.ask("GET", self.at)
        return r.status, text


def together(n, f):
    """f(0) to f(n - 1) on threads of their own; what they return, or their errors."""
    out = [None] * n

    def run(i):
        try:
            out[i] = f(i)
        except Exception as e:
            out[i] = "%s: %s" % (type(e).__name__, e)
    ts = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return out


def sites(tmp, env, n):
    wrong = []

    def check(what, ok, more=""):
        if not ok:
            wrong.append("%s: %s" % (what, str(more)[:500]))

    dump = os.path.join(tmp, "dump" + EXE)
    open(os.path.join(tmp, "dump.lych"), "w", newline="\n").write(DUMP)
    subprocess.run([LYCHEE, "build", os.path.join(tmp, "dump.lych"), "-o", dump], check=True, stdout=subprocess.DEVNULL)

    def serve(source, name, f, tables):
        exe = os.path.join(tmp, name + EXE)
        subprocess.run([LYCHEE, "build", os.path.join(db_model.ROOT, "examples", source), "-o", exe], env=env, check=True, stdout=subprocess.DEVNULL)
        cwd = os.path.join(tmp, name + "-files")
        os.mkdir(cwd)
        port = free_port(29000 + os.getpid() % 3000 + len(name))
        with open(os.path.join(cwd, "log"), "w+", encoding="utf-8", errors="replace") as log:
            p = subprocess.Popen([exe, str(port)], cwd=cwd, env=dict(env, LYCHEE_HOST="127.0.0.1", SITE="http://127.0.0.1:%d" % port), stdout=log, stderr=log, preexec_fn=children.WITH_ME)
            try:
                for _ in range(100):
                    try:
                        Visitor(port).ask("GET", "/")
                        break
                    except OSError:
                        time.sleep(0.05)
                f(port)
            finally:
                p.terminate()
                p.wait()
            log.seek(0)
            said = log.read()
        db = [x for x in os.listdir(cwd) if x.endswith(".db")]
        r = subprocess.run([dump, os.path.join(cwd, db[0]), ",".join(tables)], capture_output=True, text=True)
        check(name + " leaves a sound database", r.returncode == 0, r.stderr)
        check(name + " says nothing odd", "trap" not in said and "http_serve:" not in said and "web_serve:" not in said, said[-500:])
        return [json.loads(x) for x in r.stdout.strip().split("\n")]

    def app(port):
        # Everybody wants the same name: one gets it.
        def same(i):
            v = Visitor(port)
            v.ask("GET", "/")
            return v.ask("POST", "/signup", name="same", password="password%d" % i)[0]
        got = together(n, same)
        check("app: one of %d gets the name" % n, got.count(303) == 1, got)

        def notes(i):
            v = Visitor(port)
            v.ask("GET", "/")
            s, text = v.ask("POST", "/signup", name="user%d" % i, password="password")
            if s != 303:
                return "sign up: %d %s" % (s, text[:80])
            mine = 0
            for k in range(12):
                s, text = v.ask("POST", "/notes", title="note %d of %d" % (k, i), body="b")
                mine += 1
                s2, page = v.ask("GET", "/")
                if s != 303 or page.count('class="note"') != mine:
                    return "after note %d: %d, %d on the page of %d" % (k, s, page.count('class="note"'), mine)
                if k % 3 == 2:
                    v.ask("POST", re.search(r"/notes/\d+/delete", page).group(0))
                    mine -= 1
            return "ok"
        got = together(n, notes)
        check("app: notes", got == ["ok"] * n, got)
    users, notes = serve("app.lych", "app", app, ["users", "notes"])
    check("app: accounts", sorted(u["name"] for u in users) == sorted(["same"] + ["user%d" % i for i in range(n)]), [u["name"] for u in users])
    check("app: rows", len(notes) == n * 8, len(notes))

    def reset(port):
        def same(i):
            v = Visitor(port)
            v.ask("GET", "/signup")
            return v.ask("POST", "/signup", email="same@example.com", password="password%d" % i)[0]
        got = together(n, same)
        check("reset: one of %d gets the address" % n, got.count(303) == 1, got)

        def forgot(i):
            v = Visitor(port)
            v.ask("GET", "/forgot")
            return v.ask("POST", "/forgot", email="same@example.com")[0]
        got = together(n, forgot)
        check("reset: forgot", got == [200] * n, got)
    users, resets = serve("reset.lych", "reset", reset, ["users", "resets"])
    check("reset: accounts", len(users) == 1, users)
    check("reset: at most three links", len(resets) == 3, len(resets))

    def board(port):
        vs = [Visitor(port) for _ in range(n)]

        def enter(i):
            vs[i].ask("GET", "/")
            return vs[i].ask("POST", "/signup", name="user%d" % i, password="password")[0]
        got = together(n, enter)
        check("board: sign up", got == [303] * n, got)
        vs[0].ask("POST", "/boards", title="Work")
        for i in range(1, n):
            vs[0].ask("POST", "/boards/1/members", name="user%d" % i)

        def work(i):
            for k in range(8):
                s, text = vs[i].ask("POST", "/boards/1/cards", title="card %d-%d" % (i, k))
                if s != 303:
                    return "%d %s" % (s, text[:80])
                s, page = vs[i].ask("GET", "/boards/1")
                m = re.search(r'/cards/(\d+)">card %d-%d<' % (i, k), page)
                if not m:
                    return "card %d-%d is not on the page" % (i, k)
                s, text = vs[i].ask("POST", "/cards/%s/move" % m.group(1), column="done")
                if s != 303:
                    return "move: %d %s" % (s, text[:80])
                if k % 4 == 3:
                    vs[i].ask("POST", "/cards/%s/comments" % m.group(1), text="done")
                    vs[i].ask("POST", "/cards/%s/delete" % m.group(1))
            return "ok"
        got = together(n, work)
        check("board: cards", got == ["ok"] * n, got)
    cards, events, members, comments = serve("board/main.lych", "board", board, ["cards", "events", "members", "comments"])
    check("board: rows", (len(cards), len(events), len(members), len(comments)) == (n * 6, n - 1 + n * 18, n, 0), (len(cards), len(events), len(members), len(comments)))
    # Each card that comes or moves goes to the end: no two on one place.
    check("board: places", len(set(c["place"] for c in cards)) == len(cards), sorted(int(c["place"]) for c in cards))
    r = subprocess.run([sys.executable, os.path.join(db_model.ROOT, "tests", "tools", "oauth_check.py")], env=env, capture_output=True, text=True)
    check("signin: oauth_check.py", r.returncode == 0, r.stdout[-600:] + r.stderr[-300:])
    print("sites: %s" % ("ok, %s" % r.stdout.strip().split("\n")[-1] if not wrong else "; ".join(wrong)))
    return not wrong


def comes_back(ask, secs=10):
    """Asks until both databases take a write again: "true", or what came last."""
    end = time.time() + secs
    said = ""
    while said != "true" and time.time() < end:
        said = ask("/alive")
        time.sleep(0.01)
    return said


def step_by_step(run, ask):
    """One request after the other, each with an error at the next call of the system, and the four calls after it: also a
    commit whose record is in the log, cannot be synced and cannot be taken out."""
    begin = time.time()
    conn = Conn("127.0.0.1", run.port, timeout=60)
    for n in range(-8, 14):
        if n > 0:
            ask("/fail/2/%d" % n)
        op = "n%d-%d" % (run.part, n)
        form = urllib.parse.urlencode({"id": op, "read": KEYS[n % 60], "write": KEYS[n % 60] + "," + KEYS[(n + 7) % 60], "later": ""})
        conn.request("POST", "/do/plain", form, {"Content-Type": "application/x-www-form-urlencoded"})
        r = conn.getresponse()
        run.sent[op] = ("plain", r.status, r.read().decode())
        ask("/fail/0/0")
        if comes_back(ask) != "true":
            run.wrong.append("%s: the database does not come back" % op)
            break
    conn.close()
    return time.time() - begin


def group_by_group(run, ask, last):
    """Groups of requests that share a commit, each with an error at the next place of that commit: of the kinds of
    db_threads.py, a call of the system, five of them, a runtime error, one under the lock."""
    # Fewer than the threads of the pool (many_std), each of which waits for the answer to its request.
    size, places = 4, {}

    def post(op, i, **more):
        conn = Conn("127.0.0.1", run.port, timeout=60)
        # Each changes what the one before it wrote.
        form = urllib.parse.urlencode({"id": op, "read": KEYS[i % 3], "write": KEYS[i % 3] + "," + KEYS[10 + i], "later": "", **more})
        try:
            conn.request("POST", "/do/plain", form, {"Content-Type": "application/x-www-form-urlencoded"})
            r = conn.getresponse()
            said = ("plain", r.status, r.read().decode())
        except ConnectionResetError:
            if os.name != "nt":
                raise
            Conn.reset += 1
            said = ("plain", 500, "")
        conn.close()
        with run.lock:
            run.sent[op] = said
    # Until the route is known to write at once.
    for i in range(40):
        post("w%d-%d" % (run.part, i), i % size)
    for kind in (3, 1, 2, 4):
        n = 1
        while not run.wrong:
            resets = Conn.reset
            ask("/arm/%d/%d/%d" % (kind, n, size))
            got = together(size, lambda i: post("g%d-%d-%d-%d" % (run.part, kind, n, i), i))
            had = int(ask("/places"))
            if Conn.reset != resets:
                # Not all of the group may have come: this place once more, under other names.
                run.part += 1
                continue
            if got != [None] * size or had == 0:
                run.wrong.append("group %d of kind %d: %s, %d places" % (n, kind, got, had))
            if comes_back(ask) != "true":
                run.wrong.append("group %d of kind %d: the database does not come back" % (n, kind))
            if had < n:
                # The commit had fewer places than that: nothing failed.
                break
            places[kind] = n
            n += 1
    print("  groups of %d requests, and places of their commit at which something failed: %s" % (size, sorted(places.items())))
    if last:
        # Nothing fails (9), but the last request of the group closes the database: the others are answered 200, and are there.
        ask("/arm/9/1/%d" % size)
        together(size, lambda i: (time.sleep(0.03 * i), post("close-%d" % i, i, **({"close": "1"} if i == size - 1 else {}))))
        # The last one itself writes nothing.
        run.sent.pop("close-%d" % (size - 1))
        said = [run.sent["close-%d" % i] for i in range(size - 1)]
        if any(x[1] != 200 and x[2] for x in said):
            run.wrong.append("a request of a group closes the database: %s" % said)


def hurt(run, ask, tmp, a):
    """Lets the disk refuse everything for some seconds, or fills it, while the clients go on."""
    begin, part = time.time(), 1000 * (run.part + 1)
    secs = 9 if a.disk == "refuses" else 3
    ballast = os.path.join(tmp, "ballast")
    run.part = part
    run.go(False)
    if a.disk == "refuses":
        ask("/fail/7/%d" % (secs * 1000))
        # Both databases are over, also when the clients would have met the error in one alone.
        ask("/end")
    else:
        with open(ballast, "wb", 0) as f:
            try:
                while True:
                    f.write(b"x" * 4096)
            except OSError:
                pass
    codes = {}
    while time.time() < begin + secs:
        part += 1
        run.part = part
        n = len(run.sent)
        t = time.time()
        run.go(False)
        for kind, status, body in list(run.sent.values())[n:]:
            codes[status] = codes.get(status, 0) + 1
        if time.time() - t > (25 if os.name == "nt" else 8):
            run.wrong.append("%d requests took %d s while the disk %s" % (len(run.sent) - n, time.time() - t, a.disk))
            break
        time.sleep(0.2)
    print("  while the disk %s: %s" % (a.disk, sorted(codes.items())))
    if a.disk == "refuses":
        ask("/fail/0/0")
    else:
        os.remove(ballast)
    return time.time() - begin


def errors(tmp, exe, seed, a):
    """One site for a long time: again and again something fails in it, and it goes on. When a database has ended by
    that, the site opens it again by itself. Now and then the program stops and starts, on the same files. At
    the end everything that was ever answered is compared."""
    rnd = random.Random(seed)
    for f in ("site.db", "site.db-wal", "other.db", "other.db-wal"):
        if os.path.exists(os.path.join(tmp, f)):
            os.remove(os.path.join(tmp, f))
    port = free_port(20000 + (os.getpid() * 97 + seed) % 9000)
    env = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    log = open(os.path.join(tmp, "errors.txt"), "w+", encoding="utf-8", errors="replace")
    out, starts, walked, ends = [], 0, set(), 0
    run = Run(port, seed, a.ops, a.clients)
    run.cookies = {}
    began = time.time()

    def ask(path):
        end = time.time() + 10
        while True:
            c = Conn("127.0.0.1", port, timeout=60)
            try:
                c.request("GET", path)
                r = c.getresponse()
                said = r.read().decode()
            except ConnectionResetError:
                if os.name != "nt":
                    raise
                Conn.reset += 1
                continue
            # While a database is over every path gets 503.
            if r.status != 503 or path == "/alive" or time.time() > end:
                return said
            time.sleep(0.01)

    def tried():
        with open(log.name, encoding="utf-8", errors="replace") as f:
            said = f.read()
        # Each database waits for itself.
        return max(said.count("web_serve: %s was closed by an error of the system" % x) for x in ("site.db", "other.db"))

    def start():
        p = subprocess.Popen([exe, str(port)], cwd=tmp, env=env, stdout=subprocess.PIPE, stderr=log, text=True, preexec_fn=children.WITH_ME)
        for _ in range(200):
            try:
                ask("/alive")
                return p
            except OSError:
                time.sleep(0.03)
        raise RuntimeError("the site does not start")

    p = start()
    for turn in range(a.errors):
        kind = a.kind or 1 + turn % 6
        if a.verbose:
            print("  %.1f s: turn %d" % (time.time() - began, turn), file=sys.stderr, flush=True)
        what = "/fail/%d/%d" % (kind, rnd.randrange(1, {1: 400, 2: 400, 3: 900, 4: 300}.get(kind, 2)))
        try:
            if a.group:
                what = "groups"
                run.part = turn * 1000
                group_by_group(run, ask, turn == a.errors - 1)
                alive = "true"
            elif a.disk:
                what = "the disk " + a.disk
                before = tried()
                run.part = turn
                took = step_by_step(run, ask) if a.disk == "breaks" else hurt(run, ask, tmp, a)
                alive = comes_back(ask, 70)
                # At once, after 1, 2 and 4 seconds, and the one that finds the disk well again.
                if a.disk != "breaks" and tried() - before > 6:
                    run.wrong.append("%d tries to open one database in %d s" % (tried() - before, took))
            elif kind in (5, 6):
                ask("/deep-near")
            else:
                ask(what)
            if not a.disk and not a.group:
                # In the middle of the work of all clients, which goes on after it.
                run.part = turn
                run.go(rnd.randrange(3) == 0)
                ask("/fail/0/0")
                alive = comes_back(ask)
        except Exception as e:
            run.wrong.append("turn %d, %s: %r" % (turn, what, e))
            break
        if p.poll() is not None:
            run.wrong.append("turn %d, %s: the program ended with %s" % (turn, what, p.returncode))
            break
        if alive != "true":
            run.wrong.append("turn %d, %s: the database does not come back: %s" % (turn, what, alive[:200]))
        if turn % 5 == 4 and not run.wrong:
            ends += 1
            ask("/walked")
            ask("/stop")
            try:
                out.append(p.communicate(timeout=60)[0])
            except subprocess.TimeoutExpired:
                p.kill()
                out.append(p.communicate()[0])
                run.wrong.append("turn %d, %s: it does not stop" % (turn, what))
                break
            p = start()
        if run.wrong:
            run.wrong.insert(0, "in turn %d, %s" % (turn, what if kind < 5 else "the stack ends"))
            break
    try:
        if ask("/stop") != "ok" and os.name != "nt":
            # A site whose database is over answers 503 to this too. The signal shows whether a thread is stuck.
            run.wrong.append("it did not take /stop")
            p.terminate()
        out.append(p.communicate(timeout=60)[0])
    except Exception as e:
        p.kill()
        out.append(p.communicate()[0])
        run.wrong.append("at the end: %r" % e)
    text = "".join(out)
    for m in re.findall(r"^W(.*)$", text, re.M):
        walked.update(int(x) for x in m.split())
    log.seek(0)
    said = log.read()
    if a.group and set(re.findall("the group ends with (.)", said)) != set("012"):
        run.wrong.append("not every end of a group was seen")
    if "waited 10 s" in said:
        run.wrong.append("somebody waited 10 s for itself")
    d = subprocess.run([exe, "dump", ",".join(KEYS + OTHER + SETS) + ",again"], cwd=tmp, env=env, capture_output=True, text=True)
    lines = d.stdout.strip().split("\n")
    if d.returncode != 0 or lines[-1].startswith("DAMAGED"):
        run.wrong.append((d.stderr + lines[-1])[-600:])
        return run, run.wrong, said, ends, walked
    rows = [json.loads(x) for x in lines[:-1]]
    final = json.loads(lines[-1])
    wrong = model(run, rows, final, re.findall(r"^TWICE (.*)$", text, re.M), 0, final.pop("again"), True)
    return run, wrong, said, ends, walked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--ops", type=int, default=300)
    ap.add_argument("--clients", type=int, default=12)
    ap.add_argument("--break", dest="broken", choices=sorted(BREAKS))
    ap.add_argument("--kill", action="store_true", help="the server is killed in the middle: no request that was answered may be lost")
    ap.add_argument("--sites", action="store_true", help="the example sites instead, with many visitors")
    ap.add_argument("--ways", action="store_true", help="with --errors: which ways out were not walked")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--disk", choices=["refuses", "is full", "breaks"], help="with --errors: each time the disk refuses everything for some seconds, or is full (Linux), or breaks at each step of one request")
    ap.add_argument("--group", action="store_true", help="with --errors: requests that share a commit, which fails at each of its places")
    ap.add_argument("--kind", type=int, choices=range(1, 7), help="with --errors: only this kind of error")
    ap.add_argument("--rules", type=int, default=0, help="only the cases of the rule, so many times; with the limits of --errors when that is given too")
    ap.add_argument("--errors", type=int, default=0, help="so many errors in one long run")
    a = ap.parse_args()
    children.end_with_me()
    bad = empty = 0
    if a.disk == "is full" and not os.environ.get("SMALL_DISK"):
        # A disk of 6 MB, in a namespace of this program alone.
        d = tempfile.mkdtemp()
        cmd = 'mount -t tmpfs -o size=6m small "$0" && exec "$@"'
        env = dict(os.environ, SMALL_DISK=d)
        return subprocess.run(["unshare", "-Urm", "sh", "-c", cmd, d, sys.executable] + sys.argv, env=env).returncode
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        env = dict(os.environ, LYCHEE_STD=many_std(tmp, a.broken, errors=("refuse" if a.disk in ("refuses", "is full") else a.errors > 0)))
        if a.sites:
            return 0 if sites(tmp, env, a.clients) else 1
        # The cases of the rule one by one, then sites at random.
        src, exe = os.path.join(tmp, "rules.lych"), os.path.join(tmp, "rules" + EXE)
        open(src, "w", newline="\n").write(RULES)
        subprocess.run([LYCHEE, "build", src, "-o", exe], env=env, check=True, stdout=subprocess.DEVNULL)
        told = []
        for k in range(a.rules or 1):
            d = tempfile.mkdtemp(dir=tmp)
            try:
                r = subprocess.run([exe, os.path.join(d, "r")], capture_output=True, text=True, timeout=120)
                said = r.stdout + r.stderr[-1000:]
                if r.returncode != 0:
                    said += "\nWRONG the rules ended with %s" % r.returncode
            except subprocess.TimeoutExpired as e:
                text = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else e.stdout or ""
                said = text + "\nWRONG the rules have no end after 120 s"
            shutil.rmtree(d, ignore_errors=True)
            print(said.strip())
            if "rules, 0 wrong" not in said or "WRONG" in said:
                told.append("run %d: %s" % (k + 1, "; ".join(x for x in said.split("\n") if x.startswith("WRONG")) or said.strip()[-300:]))
        if a.rules:
            print("\n".join(told + ["%d runs of the rules, %d wrong" % (a.rules, len(told))]))
            return 1 if told else 0
        if told:
            bad += 1
            if a.broken:
                return 1
        src, exe = os.path.join(tmp, "site.lych"), os.path.join(tmp, "site" + EXE)
        open(src, "w", newline="\n").write(SITE)
        subprocess.run([LYCHEE, "build", src, "-o", exe], env=env, check=True, stdout=subprocess.DEVNULL)
        for seed in range(a.first, a.first + a.seeds) if a.errors else []:
            t = time.time()
            run, wrong, said, ends, walked = errors(os.environ.get("SMALL_DISK") or tmp, exe, seed, a)
            seen = {}
            for x in said.split("\n"):
                m = re.search(r"(another thread writes|injected|stack overflow|cannot [a-z]+|database used after|answered 500|transaction of the database open)", x)
                if m:
                    seen[m.group(1)] = seen.get(m.group(1), 0) + 1
            print("seed %d: %s, %d errors in %d s, %d requests, %d pages compared, started again %d times, databases opened again %d times; %s" % (seed, "ok" if not wrong else "%d WRONG: %s" % (len(wrong), "; ".join(wrong[:4])[:900]), a.errors, time.time() - t, len(run.sent), len(run.seen), ends, said.count("and is open again"), sorted(seen.items())))
            bad += bool(wrong)
            if wrong:
                print("  server: " + said[-700:].replace("\n", " | "))
            left = [x for k, x in db_threads.WAYS.items() if k not in walked]
            if a.ways:
                print("walked %d of %d ways out; not:\n  %s" % (len(walked), len(db_threads.WAYS), "\n  ".join(left)))
            sys.stdout.flush()
        for seed in range(a.first, a.first + a.seeds) if not a.errors else []:
            run, wrong, said = one(tmp, exe, seed, a.ops, a.clients, a.kill)
            for _ in range(3):
                # Windows gave a connection up, after 19 s in which the system on the other side took no byte: again.
                if os.name != "nt" or not any("ConnectionResetError(10054" in x for x in run.wrong):
                    break
                Conn.reset += 1
                run, wrong, said = one(tmp, exe, seed, a.ops, a.clients, a.kill)
            again = said.count("answered 500")
            if wrong:
                bad += 1
                print("seed %d: %d wrong: %s" % (seed, len(wrong), "; ".join(wrong[:4])[:900]))
                odd = [x for x in said.split("\n") if x and "as planned" not in x and "division by zero" not in x and "transaction of the database open" not in x and not x.startswith(("  at ", "another thread"))]
                print("  server: " + " | ".join(odd[:5])[:900])
                if a.broken:
                    break
                if a.kill:
                    kept = tempfile.mkdtemp()
                    for f in ("site.db", "site.db-wal"):
                        shutil.copyfile(os.path.join(tmp, "left-" + f), os.path.join(kept, f))
                    print("  the files are in " + kept)
            elif not run.seen and a.kill:
                # Killed before the first page; more than a few of these, and the test says nothing.
                empty += 1
                bad += empty * 2 > a.seeds
            elif not run.seen:
                bad += 1
                print("seed %d: nothing was tested" % seed)
            elif seed == a.first:
                print("seed %d: ok, %d requests, %d pages compared, %d conflicts answered 500; %s" % (seed, a.ops * a.clients, len(run.seen), again, sorted(run.codes.items())))
            sys.stdout.flush()
    if Conn.again or Conn.reset:
        print("the network of this machine: %d connections were tried again, and %d were reset" % (Conn.again, Conn.reset))
    if empty:
        print("%d were killed before the first page" % empty)
    # Last, because who runs many tests shows only the end of each.
    for x in told:
        print("the rules, " + x)
    print("%d seeds, %d wrong" % (a.seeds, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
