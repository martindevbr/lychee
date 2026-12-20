# Lychee reference (long form)

The complete description of the language. The short form that models read is [SPEC.md](../SPEC.md), printed by `lychee spec`. This long form is printed by `lychee spec full`.

## Function literals (after 0.9)

A function literal is a function written where it is used. The arrow form takes its types from where it is used:

```
map(xs, x => x * 2)                    // one parameter
sort(users, (a, b) => a.age < b.age)   // several
each := () => println("hi")            // no parameters
apply(x => {                           // a block body; `return` gives the result
	y := x * 2
	return y + 1
}, 3)
```

The parameter types come from the expected type: the parameter of the function called, the declared type of a variable (`var f fn(int) int = x => x + 1`), a struct field, a list element, the result type of the function being written, an assigned target. A parameter may have its type written, `(x int) => x * 2` or `(x: int) => x * 2`; then the literal needs no expected type. The result type is the expected one, or else the type of the first returned value. An arrow literal is fallible when the expected type is (`fn(str) !int`), and `?` and `fail` may then be used in it.

The `fn` form writes every type and works anywhere: `fn(x int, y int) int { return x + y }`, `fn(s str) !int { return parse_int(s)? }`. `|x| x + 1` and `|a, b| { ... }`, the Rust spelling, are accepted and read as the arrow form.

**Captures.** A literal may use the variables of the functions around it. Each one is copied into the literal when the literal is created. For a struct, list or map the copy is the same object, so changes made through it are shared both ways:

```
c := Counter{n: 0}
inc := () => { c.n += 1 }      // changes the shared struct
inc()
assert c.n == 1
```

Because the literal has a copy, a captured variable cannot be assigned inside the literal (E019), nor in the enclosing function after the literal (E019): the literal would keep the old value. Appending to a captured list, or changing a captured struct's fields, is allowed. A literal cannot call itself through the variable it is assigned to (that variable does not exist yet); write a named function.

**Cycles.** A literal stored inside a value it captures, as in `s.on_click = () => s.n` or `append(handlers, () => len(handlers))`, would keep that value alive forever, and is reported as E030. Pass the value as an argument instead.

**Cost.** A literal that captures nothing is compiled as a plain function and costs nothing to create. One that captures allocates one object for its captured values when it is created. When a literal or a named function is passed directly to a generic function (such as `map`, `filter`, `sort` or `sort_by`), the generic function is compiled for that literal: the calls are direct and usually inlined, so `map(xs, x => x * 2)` runs as a plain loop.

## Generics (after 0.9)

Functions, structs and enums may take type parameters, written in brackets after the name:

```
fn first[T](xs []T) ?T {
	if len(xs) == 0 { return none }
	return xs[0]
}

struct Pair[A, B] {
	a A
	b B
}

enum Tree[T] {
	Leaf
	Node(Tree[T], T, Tree[T])
}
```

**Inference.** The type arguments of a call come from the arguments: `first(["a"])` is `first` with `T = str`. Then from the expected type (`var xs []int = empty()`), then function literal arguments are checked with what is known: in `map(xs, x => x * 2)`, `T` comes from `xs` and `U` from the literal's result. A struct literal takes its type arguments from its fields (`Pair{a: 1, b: "x"}` is a `Pair[int, str]`), a variant from its values (`Node(Leaf, 5, Leaf)`); a variant without values, or a struct literal with fields left out, needs the type from where it is used or written: `var t Tree[int] = Leaf`, `Stack[int]{}`. When nothing determines a parameter, the error E018 says which.

**Types.** A generic type is always used with its arguments: `Pair[int, str]`, `[]Tree[str]`, `?Pair[A, B]` inside a generic function. Inside its own definition the bare name is accepted too. The text form of a value shows the arguments: `Pair[int, str]{a: 1, b: "x"}`. `<T>` instead of `[T]`, and a constraint after a parameter (`T any`, `T: Ord`), are accepted and ignored.

**Compilation.** Each set of type arguments gives a separate copy of the function, struct or enum, so generic code runs as fast as code written for the types, with no boxing. The body of a generic function is checked for each set of types it is used with: `fn largest[T](xs []T) T` that compares with `>` works for int, float and str, and calling it with a list of structs reports the comparison inside it. Errors inside a generic function of the standard library are reported at the program's call, with the function's name. A generic function that is never called is not checked beyond its signature.

Optionals of a type parameter follow the rule for optionals: `?T` with `T = int` is an error at the call.

**Helpers in the core library:**

```
map(xs []T, f fn(T) U) []U               a new list of f(x)
filter(xs []T, keep fn(T) bool) []T      the elements for which keep is true
fold(xs []T, init A, f fn(A, T) A) A     f(f(init, xs[0]), xs[1]) and so on
any(xs []T, f fn(T) bool) bool           all(xs []T, f fn(T) bool) bool
sum(xs []int) int
sort_by(xs []T, key fn(T) K)             sorts in place by a key (int, float or str), stable
sort(xs []T, before fn(T, T) bool)       sorts in place, stable
```

On large lists of structs, `sort_by` is several times faster than `sort` with a comparison, because each key is read once.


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

Function values compare with `==`: a named function is always the same value, and each evaluation of a capturing literal is a new one. Function literals are described at the top of this file. Library and `extern` functions whose names start with `__`, and builtins such as `len`, cannot be used as values.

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
- Top level allows only: `fn`, `struct`, `enum`, `const`, `import`, `extern`, `test`. No global variables.
- Declaration order does not matter. All names live in one namespace; `import` adds the names of another file.
- `name := value` declares a variable (type inferred). `name = value` assigns. `var name Type = value` declares with an explicit type. Also `+= -= *= /=`.
- No methods, classes, macros, exceptions, null, pointers or inheritance. Call plain functions: `f(x)`, never `x.f()`.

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
