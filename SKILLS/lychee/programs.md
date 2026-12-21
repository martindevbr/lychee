# Programs: command line, files, JSON, threads

## Command line

`main` that fails exits with 1 and a trace, so messages for the user are printed by hand. Usage errors go to standard error with code 2.

```lychee
import "std/fs"

fn usage() { eprintln("usage: count FILE [TOP]") }

fn count(text str) map[str]int {
	m := make(map[str]int)
	for w in split(replace(text, "\n", " "), " ") {
		if w != "" { m[w] = (m[w] or 0) + 1 }
	}
	return m
}

fn main() {
	a := args()
	if len(a) < 1 || len(a) > 2 {
		usage()
		exit(2)
	}
	top := 10
	if len(a) == 2 {
		top = parse_int(a[1]) catch e {
			usage()
			exit(2)
		}
	}
	text := read_file(a[0]) catch e {
		eprintln("error: ${e}")
		exit(1)
	}
	m := count(text)
	words := keys(m)
	sort(words, (x, y) => m[x] > m[y] || (m[x] == m[y] && x < y))
	for w in words[..min(top, len(words))] { println("${pad_left(str(m[w]), 6)} ${w}") }
}

test "count" { assert count("b a\nb")["b"] == 2 }
```

Standard input: `split(read_all(), "\n")` ends with an empty piece, and lines from Windows end in `\r`; `trim(line)` removes it. Line by line, to answer before the input ends:

```lychee
fn main() {
	while true {
		if line := read_line() { println(upper(line)) } else { break }
	}
}
```

## Data kept between runs

One JSON file is enough for a small tool. A struct holds the whole state, so escaping and types are taken care of. Use `std/db` when there are many rows or a crash must lose nothing.

```lychee
import "std/fs"
import "std/json"

struct Task {
	id int
	text str
	done bool
}

struct Data {
	next int
	tasks []Task
}

fn load(path str) !Data {
	if !file_exists(path) { return Data{next: 1} }
	return json_decode[Data](read_file(path)?)
}

fn save(path str, d Data) ! {
	write_file(path + ".tmp", json_encode(d))?
	move_file(path + ".tmp", path)?
}

test "save and load" {
	d := load("skill-test.json")?
	append(d.tasks, Task{id: d.next, text: "say \"hi\""})
	d.next += 1
	save("skill-test.json", d)?
	assert load("skill-test.json")? == d
	delete_file("skill-test.json")?
}
```

## JSON

Decode into structs: `json_decode[[]Order](text)?` checks every type and names the wrong field. A field that may be missing or null is `?T`, also `?int`; keys that no field has are skipped. Only when the shape is unknown, walk it:

```lychee
import "std/json"

fn name_of(text str) !str {
	user := json_get(json_parse(text)?, "user") or JNull
	match (json_get(user, "name") or JNull) {
		JStr(s) { return s }
		else { fail "no name" }
	}
}

test "name" { assert name_of("{\"user\": {\"name\": \"Ann\"}}")? == "Ann" }
```

## Threads

Split the work into jobs, let `cpus()` workers take them from one channel, and collect from another. Values are copied when they cross, so send indexes or ranges, not large lists. A failure inside a thread cannot reach `main` by itself: send it as a result. A runtime error in any thread ends the program.

```lychee
struct Job {
	lo int
	hi int
}

struct Pool {
	jobs chan Job
	results chan int
}

fn work(p Pool) {
	for j in p.jobs {
		n := 0
		for i in j.lo..j.hi { n += i % 7 }
		send(p.results, n)
	}
}

fn main() ! {
	p := Pool{jobs: make(chan Job), results: make(chan int)}
	for i in 0..cpus() { spawn(work, p) }
	for i in 0..100 { send(p.jobs, Job{lo: i * 1000, hi: (i + 1) * 1000}) }
	close(p.jobs)
	total := 0
	for i in 0..100 { total += recv(p.results)? }
	println(total)
}
```

It prints:

```text
299995
```
