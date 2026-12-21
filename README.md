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

> **Status: version 0.13, an early base.** The language, the compiler and the standard modules shown here work and are tested. Several goals of the project are not reached yet (it is faster than Rust on some programs and slower on others, and a whole session of a small model costs about 2.7 times one in Python), and the sections [What works today](#what-works-today) and [Limits you should know](#limits-you-should-know) say exactly which.

## At a glance

![Where Lychee stands](docs/charts/summary.svg)

Each row sets Lychee against the best other language or library measured for that task, named next to it: blue where Lychee is ahead, orange where it is behind, gray where the two are within 10%. Lychee needs fewer tokens than any other language for two of the three programs, inserts 100,000 rows five times faster than SQLite and builds a hello world 8.1 times smaller than Rust's, but it is slower than the best of Rust, Go and C on most single-threaded programs and than OpenSSL on cryptography. Every number, how it was taken and its limits: [docs/MEASUREMENTS.md](docs/MEASUREMENTS.md).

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

**About the source in this repository.** There are two compilers here that give the same executables, byte by byte. The one in `src/` is written in Rust and is the one released; it also holds the language server, the package commands and the playground. The one in `compiler/` is written in Lychee and builds itself. Everything in `std/`, `examples/` and `tests/` is Lychee (`.lych`), including the whole standard library. GitHub does not know the `.lych` extension yet, so its language bar shows only the other languages. The plan is to release the compiler in Lychee once it has the remaining commands.

## Contents

- [At a glance](#at-a-glance)
- [Install](#install)
- [Why another language](#why-another-language)
- [Quick start](#quick-start)
- [The language in five minutes](#the-language-in-five-minutes)
- [Errors that say what to change](#errors-that-say-what-to-change)
- [Measurements](docs/MEASUREMENTS.md)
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
| No training data | Familiar syntax built from common words. The whole language is described in [SPEC.md](SPEC.md), about 3,150 tokens for the language and the core library, which the compiler prints with `lychee spec` |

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

`lychee mcp` gives the same as tools, over the Model Context Protocol: `spec`, `summary`, `check` (which can apply the mechanical fixes itself), `test` and `run`, with a time limit and long output cut in the middle. In Claude Code:

```
claude mcp add lychee -- lychee mcp
```

Other clients take the command `lychee` with the argument `mcp`. The tools run the programs with your rights, so let the client ask before `run` and `test` where you do not trust the code.

[SKILLS/](SKILLS) has a skill in the open Agent Skills format that teaches an agent how to work with the language: the shortest way of working, what goes wrong, and tested patterns for tools, servers and websites. [SKILLS/README.md](SKILLS/README.md) says how to install it in Claude Code, Codex, Gemini CLI, Cursor and others.

For a chat model without tools, paste the content of [SPEC.md](SPEC.md) before the request.

A project made with `lychee new` already has this instruction in `AGENTS.md`, a `CLAUDE.md` that points to it and an `.mcp.json` for the tools, so an agent opened in that directory needs no setup. [llms.txt](llms.txt) lists the documents for tools that read that format.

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
- **Counting is optimized only in part.** Loop variables and parameters borrow; most other copies of a reference adjust a count. Removing most of those operations is the next step in [docs/RESEARCH.md](docs/RESEARCH.md).
- **Not faster than Rust in general.** Of four measured programs it is faster on two, takes about 1.15 times as long on the one that is all calls and arithmetic, and 1.3 times as long on the pipeline of function literals. Loops lose repeated work and the bounds checks that they already prove, but nothing is vectorized. `split` allocates every piece, which is most of the 2.6 times that separate `words` from C.
- **More expensive than Python for a small model.** Over five small tasks, a session in Lychee costs 2.7 times one in Python: the model reads the specification and reasons longer about a language it has never seen. Its programs passed every hidden test ([measurements](docs/MEASUREMENTS.md#whole-sessions-of-a-model)).
- **Threads share nothing, on purpose.** Values cross threads only as copies, which costs time proportional to their size; a value with a cycle cannot be sent, two references to one list inside a value arrive as two lists, and a function literal that captures values cannot go to another thread. Channels have no capacity limit, there is no `select` over several channels and no timeout on `recv`. Starting a thread costs a system thread and a heap of its own.
- **`http_serve` handlers run on many threads**, and on Linux many connections share one worker: a handler that is slow delays the other connections of its worker. State that handlers share must live in a thread of its own, reached through a channel. A runtime error in a handler answers 500, but what the handler had allocated is abandoned, not freed (a worker that has abandoned too much is replaced, which bounds the memory); the blocking API (`http_accept`, `http_read`) has no such protection.
- **Overflow checks cost something on arithmetic between call results**: 3 to 4% on the calls-and-arithmetic benchmark. The internal functions of the standard library (names starting with `__`) are not checked. A stack trace names an inlined function by its caller, with the inlined line, and a recursion expanded into itself shows one frame for two levels.
- **`stopping()` is polled**: there is no way to block until a stop request arrives, and the first call is what takes Ctrl+C over from the system.
- **Function literals copy what they capture.** A captured variable cannot be assigned inside the literal or after it (keep changing state in a struct field or a list). A literal that captures allocates one object each time it is created. A literal cannot call itself.
- **Generic bodies are checked per use.** The body of a generic function is checked for each set of types it is called with, so a function that is never called is checked only in its signature, and an error can appear when a new type is used. There are no interfaces or declared constraints. Each instance is a copy of the code.
- **Sorting with a comparison is slower than in Rust on lists of structs**, because structs are references and the comparison reads each one from memory; `sort_by` with a key is the fast way.
- **Float code is not vectorized.** Floats stay in the float registers of the processor, but the compiler does one operation at a time: a program of five bodies, the Mandelbrot set and a matrix product takes 1.3 times as long as in Rust ([measurements](docs/MEASUREMENTS.md#speed-against-more-languages)). Values that are live across a call wait in general registers or on the stack. The only formatting is `fmt(x, decimals)`. There are no big integers, fractions or decimals.
- **One value per return and per assignment.** No `a, b = b, a`, no `fn f() (int, int)`, no stepped or descending `for` range, no `~`. On ten math problems this, with the missing big integers, made the Lychee solutions 17% longer than Python's ([docs/problems](docs/problems)).
- **Map hashes are seeded, not cryptographic.** The seed differs in each run and comes from the clock and from addresses, and the hash is a multiplication per word. It stops keys prepared in advance; it is not SipHash.
- **Typed JSON has gaps.** Field names must equal the keys (keys that are Lychee keywords need a `Json` field). Database rows as structs hold only int, float, bool, byte, str and optionals of them. Forms are flat.
- **The HTTP server has no TLS.** The blocking form (`http_accept`, `http_read`) handles one connection at a time; `http_serve` handles many. Put a proxy such as Caddy or nginx in front of a public site, and set `https` in std/web's settings.
- **No rate limits.** Requests have limits on size and header count, and a connection silent for 30 seconds is closed, but there is no limit per client address and no rate limit on logins.
- **std/web sessions live in a signed cookie** unless a database is given: the visitor can read the data (it is signed, not encrypted), and browsers keep about 4 KB per cookie. `web_serve` answers requests one at a time on one thread.
- **The HTTP client is HTTP/1.1 only**: no HTTP/2, no compression, no proxies, no cookies kept between requests. Requests are made one at a time.
- **https on Linux needs TLS 1.3 and X25519.** Servers that offer only TLS 1.2 fail with a clear error; SChannel on Windows also speaks TLS 1.2. Linux does not fetch missing intermediate certificates and checks neither revocation nor name constraints; Windows does not check revocation either. See [docs/LINUX.md](docs/LINUX.md).
- **The ciphers are slower than OpenSSL**: 1.5 times for ChaCha20-Poly1305 and 1.7 for AES-GCM on processors with AES and AVX2, more on others ([measurements](docs/MEASUREMENTS.md#https-and-cryptography)). None of the cryptography has been audited.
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
SKILLS/              the skill that teaches AI agents to work with Lychee
templates/           the projects that `lychee new` writes, and their AGENTS.md
install.ps1          installer for Windows; install.sh for Linux; tests/install/ tests both against a fake release
CHANGELOG.md         what each version added; the release notes come from it
llms.txt             the documents a model should read, in the llms.txt format
examples/            hello.lych, primes.lych, shapes.lych, site.lych, api.lych, fetch.lych, notes.lych (web app on std/db), server.lych (http_serve), app.lych (std/web: accounts, sessions, uploads, static files in public/)
tests/               language and library test suites (core, types, memory, closures, generics, threads, http_client, http_serve, proc, crypto, x509, tls, db and more)
tests/lsp/           the language server driven over stdio with scripted requests
docs/REFERENCE.md    long form of the specification, printed by `lychee spec full`
docs/MEASUREMENTS.md every measured number, its method and its limits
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
