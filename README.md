# Lychee Lang

[![CI](https://github.com/martindevbr/lychee/actions/workflows/ci.yml/badge.svg)](https://github.com/martindevbr/lychee/actions/workflows/ci.yml)

Lychee Lang (Lychee for short) is a small compiled language designed to be written by AI coding agents. A model that has never seen it can read one short specification and produce working programs, and the compiler answers every mistake with the exact change to make.

The compiler turns `.lych` source into a native Windows or Linux executable by itself. It writes the machine code and the executable file directly: there is no LLVM, no C compiler, no linker and no C runtime underneath. A web application with an HTTP server and file storage compiles in about 50 ms to a 24 KB `.exe`, and a hello world is 5 KB.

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

> **Status: version 0.9, an early base.** The language, the compiler and the standard modules shown here work and are tested. Several goals of the project are not reached yet (it is faster than Rust on some programs and slower on others, and not shown to be cheaper for a model than Python), and the sections [What works today](#what-works-today) and [Limits you should know](#limits-you-should-know) say exactly which.

## Scoreboard

Where Lychee stands against other languages, updated at each version. This table is for version 0.9. Every number is measured with files in this repository; the sections under [Measurements](#measurements) explain each one and its limits.

| Measure | Lychee | Python | Rust | Verdict |
|---|---|---|---|---|
| **Written by a model** | | | | |
| Tokens of the finished programs, average per session | 3,414 | 4,336 | not measured | 21% shorter than Python |
| Runs with an error or failing test, per session | 0.7 | 1.4 | not measured | half of Python |
| Sessions finished with no failed run | 4 of 6 | 0 of 5 | not measured | ahead |
| Tokens of the whole agent session | 83,792 | 75,364 | not measured | 11% more than Python, **goal not met** |
| **Written by hand** | | | | |
| Tokens of the same small program | 304 | 344 | 441 | shortest (Go 444, TypeScript 411) |
| **Speed** | | | | |
| Calls and arithmetic | 0.16 s | not measured | 0.13 s | 1.25 times the Rust time, **goal not met** |
| Allocation (building trees) | 0.06 s | not measured | 0.24 s | 4 times faster than Rust |
| Text and maps | 0.13 s | 0.23 s | 0.15 s | faster than Rust and Python |
| HTTP server, 64 keep-alive connections, Windows | 176k to 244k requests/s | 16k | 134k to 213k | ahead of Rust in every paired run |
| HTTP server, same, Linux (WSL 2) | 81k to 92k requests/s | 1.4k | 75k to 81k | ahead of Rust, load generator is the limit |
| CPU-parallel (primes, 12 threads) | 0.24 s | not measured | 0.25 s | same as Rust |
| Build of a small program | 0.05 to 0.2 s | none | 0.4 s | faster than Rust |
| Hello world executable | 5 KB | none | 130 KB | 26 times smaller than Rust |
| **Reach** | | | | |
| Systems | Windows, Linux | many | many | behind |
| Language tests passing | 175 on each system | | | |
| Compiler written in Lychee itself | lexer, parser, formatter and type checker (6,400 lines); code generator still in Rust | | | **goal not met** |

The model figures come from eleven sessions of one model (Claude Haiku) on six tasks, which is a small sample. The speed figures are single programs on one laptop.

**About the source in this repository.** The compiler in `src/` is written in Rust for now, because a new language needs an existing one to build its first compiler. Everything in `std/`, `examples/` and `tests/` is Lychee (`.lych`), including the whole standard library. GitHub does not know the `.lych` extension yet, so its language bar shows only Rust. The plan is to rewrite the compiler in Lychee once the language can carry it.

## Contents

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
| No training data | Familiar syntax built from common words. The whole language is described in [SPEC.md](SPEC.md), about 2,300 tokens, which the compiler prints with `lychee spec` |

The reasoning and the experiments behind these decisions are in [docs/AI-STUDY.md](docs/AI-STUDY.md).

Readability for humans was not a design goal, although the result reads much like Go without the ceremony.

## Quick start

Requirements: Windows 10 or 11, or Linux, on x86-64, and a [Rust toolchain](https://rustup.rs) to build the compiler. The compiler has no dependencies besides the Rust standard library.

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
lychee summary file.lych            signatures without bodies
lychee spec                        print the language specification
```

Add `--json` right after the command to get diagnostics as JSON lines.

### Using Lychee with an AI agent

Give the agent the specification and the compiler. With a coding agent that can run commands, one instruction is enough:

```
Run `lychee spec` and read it. Write the program in Lychee, then use
`lychee test` and `lychee run` until it works. Apply the "fix:" text of each error.
```

For a chat model without tools, paste the content of [SPEC.md](SPEC.md) before the request.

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

**Standard modules.** The core library (strings, lists, maps, conversion, formatting, arguments, time, random numbers, threads and channels) is always available. `std/fs` reads, writes and lists files. `std/json` parses and writes JSON. `std/http` is an HTTP server with headers, form and query parsing: a simple blocking form, and `http_serve`, which answers on every processor with keep-alive. Any function of a Windows DLL can be declared and called directly:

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

**Functions are values.** A function is passed by its name, stored in a struct field, a list or a map, and called through the variable. `sort(users, by_age)` sorts any list with a comparison function.

**Things that do not exist, on purpose:** classes, methods, inheritance, user-defined generics, anonymous functions, macros, exceptions, operator overloading, implicit conversions between unrelated types, global variables and null.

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

The same two programs were written in Lychee and in four popular languages, each in its usual style and using only its standard library. Sources and the counting script are in [docs/tokens](docs/tokens). The tokenizer is the open `o200k_base`; other models split text differently, so read these as relative sizes.

| Program | Lychee | Python | TypeScript | Go | Rust |
|---|---|---|---|---|---|
| Inventory (structs, parsing, errors, optionals, a test) | 304 | 344 (1.13x) | 411 (1.35x) | 444 (1.46x) | 441 (1.45x) |
| HTTP server with three routes | 162 | 252 (1.56x) | not written | 206 (1.27x) | 491 (3.03x) |

Two caveats. The Rust server is long because Rust has no HTTP in its standard library, which is a library gap more than a language one. And the specification costs about 2,300 tokens of input per session, so the saving only pays off after the first couple of hundred lines of generated code.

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

### Threads and the HTTP server

**HTTP throughput.** The same small server (`/` answers `hello`) in Lychee ([server.lych](docs/bench/http/server.lych), `http_serve`), Rust with the standard library only ([server.rs](docs/bench/http/server.rs), a pool of 128 threads accepting on one socket, built with `rustc -C opt-level=3`) and Python ([server.py](docs/bench/http/server.py), `ThreadingHTTPServer`). The load generator is written in Rust with the standard library ([load.rs](docs/bench/http/load.rs)): 64 keep-alive connections, one request in flight on each, 10 seconds after one second of warm-up. Server pinned to logical processors 0 to 3 (two performance cores with hyper-threading), load generator to 4 to 11, with [run.py](docs/bench/http/run.py) on Windows and [run_linux.sh](docs/bench/http/run_linux.sh) under WSL 2. Go is not installed on this machine and was not measured.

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

### Speed, build time and size

Three programs, each also written in Rust and built with `rustc -C opt-level=3`. Times are the median of 15 runs with the process pinned to one core, taken with [docs/bench/measure.py](docs/bench/measure.py). Sources are in [docs/bench](docs/bench).

| Program | Lychee 0.9 | Lychee 0.7 | Rust | CPython 3.13 |
|---|---|---|---|---|
| `numbers`: recursive `fib(38)` plus 100 million list additions | 0.16 s | 0.28 s | 0.13 s | not measured |
| `trees`: build and walk 40 binary trees of depth 16 | 0.06 s | 0.08 s | 0.24 s | not measured |
| `words`: 300,000 lines of text split, counted in a map, upper-cased | 0.13 s | 0.19 s | 0.15 s | 0.23 s |

- **Calls and arithmetic** (`numbers`): Lychee takes 1.25 times the Rust time (0.16 s after loop alignment; it was 0.17 s). Version 0.8 replaced the code generator with one that has an intermediate form, register allocation by linear scan, inlining and a few cheap passes, which cut this test by 40%. The remaining distance is loop optimization and vectorization, which the compiler does not do.
- **Allocation** (`trees`): Lychee is about 4 times faster than Rust with `Box`. Its allocator takes and returns fixed-size blocks from free lists, and an enum variant without values (the tree's leaf) is a shared constant that is never allocated. This is a favorable case and not evidence about programs in general.
- **Text and maps** (`words`): Lychee is slightly faster than Rust written in the plain way (`String`, `HashMap`, `format!`) and 1.8 times faster than Python.

| | Lychee | Rust |
|---|---|---|
| Build of a small program | about 0.05 to 0.2 s | about 0.4 s |
| Hello world executable, Windows | 5 KB | 130 KB |
| Hello world executable, Linux | 4 KB | not measured |
| Guestbook web application | 24 KB | not written |

These are three small programs on one laptop. They show where the compiler stands, not how every program will behave.

## How the compiler works

The compiler is about 8,700 lines of Rust with no external crates.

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

A few facts about the generated programs:

- **No linker and no C runtime.** On Windows the executable imports only the system functions it calls (`kernel32.dll`, plus `ws2_32.dll` when `std/http` is used). On Linux it is a static ELF file that talks to the kernel with system calls. `lychee build --target linux` and `--target windows` work from either system.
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
| Test blocks and `lychee test` | Working |
| Diagnostics with fix hints, JSON output | Working |
| Core library: strings, lists, `remove`, `sort_ints`, `sort_strs`, conversion | Working |
| Equality by content for any type, accepted forms from other languages, default field values | Working, covered by [tests/habits.lych](tests/habits.lych) |
| Automatic memory release by reference counting, with a leak report in test runs and a compile error for certain cycles | Working, covered by [tests/memory.lych](tests/memory.lych) |
| Functions as values, `sort` with a comparison function | Working, covered by [tests/functions.lych](tests/functions.lych) |
| Text form of any value in `print`, `str` and interpolation: structs, enums, lists, maps, optionals | Working, covered by [tests/text.lych](tests/text.lych) |
| `std/fs`, `std/http`, `std/json`, direct DLL calls with `extern` | Working |
| Threads, channels, `http_serve` with keep-alive on every processor | Working, covered by [tests/threads.lych](tests/threads.lych) on both systems |
| Arguments, standard input, environment, time, random numbers, number formatting | Working, covered by [tests/library.lych](tests/library.lych) |
| Multiple files with `import` | Working |
| Native Windows x86-64 output without external tools | Working |
| Native Linux x86-64 output: static ELF, system calls only, no libc | Working, same suites pass on both systems |
| `std/math`, `std/time`, `std/encoding`, `std/hash`, `std/csv`, `std/regex`, `std/template`, `std/url` | Working, see [docs/MODULES.md](docs/MODULES.md) |

## Limits you should know

- **x86-64 only.** Windows and Linux. No macOS, ARM or microcontroller output yet. The Linux target is new; see [docs/LINUX.md](docs/LINUX.md) for what differs.
- **Cycles are not freed.** Memory is reclaimed by reference counting, so two values that refer to each other stay allocated. `lychee test` reports them as leaked objects. The usual fix is to link by an index into a list. Freed memory is reused by the program and never returned to the operating system.
- **Counting is not optimized yet.** Every copy of a reference adjusts a count. Removing most of those operations is the next step in [docs/RESEARCH.md](docs/RESEARCH.md).
- **Not faster than Rust in general.** Of three measured programs it is faster on two and takes 1.25 times as long on the one that is all calls and arithmetic. There is no loop optimization, no vectorization and no removal of bounds checks.
- **Not shown to be cheaper than Python for a model.** Programs are about 25% shorter and failed runs are fewer, but the session total reported by the harness is about 8% higher, as measured above.
- **No user-defined generics.** Lists, maps and channels are the only generic containers. Sorting exists only for lists of `int` and `str`.
- **Threads share nothing, on purpose.** Values cross threads only as copies, which costs time proportional to their size; a value with a cycle cannot be sent, and two references to one list inside a value arrive as two lists. Channels have no capacity limit, there is no `select` over several channels and no timeout on `recv`. Starting a thread costs a system thread and a heap of its own.
- **`http_serve` handlers run on many threads**, and on Linux many connections share one worker: a handler that is slow delays the other connections of its worker. State that handlers share must live in a thread of its own, reached through a channel.
- **Floats are basic.** Arithmetic, comparison, `sqrt`, parsing and printing with up to six decimals. No formatting options and no math library yet.
- **The HTTP server has no TLS.** The blocking form (`http_accept`, `http_read`) handles one connection at a time; `http_serve` handles many.
- **Structs are always references.** There are no value structs or stack allocation of aggregates yet.
- **Syntax errors are reported one per function or type**, up to ten per run. Type errors are reported in groups of up to twenty.
- **Small test surface.** The compiler is new and has seen only the programs in this repository and the model trials described above.

## Roadmap

1. Removing most reference count operations (borrowed values, moves at the last use) and reporting provable cycles at compile time.
2. Loop optimizations and removal of bounds checks. The design of the code generator is in [docs/BACKEND.md](docs/BACKEND.md).
3. Microcontrollers: RISC-V first (ESP32-C3), then Xtensa (ESP32-S3). The plan and its open questions are in [docs/EMBEDDED.md](docs/EMBEDDED.md).
4. Rewriting the compiler in Lychee. The lexer, the parser, a source formatter and the type checker are already written in Lychee in [compiler/](compiler), and the checker gives the same diagnostics as the Rust one on every test and on 19,000 mutated programs. The code generator and the executable writers remain. See [docs/SELFHOST.md](docs/SELFHOST.md).

## Repository layout

```
SPEC.md              language specification, also printed by `lychee spec`
src/                 the compiler (Rust, no dependencies)
std/                 standard library, written in Lychee and embedded in the compiler
examples/            hello.lych, primes.lych, shapes.lych, site.lych, api.lych, server.lych
tests/               language test suites (core, types, text, habits, memory, library, functions, threads, ...)
docs/REFERENCE.md    long form of the specification, printed by `lychee spec full`
editors/             syntax highlighting for VS Code and Vim, with a problem matcher for compiler errors
compiler/            the compiler being rewritten in Lychee: lexer, parser, formatter, type checker
docs/MODULES.md      functions of the extra standard modules
docs/LINUX.md        the Linux target: how to build and run, what differs
docs/BACKEND.md      the code generator: intermediate form, passes, register allocation
docs/RESEARCH.md     literature reviews on code generation, memory and models, with the decisions taken
docs/AI-STUDY.md     how models read and write code, and what that decided in the design
docs/EMBEDDED.md     plan for ESP32-class boards
docs/bench/          the speed tests in Lychee and Rust; http/ has the server benchmark and its load generator
docs/tokens/         equivalent programs in five languages and the token counting script
docs/trials/         the same tasks written by a model in Lychee and in Python, with results
```

## License

MIT. See [LICENSE](LICENSE).
