# Paxel

[![CI](https://github.com/martindevbr/paxel/actions/workflows/ci.yml/badge.svg)](https://github.com/martindevbr/paxel/actions/workflows/ci.yml)

Paxel is a small compiled language designed to be written by AI coding agents. A model that has never seen it can read one short specification and produce working programs, and the compiler answers every mistake with the exact change to make.

The compiler turns `.pxl` source into a native Windows executable by itself. It writes the machine code and the executable file directly: there is no LLVM, no C compiler, no linker and no C runtime underneath. A web application with an HTTP server and file storage compiles in about 45 ms to a 30 KB `.exe`, and a hello world is 6 KB.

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

> **Status: version 0.2, an early base.** The language, the compiler and the standard modules shown here work and are tested. Several goals of the project are not reached yet (it is not faster than Rust, and not cheaper for a model than Python), and the sections [What works today](#what-works-today) and [Limits you should know](#limits-you-should-know) say exactly which.

**About the source in this repository.** The compiler in `src/` is written in Rust for now, because a new language needs an existing one to build its first compiler. Everything in `std/`, `examples/` and `tests/` is Paxel (`.pxl`), including the whole standard library. GitHub does not know the `.pxl` extension yet, so its language bar shows only Rust. The plan is to rewrite the compiler in Paxel once the language can carry it.

## Contents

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

Paxel makes one decision for each of these:

| Cost | Decision |
|---|---|
| Tokens written | No semicolons, no parentheses around conditions, type inference for locals, string interpolation, three short forms of error handling, no imports for the core library |
| Failed builds | One way to write each thing. Every compiler error carries a `fix:` line. Mistakes imported from Rust, Go, Python and C are recognized by name |
| Context | No global variables, no methods, no hidden control flow. A signature shows what a function takes, what it returns and whether it can fail. `paxel summary` prints the signatures of a file without the bodies |
| No training data | Familiar syntax built from common words. The whole language is described in [SPEC.md](SPEC.md), about 3,100 tokens, which the compiler prints with `paxel spec` |

The reasoning and the experiments behind these decisions are in [docs/AI-STUDY.md](docs/AI-STUDY.md).

Readability for humans was not a design goal, although the result reads much like Go without the ceremony.

## Quick start

Requirements: Windows 10 or 11 (x86-64) and a [Rust toolchain](https://rustup.rs) to build the compiler. The compiler has no dependencies besides the Rust standard library.

```
git clone https://github.com/martindevbr/paxel
cd paxel
cargo build --release
```

The result is a single file, `target/release/paxel.exe`. Copy it anywhere on your `PATH`.

```
paxel run examples/hello.pxl      compile and run
paxel test tests/core.pxl         run the test blocks of a file
paxel build examples/site.pxl     write examples/site.exe
paxel check file.pxl              report errors only
paxel summary file.pxl            signatures without bodies
paxel spec                        print the language specification
```

Add `--json` right after the command to get diagnostics as JSON lines.

### Using Paxel with an AI agent

Give the agent the specification and the compiler. With a coding agent that can run commands, one instruction is enough:

```
Run `paxel spec` and read it. Write the program in Paxel, then use
`paxel test` and `paxel run` until it works. Apply the "fix:" text of each error.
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

**Tests live next to the code** and run with `paxel test`.

```
test "parse" {
	assert parse_item("x = 7")?.qty == 7
	assert (parse_item("broken") or Item{name: "", qty: -1}).qty == -1
}
```

**Standard modules.** The core library (strings, lists, conversion) is always available. `std/fs` reads and writes files. `std/http` is a small blocking HTTP server with form and query parsing. Any function of a Windows DLL can be declared and called directly:

```
extern "kernel32.dll" fn Sleep(ms int)
```

**Things that do not exist, on purpose:** classes, methods, inheritance, user-defined generics, closures, macros, exceptions, operator overloading, implicit conversions between unrelated types, global variables and null.

See [examples/site.pxl](examples/site.pxl) for a complete guestbook web application in about 80 lines, and [examples/shapes.pxl](examples/shapes.pxl) for enums, maps and floats together.

## Errors that say what to change

Diagnostics are one line each, in a fixed shape that is cheap to read and easy to parse:

```
file:line:col CODE message | fix: what to change
```

Real output for a file full of habits from other languages:

```
demo.pxl:2:1 E014 unknown type 'i64' | fix: use `int` (64-bit signed)
demo.pxl:5:11 E012 cannot read '.x' of an optional | fix: unwrap it first: `if v := x { v.field }`
demo.pxl:7:2 E010 unknown name 'coutn' | fix: did you mean `count`?
demo.pxl:8:2 E011 unknown function 'length' | fix: use `len(x)`
demo.pxl:9:16 E012 cannot add int and str | fix: interpolate instead: "${a}${b}", or convert with str(x)
demo.pxl:10:5 E012 condition: expected bool, got int | fix: compare explicitly: `x != 0`
demo.pxl:12:2 E017 'x' is already declared in this block | fix: use `x = value` to assign
```

Runtime failures also name the place:

```
trap: index out of bounds at demo.pxl:4
```

Test runs print only the failures, with the values that were compared, and one summary line:

```
FAIL totals: assert failed at demo.pxl:2: 4 == 5
tests: 11 passed, 1 failed
```

## Measurements

All numbers below come from this repository and can be reproduced. They were taken on one laptop and are indications, not a benchmark suite.

### Tokens

The same two programs were written in Paxel and in four popular languages, each in its usual style and using only its standard library. Sources and the counting script are in [docs/tokens](docs/tokens). The tokenizer is the open `o200k_base`; other models split text differently, so read these as relative sizes.

| Program | Paxel | Python | TypeScript | Go | Rust |
|---|---|---|---|---|---|
| Inventory (structs, parsing, errors, optionals, a test) | 304 | 344 (1.13x) | 411 (1.35x) | 444 (1.46x) | 441 (1.45x) |
| HTTP server with three routes | 162 | 252 (1.56x) | not written | 206 (1.27x) | 491 (3.03x) |

Two caveats. The Rust server is long because Rust has no HTTP in its standard library, which is a library gap more than a language one. And the specification costs about 3,100 tokens of input once per session, so the saving only pays off after the first few hundred lines of generated code.

### Programs written by models that had never seen the language

Two fresh agent sessions received only the output of `paxel spec` and the compiler, with the repository off limits. Each wrote three programs in one go and logged every error.

| Model | Programs | Lines | Builds that failed because of the language |
|---|---|---|---|
| Claude Haiku | word counter, bank ledger with 7 tests, HTTP todo server | 271 | 1 |
| Claude Sonnet | JSON parser, task scheduler with topological sort, HTTP notes server with file storage | 628 | 2 |

All six programs ended up working, and the servers were exercised with real requests. The three failures were a `?` applied to an optional, an ordering comparison between strings and a `catch` block used as a value. Each one led to a change in the compiler or the specification, described in [docs/AI-STUDY.md](docs/AI-STUDY.md). This is a small sample from one model family, and the same tasks were not run in other languages for comparison.

### The same tasks in Paxel and in Python

Three tasks (a log analyzer, an expression evaluator and an HTTP key-value store) were given to fresh sessions of the same model, one writing Paxel from the specification alone and one writing Python. Programs and details are in [docs/trials](docs/trials).

| | Paxel, first run | Paxel, second run | Python |
|---|---|---|---|
| Tokens spent by the whole session | 77,352 | 82,989 | 75,095 |
| Tool calls | 13 | 11 | 9 |
| Runs that reported an error or a failing test | 2 | 2 | 2 |
| Tokens of the three finished programs | 3,544 | 3,619 | 4,194 |
| Lines of the three finished programs | 393 | 481 | 514 |
| All three programs working | yes | yes | yes |

**Paxel did not come out cheaper than Python in total session tokens.** The sessions are within about 10% of each other, inside the variation between runs. The finished Paxel programs are 14% to 16% shorter, and reading the specification consumes that saving. What the result does show is that a language the model had never seen matched, in cost and correctness, the language it knows best. Each failure found in these runs was turned into a compiler change.

### Speed, build time and size

A recursive `fib(38)` plus 100 million list additions, median of five runs:

| | Run time | Build time | Executable |
|---|---|---|---|
| Paxel 0.2 | 0.41 s | about 0.05 to 0.14 s | 7 KB |
| Rust, optimized (`rustc -O`) | 0.16 s | about 0.23 s | 135 KB |
| Rust, debug build | 0.52 s | about 0.20 s | larger |
| CPython 3.13, `fib(38)` only | 4.9 s | none | none |

Paxel is about 2.5 times slower than optimized Rust on this test. The code generator is deliberately simple and performs no optimization yet: every value goes through the stack. Matching optimized native compilers is a goal for later versions, not something this version does.

## How the compiler works

The compiler is about 4,200 lines of Rust in eight files, with no external crates.

```
source.pxl
   |  lexer.rs      text to tokens; newlines end statements
   |  parser.rs     tokens to syntax tree; recognizes foreign syntax and suggests the Paxel form;
   |                after an error it resumes at the next top-level item
   |  check.rs      names and types; lowers interpolation, string operators and builtins to calls
   |  codegen.rs    syntax tree to x86-64 machine code
   |  pe.rs         writes the .exe: headers, code, data and import tables
   v
program.exe
```

A few facts about the generated programs:

- **No linker and no C runtime.** The executable imports only the Windows functions it calls (`kernel32.dll`, plus `ws2_32.dll` when `std/http` is used).
- **Only reachable functions are emitted.** Code that the program never calls, including unused parts of the standard library, is left out of the executable.
- **The standard library is written in Paxel.** `std/prelude.pxl`, `std/fs.pxl` and `std/http.pxl` are embedded in the compiler and compiled with each program. Only a handful of memory primitives are built into the code generator.
- **One word per value.** Integers, floats, booleans and bytes are stored in 64-bit slots. Strings, lists and structs are references to memory laid out as `[length][capacity][data]` or as a sequence of fields. Strings always carry a terminating zero byte, so they can be passed to C APIs unchanged.
- **Memory safety by construction, for now.** There is no way to take the address of a local, no pointer arithmetic, no null, no uninitialized variable, every index is checked, and memory is never freed before the process exits. That last point makes this version safe in the simplest possible way and also unsuitable for long-running programs with growing data. See the limits below.
- **Fallible functions cost one register.** The error string travels in `rdx` beside the normal result in `rax`. Checking it is a single test instruction.

The Rust implementation is a bootstrap stage. Once the language can express its own compiler comfortably, the compiler will be rewritten in Paxel and the Rust code retired.

## What works today

| Area | State |
|---|---|
| Functions, structs, lists, strings, optionals, constants | Working, covered by [tests/core.pxl](tests/core.pxl) |
| Enums with data, exhaustive `match`, maps, 64-bit floats | Working, covered by [tests/types.pxl](tests/types.pxl) |
| Fallible functions with `?`, `or`, `catch`, `fail` | Working |
| String interpolation, slicing, core string library | Working |
| Bounds checks, division checks, located runtime traps | Working |
| Test blocks and `paxel test` | Working |
| Diagnostics with fix hints, JSON output | Working |
| Core library: strings, lists, `remove`, `sort_ints`, `sort_strs`, conversion | Working |
| Text form of any value in `print`, `str` and interpolation: structs, enums, lists, maps, optionals | Working, covered by [tests/text.pxl](tests/text.pxl) |
| `std/fs`, `std/http`, direct DLL calls with `extern` | Working |
| Multiple files with `import` | Working |
| Native Windows x86-64 output without external tools | Working |

## Limits you should know

- **Windows x86-64 only.** No Linux, macOS or microcontroller output yet.
- **Memory is not reclaimed.** This version allocates and never frees. This is fine for tools and short-lived programs. A server that keeps allocating will grow until it is restarted. Scoped arenas are the next major piece of work.
- **Not faster than Rust.** Build time and executable size are better. Run time is not, as measured above.
- **Not cheaper than Python for a model, so far.** Programs are shorter, total session cost is about the same, as measured above.
- **No user-defined generics and no threads.** Lists and maps are the only generic containers. Sorting exists only for lists of `int` and `str`.
- **Floats are basic.** Arithmetic, comparison, `sqrt`, parsing and printing with up to six decimals. No formatting options and no math library yet.
- **The HTTP server handles one connection at a time** and has no TLS.
- **Structs are always references.** There are no value structs or stack allocation of aggregates yet.
- **Syntax errors are reported one per function or type**, up to ten per run. Type errors are reported in groups of up to twenty.
- **Small test surface.** The compiler is new and has seen only the programs in this repository and the model trials described above.

## Roadmap

1. Scoped arenas with compile-time escape checking, replacing the allocator that never frees.
2. An intermediate representation, register allocation and basic optimization.
3. Linux x86-64 output.
4. Microcontrollers: RISC-V first (ESP32-C3), then Xtensa (ESP32-S3). The plan and its open questions are in [docs/EMBEDDED.md](docs/EMBEDDED.md).
5. Rewriting the compiler in Paxel.

## Repository layout

```
SPEC.md              language specification, also printed by `paxel spec`
src/                 the compiler (Rust, no dependencies)
std/                 standard library, written in Paxel and embedded in the compiler
examples/            hello.pxl, primes.pxl, shapes.pxl, site.pxl
tests/               language test suites (core.pxl, types.pxl, text.pxl)
docs/AI-STUDY.md     how models read and write code, and what that decided in the design
docs/EMBEDDED.md     plan for ESP32-class boards
docs/tokens/         equivalent programs in five languages and the token counting script
docs/trials/         the same tasks written by a model in Paxel and in Python, with results
```

## License

MIT. See [LICENSE](LICENSE).
