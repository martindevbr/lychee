# The language in five minutes

The complete specification is [SPEC.md](../SPEC.md). This is the short tour.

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

A web server on every processor is one call, `http_serve(8080, handle)`, where `handle` is a `fn(Request) Response`. See [examples/server.lych](../examples/server.lych).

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

**Things that do not exist, on purpose:** classes, methods, interfaces, inheritance, macros, exceptions, operator overloading, implicit conversions between unrelated types, global variables and null. Why interfaces were left out is in [RESEARCH.md](RESEARCH.md).

See [examples/site.lych](../examples/site.lych) for a complete guestbook web application in about 80 lines, and [examples/shapes.lych](../examples/shapes.lych) for enums, maps and floats together.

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
