# Lychee reference (long form)

The complete description of the language. The short form that models read is [SPEC.md](../SPEC.md), printed by `lychee spec`. This long form is printed by `lychee spec full`.

## Threads and channels

A program can run functions on several threads at once. Threads share nothing: each one has its own memory, and a value goes from one thread to another only as a copy. Two threads can never change the same list, map or struct, so there are no data races and no locks to write.

```
spawn(f, value) int      runs f(value) on a new thread and returns its number; value is copied
spawn(f) int             the same for a function without parameters
wait(t)                  waits until thread t has finished
make(chan T) chan T      a channel that carries values of type T
send(c, value)           puts a copy of value into the channel; never waits
recv(c) !T               takes the oldest value, waiting until there is one; fails "channel closed"
                         once the channel is closed and empty
close(c)                 no more sends; receivers get what is left, then the error
for v in c { }           receives until the channel is closed and empty
cpus() int               number of processors the program may use
```

- `f` must return nothing. It may be fallible: an error that leaves it is printed as `error in thread: ...` and ends only that thread. To get results back, pass a channel: `spawn(work, Job{lo: 0, hi: 100, out: results})`, then `recv(results)?`.
- `f` takes at most one parameter. Pass several values in a struct.
- The copy is deep: lists, maps, structs, enums, optionals and strings inside the value are copied too. Changing the copy never changes the original. Two references to the same list inside one value arrive as two separate lists.
- A channel is the one thing threads share. Copying a value that contains a channel copies a handle to the same channel, so `send` on one side reaches `recv` on the other. Function values cross threads unchanged.
- `send` on a closed channel stops the program with a located message.
- Channels have no capacity limit: `send` returns at once. A producer that is much faster than its consumers fills memory.
- The process ends when `main` returns, even if other threads are still running. Their unflushed output is lost; `wait` for them first.
- `wait` takes each number once. Waiting for a number that `spawn` did not return in this thread stops the program.
- In `lychee test`, objects that a thread never freed are added to the `leaked:` count.
- A thread costs a system thread and its own heap (1 MB of address space at first, given back when the thread ends). Start a few per processor, not one per item: split the work into slices and use a channel of jobs.

Splitting a computation:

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
	n := cpus()
	for i in 0..n { spawn(sum, Part{lo: i * 1000000, hi: (i + 1) * 1000000, out: out}) }
	total := 0
	for i in 0..n { total += recv(out)? }
	println(total)
}
```

A pool of workers:

```
struct Work {
	jobs chan str
	results chan int
}

fn worker(w Work) {
	for path in w.jobs { send(w.results, len(path)) }
}

fn main() ! {
	w := Work{jobs: make(chan str), results: make(chan int)}
	for i in 0..4 { spawn(worker, w) }
	for p in ["a", "bb", "ccc"] { send(w.jobs, p) }
	close(w.jobs)
	total := 0
	for i in 0..3 { total += recv(w.results)? }
}
```

State that several threads need lives in one thread that owns it; the others send it requests on a channel and wait for the answer on a channel of their own (see `examples/server.lych`).

`spawn`, `wait`, `send`, `recv` and `close` are builtins; a program may still define functions with these names, and its own then win.

## Lists are shared objects (0.9)

A list is one object for as long as it lives. `append(xs, v)`, `remove(xs, i)`, `push(buf, s)` and the sort functions change that object, and every variable, field or parameter holding it sees the change, including the caller of a function that received the list. `append(xs, v)` as a statement is the normal form; `xs = append(xs, v)` still works and `ys := append(xs, v)` makes `ys` the same list as `xs`. Use `xs[..]` to get an independent copy.

`for x in xs` visits the positions the list had when the loop began: elements appended during the loop are not visited, and the loop stops early if the list becomes shorter than the position reached. The function given to `sort` must not change the list.

## Numbers (0.7)

An int value becomes a float automatically wherever a float is expected: in arithmetic and comparisons with a float, as an argument, in an assignment, in a return. Going from float to int is always explicit, with `int(x)` (drops the fraction), `floor(x)`, `ceil(x)` or `round(x)`. Float constants are allowed: `const RATE = 0.25`. A list literal of small numbers is a `[]byte` where one is expected: `hex_encode([0, 255])`.

## Functions as values (0.6)

A function named without a call is a value. Its type is written `fn(int, str) bool`, with `!` before the result for a fallible function and nothing after the parentheses when it returns nothing.

```
fn apply(f fn(int) int, n int) int { return f(n) }
fn double(n int) int { return n * 2 }

