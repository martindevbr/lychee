---
name: lychee
description: Write, run, test, fix, port and debug programs in Lychee, the small compiled language of .lych files. Load it before the first line of Lychee, whenever a task names Lychee, touches a .lych file or a project with lychee.mod, or needs the `lychee` command, and for any question about the language. Models were not trained on Lychee, so do not write it from memory. Not for lychee the fruit.
---

# Lychee Lang

A small compiled language, statically typed: Go without its ceremony. What is not said here works as in Go, or the compiler says what to write. Files end in `.lych`; `lychee run f.lych a b` compiles and runs, `lychee test f.lych` runs the `test` blocks.

This page is enough for most programs of one file: files, JSON, arguments, HTTP requests, a database, dates, CSV. Write the whole file and run it early on a sample input: every slip comes back in one line with its `fix:`, all of them in one round.

```
import "std/fs"
import "std/json"

const FILE = "library.json"

struct Book { id int  title str  tags []str  reader ?str }    // ?str: a str or none

struct Library { next int  books []Book }

enum Order { Add(str), Lend(int, str) }

fn load() !Library {                                      // `!`: may fail
	if !file_exists(FILE) { return Library{next: 1} }     // fields left out are zero, "", [], none
	return json_decode[Library](read_file(FILE)?)         // `?` passes the error up; a field missing in the text fails, unless it is ?T
}

fn parse(line str) !Order {
	w := split(trim(line), " ")
	if w[0] == "add" && len(w) > 1 { return Add(join(w[1..], " ")) }
	if w[0] == "lend" && len(w) == 3 { return Lend(parse_int(w[1])?, w[2]) }
	fail "bad line: ${line}"
}

fn main() ! {                                             // an error leaves main: `error: ...` on stderr, exit code 1
	lib := load()?
	for line in lines(read_all()) {                       // all of stdin; args() are the arguments
		order := parse(line) catch e {                    // or: `or default`, `or none`, `or return`, `or continue`
			eprintln(e)
			continue
		}
		match order {
			Add(title) {
				append(lib.books, Book{id: lib.next, title: title})
				lib.next += 1
			}
			Lend(id, who) {
				for b in lib.books { if b.id == id { b.reader = who } }    // changes the one in the list
			}
		}
	}
	count := {}
	for b in lib.books {
		if r := b.reader { count[r] = (count[r] or 0) + 1 }
	}
	names := keys(count)
	sort_by(names, n => [-count[n]])                      // changes names; most first, ties stay in order
	for n in names { println("${pad_right(n, 10)} ${fmt(float(count[n]) / 7, 2)}") }
	write_file(FILE, json_encode(lib))?
}

test "parse" {
	assert error_of(parse("x")) == "bad line: x"
	assert_stops("out of bounds", () => [1][5])?  // a runtime error with these words
}
```

## What would surprise you

- Structs, lists and maps are references: `b := a` is the same one. `S{...a, x: 1}` is new, with the other fields of a, of any struct. `xs[a..b]` is a copy; `xs[a..b] = ys` replaces as many.
- `m[k]` without the key stops the program, as an index out of range, a division by zero, an int overflow and a failed `assert` do (exit code 2). Write `m[k] or 0`, `if v := m[k] { }`, `has(m, k)`.
- `s[i]` and `'a'` are bytes, and text takes a byte as its number: `t += chr(s[i])`. For long texts `push(buf, s)` on a `[]byte`, then `str(buf)`. `"${x}"` takes any value: floats as `1.0`, an optional text with quotes.
- Maps keep the order of insertion. A key is an int, a str or a struct of such fields: `seen[Cell{x: 1, y: 2}] = true`. `==` compares lists and structs by content.
- There are no globals but `const`, and one result per function: return a struct. `if` and `match` give no value.
- `defer close(h)` runs when its block (not the function) ends; `errdefer undo(h)` only on an error.
- Types: `int float byte bool str []T map[K]V ?T chan T fn(int) str`; generic `fn first[T](xs []T) ?T`, `struct Pair[A, B] { a A  b B }`. A field may have its own value: `n int = 3`.
- A default or an exit follows `or` without braces: `or 0`, `or none`, `or return`, `or continue`, `or fail "no ${x}"`. Several statements need `catch`: `x := f() catch e { eprintln(e); return }`, whose block leaves or ends with a value.
- `if v := x or none { }` always works: for a `?T`, for `m[k]` and for a call that may fail. Before a comparison use parentheses: `(m["a"] or "") == s`.
- A variable with its type: `var n ?int = none`, `var xs []Row = []`; `[]` and `{}` alone take their type from the first use.
- `fail "text"` works only in a function declared with `!`. An error that leaves main prints `error: text` and exits with 1; for another code `work() catch e { eprintln(e); exit(3) }`.
- Names of variants are global and differ from those of structs: `enum Command { Add(AddArgs), List }`.

