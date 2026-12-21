<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.png">
    <img alt="Lychee Lang" src="assets/banner-light.png" width="720">
  </picture>
</p>

# Lychee Lang

[![CI](https://github.com/martindevbr/lychee/actions/workflows/ci.yml/badge.svg)](https://github.com/martindevbr/lychee/actions/workflows/ci.yml)

**[Try it in the browser](https://martindevbr.github.io/lychee/play/)** · [Website and documentation](https://martindevbr.github.io/lychee/)

Lychee Lang (Lychee for short) is a small compiled language designed to be written by AI coding agents. A model that has never seen it can read one short specification and produce working programs, and the compiler answers every mistake with the exact change to make.

The compiler turns `.lych` source into a native Windows or Linux executable by itself. It writes the machine code and the executable file directly: there is no LLVM, no C compiler, no linker and no C runtime underneath. A web application with an HTTP server and file storage compiles in about 50 ms to a 27 KB `.exe`, and a hello world is 5.5 KB.

```
import "std/http"

fn main() ! {
	hits := 0
	server := http_listen(8080)?
	while true {
		conn := http_accept(server)?
		req := http_read(conn) catch e { continue }
		hits += 1
		if req.path == "/" {
			name := query_get(req.query, "name") or "world"
			http_send(conn, 200, "text/html", "<h1>Hello, ${html_escape(name)}!</h1>")
		} else if req.path == "/api/hits" {
			http_send(conn, 200, "application/json", "{\"hits\":${hits}}")
		} else {
			http_send(conn, 404, "text/plain", "not found")
		}
	}
}
```

> **Status: version 0.12, an early base.** The language, the compiler and the standard modules shown here work and are tested. Several goals of the project are not reached yet (it is faster than Rust on some programs and slower on others, and not shown to be cheaper for a model than Python), and the sections [What works today](#what-works-today) and [Limits you should know](#limits-you-should-know) say exactly which.

## Install

To try the language without installing anything, use the [playground](https://martindevbr.github.io/lychee/play/): it runs the real compiler in the browser, built for WebAssembly, with an interpreter in place of the machine code ([docs/PLAYGROUND.md](docs/PLAYGROUND.md) says what it can and cannot do).

Windows (PowerShell, no administrator rights; installs to `%LOCALAPPDATA%\Programs\lychee` and adds it to your user `PATH`):

```
irm https://raw.githubusercontent.com/martindevbr/lychee/main/install.ps1 | iex
```

Linux (installs to `~/.local/bin`):

```
curl -fsSL https://raw.githubusercontent.com/martindevbr/lychee/main/install.sh | sh
```

Both download the latest [release](https://github.com/martindevbr/lychee/releases) and check its SHA-256 sum before installing. Later, `lychee upgrade` does the same in place, and `lychee version` prints the version you have. Releases exist for x86-64 only; to build from source, see [Quick start](#quick-start).

Then start a project:

```
lychee new site mysite      or api, cli, worker
cd mysite
lychee test main.lych
lychee run main.lych
```

## Scoreboard

Where Lychee stands against other languages, updated at each version. This table is for version 0.12. Every number is measured with files in this repository; the sections under [Measurements](#measurements) explain each one and its limits.

| Measure | Lychee | Python | Rust | Verdict |
|---|---|---|---|---|
| **Written by a model** | | | | |
| Tokens of the finished programs, average per session | 3,414 | 4,336 | not measured | 21% shorter than Python |
| Runs with an error or failing test, per session | 0.7 | 1.4 | not measured | half of Python |
| Sessions finished with no failed run | 4 of 6 | 0 of 5 | not measured | ahead |
| Tokens of the whole agent session | 83,792 | 75,364 | not measured | 11% more than Python, **goal not met** |
| **Written by hand** | | | | |
| Tokens of the same small program | 296 | 344 | 441 | shortest of eight languages (JavaScript 377, Java 415, Go 444, C 753) |
| Tokens of a blog backend with a database | 643 | 676 (sqlite3) | not written | 5% shorter than Python (621 with untyped rows) |
| Tokens of a data report (group, sort by key, filter) | 272 | 286 | 388 | shortest of eight languages; 387 without function literals |
| Tokens of an API client decoding nested JSON | 338 | 227 (dicts, unchecked) | not written | 20% fewer than with the Json tree (422), **50% more than Python** |
| Tokens of a web app: accounts, sessions, CSRF, uploads, static files, database | 1,476 | 2,934 (standard library only) | not written | half of Python |
| **Speed** (Windows, measured before the overflow checks; C and more languages in the table below) | | | | |
| Calls and arithmetic | 0.17 s | 5.7 s | 0.14 s | 1.2 times the Rust time, **goal not met** |
| Allocation (building trees) | 0.06 s | 0.71 s | 0.27 s | 4.7 times faster than Rust, same as Go |
| Text and maps | 0.11 s | 0.23 s | 0.15 s | faster than Rust and Python, level with Go (0.13 s before the search, hash and copy work) |
| JSON into structs, 5.3 MB | 0.04 s | 0.83 s (json + dataclasses) | not measured | 20 times faster than Python, 6 times faster than the Json tree |
| Closures and generics (filter, map, fold, sort by key) | 0.15 s | 2.0 s | 0.10 s | 1.6 times the Rust time, 13 times faster than Python (0.21 s before the radix sort) |
| HTTP server, 64 keep-alive connections, Windows | 176k to 244k requests/s | 16k | 134k to 213k | ahead of Rust in every paired run |
| HTTP server, same, Linux (WSL 2) | 81k to 92k requests/s | 1.4k | 75k to 81k | ahead of Rust, load generator is the limit |
| CPU-parallel (primes, 12 threads) | 0.25 s | 30 s (processes) | 0.31 s | ahead of Rust on Windows, 1.26 times the Rust time on Linux |
| Build of a small program | 0.05 to 0.2 s | none | 0.4 s | faster than Rust |
| Hello world executable | 16 KB | none | 130 KB | 8 times smaller than Rust; 5.5 KB before stack traces and overflow reports |
| Safety cost: overflow checks on `+ - *` | 0 to 1% on four benchmarks, 3 to 4% on calls and arithmetic | | | Rust release builds do not check; **goal of under 2% not met on one program** |
| **Numbers** | | | | |
| Largest error of the math functions, in units of the last place | 0.5 to 0.9; 1.3 for `atan2`, 2.0 for `sinh` and `tanh` | 0.5 to 1 (C library) | 0.5 to 1 | level; it was up to 4, and wrong on large arguments |
| Random expressions and programs giving the result of a Python model | 400,000 of 400,000 | | not measured | after the fixes listed under [Numbers and algorithms](#numbers-and-algorithms) |
| Ten math and logic problems, tokens of the solutions | 5,554 | 4,739 | not written | 17% more than Python, **goal not met** |
| The same ten problems, run time | 0.22 s | 2.7 s | not written | 12 times faster than Python |
| **Network** | | | | |
| HTTP GET on a kept local connection | 60 us | 290 us | 53 us | 1.1 times the Rust time, 5 times faster than Python |
| HTTPS handshake, Linux, local server | 6.6 ms | 2.3 ms | not measured | 3 times the Python (OpenSSL) time, **behind** |
| ChaCha20-Poly1305, Linux | 213 MB/s | 1,169 MB/s | none in std | OpenSSL 5.5 times faster, **behind** |
| AES-128-GCM, Linux | 96 MB/s | 2,863 MB/s | none in std | OpenSSL 30 times faster, **behind** |
| **Database** (std/db against SQLite called from Python) | | | | |
| 100,000 inserts in one transaction | 0.31 s | 1.5 s | not measured | 5 times faster |
| 100,000 point reads | 0.11 s | 1.7 s | not measured | much faster, but Python's cost per call is included |
| Commits per second, each synced to disk | 1,000 | 1,100 (WAL), 320 (default) | not measured | same as SQLite's WAL mode |
| Rows with an indexed field, inserted in one transaction | 0.58 s | 0.48 s | not measured | 1.2 times slower |
| **Reach** | | | | |
| Systems | Windows, Linux | many | many | behind |
| Language tests passing | 411 on each system (386 language and library, 25 of the compiler in Lychee) | | | |
| Compiler written in Lychee itself | lexer, parser, formatter and type checker (10,000 lines); code generator still in Rust | | | **goal not met** |

The model figures come from eleven sessions of one model (Claude Haiku) on six tasks, which is a small sample. The speed figures are single programs on one laptop. The database figures are medians of three runs on a laptop that was busy with other work; [Database](#database) has the details.

**Speed against more languages.** The same five programs in every language available on the laptop, as median times of 21 runs of the whole process on one core (start-up included); the fastest of each row is in bold. Windows has no C compiler here and the Linux side (WSL 2) has no Java compiler, so those cells are empty. [Speed against more languages](#speed-against-more-languages) has the method.

| Program | System | Lychee | C (gcc) | C (clang) | Rust | Go | Java | JavaScript | Python |
|---|---|---|---|---|---|---|---|---|---|
| `numbers` | Windows | 167 ms |  |  | **135 ms** | 217 ms | 250 ms | 483 ms | 5.7 s |
| `numbers` | Linux | 172 ms | **88 ms** | 142 ms | 149 ms | 226 ms |  | 565 ms | 4.9 s |
| `trees` | Windows | 58 ms |  |  | 271 ms | **58 ms** | 97 ms | 126 ms | 712 ms |
| `trees` | Linux | 56 ms | **38 ms** | 40 ms | 80 ms | 58 ms |  | 168 ms | 645 ms |
| `words` | Windows | 105 ms |  |  | 150 ms | **110 ms** | 272 ms | 227 ms | 231 ms |
| `words` | Linux | 103 ms | 40 ms | **39 ms** | 68 ms | 102 ms |  | 223 ms | 179 ms |
| `pipeline` | Windows | 153 ms |  |  | **96 ms** | 344 ms | 659 ms | 529 ms | 2.0 s |
| `pipeline` | Linux | 181 ms | 168 ms | 167 ms | **77 ms** | 360 ms |  | 595 ms | 1.9 s |
| `hello` (start-up) | Windows | 19 ms |  |  | **17 ms** | 26 ms | 145 ms | 128 ms | 36 ms |
| `hello` (start-up) | Linux | **1.3 ms** | 1.3 ms | **1.3 ms** | 1.4 ms | 1.7 ms |  | 75 ms | 11 ms |
| primes, 12 threads | Windows | **249 ms** |  |  | 312 ms | 373 ms | 467 ms | 339 ms | 29.9 s |
| primes, 12 threads | Linux | 323 ms | 493 ms | **256 ms** | 257 ms | 370 ms |  | 401 ms | 7.2 s |

Lychee is ahead of Rust on allocation on both systems and on text on Windows, and ahead of Go in 9 of the 12 rows. It is behind C on every Linux program but start-up, by 2.6 times on `words`, where it is now level with Go, and behind Rust on `numbers` and `pipeline` on both systems. The Lychee cells of `words` and `pipeline` were measured again after the work described under [Numbers and algorithms](#numbers-and-algorithms), in pairs against the compiler of 0.11 on the same core (Windows 132 to 108 ms and 198 to 153 ms, Linux 131 to 103 ms and 250 to 181 ms); the other languages and the charts are from the session of 20 December.

### Charts

Each chart is drawn from the result files in this repository by [docs/charts/make_charts.py](docs/charts/make_charts.py); a language that was not measured is left out, never estimated. How each figure was taken is under [Measurements](#measurements).

![Where Lychee stands](docs/charts/summary.svg)

How many times better or worse Lychee does than the best other language measured, for each speed test, token count and other measurement; bars to the left are where it loses.

![Calls and arithmetic](docs/charts/numbers.svg)

Recursive calls and a loop over a list: Lychee takes 1.2 times the Rust time and twice the time of C built by gcc.

![Allocation](docs/charts/trees.svg)

Building and dropping millions of small tree nodes: Lychee is level with Go, takes 1.5 times the time of C with `malloc`, and is 1.4 to 4.7 times faster than Rust with `Box`.

![Text and maps](docs/charts/words.svg)

Formatting, splitting and counting strings in a hash map: Lychee beats Rust, Java, JavaScript and Python on Windows, and C is 3 times faster than Lychee on Linux.

![Closures and generics](docs/charts/pipeline.svg)

Filter, map, fold and sort with function literals: Rust is 2.2 to 3.2 times faster than Lychee and C 1.5 times, while Lychee is ahead of Go, Java, JavaScript and Python.

![Start-up](docs/charts/hello.svg)

The time to run a program that prints one line, which every other speed figure includes: native programs start in about a millisecond on Linux, while Java and Node take 75 to 145 ms.

![CPU-parallel](docs/charts/parallel.svg)

Counting primes on 1 and 12 threads: Lychee, Rust and C built by clang are close; Go, Java and C built by gcc are slower, most likely because they use the 64-bit divide where LLVM and Lychee switch to the 32-bit one when the numbers fit.

![Tokens](docs/charts/tokens.svg)

Tokens of the same three programs in eight languages: Lychee is the shortest in each, Python is next on two of them.

![HTTP server](docs/charts/http.svg)

Requests per second of a small HTTP server: Lychee is ahead of a Rust server written with the standard library on both systems.

![Database](docs/charts/database.svg)

std/db against SQLite driven from Python: faster on most operations, slower on commits one by one and on inserting indexed rows.

**About the source in this repository.** The compiler in `src/` is written in Rust for now, because a new language needs an existing one to build its first compiler. Everything in `std/`, `examples/` and `tests/` is Lychee (`.lych`), including the whole standard library. GitHub does not know the `.lych` extension yet, so its language bar shows only Rust. The plan is to rewrite the compiler in Lychee once the language can carry it.

## Contents

- [Install](#install)
- [Scoreboard](#scoreboard)
- [Why another language](#why-another-language)
- [Quick start](#quick-start)
- [The language in five minutes](#the-language-in-five-minutes)
- [Errors that say what to change](#errors-that-say-what-to-change)
- [Measurements](#measurements)
- [How the compiler works](#how-the-compiler-works)
- [What works today](#what-works-today)
- [Limits you should know](#limits-you-should-know)
- [Roadmap](#roadmap)
- [Repository layout](#repository-layout)
- [License](#license)

## Why another language

Languages were designed for people typing at a keyboard. When the author is a model, the costs are different:

- **Every token is paid for**, both the ones the model reads and the ones it writes.
- **A failed build costs more than verbose syntax.** One round of "compile, read the error, try again" usually spends more tokens than the program itself.
- **Context is the scarce resource.** To change one function safely, the model has to read whatever that function might affect.
- **A new language has no training data.** It only works if it resembles what models already know and if its full description fits in the prompt.

Lychee makes one decision for each of these:

| Cost | Decision |
|---|---|
| Tokens written | No semicolons, no parentheses around conditions, type inference for locals, string interpolation, three short forms of error handling, no imports for the core library |
| Failed builds | One canonical way to write each thing, while the forms that models bring from Go, Rust, Python and JavaScript are accepted when they have a single obvious meaning. Every remaining error carries a `fix:` line |
| Context | No global variables, no methods, no hidden control flow. A signature shows what a function takes, what it returns and whether it can fail. `lychee summary` prints the signatures of a file without the bodies |
| No training data | Familiar syntax built from common words. The whole language is described in [SPEC.md](SPEC.md), about 3,700 tokens, which the compiler prints with `lychee spec` |

The reasoning and the experiments behind these decisions are in [docs/AI-STUDY.md](docs/AI-STUDY.md).

Readability for humans was not a design goal, although the result reads much like Go without the ceremony.

## Quick start

The [install scripts](#install) give you a ready compiler. To build it yourself you need Windows 10 or 11, or Linux, on x86-64, and a [Rust toolchain](https://rustup.rs). The compiler has no dependencies besides the Rust standard library.

```
git clone https://github.com/martindevbr/lychee
cd lychee
cargo build --release
```

The result is a single file, `target/release/lychee.exe`. Copy it anywhere on your `PATH`.

```
lychee run examples/hello.lych      compile and run
lychee test tests/core.lych         run the test blocks of a file
lychee build examples/site.lych     write examples/site.exe
lychee check file.lych              report errors only
lychee summary file.lych            public signatures without bodies (also a package or std module)
lychee add github.com/u/repo@v1.0  download a package and pin it in lychee.mod and lychee.lock
lychee get                         download the packages lychee.lock pins; builds never use the network
lychee spec                        print the language specification
lychee lsp                         language server for editors
lychee new api myapi               start a project: site, api, cli or worker
lychee upgrade                     replace lychee with the latest release
```

Add `--json` right after the command to get diagnostics as JSON lines. Where the fix is mechanical, each line also carries the edit to apply; the format is in [docs/REFERENCE.md](docs/REFERENCE.md#json-diagnostics).

### Editors

`lychee lsp` is a language server built into the compiler. In an editor it shows errors as you type, with their fix, and gives hover with types and doc comments, go to definition (into imported files and the standard library too), completion, signature help, an outline, find references, rename and quick fixes. [editors/](editors) has a VS Code extension that starts it, the Neovim configuration, and highlighting for both. Setup is in [editors/README.md](editors/README.md).

### Using Lychee with an AI agent

Give the agent the specification and the compiler. With a coding agent that can run commands, one instruction is enough:

```
Run `lychee spec` and read it. Write the program in Lychee, then use
`lychee test` and `lychee run` until it works. Apply the "fix:" text of each error.
```

For a chat model without tools, paste the content of [SPEC.md](SPEC.md) before the request.

A project made with `lychee new` already has this instruction in `AGENTS.md`, and a `CLAUDE.md` that points to it, so an agent opened in that directory needs no setup. [llms.txt](llms.txt) lists the documents for tools that read that format.

## The language in five minutes

The complete reference is [SPEC.md](SPEC.md). This is the short tour.

**Values and types.** `int` (64-bit), `float`, `byte`, `bool`, `str`, lists `[]T`, maps `map[K]V`, optionals `?T`, structs and enums. Locals are declared with `:=` and their type is inferred.

```
struct Item {
	name str
	qty int
}

items := [Item{name: "nuts", qty: 4}, Item{name: "bolts", qty: 9}]
items = append(items, Item{name: "gears", qty: 1})
label := "we have ${len(items)} kinds of item"
```

**Control flow.** `if`, `while`, `for x in list`, `for i, x in list`, `for i in 0..n`, `break`, `continue`.

**Errors are part of the signature.** A `!` before the return type marks a function that can fail. The compiler refuses any call that ignores the error.

```
fn parse_item(line str) !Item {
	parts := split(line, "=")
	if len(parts) != 2 { fail "bad line: ${line}" }
	return Item{name: trim(parts[0]), qty: parse_int(trim(parts[1]))?}
}

qty := parse_int(text)?                  // pass the error to the caller
qty := parse_int(text) or 0              // fall back to a value
qty := parse_int(text) catch e {         // handle it here
	println("ignored: ${e}")
	continue
}
```

**No null.** A value that may be absent has type `?T`, and the compiler requires it to be unwrapped before use.

```
fn find_item(items []Item, name str) ?Item {
	for it in items {
		if it.name == name { return it }
	}
	return none
}

if it := find_item(items, "bolts") { println(it.qty) }
qty := (find_item(items, "screws") or Item{name: "", qty: 0}).qty
```

**Enums carry data and `match` must cover every case.** Forgetting a variant is a compile error that lists the missing ones.

```
enum Shape {
	Circle(float)
	Rect(float, float)
	Empty
}

fn area(s Shape) float {
	match s {
		Circle(r) { return 3.14159 * r * r }
		Rect(w, h) { return w * h }
		Empty { return 0.0 }
	}
}
```

**Maps** keep insertion order, and a missing key is handled with the same `or` used for errors and optionals.

```
count := make(map[str]int)
for word in split(text, " ") {
	count[word] = (count[word] or 0) + 1
}
for word, n in count { println("${word}: ${n}") }
```

**Every value has a text form.** `println(x)` and `"${x}"` work on structs, enums, lists, maps and optionals without any formatting code, which keeps debugging output and test messages short.

```
println(items)        // [Item{name: "nuts", qty: 4}, Item{name: "bolts", qty: 9}]
println(count)        // {"to": 2, "be": 2}
```

**Tests live next to the code** and run with `lychee test`.

```
test "parse" {
	assert parse_item("x = 7")?.qty == 7
	assert (parse_item("broken") or Item{name: "", qty: -1}).qty == -1
}
```

**Standard modules.** The core library (strings, lists, maps, conversion, formatting, arguments, time, random numbers, threads and channels) is always available. `std/fs` reads, writes and lists files. `std/json` converts any value to JSON and back (`json_decode[User](text)?`, `json_encode(v)`), and reads form text into structs. `std/http` is an HTTP server with headers, form and query parsing (a simple blocking form, and `http_serve`, which answers on every processor with keep-alive) and an HTTP client for http and https with redirects and connection reuse. `run` and `start` run other programs. `std/crypto` has hashes, ciphers and signature checks. Any function of a Windows DLL can be declared and called directly:

```
extern "kernel32.dll" fn Sleep(ms int)
```

**Forms from other languages are accepted.** A model writes a new language by analogy with the ones it knows, and every rejected habit costs a full step of an agent session. So the compiler takes `let x = 1`, `fn f(a: int) -> int`, `xs.push(v)`, `s.len()`, `for cond { }`, `x++`, `nil`, `and`/`not`, `"n=" + n` and `Shape.Circle(1.0)` and treats them as their Lychee form. The specification teaches only the canonical form.

**Threads share nothing.** `spawn(f, x)` runs `f(x)` on a new thread with a copy of `x`; channels carry copies between threads. No value is ever reachable from two threads, so there are no data races and no locks, and reference counting stays cheap.

```
struct Part {
	lo int
	hi int
	out chan int
}

fn sum(p Part) {
	total := 0
	for i in p.lo..p.hi { total += i }
	send(p.out, total)
}

fn main() ! {
	out := make(chan int)
	for i in 0..4 { spawn(sum, Part{lo: i * 1000, hi: (i + 1) * 1000, out: out}) }
	total := 0
	for i in 0..4 { total += recv(out)? }
	println(total)
}
```

A web server on every processor is one call, `http_serve(8080, handle)`, where `handle` is a `fn(Request) Response`. See [examples/server.lych](examples/server.lych).

**Function literals.** A function is a value: passed by its name or written in place, stored in a struct field, a list or a map. The arrow form takes its types from where it is used, and a literal captures the values it uses from around it.

```
limit := 100
big := filter(orders, o => o.amount > limit)
names := map(big, o => o.name)
sort_by(orders, o => o.amount)
sort(users, (a, b) => a.age < b.age)
```

**Generics.** Functions, structs and enums take type parameters, and calls infer them. Each use is compiled for its types, and a generic function that receives a literal is compiled for that literal, so `map(xs, x => x * 2)` runs as a plain loop.

```
struct Pair[A, B] {
	a A
	b B
}

fn swap[A, B](p Pair[A, B]) Pair[B, A] {
	return Pair{a: p.b, b: p.a}
}

enum Tree[T] {
	Leaf
	Node(Tree[T], T, Tree[T])
}
```

**Things that do not exist, on purpose:** classes, methods, interfaces, inheritance, macros, exceptions, operator overloading, implicit conversions between unrelated types, global variables and null. Why interfaces were left out is in [docs/RESEARCH.md](docs/RESEARCH.md).

See [examples/site.lych](examples/site.lych) for a complete guestbook web application in about 80 lines, and [examples/shapes.lych](examples/shapes.lych) for enums, maps and floats together.

## Errors that say what to change

Diagnostics are one line each, in a fixed shape that is cheap to read and easy to parse:

```
file:line:col CODE message | fix: what to change
```

Real output for a file with eight mistakes:

```
demo.lych:10:2 E024 match does not cover: Rect, Dot | fix: add an arm for each, or a final `else { }` arm
demo.lych:17:11 E012 cannot read '.x' of an optional | fix: unwrap it first: `if v := x { v.field }`
demo.lych:19:2 E010 unknown name 'coutn' | fix: did you mean `count`?
demo.lych:20:5 E012 condition: expected bool, got int | fix: compare explicitly: `x != 0`
demo.lych:22:2 E017 'x' is already declared in this block | fix: use `x = value` to assign
demo.lych:23:7 E020 the error of 'parse_int' is not handled | fix: add `?` to pass it up, `or default` for a fallback value, or `catch e { ... }`: `parse_int(...)?`
demo.lych:25:11 E022 P has no field 'y' | fix: fields: x
demo.lych:26:17 E012 cannot mix int and float in '+' | fix: convert one side with `float(x)` or `int(x)`
```

Runtime failures also name the place:

```
trap: index out of bounds at demo.lych:4
```

Test runs print only the failures, with the values that were compared, and one summary line:

```
FAIL totals: assert failed at demo.lych:2: 4 == 5
tests: 11 passed, 1 failed
```

## Measurements

All numbers below come from this repository and can be reproduced. They were taken on one laptop and are indications, not a benchmark suite.

### Tokens

The same programs were written in Lychee and in seven popular languages, each in its usual style and using only its standard library. Sources and the counting script are in [docs/tokens](docs/tokens). The tokenizer is the open `o200k_base`; other models split text differently, so read these as relative sizes.

| Program | Lychee | Python | JavaScript | TypeScript | Java | Go | Rust | C |
|---|---|---|---|---|---|---|---|---|
| Inventory (structs, parsing, errors, optionals, a test) | 296 | 344 (1.16x) | 377 (1.27x) | 411 (1.39x) | 415 (1.40x) | 444 (1.50x) | 441 (1.49x) | 753 (2.54x) |
| HTTP server with three routes | 162 | 252 (1.56x) | 229 (1.41x) | 246 (1.52x) | 470 (2.90x) | 206 (1.27x) | 491 (3.03x) | not written |
| Report: group by city, sort by key, top 3, filter, average | 272 | 286 (1.05x) | 333 (1.22x) | 363 (1.33x) | 370 (1.36x) | 402 (1.48x) | 388 (1.43x) | 681 (2.50x) |
| Blog backend: posts, comments, authors, on a database | 643 | 676 (1.05x) | not written | not written | not written | not written | not written | not written |
| API client: fetch, decode nested JSON, post JSON | 338 | 227 (0.67x) | not written | not written | not written | not written | not written | not written |
| Web app: accounts, sessions, CSRF, uploads, static files, database | 1,476 | 2,934 (1.99x) | not written | not written | not written | not written | not written | not written |

Java has no test framework in its standard library, so its inventory test is a method with `assert` statements, and C's is a function with `assert`. C has no map, so its report searches an array of cities.

For the database the choice was between plain function calls and a small SQL subset. The same blog backend written against a SQL interface ([docs/tokens/blog_sql.txt](docs/tokens/blog_sql.txt), not implemented) takes 706 tokens, 14% more than with function calls on maps ([blog-0.10.lych](docs/tokens/blog-0.10.lych), 621), and its database lines alone take 381 tokens against 300 (27% more). SQL text is also checked only when the program runs, while a misspelled `Query` field or a wrong argument is a compile error with a fix. So std/db has no SQL.

Function literals and the generic helpers shortened the Lychee programs: the inventory from 304 to 296 tokens (one summing loop became `sum(map(items, it => it.qty))`), and the report from 387 tokens in the style of version 0.9 (named comparison functions, a helper struct and loops, kept as [report-0.9.lych](docs/tokens/report-0.9.lych)) to 272. The server has no list processing and did not change. The specification grew from 2,035 to 2,263 tokens to describe them, to 2,940 with the HTTP client, the database, threads and `http_serve`, to 3,119 with typed JSON, to 3,348 with std/web, to 3,542 with modules and packages, and to 3,724 with overflow checks, stack traces and shutdown.

The web app is [examples/app.lych](examples/app.lych) without its test ([docs/tokens/app.lych](docs/tokens/app.lych)) against [docs/tokens/app.py](docs/tokens/app.py), which does the same with Python's standard library only: `http.server`, `sqlite3`, `hashlib.scrypt`, `hmac`, `http.cookies` and `email` for the uploads. Both hash passwords with scrypt, sign the session cookie, check a CSRF token and the Origin on every POST, send the same security headers, serve the static files with ETag and path checks and send attachments as downloads. The Python side is long mostly because its standard library has no web framework: the session, CSRF and static file code that std/web provides is written out there. Against Flask or Django the gap would be much smaller; those are outside the standard library and were not measured. The routing helper alone: a handler with six routes takes 206 tokens with `route(c, "GET", "/users/:id")` and 319 with the same tests written as `if` conditions on the split path ([routes.lych](docs/tokens/routes.lych), [routes-if.lych](docs/tokens/routes-if.lych)).

Two caveats. The Rust server is long because Rust has no HTTP in its standard library, which is a library gap more than a language one; C has none either, and its server was not written. The Java server uses the JDK's `com.sun.net.httpserver` and parses the query by hand. And the specification costs about 3,700 tokens of input per session, so the saving only pays off after the first couple of hundred lines of generated code.

### Programs written by models that had never seen the language

Two fresh agent sessions received only the output of `lychee spec` and the compiler, with the repository off limits. Each wrote three programs in one go and logged every error.

| Model | Programs | Lines | Builds that failed because of the language |
|---|---|---|---|
| Claude Haiku | word counter, bank ledger with 7 tests, HTTP todo server | 271 | 1 |
| Claude Sonnet | JSON parser, task scheduler with topological sort, HTTP notes server with file storage | 628 | 2 |

All six programs ended up working, and the servers were exercised with real requests. The three failures were a `?` applied to an optional, an ordering comparison between strings and a `catch` block used as a value. Each one led to a change in the compiler or the specification, described in [docs/AI-STUDY.md](docs/AI-STUDY.md). This is a small sample from one model family, and the same tasks were not run in other languages for comparison.

### The same tasks in Lychee and in Python

Three tasks (a log analyzer, an expression evaluator and an HTTP key-value store) were given to fresh sessions of the same model, some writing Lychee from the specification alone and some writing Python. Every session and every program is in [docs/trials](docs/trials). Averages of three sessions per side:

| | Lychee 0.3 | Python |
|---|---|---|
| Tokens of the finished programs | 3,249 | 4,358 |
| Runs that reported an error or a failing test | 0.7 | 1.7 |
| Sessions with no failed run at all | 2 of 3 | 0 of 3 |
| Session tokens reported by the agent harness | 80,230 | 74,356 |
| All programs working at the end | yes | yes |

The Lychee programs are about 25% shorter and needed fewer corrections, for a language the model met a minute earlier. **The total reported for the session is still about 8% higher for Lychee**, and halving the specification did not change it. That total includes the fixed instructions of the agent harness, which are far larger than the programs, and its breakdown into cached input, fresh input and output was not available, so the cost in money is unknown. Three sessions per side is a small sample. The protocol for a proper comparison is in [docs/RESEARCH.md](docs/RESEARCH.md).

### Typed JSON

`json_decode[T]` and `json_encode` work on any type: the compiler writes an encoder and a decoder for each struct and enum, and decoding reads the text once, straight into the structs. On 20,000 orders of an API response (5.3 MB of nested objects and lists, [docs/bench/json_typed.lych](docs/bench/json_typed.lych) and [json_typed.py](docs/bench/json_typed.py)), one laptop, one session:

| | Lychee | Python 3.13 |
|---|---|---|
| Into structs | 40 ms (`json_decode`) | 833 ms (`json.loads` and dataclasses) |
| Through a tree, then copied by hand | 250 ms (`json_parse`) | |
| Tree only | 220 ms | 363 ms (`json.loads`, C code) |
| Encode | 32 ms | 556 ms (`asdict` and `json.dumps`) |

Floats are read with correct rounding and written with the fewest digits that read back exactly; on 20,000 random doubles over the whole range the output matched Python's `repr`. Rust's serde could not be measured, since the compiler has no crates.

In tokens, an API client that fetches issues with nested users, labels and an optional milestone ([api.lych](docs/tokens/api.lych)) is 338 tokens against 422 with the `Json` tree ([api-0.10.lych](docs/tokens/api-0.10.lych)), but Python with plain dicts ([api.py](docs/tokens/api.py)) is 227: Python declares no types and checks nothing, while the Lychee program fails with `field "user.login": missing` when the API does not match. The blog backend with forms and rows as structs is 643 tokens against 621 with maps. The choices behind the API are in [docs/RESEARCH.md](docs/RESEARCH.md).

### Threads and the HTTP server

**HTTP throughput.** The same small server (`/` answers `hello`) in Lychee ([server.lych](docs/bench/http/server.lych), `http_serve`), Rust with the standard library only ([server.rs](docs/bench/http/server.rs), a pool of 128 threads accepting on one socket, built with `rustc -C opt-level=3`) and Python ([server.py](docs/bench/http/server.py), `ThreadingHTTPServer`). The load generator is written in Rust with the standard library ([load.rs](docs/bench/http/load.rs)): 64 keep-alive connections, one request in flight on each, 10 seconds after one second of warm-up. Server pinned to logical processors 0 to 3 (two performance cores with hyper-threading), load generator to 4 to 11, with [run.py](docs/bench/http/run.py) on Windows and [run_linux.sh](docs/bench/http/run_linux.sh) under WSL 2. Go, Java and Node were not measured with this load generator.

| Server | Windows 11 | Linux (WSL 2) |
|---|---|---|
| Lychee | 176,000 to 244,000 requests/s, p50 latency 32 to 46 us | 81,000 to 92,000 requests/s |
| Rust (std threads) | 134,000 to 213,000, p50 39 to 44 us | 75,000 to 81,000 |
| Python 3.13 | 16,000, p50 2.5 ms | 1,400 |

Each figure is the range of two to four runs of 10 seconds; in every pair of runs taken one after the other, Lychee was ahead of Rust, by 5 to 30%. The machine is a laptop whose speed varies with temperature, so the ranges are wide. Both servers are limited by the system calls of the loopback connection more than by their own code: with the server on two processors instead of four, both fall by half. Under WSL 2 the load generator is the limit (the server used 2.5 of its 4 processors), so the Linux figures understate both servers. Lychee answers with one `send` per response and parses the request in place; the Rust server reads lines through a `BufReader`, which is the plain way to write it, not the fastest possible.

**CPU-parallel work.** Counting the primes below 10 million by trial division, split over threads ([parallel.lych](docs/bench/parallel.lych), [parallel.rs](docs/bench/parallel.rs), timed by [par_time.py](docs/bench/par_time.py), high priority, up to 8 threads on the performance cores, median of 5 runs):

| Threads | 1 | 2 | 4 | 8 | 12 |
|---|---|---|---|---|---|
| Lychee, Windows | 1.28 s | 0.66 s | 0.34 s | 0.34 s | 0.24 s |
| Rust, Windows | 1.29 s | 0.66 s | 0.34 s | 0.34 s | 0.25 s |
| Lychee, Linux | 1.29 s | | 0.46 s | | 0.25 s |
| Rust, Linux | 1.28 s | | 0.41 s | | 0.24 s |

The work scales with the number of cores; hyper-threading adds nothing to a loop of divisions, and the four efficiency cores add a little. Before this version Lychee took 2.13 s on one thread: a division by a variable now uses the 32-bit divide when both operands fit, as LLVM does.

**Single-threaded code** did not get slower. Each thread having its own globals, reached through the thread's TLS, was measured against the previous version on the three benchmarks above (medians of 41 pinned runs): `numbers` 177 ms before, 163 ms after; `trees` 60 and 59 ms; `words` 127 and 126 ms. The gain on `numbers` comes from aligning loops, added while measuring. Details in [docs/BACKEND.md](docs/BACKEND.md).

**After threads and function literals were combined** in 0.10, everything was measured again in one session, against the compilers of each feature alone: `numbers` 160 ms (162 with threads alone, 173 with function literals alone), `trees` 56 ms (59, 59), `words` 126 ms (124, 123), `pipeline` 195 ms (204 with function literals alone), the HTTP server 212,000 to 223,000 requests/s (214,000 to 220,000 with threads alone; Rust 196,000 to 203,000 in the same runs), and the primes on 12 threads 0.24 s (0.26 with threads alone, Rust 0.26). The executables grew with the threads support (16-byte alignment of functions and loop heads, globals reached through the thread): the guestbook from 25 to 27 KB, hello world from 5.0 to 5.5 KB.

### Speed, build time and size

Four programs, each also written in Rust and built with `rustc -C opt-level=3`. Times are the median of 15 runs with the process pinned to one core, taken with [docs/bench/measure.py](docs/bench/measure.py). Sources are in [docs/bench](docs/bench).

| Program | Lychee 0.10 | Lychee 0.7 | Rust | CPython 3.13 |
|---|---|---|---|---|
| `numbers`: recursive `fib(38)` plus 100 million list additions | 0.16 s | 0.28 s | 0.13 s | not measured |
| `trees`: build and walk 40 binary trees of depth 16 | 0.06 s | 0.08 s | 0.24 s | not measured |
| `words`: 300,000 lines of text split, counted in a map, upper-cased | 0.13 s | 0.19 s | 0.15 s | 0.23 s |
| `pipeline`: 2 million structs filtered, mapped, folded and sorted by key with function literals | 0.20 s | cannot compile it | 0.09 s | 2.1 s |

- **Calls and arithmetic** (`numbers`): Lychee takes 1.25 times the Rust time (0.16 s after loop alignment; it was 0.17 s). Version 0.8 replaced the code generator with one that has an intermediate form, register allocation by linear scan, inlining and a few cheap passes, which cut this test by 40%. The remaining distance is loop optimization and vectorization, which the compiler does not do.
- **Allocation** (`trees`): Lychee is about 4 times faster than Rust with `Box`. Its allocator takes and returns fixed-size blocks from free lists, and an enum variant without values (the tree's leaf) is a shared constant that is never allocated. This is a favorable case and not evidence about programs in general.
- **Text and maps** (`words`): Lychee is slightly faster than Rust written in the plain way (`String`, `HashMap`, `format!`) and 1.8 times faster than Python.
- **Closures and generics** (`pipeline`): Lychee takes about 2.3 times the Rust time and is about 10 times faster than CPython. The literals are inlined into the instances of `filter`, `map` and `fold`; what remains is allocation (each order is a heap object, where Rust stores them inline in the vector), and `sort_by`, which takes about 90 ms of the 0.22 s. With a comparison function instead of a key, the sort alone takes about 0.27 s, because each comparison reads two structs from scattered memory. Times varied between 0.20 and 0.24 s across sessions on this machine. The three programs that do not use function values compile to the same bytes as before function literals were added.

| | Lychee | Rust |
|---|---|---|
| Build of a small program | about 0.05 to 0.2 s | about 0.4 s |
| Hello world executable, Windows | 16 KB | 130 KB |
| Hello world executable, Linux | 15 KB | not measured |
| Guestbook web application | 44 KB | not written |

The executables grew after 0.10 (5.5 KB, 4.6 KB and 27 KB before) with the stack trace table, the code that prints traces, and the handlers for stack overflow and stop requests.

**Safety cost.** Integer overflow stops the program (after 0.10). The same compiler built each program with the checks and without them (`LYCHEE_OVF=0`), and both were timed interleaved, pinned to one core, 31 runs each:

| Program | Without checks | With checks | Cost |
|---|---|---|---|
| `numbers` | 172 ms | 179 ms | +3 to +4% |
| `trees` | 80 ms | 83 ms | 0 to +2% |
| `words` | 131 ms | 130 ms | none visible |
| `pipeline` | 195 ms | 197 ms | +1% |
| `crypto` (std/crypto, mostly unchecked internals) | 278 ms | 279 ms | +0.5% |

Medians in wall time; the counts of processor cycles gave the same picture (+3.1%, 0, -1.3%, +0.8%, +0.7%). The range pass removes most checks: loop counters, indexes below a length, bytes, masks. What is left in `numbers` is `fib(n - 1) + fib(n - 2)`, an addition of two call results that nothing can bound, one `jo` per call, and `total += x` in the summing loop. Against the compiler before this work, which also lacked the stack traces, the five programs moved by -0.5% to +3.7%, and the HTTP server benchmark measured 211k to 214k requests/s against 213k to 222k, within its noise.

These are three small programs on one laptop. They show where the compiler stands, not how every program will behave.

### Speed against more languages

The four programs above, the primes of [CPU-parallel work](#threads-and-the-http-server) and a hello world were also written in C, Go, Java, JavaScript and Python, next to the Rust versions, all in [docs/bench](docs/bench): the same algorithm in each, in the usual style of the language, with its standard library only. The results are in the [Scoreboard](#scoreboard) and the [charts](#charts), and the raw medians with the versions of every tool are in [docs/bench/results](docs/bench/results).

To run them again, from the repository root, on Windows or Linux:

```
cargo build --release
python docs/bench/compare.py            all programs, 15 runs each; --runs 21 was used
```

The script finds the compilers on `PATH` (or in the variables `LYCHEE`, `RUSTC`, `GO`, `GCC`, `CLANG`, `JAVA`, `JAVAC`, `NODE`, `PYTHON`), builds each program, checks that every language prints the same output as Lychee, and writes `docs/bench/results/windows.json` or `linux.json`. Then `python docs/charts/make_charts.py` redraws the charts.

How the numbers were taken, on 20 December 2026:

- One laptop, 12th Gen Intel Core i5-12450HX (8 performance threads, 4 efficiency cores), which was on battery power for at least part of the runs and also running other work. Windows 11 for one set; WSL 2 with Parrot 7.1 (kernel 6.6) on the same laptop for the other.
- Each run is the whole process from start to exit, so it includes the start-up of the JVM, Node and the Python interpreter, and the JIT warm-up of Java and JavaScript. The `hello` row shows that cost alone. No run is discarded as warm-up.
- Each process is confined to one logical processor before it starts (on Windows it is created suspended, given its affinity and high priority, then resumed; on Linux the affinity is set before `exec`), so the runtimes see one core. The languages take turns run by run, so that a change in clock speed hits all of them alike. Figures are medians of 21 runs; the primes are medians of 5 runs with 1 to 12 threads.
- Compilers and flags: Lychee 0.10; Rust 1.99.1 with `-C opt-level=3` (on Linux, installed for the user under WSL); Go 1.27.5 (a portable copy, default flags); gcc 14.2 and clang 19.1 with `-O2`, on Linux only, as Windows has no C compiler here; OpenJDK 25.0.1 on Windows only, as WSL has no `javac`; Node 24.11 on Windows and 20.19 on Linux; CPython 3.13.
- Where a language lacks something, the version says so in a comment: C has no map, so `words.c` carries a small hash table, and its `qsort` is not stable, so `pipeline.c` breaks ties by id; JavaScript cannot hold the 64-bit seed product of `pipeline` in a double and computes it modulo 2^32 with `Math.imul`, which gives the same numbers; Python runs the primes in processes, as its threads share one lock. In `trees` the leaf is a shared value or a null pointer in every language except Rust, which boxes each leaf as before.

A second Windows set was taken on 21 December 2026 on a desktop, AMD Ryzen 5 5600GT (6 cores, 12 threads), with Lychee 0.12, Rust 1.99, OpenJDK 21, Node and CPython, 11 runs each: [docs/bench/results/windows-desktop-ryzen5-5600gt.json](docs/bench/results/windows-desktop-ryzen5-5600gt.json). Lychee was the fastest in `trees` (60 ms against 123 ms for JavaScript and 261 ms for Rust) and `words` (98 ms against 185 ms for Rust), second to Rust in `numbers` (135 ms against 118 ms) and `pipeline` (132 ms against 65 ms), and within 2% of Rust on the primes with 1 to 12 threads.

The spread between runs was wide on this laptop (the best run was often 10 to 20% under the median), so read differences under about 10% as ties. The Windows start-up times in particular varied from 8 to over 40 ms between runs.

### HTTP client

A local server ([docs/bench/http_server.lych](docs/bench/http_server.lych)) answers each GET with 1 KB. The clients make sequential requests to it: Lychee with `http_get` ([http_get.lych](docs/bench/http_get.lych)), Rust with a minimal client over `std::net::TcpStream` written for the test, since its standard library has no HTTP client ([http_get.rs](docs/bench/http_get.rs)), and Python with `http.client` ([http_get.py](docs/bench/http_get.py)). Windows 11, median of five runs, on a machine that was busy with other work at the time, so the absolute times are high and only the ratios mean much.

| | Lychee | Rust | Python 3.13 |
|---|---|---|---|
| 10,000 requests on one kept connection | 60 us each | 53 us each | 290 us each |
| 1,000 requests, the server closing each connection | 0.44 ms each | 0.32 ms each | 1.3 ms each |

Lychee is close to the hand-written Rust client and 3 to 5 times faster than Python. Its client does more than the Rust one: it parses the URL, builds the header map of every response and handles chunked bodies and redirects.

### HTTPS and cryptography

On Windows https goes through SChannel, the system's TLS, and costs what it costs any program there. On Linux it goes through the TLS 1.3 client written in Lychee, measured against `openssl s_server` on the same machine (WSL 2) with [docs/bench/tls_bench.sh](docs/bench/tls_bench.sh). Python uses OpenSSL with its assembly code.

| Linux, local server | Lychee | Python 3.13 (OpenSSL) |
|---|---|---|
| New connection and TLS 1.3 handshake per request, P-256 server key | 6.6 ms | 2.3 ms |
| The same with an RSA 2048 server key | 6.6 ms | 3.4 ms |
| 20 MB download, ChaCha20-Poly1305 | 85 to 120 MB/s | 120 to 170 MB/s |
| 20 MB download, AES-128-GCM | 51 to 63 MB/s | 135 to 160 MB/s |

The primitives alone, on 16 KB messages ([crypto.lych](docs/bench/crypto.lych), [crypto.py](docs/bench/crypto.py)), Linux, best of three:

| | Lychee | OpenSSL | OpenSSL is faster by |
|---|---|---|---|
| ChaCha20-Poly1305 | 213 MB/s | 1,169 MB/s | 5.5 times |
| AES-128-GCM | 96 MB/s | 2,863 MB/s | 30 times |
| SHA-256 | 159 MB/s | 1,594 MB/s | 10 times |
| SHA-384 | 179 MB/s | 771 MB/s | 4.3 times |
| X25519, one key | 0.66 ms | 0.57 ms | 1.2 times |

Lychee loses here, and by a lot for AES: OpenSSL uses the processor's AES and carry-less multiply instructions and vector code, while Lychee's AES is table based and every operation is a 64-bit integer one. The client offers ChaCha20-Poly1305 first for that reason. A handshake spends most of its time checking two ECDSA signatures (about 2.5 ms each). The intrinsic `__rotl32`, added for this work, made ChaCha20 and SHA-256 about 1.5 times faster. The same programs ran 2 to 3 times slower natively on the busy Windows machine than in WSL, so these numbers are from Linux.
### Numbers and algorithms

After 0.11 the numbers and the algorithms of the library were checked against Python and measured. [docs/RESEARCH.md](docs/RESEARCH.md#9-numbers-and-the-algorithms-of-the-library) has what was wrong and what was decided; [docs/REFERENCE.md](docs/REFERENCE.md#numbers) has the rules.

```
python tests/tools/difftest.py               random int and float expressions, small programs, text of numbers
python tests/tools/diff_core.py              sorting, maps, text search
python tests/tools/math_accuracy.py          std/math against mpmath (pip install mpmath)
python docs/problems/run.py                  ten problems in Lychee and Python: output, tokens, time
```

- **Correctness.** `difftest.py` ran 400,000 cases over several seeds and `diff_core.py` 310,000 with no difference left. The first runs found the items now listed in the research notes: float text of six decimals, `parse_float` that added digits one by one, `round` and `fmt` rounding twice, the smallest int divided by -1, a biased `random`.
- **Accuracy of std/math**, largest error in units of the last place over 50,000 random inputs per function: 0.5 for `sqrt`, 0.55 to 0.87 for `exp expm1 ln log2 log10 pow sin cos tan asin acos atan cbrt`, 0.96 for `hypot`, 1.28 for `atan2`, 1.22 to 1.95 for `cosh sinh tanh`. Before, `exp` reached 3.9, `ln` 2.6, `atan` 4.0, `pow` over 1,000 on large results, and `sin`, `cos` and `tan` gave `nan` above about 1e19. Time per call, before and after: `exp` 155 to 54 ns, `ln` 105 to 45, `pow` 215 to 140, `sin` 96 to 37, `atan` 88 to 42.
- **Library speed**, `docs/bench/micro.lych` built with the compiler of 0.11 and with this one, median of three runs, pinned to one performance core (`docs/bench/pin.py`):

| Operation | Before | After |
|---|---|---|
| find rare | 580 ms | 84 ms |
| find byte | 333 ms | 18 ms |
| find near miss | 63 ms | 9 ms |
| split lines | 59 ms | 19 ms |
| split words | 40 ms | 28 ms |
| replace | 96 ms | 75 ms |
| contains short | 6 ms | 5 ms |
| upper lower | 138 ms | 26 ms |
| str equal | 184 ms | 55 ms |
| map int insert | 50 ms | 49 ms |
| map int lookup | 51 ms | 57 ms |
| map seq keys | 77 ms | 77 ms |
| map str | 54 ms | 44 ms |
| map delete 10k of 20k | 944 ms | 0 ms |
| map churn 30k | 16 ms | 1 ms |
| sort ints random 1M | 163 ms | 19 ms |
| sort ints sorted 1M | 15 ms | 1 ms |
| sort ints few keys 1M | 30 ms | 14 ms |
| sort strs | 205 ms | 68 ms |
| sort_by int key 1M | 95 ms | 40 ms |
| sort cmp 1M | 21 ms | 21 ms |
| str(int) 3M | 168 ms | 83 ms |
| parse_int 3M | 52 ms | 56 ms |
| str(float) 200k | 39 ms | 39 ms |
| parse_float 200k | 16 ms | 31 ms |
| fmt(x, 2) 200k | 20 ms | 14 ms |
| str(short float) 200k | 28 ms | 10 ms |
| push 2M | 13 ms | 16 ms |
| join 1M | 12 ms | 14 ms |
| s = s + x 20k | 39 ms | 38 ms |
| interpolate 1M | 167 ms | 103 ms |

`find rare` looks 40 times for a 23-byte pattern that is not in 7 MB of text, `find near miss` is a pattern whose first 15 bytes match everywhere, `map delete` removes every second key of 20,000, `str(float)` prints floats of 16 and 17 digits (which the old code cut to six decimals). `parse_float` is slower than before on such text because it now rounds correctly; on short numbers it is the same.

- **Standard modules.** Seven more scripts (`tests/tools/diff_time.py` and the others of that name) compare std/time, std/encoding, std/hash, std/crypto, std/csv, std/url, std/template and std/regex with Python on a million cases in all. They found six bugs, listed in the changelog. `tests/tools/regex_linear.py` times one search on patterns that defeat backtracking engines: `(a*)*b`, `(a|aa)+$`, `(a+)+$` and `(.*)*x` take 3 to 4 ms on 100,000 bytes and ten times less on 10,000. The regex engine is about 3 times faster than in 0.11, `hex_encode` and `base64_encode` 5 to 9 times, RSA-2048 verification 3 times (27 to 9 ms for 50).
- **Ten problems** (primes, gcd and fractions, Fibonacci with big values, matrices, binary search, sorting with ties, n-queens, knapsack, Dijkstra, modular arithmetic), each solved in both languages with the same output: 5,554 tokens in Lychee against 4,739 in Python, and 0.22 s against 2.7 s for all ten. Lychee is shorter or equal on two of the ten. The rest of the difference is named in [docs/problems/README.md](docs/problems/README.md).

### Database

`std/db` was measured against SQLite 3.50.4 driven by Python 3.13's `sqlite3` module, on the same laptop and disk. Both sides wait for the disk on every commit (SQLite with `synchronous=FULL`). SQLite uses its default page cache of 2 MB and std/db its cache of 16 MB; SQLite reads run inside one transaction so that its cache stays valid between statements. The programs are [docs/bench/db.lych](docs/bench/db.lych) and [docs/bench/db_sqlite.py](docs/bench/db_sqlite.py). Keys are 10 bytes in a scrambled order, values about 25 bytes. Times are medians of three runs, in milliseconds; the machine was busy with other work and single runs varied by up to a factor of three.

| 100,000 keys or rows | std/db | SQLite, WAL | SQLite, default journal |
|---|---|---|---|
| Insert in one transaction | 309 | 1,539 | 1,278 |
| Point reads | 113 | 1,704 | 1,501 |
| Full scan | 40 | 133 | 122 |
| 1,000 scans of 100 keys | 31 | 118 | 126 |
| 1,000 inserts, one commit each | 986 | 887 | 3,107 |
| Rows with an indexed field, inserted in one transaction | 582 | 479 | 361 |
| 1,000 queries on the indexed field, 100 rows each | 167 | 213 | 193 |
| 10,000 rows read by id | 19 | 149 | 150 |
| Query on a field without an index | 10 | 11 | 9 |

With a million keys (one run each, WAL for SQLite): inserting in one transaction took 2.8 s against 26.6 s, point reads 8.2 s against 22.5 s, the indexed table insert 7.1 s against 21.5 s, 1,000 indexed queries of 1,000 rows 3.6 s against 9.2 s, and the query without an index 0.34 s against 0.12 s.

What the numbers mean, and what they do not:

- Every SQLite call goes through Python, which costs about 2.7 microseconds per statement on this machine (measured with `select ?`). Point reads and reads by id are dominated by it, so the distance to SQLite called from C or Rust is smaller than the table shows. No such comparison was made.
- SQLite's default cache of 2 MB is smaller than these databases, which hurts its large inserts. With a 64 MB cache SQLite inserted the 100,000 keys in 0.63 s and read them in 1.0 s.
- std/db keeps all pages changed by a transaction in memory: the million-key transaction peaked at 248 MB. Loading the same million keys in commits of 1,000 keys used 61 MB but took 77 s, because every commit of scattered keys rewrites about a thousand pages. SQLite took 17 to 18 s for 200,000 keys that way, std/db 12.7 s.
- Inserting rows with an index is where SQLite is ahead: each row of std/db costs three tree updates (the row, the index entry, the table's id counter) on decoded pages.
- Commit times depend on how fast the disk confirms a sync, which varied a lot between runs.

Crash safety was tested in two ways. The suite in [tests/db.lych](tests/db.lych) restores the files to their state at chosen moments (log synced but main file not written, log cut at a dozen points, a byte of the log flipped, half-written pages in the main file, a log that is garbage) and checks that each transaction is fully there or fully absent. [docs/bench/db_crash.sh](docs/bench/db_crash.sh) kills a writer process ([db_crash.lych](docs/bench/db_crash.lych)) at random moments and checks after each kill that the database holds exactly the last committed transaction, its keys, its rows and its index. On Windows [docs/bench/db_crash.ps1](docs/bench/db_crash.ps1) does the same with `Stop-Process -Force`. Both passed 200 kills, on Windows and on Linux (WSL 2, ext4), in each of several runs. Power loss was not tested: it depends on the disk honoring the sync.

## How the compiler works

The compiler is about 10,600 lines of Rust with no external crates.

```
source.lych
   |  lexer.rs      text to tokens; newlines end statements
   |  parser.rs     tokens to syntax tree; recognizes foreign syntax and suggests the Lychee form;
   |                after an error it resumes at the next top-level item
   |  check.rs      names and types; lowers interpolation, string operators and builtins to calls
   |  lower.rs      typed tree to an intermediate form with explicit reference counting (ir.rs)
   |  opt.rs        constant and copy propagation, dead code, inlining, strength reduction,
   |                removal of redundant count operations
   |  regalloc.rs   linear scan register allocation
   |  x64.rs        machine code for x86-64
   |  pe.rs, elf.rs write the executable for Windows or Linux
   v
program.exe
```

In the [playground](https://martindevbr.github.io/lychee/play/) the compiler is built for WebAssembly, and `interp.rs` runs the optimized intermediate form instead of `regalloc.rs` and `x64.rs`. `LYCHEE_INTERP=1 lychee run` does the same on any system; see [docs/PLAYGROUND.md](docs/PLAYGROUND.md).

A few facts about the generated programs:

- **No linker and no C runtime.** On Windows the executable imports only the system functions it calls (`kernel32.dll`, plus `ws2_32.dll` when `std/http` is used and `secur32.dll` for https). On Linux it is a static ELF file that talks to the kernel with system calls. `lychee build --target linux` and `--target windows` work from either system.
- **Only reachable functions are emitted.** Code that the program never calls, including unused parts of the standard library, is left out of the executable.
- **The standard library is written in Lychee.** `std/prelude.lych`, `std/fs.lych` and `std/http.lych` are embedded in the compiler and compiled with each program. Only a handful of memory primitives are built into the code generator.
- **One word per value.** Integers, floats, booleans and bytes are stored in 64-bit slots. Strings and lists are references to an object laid out as `[length][capacity][address of the elements]`, and structs to a sequence of fields. A list keeps its identity when it grows, so every variable holding it sees the change. Strings always carry a terminating zero byte, so they can be passed to C APIs unchanged.
- **Memory safety without a collector.** There is no way to take the address of a local, no pointer arithmetic, no null, no uninitialized variable, and every index is checked. Every heap object carries a reference count, and the compiler inserts the code that releases a value when its last reference goes away: at the end of a block, on overwrite, and on every early exit including error propagation. The programmer writes nothing for this.
- **A small allocator written in Lychee.** Blocks come in power-of-two sizes with one free list per size. `lychee test` counts live objects and reports any that were never released.
- **Fallible functions cost one register.** The error string travels in `rdx` beside the normal result in `rax`. Checking it is a single test instruction.

The Rust implementation is a bootstrap stage. Once the language can express its own compiler comfortably, the compiler will be rewritten in Lychee and the Rust code retired.

## What works today

| Area | State |
|---|---|
| Functions, structs, lists, strings, optionals, constants | Working, covered by [tests/core.lych](tests/core.lych) |
| Enums with data, exhaustive `match`, maps, 64-bit floats | Working, covered by [tests/types.lych](tests/types.lych) |
| Fallible functions with `?`, `or`, `catch`, `fail` | Working |
| String interpolation, slicing, core string library | Working |
| Bounds checks, division checks, located runtime traps | Working |
| Integer overflow checks with `wrapping_add`, `wrapping_sub`, `wrapping_mul`; stack traces on every runtime error; a reported stack overflow | Working, covered by [tests/errors.lych](tests/errors.lych) on both systems |
| `http_serve`: a runtime error answers 500 and the server goes on; `stopping()` and a graceful stop on Ctrl+C or SIGTERM | Working, covered by [tests/http_serve.lych](tests/http_serve.lych) (the signal test on Linux) |
| Test blocks and `lychee test` | Working |
| Diagnostics with fix hints, JSON output | Working |
| Language server (`lychee lsp`): errors as you type, hover, definition, completion, signature help, outline, references, rename, quick fixes | Working, covered by [tests/lsp](tests/lsp) |
| Core library: strings, lists, `remove`, `sort_ints`, `sort_strs`, conversion | Working |
| Equality by content for any type, accepted forms from other languages, default field values | Working, covered by [tests/habits.lych](tests/habits.lych) |
| Automatic memory release by reference counting, with a leak report in test runs and a compile error for certain cycles | Working, covered by [tests/memory.lych](tests/memory.lych) |
| Functions as values, `sort` with a comparison function | Working, covered by [tests/functions.lych](tests/functions.lych) |
| Function literals with captures, generic functions, structs and enums, `map` `filter` `fold` `any` `all` `sum` `sort_by` | Working, covered by [tests/closures.lych](tests/closures.lych) and [tests/generics.lych](tests/generics.lych) |
| Text form of any value in `print`, `str` and interpolation: structs, enums, lists, maps, optionals | Working, covered by [tests/text.lych](tests/text.lych) |
| `std/fs`, `std/http`, `std/json`, direct DLL calls with `extern` | Working |
| Typed JSON (`json_decode[T]`, `json_encode`), forms into structs, database rows as structs, with the conversions written by the compiler for each type | Working, covered by [tests/json.lych](tests/json.lych) and [tests/db.lych](tests/db.lych) |
| Threads, channels, `http_serve` with keep-alive on every processor | Working, covered by [tests/threads.lych](tests/threads.lych) and [tests/http_serve.lych](tests/http_serve.lych) on both systems |
| HTTP client: `http_get`, `http_post`, `http_fetch`, chunked bodies, redirects, kept connections, time limits | Working, covered by [tests/http_client.lych](tests/http_client.lych) against a local server |
| https: SChannel on Windows, a TLS 1.3 client in Lychee with certificate checks on Linux | Working, covered by [tests/x509.lych](tests/x509.lych) and, on Linux, [tests/tls.lych](tests/tls.lych) against `openssl s_server` |
| Other programs: `run`, `run_input`, `start`, `wait_proc`, `kill` | Working, covered by [tests/proc.lych](tests/proc.lych) |
| `std/crypto`: SHA-2, HMAC, HKDF, ChaCha20-Poly1305, AES-GCM, X25519, RSA and ECDSA checks | Working, covered by [tests/crypto.lych](tests/crypto.lych) with the published test vectors |
| Password hashing: scrypt, PBKDF2-HMAC-SHA256, `password_hash` and `password_check`, constant-time comparison | Working, covered by [tests/password.lych](tests/password.lych) with the RFC 7914 vectors |
| `std/web`: routes, cookies, signed sessions (in the cookie or in std/db), CSRF checks with the field added to forms, urlencoded and multipart forms, static files with ETag and path checks, security headers, `web_serve` | Working, covered by [tests/web.lych](tests/web.lych) against a local server, with attack cases; see [docs/MODULES.md](docs/MODULES.md#stdweb) |
| Templates that escape each value for its place in the HTML: text, attributes, URLs, scripts, event attributes, styles | Working, covered by [tests/template_ctx.lych](tests/template_ctx.lych) |
| Arguments, standard input, environment, time, random numbers, number formatting | Working, covered by [tests/library.lych](tests/library.lych) |
| Multiple files with `import`, private `_names`, `import "x" as x` with `x.name`, clashes reported where used | Working, covered by [tests/modules.lych](tests/modules.lych) and the checker cases |
| Packages from git repositories: `lychee add`, `lychee get`, `lychee.lock` with commits and SHA-256, offline builds that check the hash | Working, covered by the Rust tests with local repositories and by [tests/pkgproj](tests/pkgproj) |
| Native Windows x86-64 output without external tools | Working |
| Native Linux x86-64 output: static ELF, system calls only, no libc | Working, same suites pass on both systems |
| `std/math`, `std/time`, `std/encoding`, `std/hash`, `std/csv`, `std/regex`, `std/template`, `std/url`, `std/heap`, `std/deque` | Working, see [docs/MODULES.md](docs/MODULES.md) |
| `std/db`: a database in one file with a write-ahead log, crash recovery, transactions, tables of rows, indexes and queries | Working, covered by [tests/db.lych](tests/db.lych), including simulated crashes; see [docs/MODULES.md](docs/MODULES.md#stddb) |

## Limits you should know

- **x86-64 only.** Windows and Linux. No macOS, ARM or microcontroller output yet. The Linux target is new; see [docs/LINUX.md](docs/LINUX.md) for what differs.
- **Cycles are not freed.** Memory is reclaimed by reference counting, so two values that refer to each other stay allocated. `lychee test` reports them as leaked objects. The usual fix is to link by an index into a list. Freed memory is reused by the program and never returned to the operating system.
- **Counting is not optimized yet.** Every copy of a reference adjusts a count. Removing most of those operations is the next step in [docs/RESEARCH.md](docs/RESEARCH.md).
- **Not faster than Rust in general.** Of four measured programs it is faster on two, takes 1.25 times as long on the one that is all calls and arithmetic, and 1.6 times as long on the pipeline of function literals. There is no loop optimization, no vectorization and no removal of bounds checks. `split` allocates every piece, which is most of the 2.6 times that separate `words` from C.
- **Not shown to be cheaper than Python for a model.** Programs are about 25% shorter and failed runs are fewer, but the session total reported by the harness is about 8% higher, as measured above.
- **Threads share nothing, on purpose.** Values cross threads only as copies, which costs time proportional to their size; a value with a cycle cannot be sent, two references to one list inside a value arrive as two lists, and a function literal that captures values cannot go to another thread. Channels have no capacity limit, there is no `select` over several channels and no timeout on `recv`. Starting a thread costs a system thread and a heap of its own.
- **`http_serve` handlers run on many threads**, and on Linux many connections share one worker: a handler that is slow delays the other connections of its worker. State that handlers share must live in a thread of its own, reached through a channel. A runtime error in a handler answers 500, but what the handler had allocated is abandoned, not freed (a worker that has abandoned too much is replaced, which bounds the memory); the blocking API (`http_accept`, `http_read`) has no such protection.
- **Overflow checks cost something on arithmetic between call results**: 3 to 4% on the calls-and-arithmetic benchmark. The internal functions of the standard library (names starting with `__`) are not checked. A stack trace names an inlined function by its caller, with the inlined line, and a recursion expanded into itself shows one frame for two levels.
- **`stopping()` is polled**: there is no way to block until a stop request arrives, and the first call is what takes Ctrl+C over from the system.
- **Function literals copy what they capture.** A captured variable cannot be assigned inside the literal or after it (keep changing state in a struct field or a list). A literal that captures allocates one object each time it is created. A literal cannot call itself, and a call result cannot be called directly (`f(x)(y)`); store it in a variable first.
- **Generic bodies are checked per use.** The body of a generic function is checked for each set of types it is called with, so a function that is never called is checked only in its signature, and an error can appear when a new type is used. There are no interfaces or declared constraints. Each instance is a copy of the code.
- **Sorting with a comparison is slower than in Rust on lists of structs**, because structs are references and the comparison reads each one from memory; `sort_by` with a key is the fast way.
- **Floats are exact but not fast.** Text and floats convert exactly and std/math is within one unit in the last place, but the compiler moves floats through general registers: a call of `sin` or `exp` costs 35 to 55 ns, several times C. The only formatting is `fmt(x, decimals)`. There are no big integers, fractions or decimals, no matrices and no solvers.
- **One value per return and per assignment.** No `a, b = b, a`, no `fn f() (int, int)`, no stepped or descending `for` range, no `~`. On ten math problems this, with the missing big integers, made the Lychee solutions 17% longer than Python's ([docs/problems](docs/problems)).
- **Map hashes are seeded, not cryptographic.** The seed differs in each run and comes from the clock and from addresses, and the hash is a multiplication per word. It stops keys prepared in advance; it is not SipHash.
- **Typed JSON has gaps.** Field names must equal the keys (keys that are Lychee keywords need a `Json` field), and int, float and bool cannot be optional, so a number that may be missing needs a `Json` field. Database rows as structs hold only int, float, bool, byte, str and ?str fields. Forms are flat.
- **The HTTP server has no TLS.** The blocking form (`http_accept`, `http_read`) handles one connection at a time; `http_serve` handles many. Put a proxy such as Caddy or nginx in front of a public site, and set `https` in std/web's settings.
- **No rate limits.** Requests have limits on size and header count, and a connection silent for 30 seconds is closed, but there is no limit per client address and no rate limit on logins.
- **std/web sessions live in a signed cookie** unless a database is given: the visitor can read the data (it is signed, not encrypted), and browsers keep about 4 KB per cookie. `web_serve` answers requests one at a time on one thread.
- **The HTTP client is HTTP/1.1 only**: no HTTP/2, no compression, no proxies, no cookies kept between requests. Requests are made one at a time.
- **https on Linux needs TLS 1.3 and X25519.** Servers that offer only TLS 1.2 fail with a clear error; SChannel on Windows also speaks TLS 1.2. Linux does not fetch missing intermediate certificates and checks neither revocation nor name constraints; Windows does not check revocation either. See [docs/LINUX.md](docs/LINUX.md).
- **Cryptography is slower than OpenSSL**: 5 times for ChaCha20-Poly1305, 30 times for AES-GCM, as measured above. A handshake takes about 3 times as long as with OpenSSL.
- **The database is for one program at a time**, has no SQL and no joins, keeps the pages a transaction changes in memory until the commit, and never shrinks its file. Inserting rows with indexes is about 1.2 times slower than SQLite. See [docs/MODULES.md](docs/MODULES.md#limits).
- **Structs are always references.** There are no value structs or stack allocation of aggregates yet.
- **Syntax errors are reported one per function or type**, up to ten per run. Type errors are reported in groups of up to twenty. The language server goes further: it skips a broken statement and checks the rest of the function.
- **The language server is basic.** It rechecks the whole program on each change (about 3 ms for a small file, 40 to 80 ms for the 3,900 lines of `compiler/check.lych` with its imports), has no formatting, no workspace-wide symbol search, and finds references only in the files the open document loads. Completion after `.` reads the expression before the dot from the text, so it knows names, fields, calls and indexing but not every expression. The standard library opened through "go to definition" is a read-only copy in a temporary folder and is not checked.
- **Packages are minimal.** There is no registry, no search and no `lychee audit`; a package is found by its git URL and pinned by commit and hash. A package that is no longer needed stays in `lychee.lock` until it is removed by hand. Without git only github.com packages can be downloaded, and an archive from GitHub leaves out files that the repository marks `export-ignore`, so its hash can differ from a clone of the same commit.
- **Small test surface.** The compiler is new and has seen only the programs in this repository and the model trials described above.

## Roadmap

The full list of what is still missing, explained item by item, is in [TODO.md](TODO.md).

1. Removing most reference count operations (borrowed values, moves at the last use) and reporting provable cycles at compile time.
2. Loop optimizations and removal of bounds checks. The design of the code generator is in [docs/BACKEND.md](docs/BACKEND.md).
3. Microcontrollers: RISC-V first (ESP32-C3), then Xtensa (ESP32-S3). The plan and its open questions are in [docs/EMBEDDED.md](docs/EMBEDDED.md).
4. Rewriting the compiler in Lychee. The lexer, the parser, a source formatter and the type checker are already written in Lychee in [compiler/](compiler), and the checker gives the same diagnostics as the Rust one on every test and on 19,000 mutated programs. The code generator and the executable writers remain. See [docs/SELFHOST.md](docs/SELFHOST.md).

## Repository layout

```
SPEC.md              language specification, also printed by `lychee spec`
src/                 the compiler (Rust, no dependencies)
std/                 standard library, written in Lychee and embedded in the compiler
templates/           the projects that `lychee new` writes, and their AGENTS.md
install.ps1          installer for Windows; install.sh for Linux; tests/install/ tests both against a fake release
CHANGELOG.md         what each version added; the release notes come from it
llms.txt             the documents a model should read, in the llms.txt format
examples/            hello.lych, primes.lych, shapes.lych, site.lych, api.lych, fetch.lych, notes.lych (web app on std/db), server.lych (http_serve), app.lych (std/web: accounts, sessions, uploads, static files in public/)
tests/               language and library test suites (core, types, memory, closures, generics, threads, http_client, http_serve, proc, crypto, x509, tls, db and more)
tests/lsp/           the language server driven over stdio with scripted requests
docs/REFERENCE.md    long form of the specification, printed by `lychee spec full`
docs/PLAYGROUND.md   the playground in the browser and the interpreter behind it
site/                the website: build.py makes it from the repository; static/ has the editor and the WASI host, examples/ the playground examples
editors/             VS Code extension with a client for `lychee lsp`, Vim and Neovim files, setup for other editors
compiler/            the compiler being rewritten in Lychee: lexer, parser, formatter, type checker
docs/MODULES.md      functions of the extra standard modules
docs/LINUX.md        the Linux target: how to build and run, what differs
docs/BACKEND.md      the code generator: intermediate form, passes, register allocation
docs/RESEARCH.md     literature reviews on code generation, memory and models, with the decisions taken
docs/AI-STUDY.md     how models read and write code, and what that decided in the design
docs/EMBEDDED.md     plan for ESP32-class boards
docs/bench/          the speed tests in Lychee, Rust and Python, including the HTTP client, crypto, and std/db against SQLite; http/ has the server benchmark and its load generator
docs/tokens/         equivalent programs in five languages, a blog backend three ways, a web app in Lychee and Python, and the token counting script
docs/trials/         the same tasks written by a model in Lychee and in Python, with results
```

## License

MIT. See [LICENSE](LICENSE).
