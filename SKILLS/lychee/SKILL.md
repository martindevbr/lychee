---
name: lychee
description: Write, run, test, fix, port and debug programs in Lychee, the small compiled language of .lych files. Load it before the first line of Lychee, whenever a task names Lychee, touches a .lych file or a project with lychee.mod, or needs the `lychee` command, and for any question about the language. Models were not trained on Lychee, so do not write it from memory. Not for lychee the fruit.
---

# Lychee

Statically typed, compiled, close to Go, with `?` for errors and `match` on enums as in Rust. This page is enough for a program on text, files and JSON; [More](#more) says what to open for anything else.

## Work loop

1. Write the whole file at once, after the pattern below. Do not weigh syntax or check it in your head: the compiler names every slip with its `fix:`, one line each.
2. Try it with one command: `lychee test main.lych && printf 'input\n' | lychee run main.lych args`. Both compile first.
3. Apply each `fix:` as written, all in one edit, and run again. Stop when the output is right.
4. Before you hand over a change in a git project: `lychee can --since HEAD`. Each line is something that the program can reach now and could not before; name those you meant, take out the others.

No `lychee` command: [setup.md](setup.md).

## The pattern

```lychee
import "std/fs"
import "std/json"

enum Event { Arrive(int, str), Leave(int) }

struct Parcel {
	id int
	city str
	left bool
	note ?str                                         // may be none
}

struct Depot { day int  parcels []Parcel }

fn load(path str) !Depot {                            // `!`: can fail
	if !file_exists(path) { return Depot{day: 1} }    // fields left out are zero, "", [], none
	return json_decode[Depot](read_file(path)?)       // `?` passes the error up; types are checked
}

fn parse(line str) !Event {
	w := filter(split(line, " "), x => x != "")       // words
	if len(w) == 3 && w[0] == "arrive" { return Arrive(parse_int(w[1])?, w[2]) }
	if len(w) == 2 && w[0] == "leave" { return Leave(parse_int(w[1])?) }
	fail "bad line: ${line}"
}

fn apply(d Depot, e Event) ! {                        // `!` alone: fails or returns nothing
	match e {
		Arrive(id, city) { append(d.parcels, Parcel{id: id, city: city}) }
		Leave(id) {
			for p in d.parcels {
				if p.id == id {
					p.left = true                     // changes the one in the list
					return
				}
			}
			fail "no parcel ${id}"
		}
	}
}

fn report(d Depot) []str {
	count := {}
	for p in d.parcels {
		if !p.left { count[p.city] = (count[p.city] or 0) + 1 }
	}
	cities := keys(count)
	sort_strs(cities)
	sort_by(cities, c => -count[c])                   // stable: most first, ties by name
	return map(cities, c => "${pad_right(c, 10)} ${count[c]}")
}

fn main() {
	a := args()                                       // without the program name
	if len(a) != 1 {
		eprintln("usage: depot FILE < events")
		exit(2)
	}
	d := load(a[0]) catch e {                         // e is the message; the block leaves or ends with a value
		eprintln("error: ${e}")
		exit(1)
	}
	for i, line in lines(read_all()) {                // standard input
		event := parse(line) catch e {
			eprintln("line ${i + 1}: ${e}")
			continue
		}
		apply(d, event) catch e { eprintln(e) }
	}
	for l in report(d) { println(l) }
	write_file(a[0], json_encode(d)) catch e { eprintln(e) }
}

test "depot" {
	d := Depot{}
	apply(d, parse("arrive 7 Oslo")?)?                // `?` works in tests
	assert report(d) == ["Oslo       1"]
	assert error_of(parse("arrive")) == "bad line: arrive"
	assert (parse_int("x") or 0) == 0
}
```

## What may differ from what you expect

- `x := 1` declares, `x = 2` assigns; one statement per line. There are no ternaries, tuples, `a, b = b, a`, default arguments, globals, `try`, or methods inside structs (`x.f()` calls the function `f(x)`). `if` and `match` give no value. `match` takes enums, int, byte and str: `A(n) | B(n) { }`, `"a" | "b" { }`. Parameters and fields: `a, b int`.
- Loops: `for x in xs`, `for i, x in xs`, `for k, v in m`, `for i in 0..n` (without n, no step), `while c`, `while line := read_line()`.
- `if v := m[k] { } else { }` for a key or any `?T`. `x or y` gives a default; also `or return z`, `or continue`, `or fail "message"`. It takes in all that follows: `(m[k] or 0) + 1`.
- These stop the program: `m[k]` without the key, also in `m[k] += 1` and `append(m[k], v)` (before it `if !has(m, k) { m[k] = [] }`); an index or slice out of range, so no `xs[-1]`, and `s[..min(9, len(s))]`; int overflow; division by zero.
- Lists, maps and structs are references: `b := a` shares, `a[..]` copies a list. `make([]int, n, 0)` is n zeros; `map(make([]int, n), _ => make([]int, m, 0))` is n rows of them.
- `s[i]` and `for c in s` give bytes: compare with `'a'`, back to text with `chr(c)`. Long texts: `b := []`, `push(b, t)`, `str(b)`; `s += t` in a loop is slow.
- Begin with `m := {}`, `xs := []`: the first use shows the type. A set is a `map[str]bool`. Keys are str, int or a struct of these; the order is that of insertion.
- `append(xs, v)`, `sort_by(xs, x => [-x.age, x.id])`, `sort(xs, (a, b) => a < b)`, `reverse(xs)` change the list. `pop(xs)` gives its last element.
- `7 / 2` is 3. An int turns into a float by itself; back with `int(x)`, `round(x)`. `fmt(x, 2)` rounds to text. `"${x}"` and `text + x` take any value.
- A function literal copies outer variables: keep what changes in a struct or list.
- A struct literal has to give the fields that are enums, functions, channels, or structs with one. Variants of all enums and names of structs differ.

Core functions, no import: `len str int float byte min max abs sqrt floor ceil round random(n)`, `split(s, sep) join(xs, sep) trim trim_start trim_end lower upper replace(s, a, b) repeat contains starts_with ends_with find(s, t) find_last(s, t)` (-1 if absent), `pad_left(s, n) pad_right lines chr bytes`, `parse_int parse_float is_digits(s)`, `is_digit is_letter is_space` (of a byte), `remove(xs, i) swap(xs, i, j) sort_ints contains(xs, v) map filter fold(xs, init, (acc, x) => ...) any all sum min_of max_of`, `has keys delete(m, k)`, `print println eprintln read_all read_line args env(name) exit time_ms unix_time sleep`, `run(["git", "log"])?` with `.code .out .err`. std/fs: `read_file write_file append_file file_exists delete_file copy_file list_dir make_dir`; whole directories, paths: `lychee spec fs`.

`lychee doc NAME` explains any function, `lychee summary std/csv` lists a module, `lychee spec csv time` shows modules in use. `lychee spec` alone is the whole language: only for what this page leaves open.

## More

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

Also there: `regex`, `template`, `compress`, `zip`, `math`, `encoding`, `hash`, `crypto`, `url`, `heap`, `deque`, `ai` (language models), each with `lychee spec NAME`. Look before you call: the names are often the usual ones, the arguments not always.