## Core functions

```
print println eprintln (any values, a space between)   read_line() ?str   env(name) ?str   exit(code)
parse_int(s) !int   parse_float(s) !float   fmt(x, decimals) str   int float byte str round floor ceil   random(n)
is_digits(s) is_utf8(s)   is_digit is_letter is_space (c byte)   min max abs sqrt   sum min_of max_of (xs)
append(xs, v)  append(xs, ys...)  remove(xs, i)  pop(xs)  clear(xs or m)  reverse(xs)  swap(xs, i, j)  sort_ints(xs)  sort_strs(xs)
sort_by(xs, x => x.key)  sort(xs, (a, b) => a < b)   map(xs, f) filter any all  fold(xs, init, (acc, x) => ...)
make([]T, n, value)  make(map[K]V)  contains(xs, v)  bisect(sorted, v)   keys(m)  delete(m, k)
split(s, sep) join(xs, sep) trim lower upper  replace(s, old, new) repeat(s, n) pad_left(s, width) or (s, width, "0") pad_right
contains starts_with ends_with (s, part)  find(s, part) int, -1 if absent  find_from(s, part, start) find_last   bytes(s) []byte
sleep(ms)  time_us() (a clock in microseconds)
```

## The library in one look

Each line needs `import "std/NAME"`; `?` and `!` say what may be missing or fail.

