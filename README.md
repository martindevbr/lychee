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
| Tokens of the same small program | 296 | 344 | 441 | shortest (Go 444, TypeScript 411) |
| Tokens of a data report (group, sort by key, filter) | 272 | 286 | 388 | shortest; 387 without function literals |
| **Speed** | | | | |
| Calls and arithmetic | 0.17 s | not measured | 0.13 s | 1.4 times the Rust time, **goal not met** |
| Allocation (building trees) | 0.06 s | not measured | 0.24 s | 4 times faster than Rust |
| Text and maps | 0.13 s | 0.23 s | 0.15 s | faster than Rust and Python |
| Closures and generics (filter, map, fold, sort by key) | 0.22 s | 2.1 s | 0.09 s | 2.4 times the Rust time, 9 times faster than Python |
| Build of a small program | 0.05 to 0.2 s | none | 0.4 s | faster than Rust |
| Hello world executable | 5 KB | none | 130 KB | 26 times smaller than Rust |
| **Reach** | | | | |
| Systems | Windows, Linux | many | many | behind |
| Language tests passing | 178 on each system | | | |
| Compiler written in Lychee itself | lexer, parser, formatter and type checker (8,200 lines); code generator still in Rust | | | **goal not met** |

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
| No training data | Familiar syntax built from common words. The whole language is described in [SPEC.md](SPEC.md), about 1,650 tokens, which the compiler prints with `lychee spec` |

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

**Standard modules.** The core library (strings, lists, maps, conversion, formatting, arguments, time, random numbers) is always available. `std/fs` reads, writes and lists files. `std/json` parses and writes JSON. `std/http` is a small blocking HTTP server with headers, form and query parsing. Any function of a Windows DLL can be declared and called directly:

```
extern "kernel32.dll" fn Sleep(ms int)
```

**Forms from other languages are accepted.** A model writes a new language by analogy with the ones it knows, and every rejected habit costs a full step of an agent session. So the compiler takes `let x = 1`, `fn f(a: int) -> int`, `xs.push(v)`, `s.len()`, `for cond { }`, `x++`, `nil`, `and`/`not`, `"n=" + n` and `Shape.Circle(1.0)` and treats them as their Lychee form. The specification teaches only the canonical form.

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

The same two programs were written in Lychee and in four popular languages, each in its usual style and using only its standard library. Sources and the counting script are in [docs/tokens](docs/tokens). The tokenizer is the open `o200k_base`; other models split text differently, so read these as relative sizes.

| Program | Lychee | Python | TypeScript | Go | Rust |
|---|---|---|---|---|---|
| Inventory (structs, parsing, errors, optionals, a test) | 296 | 344 (1.16x) | 411 (1.39x) | 444 (1.50x) | 441 (1.49x) |
| HTTP server with three routes | 162 | 252 (1.56x) | not written | 206 (1.27x) | 491 (3.03x) |
| Report: group by city, sort by key, top 3, filter, average | 272 | 286 (1.05x) | not written | not written | 388 (1.43x) |

Function literals and the generic helpers shortened the Lychee programs: the inventory from 304 to 296 tokens (one summing loop became `sum(map(items, it => it.qty))`), and the report from 387 tokens in the style of version 0.9 (named comparison functions, a helper struct and loops, kept as [report-0.9.lych](docs/tokens/report-0.9.lych)) to 272. The server has no list processing and did not change. The specification grew from 2,035 to 2,263 tokens to describe them.

Two caveats. The Rust server is long because Rust has no HTTP in its standard library, which is a library gap more than a language one. And the specification costs about 1,650 tokens of input per session, so the saving only pays off after the first couple of hundred lines of generated code.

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

### Speed, build time and size

Three programs, each also written in Rust and built with `rustc -C opt-level=3`. Times are the median of 15 runs with the process pinned to one core, taken with [docs/bench/measure.py](docs/bench/measure.py). Sources are in [docs/bench](docs/bench).

| Program | Lychee 0.9 | Lychee 0.7 | Rust | CPython 3.13 |
|---|---|---|---|---|
| `numbers`: recursive `fib(38)` plus 100 million list additions | 0.17 s | 0.28 s | 0.13 s | not measured |
| `trees`: build and walk 40 binary trees of depth 16 | 0.06 s | 0.08 s | 0.24 s | not measured |
| `words`: 300,000 lines of text split, counted in a map, upper-cased | 0.13 s | 0.19 s | 0.15 s | 0.23 s |
| `pipeline`: 2 million structs filtered, mapped, folded and sorted by key with function literals | 0.22 s | cannot compile it | 0.09 s | 2.1 s |