apply(double, 21)                       // 42
var op fn(int) int = double             // in a variable
handlers := [double, square]            // in a list
struct Route { path str, handler fn(str) str }
r.handler("x")                          // called through a field
table := make(map[str]fn(str) str)      // in a map
```

Function values compare with `==`. There are no anonymous functions and no captured variables: pass what the function needs as arguments. Library and `extern` functions whose names start with `__`, and builtins such as `len`, cannot be used as values.

`sort(xs, before)` sorts any list in place and keeps the order of equal elements. `before` is a `fn(T, T) bool` that tells whether its first argument goes before the second.

The compiler rejects, with error E030, code where two local values are each stored inside the other, because such a cycle is never freed.

## Library added in 0.5

Core, always available:

```
args() []str                  command line arguments, without the program name
read_line() ?str              one line of standard input, none at the end
env(name str) ?str            environment variable
time_ms() int                 milliseconds since system start, for measuring
unix_time() int               seconds since 1970-01-01 UTC
sleep(ms int)
random(n int) int             0 to n-1, not for cryptography
floor(x) ceil(x) round(x)     float to int
fmt(x float, decimals int) str
repeat(s str, n int) str      pad_left(s, width) str      pad_right(s, width) str
live_objects() int            heap objects alive now
```

`import "std/fs"` gained `append_file(path, data) !`, `make_dir(path) !` and `list_dir(path) ![]str` (sorted names).

`import "std/http"`: `Request` gained `headers map[str]str` with lower-case names, and `http_json(conn, status, body)` sends a JSON body.

`import "std/json"`:

```
enum Json { JNull, JBool(bool), JNum(float), JStr(str), JList([]Json), JObj(map[str]Json) }
json_parse(text str) !Json    errors name the position
json_text(j Json) str         compact text
json_get(j Json, key str) ?Json
json_quote(s str) str         a string as a JSON literal
```

A program may define a function with the same name as a library function. Its own code then calls its version, and the library keeps using the original.

## Memory (0.4)

Memory is freed automatically when the last reference to a value goes away. Nothing is written for it. Two values that refer to each other in a cycle are never freed, and `lychee test` reports them as `leaked: N objects`. Link such values by an index into a list instead of a direct reference. `live_objects()` returns the number of heap objects alive, for tests that check a piece of code frees what it allocates.

## Changes in 0.3

This long form describes the canonical language. Since 0.3 the compiler also accepts these forms and treats them as the canonical one:

| Accepted | Meaning |
|---|---|
| `let x = 1`, `let mut x: int = 1`, `var x = 1`, `const x = 1` inside a function | `x := 1` |
| `fn f(a: int) -> int`, field `name: str` | `fn f(a int) int`, `name str` |
| `i64 u64 usize`, `f64 double`, `u8 char`, `string`, `boolean` | `int`, `float`, `byte`, `str`, `bool` |
| `x.f(a)` | `f(x, a)`; also `x.len()`, `xs.push(v)`, `s.contains(t)`, `n.to_string()` |
| `for cond { }`, `for { }` | `while cond { }`, `while true { }` |
| `x++`, `x--` | `x += 1`, `x -= 1` |
| `a and b`, `not a`, `a or b` between booleans | `a && b`, `!a`, `a \|\| b` |
| `nil`, `null` | `none` |
| `"n=" + n` | `"n=${n}"` |
| `Shape.Circle(1.0)`, `Shape.Dot` | `Circle(1.0)`, `Dot` |
| `[]` | an empty list of the type the context expects |
| `return f()` where `f` is fallible | `return f()?` |
| `append(xs, v)`, `remove(xs, i)`, `push(buf, s)` as a whole statement | `xs = append(xs, v)` and so on |
| `println(a, b)` | values separated by spaces |
| a struct literal with fields left out | those fields are zero, empty or `none` (struct and enum fields must be given) |

Also new: `==` and `!=` compare any two values of the same type by content, `contains(list_or_text, value)`, and `lychee test a.lych b.lych` with several files.

## Complete example

```
import "std/fs"

