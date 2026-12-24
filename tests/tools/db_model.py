"""Random work on std/db, compared with a map, on a copy of std/ whose limits are tiny.

    python tests/tools/db_model.py [--seeds 20] [--first 1] [--steps 4000]

Transactions spill to the log after 8 changed pages, the log starts again after 90 KB and the
cache has 12 frames, so what happens to a database of gigabytes happens to one of a megabyte.
After each transaction, commit, rollback, compaction and opening the content has to be that of the
map, and the pages of the file have to add up: each in the tree or on the free list, once, with
keys in order and no more in a page than fits. Needs target/release/lychee.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + EXE)

LIMITS = {"__DB_FRAMES": 12, "__DB_NODES": 6, "__DB_LOG_LIMIT": 90000, "__DB_DIRTY": 8, "__DB_PENDING": 50}

VERIFY = '''
// ---- added by tests/tools/db_model.py ----
fn db_verify(db Db) str {
	if db.depth > 0 { return "inside a transaction" }
	seen := make([]int, db.npages)
	why := __verify_page(db, db.root, "", "", seen, 0)
	if why != "" { return why }
	free := 0
	p := db.free
	while p != 0 {
		if p < 0 || p >= db.npages || seen[p] != 0 { return "page ${p} is free and used" }
		seen[p] = 1
		n := __db_view(db, p)
		if n.kind != 4 { return "page ${p} on the free list has kind ${n.kind}" }
		p = n.next
		free += 1
	}
	if db.nfree >= 0 && db.nfree != free { return "${free} free pages, not ${db.nfree}" }
	for i in 1..db.npages {
		if seen[i] == 0 { return "page ${i} is lost" }
	}
	if __os_size(db.fd) < db.npages * 4096 { return "the file is shorter than its pages" }
	return ""
}

fn __verify_page(db Db, p int, lo str, hi str, seen []int, depth int) str {
	if p <= 0 || p >= db.npages || seen[p] != 0 { return "page ${p} is used twice or does not exist" }
	seen[p] = 1
	n := __db_view(db, p)
	if n.size != __db_node_size(n) || n.size > 4096 { return "page ${p} says ${n.size} bytes" }
	for i, k in n.keys {
		if k < lo || (hi != "" && k >= hi) || (i > 0 && n.keys[i - 1] >= k) { return "a key out of place in page ${p}" }
	}
	if n.kind == 2 {
		if len(n.kids) != len(n.keys) + 1 { return "page ${p}: ${len(n.kids)} children, ${len(n.keys)} keys" }
		for i, c in n.kids {
			a := lo
			b := hi
			if i > 0 { a = n.keys[i - 1] }
			if i < len(n.keys) { b = n.keys[i] }
			why := __verify_page(db, c, a, b, seen, depth + 1)
			if why != "" { return why }
		}
		return ""
	}
	if n.kind != 1 { return "page ${p} of the tree has kind ${n.kind}" }
	for o in n.ovf {
		q := o >> 32
		left := o & 4294967295
		while q != 0 {
			if seen[q] != 0 { return "page ${q} is used twice" }
			seen[q] = 1
			c := __db_view(db, q)
			left -= len(c.data)
			q = c.next
		}
		if left != 0 { return "an overflow chain of another length" }
	}
	return ""
}

fn db_file_pages(db Db) int { return db.npages }
fn db_spilled(db Db) bool { return len(db.sums) > 0 }
fn db_leave(db Db) {
	__os_close(db.fd)
	__os_close(db.wal)
}
'''

PROGRAM = '''import "std/db"
import "std/fs"

struct R { s int }

fn next(r R, n int) int {
	r.s = wrapping_add(wrapping_mul(r.s, 6364136223846793005), 1442695040888963407)
	return ((r.s >> 33) & 0x3FFFFFFF) % n
}

fn key(r R) str {
	n := next(r, 400)
	if n % 9 == 0 { return "k${n}-${repeat("long", 60 + n % 170)}" }
	return "k${n}"
}

fn value(r R, step int) str {
	k := next(r, 20)
	if k == 0 { return repeat("${step}.", 300 + next(r, 5000)) }
	return repeat("${step},", next(r, 60))
}

fn same(db Db, m map[str]str, row map[str]str, step int) ! {
	why := db_verify(db)
	if why != "" { fail "step ${step}: ${why}" }
	items := db_scan(db, "", "", 0)
	if len(items) != len(m) { fail "step ${step}: ${len(items)} keys, not ${len(m)}" }
	for it in items {
		if (m[it.key] or "?") != it.value { fail "step ${step}: another value for ${it.key}" }
	}
	if db_count(db, Query{table: "t"}) != len(row) { fail "step ${step}: ${db_count(db, Query{table: "t"})} rows, not ${len(row)}" }
	for g in 0..5 {
		want := 0
		for id, v in row {
			if v == "g${g}" { want += 1 }
		}
		got := db_select(db, Query{table: "t", where: "group", eq: "g${g}"})
		if len(got) != want { fail "step ${step}: ${len(got)} rows of g${g} in the index, not ${want}" }
		for x in got {
			if (row[x["id"]] or "") != "g${g}" { fail "step ${step}: a wrong row in the index" }
		}
	}
}

fn copy(m map[str]str) map[str]str {
	out := make(map[str]str)
	for k, v in m { out[k] = v }
	return out
}

fn main() ! {
	a := args()
	r := R{s: parse_int(a[1])? * 7919}
	steps := parse_int(a[2])?
	db := db_open(a[0])?
	db_index(db, "t", "group")?
	m := make(map[str]str)
	row := make(map[str]str)
	was := copy(m)
	was_row := copy(row)
	inside := false
	spills := 0
	shrunk := 0
	rolled := 0
	for step in 0..steps {
		// Times of growing and of shrinking.
		shrink := (step / 700) % 2 == 1
		what := next(r, 100)
		if what < 45 {
			k := key(r)
			if shrink && next(r, 5) > 0 {
				found := db_delete(db, k)?
				if found != has(m, k) { fail "step ${step}: delete" }
				if found { delete(m, k) }
			} else {
				v := value(r, step)
				db_put(db, k, v)?
				m[k] = v
			}
		} else if what < 75 {
			if !shrink || next(r, 5) == 0 {
				g := "g${next(r, 5)}"
				id := db_insert(db, "t", db_fields(["group", g, "text", value(r, step)]))?
				row[str(id)] = g
			} else if len(row) > 0 {
				ids := keys(row)
				id := ids[next(r, len(ids))]
				if next(r, 3) == 0 {
					db_update(db, "t", parse_int(id)?, db_fields(["group", "g4"]))?
					row[id] = "g4"
				} else {
					if !db_remove(db, "t", parse_int(id)?)? { fail "step ${step}: remove" }
					delete(row, id)
				}
			}
		} else if what < 84 {
			k := key(r)
			if (db_get(db, k) or "none") != (m[k] or "none") { fail "step ${step}: ${k} reads as another" }
		} else if what < 86 {
			g := "g${next(r, 5)}"
			want := 0
			for id, v in row { if v == g { want += 1 } }
			if db_count(db, Query{table: "t", where: "group", eq: g}) != want { fail "step ${step}: count" }
		} else if inside && what < 92 {
			if db_spilled(db) { spills += 1 }
			if next(r, 3) == 0 {
				db_rollback(db)
				m = was
				row = was_row
				rolled += 1
			} else {
				db_commit(db)?
			}
			inside = false
			same(db, m, row, step)?
		} else if !inside && what < 95 {
			was = copy(m)
			was_row = copy(row)
			db_begin(db)
			inside = true
		} else if !inside && what == 95 {
			before := db_file_pages(db)
			db_compact(db)?
			if db_file_pages(db) < before { shrunk += 1 }
			same(db, m, row, step)?
			if file_size(a[0])? != db_file_pages(db) * 4096 { fail "step ${step}: the file was not cut" }
		} else if !inside && what == 96 {
			if next(r, 2) == 0 { db_close(db) } else { db_leave(db) }
			db = db_open(a[0])?
			same(db, m, row, step)?
		}
	}
	if inside { db_commit(db)? }
	same(db, m, row, steps)?
	db_close(db)
	println("ok, ${spills} spilled, ${rolled} rolled back, ${shrunk} times smaller")
}

fn file_size(path str) !int { return len(read_file(path)?) }
'''


def small_std(tmp):
    """A copy of std/ with tiny limits and the check of the pages."""
    std = os.path.join(tmp, "std")
    shutil.copytree(os.environ.get("LYCHEE_STD") or os.path.join(ROOT, "std"), std)
    p = os.path.join(std, "db.lych")
    s = open(p, encoding="utf-8").read()
    for name, n in LIMITS.items():
        s, k = re.subn(r"const %s = \d+" % name, "const %s = %d" % (name, n), s)
        assert k == 1, name
    # The memory of this machine does not count.
    assert "__os_memory() / 98304" in s
    s = s.replace("__os_memory() / 98304", "0")
    open(p, "w", encoding="utf-8", newline="\n").write(s + VERIFY)
    return std


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--steps", type=int, default=4000)
    a = ap.parse_args()
    tmp = tempfile.mkdtemp()
    env = dict(os.environ, LYCHEE_STD=small_std(tmp))
    src = os.path.join(tmp, "model.lych")
    open(src, "w", newline="\n").write(PROGRAM)
    exe = os.path.join(tmp, "model" + EXE)
    check = env.get("LYCHEE_INTERP")
    if not check:
        subprocess.run([LYCHEE, "build", src, "-o", exe], env=env, check=True, stdout=subprocess.DEVNULL)
    bad = 0
    for seed in range(a.first, a.first + a.seeds):
        for f in ("m.db", "m.db-wal"):
            if os.path.exists(os.path.join(tmp, f)):
                os.remove(os.path.join(tmp, f))
        r = subprocess.run(([LYCHEE, "run", src] if check else [exe]) + ["m.db", str(seed), str(a.steps)], cwd=tmp, env=env, capture_output=True, text=True)
        said = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or not said.startswith("ok"):
            bad += 1
            print("seed %d: %s" % (seed, said[-1500:]))
        elif seed == a.first:
            print("seed %d: %s" % (seed, said))
    shutil.rmtree(tmp, ignore_errors=True)
    print("%d seeds of %d steps, %d wrong" % (a.seeds, a.steps, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