```
fs     read_file(path) !str (any bytes)   write_file(path, text) !   replace_file(path, text) ! (never half written)   append_file(path, text) !
       file_exists is_dir (path) bool   file_size file_time (path) !int (ms)   list_dir(dir) ![]str
       files_below(dir) ![]str (all, sorted, as "sub/b.txt")   make_dir(path) !bool (with those above; true when new)
       delete_file(path) !   delete_tree(dir) !   copy_file move_file (from, to) !   make_temp_dir() !str
       path_join(a, b)  path_parent(p)  path_name(p)  path_ext(p) ".txt"       `/` works in paths on every system
json   json_encode(v) str   json_decode[Row](text) !Row, also [[]Row], [map[str]int]: checks the types; unknown keys are skipped
       json_decode[Dyn](text)? for unknown shapes: d.name, d.items[0], for x in d.rows { }, d.size or 10; it encodes back as it was
args   o := args_as[Opts]("wc FILES... [--out FILE] [--port N] [-v|--verbose]")      struct Opts { files []str  out ?str  port ?int  verbose bool }     without [ ] an option is required
       match args_as[Command]("todo --db FILE add TEXT | todo --db FILE list") { Add(o) { } List(o) { } }     // struct AddArgs { db str  text str }
       wrong arguments print what is wrong and exit with 2; each command names all its options
http   http_get(url) !Response   http_fetch(method, url, headers map[str]str, body str) !Response      .status .body .headers["retry-after"]
       any status is a result, redirects are followed (to another host without your headers); http_try(5, method, url, headers, body) ! repeats after 429, 5xx and lost connections; http_timeout(ms)
       a server: `lychee spec http`; sites: web
url    url_encode(s) str   query_parse(query) map[str]str
db     db := db_open(path)?     tables of structs with `id int` and int, float, bool, str, ?T of these:
       db_insert(db, "jobs", job) !int (the id, from 1)   db_update(db, "jobs", id, job) !   db_remove(db, "jobs", id) !
       db_row_as[Job](db, "jobs", id) !?Job   db_select_as[Job](db, Query{table: "jobs", where: "state", eq: "due", order: "at", limit: 9}) ![]Job
       db_transaction(db, () => { ... }) !      kept as a whole or not at all, also when the process is killed
time   unix_time() int (s)   unix_ms() int   time_ms() int (only for intervals)   d := date_from_unix(t) (UTC)   date_to_unix(d) int   .year .month .day .hour .minute .second
       date_format(d, "%Y-%m-%dT%H:%M:%S") str   date_parse(s, "%d/%b/%Y:%H:%M:%S %z") !Date (UTC)   date_parse_iso("2026-01-05") !Date
       iso_to_unix("2026-12-18T17:43:56Z") !int   date_add_days(d, n) Date
csv    csv_parse(text) ![][]str   csv_text(rows [][]str) str (with quotes where needed)
regex  re := regex_compile("^(\\S+) (\\d+)$")?     if m := regex_find(re, s) { m.groups[0] }: the first group; m.text is the whole match     regex_replace(re, s, "$1")
hash   sha256_hex(s) str      encoding   base64_encode(bytes(s)) str   base64_decode(s) ![]byte
```

Without an import: `run("cmd | more", RunOptions{input: "", timeout: 5000})?` goes through the shell, `run(["git", "log"])?` does not; `.code .out .err`.

## Modules

Only for what is not above, and all in one call: `lychee doc regex_find csv "child process" redirect` gives heads, errors and examples for names, modules and plain words; `lychee spec http` a whole module, `lychee start "the task in a few words"` a tested program close to it. There are also `pack` (numbers as 32-bit ones in a []byte, for WebGPU), `web` (sites with sessions and forms), `ws`, `wire` (functions of another program), `ui` (pages without JavaScript), `net`, `postgres`, `jobs`, `mail`, `ai`, `oauth`, `log`, `template`, `crypto`, `compress`, `zip`, `xlsx`, `pdf`, `math`, `big`, `decimal` (money), `linalg`, `sparse`, `solve`, `special`, `stats`, `fourier`, `heap`, `deque`, `chip`, `bus`, `extern` (C libraries; libraries for C and Python), `threads` (channels, `select`, signals), `proc`, `packages` (several files).

## More

No `lychee` command: [setup.md](setup.md). In a git project, before handover: `lychee review HEAD` prints new powers and untested lines.

| The task has | Open | Then, if needed |
|---|---|---|
| options, commands, other programs | [cli.md](cli.md) | `lychee spec args proc` |
| JSON of unknown shape, CSV, spreadsheets, money, dates, a database | [data.md](data.md) | `lychee spec db postgres time` |
| an HTTP API or client, WebSockets, sockets, work in the background | [services.md](services.md) | `lychee spec http ws net jobs log` |
| pages, forms, login, uploads | [websites.md](websites.md) | `lychee spec web oauth mail` |
| threads, all processors | [threads.md](threads.md) | `lychee spec threads` |
| matrices, statistics, equations, huge numbers | [numbers.md](numbers.md) | `lychee spec linalg solve stats big` |
| a microcontroller, WebAssembly | [chips.md](chips.md) | `lychee spec bus` |
| several files, packages, an existing project | [projects.md](projects.md) | |
| code to translate from another language | [porting.md](porting.md) | |
| an error without a useful `fix:`, a trace, a slow program | [debugging.md](debugging.md) | |
| a platform, protocol or library you are not sure of | [limits.md](limits.md) | |