const LIMIT = 3

struct Item {
	name str
	qty int
}

fn total(items []Item) int {
	sum := 0
	for it in items { sum += it.qty }
	return sum
}

fn find_item(items []Item, name str) ?Item {
	for it in items {
		if it.name == name { return it }
	}
	return none
}

fn parse_item(line str) !Item {
	parts := split(line, "=")
	if len(parts) != 2 { fail "bad line: ${line}" }
	return Item{name: trim(parts[0]), qty: parse_int(trim(parts[1]))?}
}

fn main() ! {
	items := make([]Item, 0)
	for line in split(read_file("stock.txt") or "nuts=4\nbolts=9", "\n") {
		it := parse_item(line) catch e {
			println("skipped: ${e}")
			continue
		}
		items = append(items, it)
	}
	if b := find_item(items, "bolts") { println("bolts: ${b.qty}") }
	println("total=${total(items)} over_limit=${total(items) > LIMIT}")
}

test "total" {
	assert total([Item{name: "a", qty: 2}, Item{name: "b", qty: 3}]) == 5
	assert parse_item("x = 7")?.qty == 7
}
```

## Rules

- One statement per line. No semicolons. Blocks always use `{ }`. Comments: `// text`.
- Top level allows only: `fn`, `struct`, `enum`, `const`, `import`, `extern`, `test`. No global variables (the standard library has `global` declarations; each thread has its own copy of them).
- Declaration order does not matter. All names live in one namespace; `import` adds the names of another file.
- `name := value` declares a variable (type inferred). `name = value` assigns. `var name Type = value` declares with an explicit type. Also `+= -= *= /=`.
- No methods, classes, user generics, closures, macros, exceptions, null, pointers or inheritance. Call plain functions: `f(x)`, never `x.f()`.

## Types

| Type | Meaning | Literals |
|---|---|---|
| `int` | 64-bit signed integer, wraps on overflow | `42` `-7` `0xFF` `1_000` `'a'` (byte value) |
| `float` | 64-bit floating point | `1.5` `2.0` `1e9` |
| `byte` | 0..255, converts to `int` automatically | `byte(n)` to convert from int |
| `bool` | | `true` `false` |
| `str` | immutable byte string (UTF-8 text) | `"text"`, may span lines |
| `[]T` | growable list | `[1, 2, 3]`, `[]` where the type is known, `make([]T, n)` |
| `?T` | optional, only for str, lists and structs | `none` or a plain `T` value |
| `map[K]V` | hash map, K is `str` or `int`, keeps insertion order | `make(map[str]int)` |
| `chan T` | channel between threads, carries copies of `T` values | `make(chan T)` |
| `Name` | struct, names start uppercase | `Name{field: value, ...}` all fields required |
| `Name` | enum: one of several variants | `Red`, `Circle(1.5)` |

Structs, enums, lists, maps and strings are references: assigning or passing them does not copy, so a function can modify the caller's struct fields and list elements.

String escapes: `\n \t \r \0 \\ \" \$`. Character literals take the same escapes: `'\n'`, `'\\'`, `'\''`. Interpolation: `"x=${expr}"` accepts any value.

## Operators

Arithmetic `+ - * / %`, bitwise `& | ^ << >>`, comparison `== != < <= > >=`, logic `&& || !`. `+` also joins two `str`. `==` and `!=` work on int, byte, bool, str (by content) and on an optional against `none`. `< <= > >=` work on int, byte and str (byte order). Structs and lists have no `==`. Division by zero and out-of-range indexes stop the program with a message and line number.

Floats support `+ - * /` and comparisons. Int and float do not mix: convert with `float(n)` or `int(x)` (drops the fraction). An int literal next to a float is accepted: `x * 2`.

Indexing: `xs[i]`, `s[i]` (a byte). Assigning: `xs[i] = v`, `p.field = v`, `xs[i].field += 1`. Copies of a range: `xs[a..b]`, `s[a..]`, `s[..b]`.

