# Lychee Lang 0.13

Statically typed, compiled to a native executable. Files end in `.lych`.
`lychee run f.lych a b` compiles and runs it with the arguments `a b`. `lychee test f.lych` runs its `test` blocks. Errors come one per line, each with a `fix:` to apply; `lychee check f.lych` only reports them.

```
import "std/fs"

const LIMIT = 3

struct Item {
	name str
	qty int
}

enum Cmd {
	Add(str, int)
	Drop(str)
	Clear
}

fn parse(line str) !Cmd {
	p := split(trim(line), " ")
	if p[0] == "add" && len(p) == 3 { return Add(p[1], parse_int(p[2])?) }
	if p[0] == "drop" && len(p) == 2 { return Drop(p[1]) }
	if p[0] == "clear" { return Clear }
	fail "bad command: ${line}"
}

fn lookup(items []Item, name str) ?Item {
	for it in items {
		if it.name == name { return it }
	}
	return none
}

fn apply(items []Item, c Cmd) []Item {
	match c {
		Add(name, n) {
			if it := lookup(items, name) { it.qty += n } else { append(items, Item{name: name, qty: n}) }
		}
		Drop(name) {
			for i, it in items {
				if it.name == name { remove(items, i); break }
			}
		}
		Clear { return [] }
	}
	return items
}

fn main() ! {
	items := make([]Item, 0)
	totals := make(map[str]int)
	for line in split(read_file("cmds.txt") or "add nuts 4\nadd bolts 9\noops", "\n") {
		c := parse(line) catch e {
			println("skipped: ${e}")
			continue
		}
		items = apply(items, c)
	}
	for it in items { totals[it.name] = (totals[it.name] or 0) + it.qty }
	println(items, totals, len(items) > LIMIT)
}

test "apply" {
	items := apply([], parse("add nuts 4")?)
	assert items == [Item{name: "nuts", qty: 4}]
	assert (parse("jump") or Clear) == Clear
}
```

## Rules

- One statement per line, blocks in `{ }`, `//` comments. Top level: `fn struct enum const import extern test`. No globals, classes, exceptions or null.
- `x := v` declares, `x = v` assigns (one per line, no `a, b = b, a`), `var x T = v` declares with a type. `+= -= *= /= %=`. Fields left out of a struct literal are zero, empty or `none`; one that is a struct or an enum must be given. A plain value goes where a `?T` is expected.
- Types: `int` (64-bit) `float` `byte` `bool` `str` `[]T` `map[K]V` (K is str or int) `?T` (optional: `none` or a value) `chan T` and your structs and enums. Structs, enums, lists and maps are references: passing one does not copy it. Memory is freed automatically, except values that refer to each other in a cycle: link those by an index into a list.
- Operators: `+ - * / %`, `& | ^ << >>`, `== != < <= > >=`, `&& ||` (the right side only when needed) `!`. On int, `+ - *` stop the program on overflow (`wrapping_add(a, b)` `wrapping_sub` `wrapping_mul` wrap instead), `/` rounds toward zero and `%` takes the sign of the left side. No `~` (`x ^ -1`) and no `**`. `==` compares any two values of the same type by content. Text `+` anything joins. An int becomes a float where a float is expected or compared; the other way needs `int(x)`, `floor(x)`, `ceil(x)` or `round(x)`. A function returns one value: for two, a struct or a list.
- Strings: `"a ${expr} b"` interpolates any value, may span lines, escapes `\n \t \" \\ \$ \x41`. Text is UTF-8 and `s[i]` is a byte, compared like a number: `s[i] >= '0' && s[i] <= '9'`. `s[a..b]` (b not included) `s[a..]` `s[..b]` are copies. Strings are immutable.
- Control: `if c { } else if d { } else { }`, `while c { }`, `for i in 0..n { }` (n not included), `for x in list { }`, `for i, x in list { }`, `for k, v in map { }`, `break`, `continue`. Conditions must be bool.
- Lists, maps and structs are shared: after `t := tasks[i]`, `t.done = true` changes the one in the list, and what a function appends to a list or changes in it, its caller sees.
- Functions are values: `f fn(int) int` takes a named function or a literal `x => x * 2`, `(a, b) => a < b`, `x => { ... }`, `fn(x int) int { ... }`, and is called as `f(x)`. Parameter types come from the expected type, or write them: `(x int) => x`. A literal copies the outer variables it uses: do not assign them inside it or after it; shared state goes in a struct or list. Recursion needs a named `fn`.
- Generics: `fn first[T](xs []T) ?T`, `struct Pair[A, B] { a A  b B }`, `enum Tree[T] { Leaf, Node(Tree[T], T, Tree[T]) }`. Type arguments are inferred (`first(xs)`, `Pair{a: 1, b: "x"}`); write them where nothing tells them: `empty[int]()`, `var t Tree[int] = Leaf`, `Stack[int]{}`.
- `match` works on enums only and needs an arm per variant or an `else { }` arm. `_` ignores a value: `Add(name, _) { }`. `if` and `match` are statements, not expressions. For text or numbers use `if`/`else if`.

