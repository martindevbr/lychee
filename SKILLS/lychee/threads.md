# Threads

Threads share nothing: `spawn(f, a, b)` and channels copy what they carry, so there are no locks and no races, and a struct or map changed in a thread changes there only. `f` is a named function, or a literal that captures nothing; it returns nothing, so it sends its result.

For a loop whose turns do not need each other, take `parallel for`: it runs on all processors, copies nothing, and the compiler checks that the turns share nothing they change.

```lychee
fn score(s str) int { return len(split(s, " ")) }

fn main() {
	texts := ["a b", "c", "d e f"]
	out := make([]int, len(texts))
	total := 0
	parallel for i, t in texts {
		out[i] = score(t)      // an element of its own
		total += out[i]        // also -=, *=, min, max, &&, ||
	}
	lens := parallel_map(texts, t => len(t))
	println(out, total, lens)
}
```

For work that goes on beside the rest, split it into jobs, let `cpus()` workers take them from one channel, and collect from another. Send indexes, ranges or paths rather than large lists. An error cannot leave a thread by itself: make it part of the result.

```lychee
struct Job { lo int  hi int }

struct Result { sum int  error ?str }

fn part(j Job) !int {
	if j.hi < j.lo { fail "bad range" }
	n := 0
	for i in j.lo..j.hi { n += i % 7 }
	return n
}

fn work(jobs chan Job, results chan Result) {
	for j in jobs {                                   // until closed and empty
		n := part(j) catch e {
			send(results, Result{error: e})
			continue
		}
		send(results, Result{sum: n})
	}
}

fn main() ! {
	jobs := make(chan Job)
	results := make(chan Result)
	for i in 0..cpus() { spawn(work, jobs, results) }
	for i in 0..100 { send(jobs, Job{lo: i * 1000, hi: (i + 1) * 1000}) }
	close(jobs)
	total := 0
	for i in 0..100 {                                 // one result for each job, in any order
		r := recv(results)?
		if e := r.error { fail e }
		total += r.sum
	}
	println(total)
}
```

It prints:

```text
299995
```

State that several threads change lives in one thread that owns it. The others ask, and send along the channel for the answer:

```lychee
struct Ask { name str  answer chan int }

fn counter(asks chan Ask) {
	seen := make(map[str]int)
	for a in asks {
		seen[a.name] = (seen[a.name] or 0) + 1
		send(a.answer, seen[a.name])
	}
}

fn hit(asks chan Ask, name str) !int {
	answer := make(chan int)
	send(asks, Ask{name: name, answer: answer})
	return recv(answer, 5000)?                        // fails after 5 s, or when closed and empty
}

test "counter" {
	asks := make(chan Ask)
	t := spawn(counter, asks)
	assert hit(asks, "a")? == 1 && hit(asks, "a")? == 2
	close(asks)
	wait(t)
}
```

- `make(chan T)` takes any number of values; `make(chan T, 100)` makes `send` wait at 100, for producers that are too fast.
- `select(a, b, ms)` gives 0 or 1 for the channel that can `recv`, -1 after `ms`.
- When `main` ends, all threads end: `wait(t)` or collect first.
- A runtime error in a thread ends the whole program (in a handler of `http_serve` only the request).
- An orderly end: loop `while !stopping()`, which turns true after Ctrl+C or SIGTERM.
- A `Db` of std/db may go to threads as it is: open it once.