- **Calls and arithmetic** (`numbers`): Lychee takes 1.4 times the Rust time. Version 0.8 replaced the code generator with one that has an intermediate form, register allocation by linear scan, inlining and a few cheap passes, which cut this test by 40%. The remaining distance is loop optimization and vectorization, which the compiler does not do.
- **Allocation** (`trees`): Lychee is about 4 times faster than Rust with `Box`. Its allocator takes and returns fixed-size blocks from free lists, and an enum variant without values (the tree's leaf) is a shared constant that is never allocated. This is a favorable case and not evidence about programs in general.
- **Text and maps** (`words`): Lychee is slightly faster than Rust written in the plain way (`String`, `HashMap`, `format!`) and 1.8 times faster than Python.
- **Closures and generics** (`pipeline`): Lychee takes about 2.4 times the Rust time and is about 9 times faster than CPython. The literals are inlined into the instances of `filter`, `map` and `fold`; what remains is allocation (each order is a heap object, where Rust stores them inline in the vector), and `sort_by`, which takes about 90 ms of the 0.22 s. With a comparison function instead of a key, the sort alone takes about 0.27 s, because each comparison reads two structs from scattered memory. Times varied between 0.21 and 0.24 s across sessions on this machine. The three programs that do not use function values compile to the same bytes as before function literals were added.

| | Lychee | Rust |
|---|---|---|
| Build of a small program | about 0.05 to 0.2 s | about 0.4 s |
| Hello world executable, Windows | 5 KB | 130 KB |
| Hello world executable, Linux | 4 KB | not measured |
| Guestbook web application | 24 KB | not written |

These are three small programs on one laptop. They show where the compiler stands, not how every program will behave.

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
| Function literals with captures, generic functions, structs and enums, `map` `filter` `fold` `any` `all` `sum` `sort_by` | Working, covered by [tests/closures.lych](tests/closures.lych) and [tests/generics.lych](tests/generics.lych) |
| Text form of any value in `print`, `str` and interpolation: structs, enums, lists, maps, optionals | Working, covered by [tests/text.lych](tests/text.lych) |
| `std/fs`, `std/http`, `std/json`, direct DLL calls with `extern` | Working |
| Arguments, standard input, environment, time, random numbers, number formatting | Working, covered by [tests/library.lych](tests/library.lych) |
| Multiple files with `import` | Working |
| Native Windows x86-64 output without external tools | Working |
| Native Linux x86-64 output: static ELF, system calls only, no libc | Working, same suites pass on both systems |
| `std/math`, `std/time`, `std/encoding`, `std/hash`, `std/csv`, `std/regex`, `std/template`, `std/url` | Working, see [docs/MODULES.md](docs/MODULES.md) |

## Limits you should know

- **x86-64 only.** Windows and Linux. No macOS, ARM or microcontroller output yet. The Linux target is new; see [docs/LINUX.md](docs/LINUX.md) for what differs.
- **Cycles are not freed.** Memory is reclaimed by reference counting, so two values that refer to each other stay allocated. `lychee test` reports them as leaked objects. The usual fix is to link by an index into a list. Freed memory is reused by the program and never returned to the operating system.
- **Counting is not optimized yet.** Every copy of a reference adjusts a count. Removing most of those operations is the next step in [docs/RESEARCH.md](docs/RESEARCH.md).
- **Not faster than Rust in general.** Of three measured programs it is faster on two and takes 1.4 times as long on the one that is all calls and arithmetic. There is no loop optimization, no vectorization and no removal of bounds checks.
- **Not shown to be cheaper than Python for a model.** Programs are about 25% shorter and failed runs are fewer, but the session total reported by the harness is about 8% higher, as measured above.
- **No threads.**
- **Function literals copy what they capture.** A captured variable cannot be assigned inside the literal or after it (keep changing state in a struct field or a list). A literal that captures allocates one object each time it is created. A literal cannot call itself, and a call result cannot be called directly (`f(x)(y)`); store it in a variable first.
- **Generic bodies are checked per use.** The body of a generic function is checked for each set of types it is called with, so a function that is never called is checked only in its signature, and an error can appear when a new type is used. There are no interfaces or declared constraints. Each instance is a copy of the code.
- **Sorting with a comparison is slower than in Rust on lists of structs**, because structs are references and the comparison reads each one from memory; `sort_by` with a key is the fast way.
- **Floats are basic.** Arithmetic, comparison, `sqrt`, parsing and printing with up to six decimals. No formatting options and no math library yet.
- **The HTTP server handles one connection at a time** and has no TLS.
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
examples/            hello.lych, primes.lych, shapes.lych, site.lych
tests/               language test suites (core, types, text, habits, memory, library, functions)
docs/REFERENCE.md    long form of the specification, printed by `lychee spec full`
editors/             syntax highlighting for VS Code and Vim, with a problem matcher for compiler errors
compiler/            the compiler being rewritten in Lychee: lexer, parser, formatter, type checker
docs/MODULES.md      functions of the extra standard modules
docs/LINUX.md        the Linux target: how to build and run, what differs
docs/BACKEND.md      the code generator: intermediate form, passes, register allocation
docs/RESEARCH.md     literature reviews on code generation, memory and models, with the decisions taken
docs/AI-STUDY.md     how models read and write code, and what that decided in the design
docs/EMBEDDED.md     plan for ESP32-class boards
docs/bench/          the speed tests in Lychee and Rust
docs/tokens/         equivalent programs in five languages and the token counting script
docs/trials/         the same tasks written by a model in Lychee and in Python, with results
```

## License

MIT. See [LICENSE](LICENSE).
