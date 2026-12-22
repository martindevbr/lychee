"""Kills a program at random moments while std/jobs works, and looks for lost jobs.

The program adds orders, each with a job in the same transaction, runs jobs on two threads, some
of which fail at first, and says which orders it has added. It is killed after a few
milliseconds and started again on the same database, thousands of times. In the end the queue is
worked off, and then every order that was reported must be there, and each order must have

  - one row that `done` wrote in the transaction that ends the job: not none, not two;
  - at least one line in the file that `work` appends to, the effect outside of the database.

A kill keeps what the program has written; a power failure is the subject of db_power.py, and
std/jobs has nothing beside the transactions of std/db. Run from the repository root:

    python tests/tools/jobs_kill.py [--kills 2000] [--seed 1] [--lychee PATH]

Exit status 1 when something is lost or done twice.
"""
import argparse
import collections
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

import lychdiff

PROGRAM = r'''
import "std/db"
import "std/fs"
import "std/jobs"
import "std/log"

fn work(job Job) !str {
	if job.kind == "tick" { return "" }
	n := job_data[int](job)?
	append_file("${args()[0]}.effects", "${n} ${job.id} ${job.try}\n")?
	if n % 5 == job.try { fail "not yet" }
	if n % 3 == 0 { sleep(n % 4) }
	return "out ${n}"
}

fn done(db Db, job Job, out str) ! {
	if job.kind == "tick" { return }
	n := job_data[int](job)?
	if out != "out ${n}" { fail "wrong result" }
	db_insert(db, "done", {"n": str(n), "job": str(job.id)})?
	if n % 7 == job.try { fail "not at the end" }
}

fn main() ! {
	log_setup("off", false)?
	db := db_open(args()[0])?
	j := jobs_new(db, work, done)?
	j.threads = 2
	j.pause = 0
	j.tries = 1000000
	if args()[1] == "add" {
		jobs_every(j, "tick", 1)?
		while true {
			n := db_transaction(db, () => {
				n := db_insert(db, "orders", {"what": "x"})?
				job_add(db, "order", n)?
				return n
			})?
			println(n)
			flush()
			for i in 0..3 { jobs_step(j)? }
		}
	}
	while db_count(db, Query{table: "jobs"}) > 0 {
		jobs_step(j)?
		if j.running > 0 { sleep(1) }
	}
	orders := db_count(db, Query{table: "orders"})
	println("orders ${orders}")
	for r in db_select(db, Query{table: "done"}) { println("done", r["n"], r["job"]) }
	db_close(db)
}
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--kills", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--lychee", default=lychdiff.default_lychee())
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, "kill.lych")
    exe = os.path.join(tmp, "kill" + (".exe" if os.name == "nt" else ""))
    open(src, "w", newline="\n").write(PROGRAM)
    subprocess.run([os.path.abspath(a.lychee), "build", src, "-o", exe], check=True, stdout=subprocess.DEVNULL)
    wrong, reported, jobs, tries, killed, again = [], 0, 0, 0, 0, 0
    # How long a new database takes until the first order is reported.
    t0 = time.time()
    p = subprocess.Popen([exe, os.path.join(tmp, "first.db"), "add"], stdout=subprocess.PIPE)
    p.stdout.readline()
    first = time.time() - t0
    p.kill()
    p.communicate()
    part = 0
    # A new database now and then, so that a run does not get slower and small ones are met too.
    while killed < a.kills and not wrong:
        part += 1
        db = os.path.join(tmp, "k%d.db" % part)
        said = set()
        for _ in range(min(rnd.choice([1, 20, 200]), a.kills - killed)):
            out = open(os.path.join(tmp, "out"), "wb")
            p = subprocess.Popen([exe, db, "add"], stdout=out, stderr=subprocess.PIPE)
            time.sleep(first * rnd.uniform(0.5, 1) + rnd.choice([0.002, 0.01, 0.03, 0.06]) * rnd.random())
            p.kill()
            err = p.communicate()[1]
            out.close()
            killed += 1
            if err:
                wrong.append("the program said: " + err.decode(errors="replace"))
            for line in open(os.path.join(tmp, "out"), "rb").read().split(b"\n")[:-1]:
                said.add(int(line))
        r = subprocess.run([exe, db, "finish"], capture_output=True, timeout=600)
        if r.returncode != 0:
            wrong.append("the last run ended with %d: %s" % (r.returncode, r.stderr.decode(errors="replace")))
            break
        got = [line.split() for line in r.stdout.decode().splitlines()]
        orders = int(got[0][1])
        done = collections.Counter(int(g[1]) for g in got[1:])
        effects = collections.Counter()
        if os.path.exists(db + ".effects"):
            for line in open(db + ".effects"):
                effects[int(line.split()[0])] += 1
        if said and max(said) > orders:
            wrong.append("%d orders, but %d was reported" % (orders, max(said)))
        for n in range(1, orders + 1):
            if done[n] != 1:
                wrong.append("order %d: %d rows of done" % (n, done[n]))
            if effects[n] < 1:
                wrong.append("order %d: its work was never done" % n)
        reported += len(said)
        jobs += orders
        tries += sum(effects.values())
        # Work done more often than its planned failures ask for: the kill came in between.
        again += sum(1 for n in effects if effects[n] > 1 + (n % 5 != 0) + (n % 7 != 0))
    for w in wrong[:20]:
        print(w)
    shutil.rmtree(tmp, ignore_errors=True)
    print("std/jobs: %d kills, %d databases, %d jobs, %d reported before a kill, %d tries, %d jobs done again after a kill, %d problems"
          % (killed, part, jobs, reported, tries, again, len(wrong)))
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