## Control flow

```
if cond { } else if other { } else { }
while cond { }
for i in 0..n { }          // i from 0 to n-1
for x in list { }          // each element; for a str, each byte
for i, x in list { }       // index and element
break    continue    return value
```

Conditions must be `bool` (write `n != 0`, not `n`).

## Enums and match

```
enum Shape {
	Circle(float)
	Rect(float, float)
	Empty
}

s := Rect(2.0, 3.0)            // variant names are global: no `Shape.` prefix
match s {
	Circle(r) { println(r) }
	Rect(w, _) { println(w) }  // _ ignores a value
	else { }                   // without else, every variant needs an arm
}
```

`match` is a statement and works only on enums; use `return` inside the arms to produce a value. Enums may contain themselves: `enum Json { Num(int), List([]Json), Object(map[str]Json), Null }`. An enum whose variants carry no values compares with `==`: `if color == Red { }`.

## Maps

```
m := make(map[str]int)
m["a"] = 1
n := m["a"]                    // stops the program if the key is missing
n := m["zz"] or 0              // default when missing
m["a"] = (m["a"] or 0) + 1     // counting
if has(m, "a") { }
delete(m, "a")
for k, v in m { }              // insertion order; keys only: for k in m { }
ks := keys(m)                  // []K
```

## Functions and errors

```
fn name(a int, b str) int { ... }     // returns int
fn name(a int) { ... }                // returns nothing
fn name(a int) !int { ... }           // fallible: returns int or an error message
fn name() ! { ... }                   // fallible, returns nothing
```

Inside a fallible function, `fail "message"` returns an error. Every call to a fallible function must handle the error in one of three ways:

```
v := f()?                      // pass the error up (only inside a fallible function or a test)
v := f() or 0                  // use a default value
v := f() catch e { return }    // e is the message (str); the block leaves (return, fail, break, continue, exit(n))
v := f() catch e { -1 }        // or ends with a value of the same type as the call
f() catch e { println(e) }     // when the value is not used, the block may simply finish
```

`return f()` in a fallible function passes the error of `f` up without needing `?`.

To keep the error text: `msg := ""` then `f() catch e { msg = e }`.

`fn main()` or `fn main() !` is the entry point. An error leaving `main` prints `error: message` and exits with code 1.

## Optionals

A `?T` holds a `T` or `none`. Use it with:

```
if v := maybe { use(v) } else { }     // v is the plain T inside the block
v := maybe or default_value
if maybe == none { }
var cur ?Node = none
```

## Builtins and core library (always available)

```
print(x) println(x)                 any value; structs, enums, lists and maps print in literal form
len(x)                              str, list or map
append(xs, v) []T                   always write: xs = append(xs, v)
remove(xs, i) []T                   removes the item at index i: xs = remove(xs, i)
make([]T, n) []T                    n items set to 0 / false / none; for str, list or struct items only n = 0
str(x) str                          text form of any value ([]byte becomes its text)
int(x) int   byte(x) byte   float(x) float      conversions
sqrt(x float) float   parse_float(s str) !float
has(m, key) bool   delete(m, key)   keys(m) []K     maps
bytes(s str) []byte                 mutable copy of a string
chr(b int) str                      one-byte string
push(buf []byte, s str) []byte      append text to a byte buffer: buf = push(buf, s)
parse_int(s str) !int
find(s str, sub str) int            index or -1
find_from(s str, sub str, start int) int
starts_with(s str, p str) bool      ends_with(s str, p str) bool
split(s str, sep str) []str         join(xs []str, sep str) str
trim(s str) str   lower(s str) str   upper(s str) str
replace(s str, old str, new str) str
min(a int, b int) int   max(a int, b int) int   abs(a int) int
sort_ints(xs []int)   sort_strs(xs []str)      sort in place, ascending
exit(code int)   flush()
spawn(f, value) int   wait(t)   send(c, value)   recv(c) !T   close(c)   cpus() int     threads, see above
```

Building long text: collect into `buf := make([]byte, 0)` with `push`, finish with `str(buf)`.

