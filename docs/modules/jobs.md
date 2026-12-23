# std/jobs

Work for later, kept in a table of [std/db](db.md) until it is done: **every job is done at least once**, also when the program is killed in the middle, so the work of a job must be safe to repeat.

```
import "std/db"
import "std/jobs"

struct Mail { to str  text str }

// On a thread of its own, without the database.
fn work(job Job) !str {
	m := job_data[Mail](job)?
	r := http_fetch("POST", MAIL_API, {"Idempotency-Key": "mail-${job.id}"}, json_encode(m))?
	if r.status >= 300 { fail "status ${r.status}" }
	return r.body
}

// On the thread of the database, in one transaction with the end of the job.
fn done(db Db, job Job, out str) ! {
	db_insert(db, "sent", {"job": "${job.id}", "answer": out})?
}

fn main() ! {
	db := db_open("app.db")?
	j := jobs_new(db, work, done)?
	job_add(db, "mail", Mail{to: "ann@example.com", text: "hi"})?
	jobs_run(j)?                 // until Ctrl+C or SIGTERM
	db_close(db)
}
```

```
job_add(db Db, kind str, data) !int              adds a job, returns its id; data is any value
job_add_at(db Db, kind str, data, at int) !int   due at a time, in seconds since 1970
job_data[T](job Job) !T                          the data as the type it was added with
job_again(db Db, id int) !bool                   puts a job that failed for good back into the queue
jobs_new(db Db, work, done) !Jobs                one for a Db; j.threads j.tries j.pause can be set
jobs_every(j Jobs, kind str, seconds int) !      a job at each multiple of so many seconds
jobs_daily(j Jobs, kind str, clock str, zone Zone) !    a job each day, "06:00" in the zone
jobs_run(j Jobs) !                               runs jobs until the program is asked to stop
jobs_serve(j Jobs, inbox chan M, on fn(Db, M) !) !      the same, and answers messages
jobs_step(j Jobs) !int                           one round, for a loop of your own; ms to wait at most

struct Job { id int, kind str, data str, try int, due int }
```

`work` gets every kind of job and looks at `job.kind`. `done` may do nothing: `fn done(db Db, job Job, out str) ! { }`. A job that only works on the database does it there, and then it happens exactly once.

## Safe to repeat

A job runs again when `work` or `done` fails and when the program ends before `done` is on the disk: a mail may have gone out a moment before. Three ways to live with that:

- Give the receiver `job.id`, the same at every try and never used for another job, as the header `Idempotency-Key` that many services understand, or as a part of a file name.
- Do in `done` what belongs in the database: it is written together with the end of the job, or not at all.
- Set, do not add: "the balance of May is 120", not "20 more".

## Adding jobs

A job added inside `db_transaction` is kept or dropped with the rest of the transaction: an order without its mail, or a mail without its order, cannot be. Any thread that has a copy of the `Db` can add jobs; the thread of `jobs_run` or `jobs_serve` finds them within a second. Or the other threads, such as the handlers of `http_serve`, send a message to the thread that has the database:

```
fn owner(inbox chan Ask) ! {
	db := db_open("app.db")?
	jobs_serve(jobs_new(db, work, done)?, inbox, answer)?      // fn answer(db Db, m Ask) !
	db_close(db)
}

fn main() ! {
	inbox := make(chan Ask)
	t := spawn(owner, inbox)
	http_serve(8080, handle, inbox)?      // fn handle(req Request, inbox chan Ask) !Response
	close(inbox)
	wait(t)
}
```

[examples/reports.lych](../../examples/reports.lych) is a whole service of this form. The thread stays free for messages while jobs run. An error of `answer` goes to the log; a runtime error in it ends the program, one in `work` or `done` is a failure of the job.

## Failures

After a failure the job waits 10 seconds (`j.pause`), then four times as long each time, up to a day. After 8 tries (`j.tries`), some 15 hours, it stays in the table with `at` as `failed` and the last `error`. Each failure is a line of [std/log](log.md) with `request=job-ID`. A program that ends during a job counts as a failure of it, so a job that kills the program is given up in the end too.

```
db_select(db, Query{table: "jobs", where: "at", eq: "failed"})     // to look at
job_again(db, id)?                                                  // all tries again, the same id
db_remove(db, "jobs", id)?                                          // or forget it
```

`j.threads` is how many jobs run at once, 1 at first. Jobs start in the order in which they are due, those of the same second in the order in which they were added. Nothing stops a job that hangs: give what it calls a limit of time, as the http client has.

## Times that come again

`jobs_every` and `jobs_daily` are called at each start of the program; what the program does not name any more stops. The data of such a job is `null`, and `job.due` is the time it was meant for.

- After a pause of the program, one job is added for the last time missed, not one for each.
- A turn is left out while the job of the one before still waits or runs.
- The first time of a new entry is its next one.
- **Summer time:** a daily job runs once on each day. A time that clocks skip is taken an hour later, and one that they show twice the first time.
- **Clocks that are set back:** a daily job that has run does not run again, and pauses after a failure do not get longer. While the clock shows a year before 2026 it counts as not set, and no such job is added.

## The end of the program

Once the program is asked to stop (`stopping()`), or the channel of `jobs_serve` is closed, no job starts; the jobs in progress end, and the call returns. A long job can look at `stopping()` itself and `fail`: it is tried again after the next start.

## How it was tested, and limits

`tests/tools/jobs_kill.py` kills a program at random moments while it adds and runs jobs: in 160 kills none was lost, and none ended twice. Beside that, `tests/jobs.lych` moves the clock through changes to and from summer time and back by minutes and by years.

- The queue is the table `jobs` with an index on `at`: finding the next job takes the same time whatever waits. A job costs two transactions, about 2.4 ms where a commit takes 0.4 ms; 400 jobs a second were measured, and 45 while other programs kept the disk busy.
- One program at a time has the database, so one program runs its jobs.
- Times are whole seconds.
- With `web_serve` the handler has the database, and nothing calls `jobs_step` between requests: use `http_serve` and `jobs_serve`.