## Errors and optionals

A function whose return type starts with `!` can `fail "message"`; `return v` is its success. Every call to it must handle the error:

```
v := f()?                    // pass the error up; allowed in fallible functions, main() ! and tests
v := f() or 0                // default value
v := f() catch e { return }  // e is the message; the block leaves (return, fail, continue, exit) or ends with a value
f() catch e { println(e) }   // value unused
```

A `?T` is a `T` or `none`: `if v := maybe { use(v) } else { }`, `maybe or default`, `maybe == none`.

## Core functions

```
print(a, b)   println(a, b)   eprintln(a, b)    any values, a space between; eprintln to standard error
read_line() ?str    without the line ending; none at the end     read_all() str    all of standard input
args() []str    without the program name     env(name) ?str     exit(code)    never returns

len(x)    str (bytes), list, map     str(x) int(x) float(x) byte(x)
parse_int(s) !int    only digits and a leading -     parse_float(s) !float     fmt(x, decimals) str
min(a, b) max(a, b) abs(a)    ints or floats     min_of(xs) max_of(xs) sum(xs)
floor(x) ceil(x) round(x) int     sqrt(x) float     random(n) int     random_float()

append(xs, v)   remove(xs, i)   reverse(xs)   swap(xs, i, j)   sort_ints(xs)   sort_strs(xs)     change xs, return nothing
sort(xs, (a, b) => a.age < b.age)   sort_by(xs, x => x.age)     the same, stable
make([]T, n)    make([]T, n, value)    [1, 2]    []    xs[i] = v    xs[a..b]    xs[..] copy    contains(xs, v) bool
map(xs, f)   filter(xs, f)   fold(xs, init, (acc, x) => acc + x)   any(xs, f)   all(xs, f)
bisect(sorted, v) int    first position whose element is not below v

make(map[str]int)   m[k] = v   m[k]   m[k] or default   has(m, k)   delete(m, k)   keys(m) []K    in order of insertion

split(s, sep) []str    keeps empty pieces     join(xs, sep) str    any elements     trim(s)    spaces and line endings
lower(s)   upper(s)    accents too     replace(s, old, new)     repeat(s, n)   pad_left(s, width)   pad_right(s, width)
contains(s, sub)   starts_with(s, p)   ends_with(s, p)   find(s, sub) int    -1 if absent     find_from(s, sub, start)
chr(b) str   bytes(s) []byte   push(buf, s)    adds text to a []byte; str(buf) at the end, for long texts     time_ms()   unix_time()   sleep(ms)
run(cmd) !RunResult    through the shell; r.code r.out r.err     run_input(cmd, stdin) !RunResult
start(cmd) !int   wait_proc(p) int   kill(p)   exe_path() str    started processes end with the program
stopping() bool    true after Ctrl+C or SIGTERM; the first call takes them over, so the program ends itself
import "std/process": exec(["prog", "arg"], Exec{timeout: 5000})!    without the shell; r.code r.out r.err
embed("file.txt") str    contents of a file, read when the program is compiled; relative to the source file
```

## Threads

Threads share nothing; values cross between them as deep copies, so there are no data races.

```
t := spawn(f, x)       // an int; runs f(x) on a new thread; f returns nothing; x is copied; spawn(f) for fn()
                       // f is a named function or a literal that captures nothing
wait(t)                // waits for it to end
c := make(chan int)    // channel; copies of the value inside it keep the same channel
send(c, v)             // never waits, unless c is make(chan int, 100) and 100 are waiting
v := recv(c)?          // waits for a value; fails once c is closed and empty; recv(c, ms) also after ms milliseconds
i := select(a, b, ms)  // waits until channel a (0) or b (1) can recv; -1 after ms, which may be left out
close(c)
for v in c { }         // until closed and empty
cpus()                 // processors
```

