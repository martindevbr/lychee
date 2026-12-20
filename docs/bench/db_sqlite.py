"""The workloads of db.lych on SQLite, through Python's sqlite3 module.

Run: python db_sqlite.py [n] [dir] [journal] [cache MB]
journal is "wal" (journal_mode=WAL) or "delete" (the SQLite default). synchronous is
FULL in both, so every commit waits for the disk, as std/db does. The page cache is the
SQLite default (2 MB) unless a size is given; std/db keeps 16 MB of pages.
Reads run inside one transaction, so SQLite keeps its cache between statements.
"""
import os
import sqlite3
import sys
import time

n = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
folder = sys.argv[2] if len(sys.argv) > 2 else "."
journal = sys.argv[3] if len(sys.argv) > 3 else "wal"
cache_mb = int(sys.argv[4]) if len(sys.argv) > 4 else 0
path = os.path.join(folder, "bench.sqlite")


def key(i):
    return "k%9d" % ((i * 7919) % n)


def report(what, count, seconds):
    ms = max(int(seconds * 1000), 1)
    print(f"{what:<34} {count:>8} in {ms:>6} ms  {count * 1000 // ms:>9} per second")


def fresh():
    for p in (path, path + "-wal", path + "-shm", path + "-journal"):
        if os.path.exists(p):
            os.remove(p)
    con = sqlite3.connect(path, isolation_level=None)
    con.execute(f"pragma journal_mode={journal}")
    con.execute("pragma synchronous=full")
    if cache_mb:
        con.execute(f"pragma cache_size=-{cache_mb * 1024}")
    return con


con = fresh()
con.execute("create table kv (k text primary key, v text) without rowid")
t = time.perf_counter()
con.execute("begin")
con.executemany("insert into kv values (?, ?)", ((key(i), f"value of key number {i}") for i in range(n)))
con.execute("commit")
report("insert, one transaction", n, time.perf_counter() - t)

con.execute("begin")
t = time.perf_counter()
found = 0
for i in range(n):
    if con.execute("select v from kv where k = ?", (key(i * 13),)).fetchone() is not None:
        found += 1
report("point reads", n, time.perf_counter() - t)
assert found == n

t = time.perf_counter()
items = con.execute("select k, v from kv order by k").fetchall()
report("full scan", len(items), time.perf_counter() - t)

t = time.perf_counter()
got = 0
for i in range(1000):
    got += len(con.execute("select k, v from kv where k >= ? order by k limit 100", (key(i * 97),)).fetchall())
report("1000 scans of 100 keys", got, time.perf_counter() - t)
con.execute("commit")

t = time.perf_counter()
for i in range(1000):
    con.execute("insert or replace into kv values (?, ?)", (f"single{i}", "x"))
report("insert, one commit each", 1000, time.perf_counter() - t)
con.close()

con = fresh()
con.execute("create table notes (id integer primary key, user text, rank text, body text)")
con.execute("create index notes_user on notes (user)")
t = time.perf_counter()
con.execute("begin")
con.executemany("insert into notes (user, rank, body) values (?, ?, ?)",
                ((f"user{i % 1000}", str(i % 97), f"the text of note {i}") for i in range(n)))
con.execute("commit")
report("table insert with index, one tx", n, time.perf_counter() - t)

con.execute("begin")
t = time.perf_counter()
rows = 0
for i in range(1000):
    rows += len(con.execute("select * from notes where user = ? order by id", (f"user{i}",)).fetchall())
report("1000 indexed queries", rows, time.perf_counter() - t)

t = time.perf_counter()
for i in range(10000):
    if con.execute("select * from notes where id = ?", (1 + (i * 7919) % n,)).fetchone() is not None:
        rows += 1
report("rows by id", 10000, time.perf_counter() - t)

t = time.perf_counter()
top = con.execute("select * from notes where rank = '5' order by body limit 10").fetchall()
report("query on a field without index", n, time.perf_counter() - t)
con.execute("commit")
con.close()
for p in (path, path + "-wal", path + "-shm"):
    if os.path.exists(p):
        os.remove(p)
