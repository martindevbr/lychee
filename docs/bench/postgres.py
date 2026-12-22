"""std/postgres beside libpq from C, against a server of tests/tools/pg_server.py. Linux.

    python3 docs/bench/postgres.py [--rounds N] [path to lychee]
"""
import argparse
import os
import statistics
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tests", "tools"))
import pg_server  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--rounds", type=int, default=7)
p.add_argument("lychee", nargs="?", default=os.path.join(ROOT, "target", "release", "lychee"))
a = p.parse_args()

with tempfile.TemporaryDirectory() as tmp, pg_server.Server() as s:
    subprocess.run([a.lychee, "build", os.path.join(HERE, "postgres.lych"), "-o", tmp + "/l"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["cc", "-O2", os.path.join(HERE, "postgres.c"), "-o", tmp + "/c", "/usr/lib/x86_64-linux-gnu/libpq.so.5"], check=True)
    s.sql("create table items (id serial primary key, name text, price float8, note text); insert into items (name, price, note) select 'item number ' || i, i / 7.0, case when i % 3 = 0 then 'a note' end from generate_series(1, 200000) i; analyze items; grant all on items to public; create table fresh (name text, price float8); grant all on fresh to public", "shop")
    tls = s.url("tls", "sslmode=verify-full&sslrootcert=" + s.root, "localhost")
    print("| | std/postgres | libpq |\n|---|---|---|")
    for title, lychee, c, n, url in [
        ("one row by its key, 5,000 times", "one", "one", 5000, s.url()),
        ("the same over TLS", "one", "one", 5000, tls),
        ("200,000 rows as maps", "maps", "rows", 200000, s.url()),
        ("200,000 rows as structs", "structs", "rows", 200000, s.url()),
        ("10,000 inserts in a transaction", "insert", "insert", 10000, s.url()),
        ("10,000 inserts with pg_exec_many", "many", None, 10000, s.url()),
    ]:
        t = {"l": [], "c": []}
        for _ in range(a.rounds):
            for k, way in (("l", lychee), ("c", c)):
                if way:
                    s.sql("truncate fresh", "shop")
                    r = subprocess.run([tmp + "/" + k, url, way, str(n)], capture_output=True, text=True)
                    if r.returncode:
                        sys.exit(r.stderr)
                    t[k].append(int(r.stdout.split()[0]))
        print("| %s | %s | %s |" % (title, *["%d ms" % statistics.median(t[k]) if t[k] else "" for k in "lc"]), flush=True)