Return results through a channel passed in `x` (put several values in a struct).

`m[k]` stops the program when the key is missing; use `m[k] or default`. Indexing out of range, dividing by zero, int overflow, a failed `assert` and a stack overflow also stop it (exit code 2), printing the line and the calls that led there. An error that `main() !` does not handle prints the same way (exit code 1).

`import "std/fs"`: `read_file(path) !str`, `write_file(path, data) !`, `append_file(path, data) !`, `file_exists(path) bool`, `delete_file(path) !`, `move_file(from, to) !`, `list_dir(path) ![]str`, `make_dir(path) !`, `is_dir(path) bool`.

`import "std/json"`:

```
u := json_decode[User](text)?     // any type, also []User; keys are field names, unknown keys skipped; null or a missing field fails unless ?T;
                                  // an int field takes whole numbers only
text := json_encode(u)            // compact, fields in order, [] when empty, none as null, enums as "Name" or {"Name": value}
f := form_decode[Signup](req.body)?   // form text into a struct; numbers and bools read from text, missing fields zero
```

Errors name the field: `field "user.age": expected int, found string`. Untyped: `json_parse(text) !Json`, `json_text(j) str`, `json_get(j, key) ?Json` (none too when j is not an object), `json_quote(s) str`, with

```
enum Json { JNull, JBool(bool), JNum(float), JStr(str), JList([]Json), JObj(map[str]Json) }
```

## More modules

`lychee spec http` prints the section of a module, also several: `lychee spec http db`.

- `http`: servers and clients. `web`: websites with sessions, forms, uploads. `ws`: WebSockets. `db`: a crash-safe database in one file.
- `math`, `linalg` (matrices), `solve` (equations, integrals), `heap`, `deque`.

Others: `std/time`, `std/encoding`, `std/hash`, `std/crypto`, `std/csv`, `std/regex`, `std/template`, `std/url`; `lychee summary std/time` lists the functions of any module.

`import "file.lych"` adds the public names of a file and of the files it imports. `import "file.lych" as f` gives them only as `f.name`, `f.Type{...}`, `f.Variant`, `f.decode[f.Row](t)`. Names starting with `_` stay in their file. A file's own names win; a name that two imports define is an error where it is used: import one with `as`. `x.f()` also finds `f` in the file of x's type.

Packages: `lychee add github.com/user/repo@v1.2.0` pins one in `lychee.mod` and `lychee.lock`; then `import "github.com/user/repo"` loads its `lib.lych`, `"github.com/user/repo/x"` its `x.lych`. `lychee summary github.com/user/repo` prints its public signatures.

`test "name" { assert cond }` blocks sit beside the code. More detail: `lychee spec full`.

## Modules

### std/http

Servers and clients. `import "std/http"`:

```
server := http_listen(8080)?
while true {
	conn := http_accept(server)?
	req := http_read(conn) catch e { continue }      // req.method req.path (without the query) req.query ("" if none) req.body req.headers
	if req.method == "GET" && req.path == "/" {
		http_send(conn, 200, "text/html", "<h1>hi</h1>")   // sends and closes
	} else {
		http_send(conn, 404, "text/plain", "not found")
	}
}
```

Also `query_get(text, key) ?str` (decoded value from `req.query` or a form `req.body`), `http_redirect(conn, url)`, `http_json(conn, status, body)`, `html_escape(s)`, `url_decode(s)`. `req.headers` is a map with lower-case names. One request per connection.

Client, http and https:

```
r := http_get(url)?                          // r.status r.body r.type r.headers (lower-case names)
r = http_post(url, "application/json", body)?
r = http_fetch("PUT", url, headers, body)?   // headers map[str]str
```

Any status is a result, not an error. Redirects are followed and connections reused. `http_timeout(ms)` sets the limit for each wait (default 30 s).

Parallel server with keep-alive, one worker per processor:

```
fn handle(req Request) !Response {
	return Response{status: 200, type: "text/html", body: "<h1>hi</h1>"}   // type defaults to text/plain; also headers map[str]str
}
http_serve(8080, handle)?                 // returns after Ctrl+C or SIGTERM
http_serve(8080, handle2, state)?         // handle2(req Request, s T) !Response; each worker gets a copy of state
```

Port 0 takes a free port; `http_port()?` returns it once the server, running on another thread, accepts connections.