## Modules

`import "std/fs"`:

```
read_file(path str) !str      write_file(path str, data str) !
file_exists(path str) bool    delete_file(path str) !
```

`import "std/http"` (blocking server, one request per connection):

```
struct Request { method str, path str, query str, body str }    path has no query string; query is the text after '?'
http_listen(port int) !int                      server handle
http_accept(server int) !int                    connection handle
http_read(conn int) !Request                    on failure the connection is already closed
http_send(conn int, status int, content_type str, body str)    sends and closes
http_redirect(conn int, url str)                303 redirect, closes
http_close(conn int)                            closes without answering
query_get(query str, key str) ?str              value already URL-decoded; works on req.query and on a form body
url_decode(s str) str    html_escape(s str) str
```

Server loop:

```
server := http_listen(8080)?
while true {
	conn := http_accept(server)?
	req := http_read(conn) catch e { continue }
	if req.path == "/" { http_send(conn, 200, "text/html", "<h1>hi</h1>") } else { http_send(conn, 404, "text/plain", "not found") }
}
```

`import "std/http"` also has a parallel server:

```
struct Response { status int, body str, type str, headers ?map[str]str }    type defaults to "text/plain"
http_serve(port int, handler fn(Request) Response) !
http_serve(port int, handler fn(Request, T) Response, state T) !
```

`http_serve` never returns; it fails only when the port cannot be opened. It runs one worker thread per processor, answers every request with the handler and keeps connections open (HTTP/1.1 keep-alive, several requests per connection, also sent back to back). The handler runs on many threads at once and shares nothing with them. With a third argument, each worker gets its own copy of `state` as the handler's second argument; channels inside it are shared, which is how handlers reach a thread that holds shared data. Extra response headers go in `headers`.

```
fn handle(req Request) Response {
	if req.path == "/" { return Response{status: 200, type: "text/html", body: "<h1>hi</h1>"} }
	return Response{status: 404, body: "not found"}
}

fn main() ! {
	http_serve(8080, handle)?
}
```

On Linux each worker has its own listening socket (SO_REUSEPORT) and serves all its connections from one epoll loop, so a handler that takes long (a `sleep`, a slow computation) delays the other connections of its worker. On Windows each worker serves one connection at a time, and a new worker starts when all are busy.

The request body may be up to 16 MB and the request head up to 64 KB; a larger request closes the connection.

`import "other.lych"` loads a file relative to the importing file.

Calling a Windows DLL directly: `extern "kernel32.dll" fn Sleep(ms int)`. Parameter types are `int` or `ptr` (a str or list passes the address of its data); the return type is `int`, `i32` or nothing.

## Tests

`test "name" { ... }` blocks sit next to the code. `assert cond` fails the test; `?` is allowed inside. Outside tests, a failed `assert` stops the program.

## Commands

```
lychee run file.lych        compile and run
lychee test file.lych       run the test blocks; prints failures and a summary line
lychee check file.lych      errors only
lychee build file.lych      write file.exe
lychee summary file.lych    signatures of a file without bodies
lychee summary std/http    signatures of a standard module: std/http, std/fs, core
```

Errors come one per line as `file:line:col CODE message | fix: what to change`. Apply the fix text and run again.

## Common mistakes

| Wrong | Right |
|---|---|
| `let x = 1;` | `x := 1` |
| `fn f(a: int) -> int` | `fn f(a int) int` |
| `x.len()`, `xs.push(v)` | `len(x)`, `xs = append(xs, v)` |
| `"a" + 1` | `"a${1}"` |
| `null`, `nil` | `none` |
| `if x { }` with x int | `if x != 0 { }` |
| `for (i = 0; i < n; i++)` | `for i in 0..n { }` |
| `for cond { }`, `loop { }` | `while cond { }`, `while true { }` |
| `switch`, `case X:`, `Shape.Circle(1)`, `X => ...` | `match v { Circle(r) { } else { } }` |
| `x := 1` twice in one block | second time `x = 2` |
| ignoring a fallible call | add `?`, `or default`, or `catch e { }` |
| `maybe?` on an optional | `maybe or default`, or `if v := maybe { }` |