An error that leaves a handler answers 500 and goes to stderr; so does a runtime error, and the server goes on. After `http_serve`, close the channel of a thread that owns a database and `wait` for its `db_close(db)`.

### std/db

`import "std/db"`: a crash-safe database in one file. `db := db_open("app.db")?`, `db_put(db, k, v)?`, `db_get(db, k) ?str`, `db_delete(db, k)?`, `db_prefix(db, p, 0) []DbItem` (`.key .value`). Rows are `map[str]str` with an `"id"`: `id := db_insert(db, "notes", db_fields(["title", t]))?`, `db_row(db, "notes", id) ?map[str]str`, `db_update(db, "notes", id, changes)?`, `db_remove(db, "notes", id)?`, `db_index(db, "notes", "user")?`, `db_select(db, Query{table: "notes", where: "user", eq: u, desc: true, limit: 20}) []map[str]str` (also `min max prefix order offset`, and one more condition as `also: Query{where: "done", eq: "false"}`). Structs of int, float, bool, str fields and optionals of them work as rows: `db_insert(db, "notes", note)?`, `db_select_as[Note](db, q)? []Note`, `db_row_as[Note](db, "notes", id)? ?Note`. `db_transaction(db, () => { ...; return id })?` keeps all of its changes or none.

### std/web

`import "std/web"` (has std/http, std/db, std/template, std/crypto):

```
fn handle(req Request, w Web) !Response {
	c := web(req, w)              // c.form c.files c.query c.session; 403 for a POST without the CSRF token
	if r := c.stop { return r }   // also static files under w.files
	if route(c, "GET", "/n/:id") { return web_page(c, TPL, note) }
	return web_text(c, 404, "no")  // also web_html web_json web_redirect web_done(c, Response)
}
http_serve(8080, handle, web_setup()?)?   // web_serve(port, handle, app): one thread, app may hold a Db
```

HTML POST forms get the CSRF field by themselves. `web_form[T](c)?` reads the form into a struct. `web_login(c, user)`, `password_hash(pw)`, `password_check(pw, h)`. A template gets a struct or map: `{{x}}` is a field, escaped for its place in the HTML, `{{#xs}}...{{/xs}}` repeats for a list or shows when x is not empty, `{{^xs}}` when it is.

Uploads: `web_save(c.files["photo"], "photos/${id}")?`. Bodies above 1 MB need `http_max_body("/upload", 500 * 1048576)` before the server starts.

### std/ws

`import "std/ws"`, WebSockets: a handler answers `return ws_accept(req, chat, state)`, which runs `fn chat(ws Ws, state T) !` on its own thread. `ws_read(ws)?` waits for a message (str) and fails once the client is gone; `ws_send(ws, text)?`, `ws_join(ws, "room")`, `ws_broadcast("room", text)` from any thread; `ws_messages(ws)` is a channel of messages for `select`. `Response{status: 200, file: path}` sends a file of any size.

### std/math

`import "std/math"`: `PI E pow(x, y) exp ln log2 log10 sin cos tan asin acos atan atan2(y, x) hypot` on floats; on ints `gcd lcm mod(a, m)` (never negative for m > 0) `ipow(b, e) isqrt pow_mod(b, e, m) inv_mod(a, m) is_prime choose(n, k) clamp(x, lo, hi)`.

### std/heap

`import "std/heap"`: `h := Heap[int, str]{}` (key type, item type), `heap_push(h, key, item)`, `heap_pop(h)` gives the item with the smallest key, `heap_key(h)` that key, `heap_len(h)`. 

### std/deque

`import "std/deque"`: `d := Deque[int]{}`, `push_back push_front pop_back pop_front deque_len`.

### std/linalg

`import "std/linalg"`, NumPy's names: `a := mat([[2, 1], [1, 3]])` is a `Mat{rows, cols, data}`, a vector is a `[]float`; `a.get(i, j)`, `a.set(i, j, v)`, `matmul(a, b)`, `matvec(a, x)`, `transpose(a)`, `dot(x, y)`, `norm(x)`, `solve(a, b)?`, `inv(a)?`, `lstsq(a, b)?`.

### std/solve

`import "std/solve"`, SciPy's names: `brentq(f, lo, hi)?`, `fsolve(f, x0)?`, `roots([1, -3, 2])?`, `quad(f, a, b)?`, `minimize(f, x0)?`, `solve_ivp((t, y) => [-y[0]], [0, 5, 10], y0, 1e-6)?` (y at each time).
