# Lychee reference (long form)

The long description of the language. Sections with a version in their title say what that version brought; all of it is there today. The short form that models read is [SPEC.md](../SPEC.md), printed by `lychee spec`. This long form is printed by `lychee spec full`.

## Typed JSON, forms and database rows (after 0.10)

`import "std/json"` converts any value to JSON text and back, with no code written for it:

```
json_encode(v T) str
json_encode_some(v T) str               without the fields that are none
json_decode[T](text str) !T
form_decode[T](text str) !T          form or query text: name=Ann&age=31
form_decode_with[T](text str, decimal str) !T   the same with "," or "." before the decimals of a Decimal field
```

```
struct Issue {
	number int
	title str
	labels []Label
	milestone ?Milestone
}

issues := json_decode[[]Issue](r.body)?
var first Issue = json_decode(text)?      // the type may come from where the value goes
r = http_post(url, "application/json", json_encode(NewIssue{title: "Crash", labels: ["bug"]}))?
```

| Lychee | JSON |
|---|---|
| int, byte, float | number; floats are written with the fewest digits that read back exactly, NaN and infinities as null |
| bool, str | true/false, string with escapes; `\u` escapes and surrogate pairs are read. A raw line end or tab in a text, any other escape and a number such as `01` are no JSON and refused |
| `[]T` | array (`[]byte` too) |
| `map[str]V`, `map[int]V` | object; int keys are written as decimal text; a map with other keys is an error: write a list of structs with the key in a field |
| `?T` | null when none; reading accepts null or a missing key |
| struct | object with the fields in order; keys match field names exactly |
| enum | `"Variant"`, `{"Variant": value}`, `{"Variant": [a, b]}` |
| `Json` | itself, for parts whose shape is not known |

Reading skips keys the struct does not have and fails on a missing field whose type is not optional, on a value of the wrong kind, on an int outside 64 bits and on text after the value. The message names the field path: `field "items[2].price": expected float, found string`, `field "user.login": missing, expected str`, `json: expected ',' or '}' at position 41`. Generic types work (`json_decode[Page[User]](t)`), and so do recursive ones. Types that JSON cannot hold (functions, channels) are a compile error that names the field.

**JSON without declared types.** `Dyn` holds any JSON value. A field, an item and a key are read as in a struct, a list and a map, and the value is checked where it is used:

```
d := json_decode[Dyn](r.body)?
println(d.user.name, len(d.items))
for item in d.items { total += int(item.price) }
d.seen = true                            // sets a field
title := d.title or "none"               // for a field that is missing, null or no text; also `if t := d.title { }`, `d.title == none`
```

- Where the type is known (an argument, an operand, a declared variable, `if`), the value becomes that type; elsewhere `str(x)`, `int(x)`, `float(x)` say it. One of another kind stops the program with the name of the field, and so does a field that is not there, except before `or`, in `if v := ...`, beside `== none` and as the source of a longer path, so `d.a.b or 0` is enough.
- **Before `or`, a value of another kind counts as missing**: `d.title or ""` is a text whatever the sender wrote, `d.size or 10` is 10 for `"big"`, for 2.5 and for a number that no int holds, and `d.items or []` is a list. So a request of any shape is read with a default for each field, and nothing in it stops the program. To tell a value of another kind from a missing one, ask without `or`: `if v := d.title { }` runs for a value of any kind, and `d.title == none` is true only for a field that is missing or null.
- Before `or return`, `or fail`, `or continue` and `or break` the same holds where the place says the type: `greet(d.title or fail "no title")` and `var s str = d.title or return` leave for a title that is no text. In `t := d.title or return` nothing says one, so `t` is whatever is there. In `d.title or d.name or ""` the last default gives the type for all before it. A null field leaves, `d.a or return`, while a null in a map is a value: `m["a"] or return` leaves only when the key is missing. `catch` is about the call alone: after `d := json_decode[Dyn](text) catch e { return }`, valid JSON of another shape still stops the program where a type is needed without `or`.
- A list or map literal with values of several types is a `Dyn`: `{"id": 5, "tags": ["a"]}`. With values of one type it is a map, unless a `Dyn` is expected there.
- Numbers keep the digits they came with, so large ints are exact. `json_encode` writes fields in their order; one that got a missing field is left out.
- Comparing two `Dyn` compares their JSON text. `[]Dyn` and `map[str]Dyn` work in `map`, `filter`, `sort_by(rows, r => int(r.id))` and the like.

A struct finds a wrong name when the program is compiled, `Dyn` only when that line runs: use structs for what a program keeps, `Dyn` for large answers of which it shows a part.

`form_decode` reads `name=value&...` text (`req.body` of a form, or `req.query`) into a struct: values are URL-decoded, numbers and bools are read from the text (`on`, `1`, `yes` and `true` are true), and fields left out are zero, so an unchecked checkbox is false.

**Type arguments in calls.** Any generic function may be called with its type arguments written: `json_decode[User](t)`, `empty[int]()`. They must all be given. A call whose result type is not fixed by its arguments takes it from where its value goes: a declared variable, a `return`, an argument of a known type, `append`, an assignment.

**Database rows.** `db_insert` and `db_update` take a struct as well as a `map[str]str`; `db_select_as[T](db, q) ![]T` and `db_row_as[T](db, table, id) !?T` read rows as structs. Fields are matched by name, numbers and bools are read from their text, and fields the row lacks are zero, or `none` for an optional. Only structs of int, float, bool, byte, str and `Decimal` (std/decimal) fields, and optionals of these such as `?int`, can be rows; for a list, store `json_encode(list)` in a str field.

```
struct Note {
	id int
	title str
	stars int
}

id := db_insert(db, "notes", Note{title: "hi", stars: 3})?
notes := db_select_as[Note](db, Query{table: "notes", desc: true})?
if n := db_row_as[Note](db, "notes", id)? { println(n.stars) }
```

`?` also applies to a fallible call that returns an optional, as above.

## Runtime errors, overflow and stopping (after 0.10)

### Integer overflow

`+`, `-`, `*`, `+=`, `-=`, `*=`, `++`, `--` and the negation of an `int` stop the program when the result does not fit in 64 bits, like an index out of range:

```
trap: integer overflow at shop.lych:14
  at total (shop.lych:14)
  at main (shop.lych:30)
```

So do `int(x)` of a float that is NaN or out of the int range, and a shift `<<` or `>>` by a count below 0 or above 63. Code that wants arithmetic modulo 2^64 (hashes, checksums, random number generators) says so:

```
wrapping_add(a, b) int    wrapping_sub(a, b) int    wrapping_mul(a, b) int
```

Each check is one instruction after the operation, a jump that is never taken. The compiler leaves it out where the values prove the result fits: constants, bytes, lengths, masks with `&`, shifts, remainders, a loop counter of `for i in a..b`, and a value tested on the way, such as `i + 1` inside `while i < n`. The internal functions of the standard library (names starting with `__`) work on addresses and on the sizes of objects that exist, and are not checked; every public function is. `parse_int` fails with `number out of range` instead of wrapping.

`LYCHEE_OVF=0` builds without the checks, to measure what they cost. `LYCHEE_OVF=log` builds a program that prints `overflow at file:line` at each overflow and goes on with the wrapped result, to find every place in old code that relies on wrapping.

`LYCHEE_HOST=127.0.0.1` makes `http_listen` and `http_serve` listen on this machine only instead of on every interface. `lychee test` sets it, and on Windows `lychee run` too, so the firewall never asks about a program that is being tried; `LYCHEE_HOST=0.0.0.0 lychee run main.lych` lets other machines in. An executable of `lychee build` listens on every interface.

`lychee run` and `lychee test` end together with the program they run: a signal that asks them to stop goes on to it, and when they are killed it is ended as well (on macOS only the signals do that). What that program has started on purpose to go on living does so.

### What a stopped program prints

Every runtime error prints its message and place, then the calls that led there, innermost first, and exits with code 2:

```
trap: index out of bounds at report.lych:8
  at cell (report.lych:8)
  at row (report.lych:15)
  ... 3 more frames of the line above
  at main (report.lych:40)
```

Calls that the compiler expanded in place are shown like the others, except on chips. The functions of the runtime are left out, a function literal shows as `function literal` and a test as `test`. Frames that repeat one line are counted, and at most 40 lines are shown.

A stack overflow names the function that overflowed:

```
trap: stack overflow in walk
  at walk
  at walk (tree.lych:12)
  ... 524023 more frames of the line above
  at main (tree.lych:30)
```

An error that `main() !` does not handle prints `error: message` and exits with code 1. Under `lychee run`, `lychee test` and `lychee dev` the lines below it say where `main` received it; for a built program `LYCHEE_TRACE=1` in the environment adds them (up to 0.48 it always printed them; a program for WebAssembly or a chip still does). Assertions outside tests stop the program the same way.

The trace costs nothing while the program runs. The compiler writes a table into the executable (function code ranges, frame sizes, the line of each call) that only the error path reads; it adds about 4 KB to a hello world.

### Stopping

```
stopping() bool
```

is true once the program has been asked to stop: Ctrl+C, SIGTERM or SIGHUP on Linux, Ctrl+C, Ctrl+Break or closing the console window on Windows. The first call takes these over: until then they end the program at once, as usual; after it, the program decides when to end.

```
fn main() {
	while !stopping() {
		work()
	}
	save()
}
```

`http_serve` calls it. When the program is asked to stop, the server stops accepting connections, answers the requests under way, closes idle keep-alive connections and returns, after 10 seconds at most. The shutdown path of a program is the code after `http_serve`. The threads of a program share a database, so the handlers get it as their state, and it is closed there:

```
fn handle(req Request, db Db) !Response {
	id := db_insert(db, "visits", {"path": req.path})?
	return Response{status: 200, body: "visit ${id}"}
}

fn main() ! {
	db := db_open("app.db")?
	http_serve(8080, handle, db)?
	db_close(db)                 // every committed write was on disk before; this tidies up
}
```

Data in memory that handlers share lives in a thread of its own, which they ask through a channel. Closing the channel after `http_serve` ends the loop of that thread, and `main` waits for it with `wait(t)`.

### Requests as structs

```
struct Note { title str  stars int  done ?bool }
struct Search { word str  page ?int }

n := http_body[Note](req)?          // JSON, or a form by its content type
q := http_query[Search](req)?       // ?word=x&page=2
```

What does not fit answers 400 and names the field: `{"error": "field \"stars\": expected int, found string"}`. JSON follows the rules of `json_decode` (a field that may be missing is a `?T`), forms and queries those of `form_decode` (what is left out is zero). `web_form[T](c)` of std/web answers the same way and takes JSON too. In a server made with `http_accept` they fail with that text, and the answer is yours.

### An error in a request handler

A handler may fail: an error that leaves it, through `?` or `fail`, answers `500 internal server error` and writes `http_serve: GET /report: the message` to stderr. The visitor never sees the message, because it may name files or data. What the visitor should read is an answer, `return web_text(c, 404, "no such report")`, or an error with its status, from any function below the handler: `fail http_error(404, "no such report")` answers 404 with `{"error": "no such report"}`, or with the plain text when a browser opens a page. Caught, it is its text; an error made from it, `fail "reading: ${e}"`, is an ordinary one. A function that cannot fail may be written without the `!`.

A runtime error inside a handler of `http_serve` (index, division, overflow, missing key, assert, stack overflow) answers `500 Internal Server Error`, writes the request, the error and the trace to stderr, and the worker goes on with the next request:

```
http_serve: GET /report: trap: division by zero at app.lych:52
  at report (app.lych:52)
  at handle (app.lych:20)
```

What the failed handler had allocated stays allocated. A worker whose failed requests have left more than 100,000 objects behind starts a new worker on the same socket, finishes its connections and ends, which gives its memory back to the system. The blocking API (`http_accept`, `http_read`) has no such protection.

## HTTP client, other programs and cryptography

### HTTP client

`import "std/http"` also has a client for http and https URLs:

```
struct Response { status int, body str, type str, headers map[str]str }
http_get(url str) !Response
http_post(url str, content_type str, body str) !Response
http_fetch(method str, url str, headers map[str]str, body str) !Response
http_try(tries int, method str, url str, headers map[str]str, body str) !Response    http_fetch, again after an error that may pass
http_timeout(ms int)                      limit for connecting, for the headers of an answer, and for each wait for data after them

http_stream(method str, url str, headers map[str]str, body str) !HttpStream    .status .type .headers, the body still to come
http_piece(s HttpStream) !?str            the next bytes of the body, as soon as they are here; none at the end
http_event(s HttpStream) !?HttpEvent      the next server-sent event: .name .data .id
http_stop(s HttpStream)                   cuts the answer off, which closes the connection
```

```
r := http_get("https://api.example.com/items")?
if r.status != 200 { fail "status ${r.status}: ${r.body}" }
items := json_parse(r.body)?
h := make(map[str]str)
h["authorization"] = "Bearer ${token}"
r = http_fetch("DELETE", "https://api.example.com/items/7", h, "")?
```

- Every status is a `Response`. The call fails only when there is no answer: the name cannot be resolved, the connection is refused or breaks, the time limit passes, the answer is not HTTP, or the TLS handshake or the certificate check fails. The message says which, for example `cannot resolve host example.invalid`, `cannot connect to 127.0.0.1:1`, `timed out waiting for example.com`, `TLS with example.com: the certificate has expired or is not valid yet`.
- `headers` of the response has lower-case names. A header that appears more than once has its values joined with `, `. `type` is the `Content-Type` header, `""` when there is none. The same struct is what an `http_serve` handler returns.
- `http_fetch` takes the method in any case and header names in any case. The client adds `Host`, `User-Agent: lychee`, `Accept: */*` and `Content-Length` unless the map has them. It refuses a `Content-Length` that does not fit the body, and `Transfer-Encoding`. `http_post` sets `Content-Type`.
- `http_try` repeats after an error of the network, 429, 500, 502, 503 and 504. It waits half a second, then about twice as long each time up to 20 s, partly by chance, or as long as `Retry-After` says, in seconds or as a date; when that is more than 60 s it does not wait and gives the answer. The last answer or error is the result. A POST or PATCH without a header `Idempotency-Key` is repeated only when no connection could be opened, or after 429 or 503 with `Retry-After`. An empty key is none. Errors of the certificate and of the request itself are not repeated.
- Bodies come with `Content-Length`, chunked transfer encoding, or up to the end of the connection. `HEAD`, 204 and 304 answers have no body. 1xx answers before the real one are skipped.
- Redirects (301, 302, 303, 307, 308) are followed up to 10 times; then the call fails with `too many redirects`. A 303, and a 301 or 302 answer to a POST, continue as a GET without a body. When the host, the port or the scheme changes, only these headers of the program go along: `Accept` and `Accept-*`, `Cache-Control`, `Pragma`, `Content-Type`, `-Length`, `-Encoding`, `-Language`, `Range`, `User-Agent`. All others (`Authorization`, `Cookie`, `X-Api-Key`, ...) may hold a secret and stay behind; the body goes along with a 307 or 308.
- Connections are kept open after a response and used again by the next request to the same scheme, host and port; up to 16 stay open. A kept connection that the server closed in the meantime is replaced without an error. A `POST`, a `PATCH` or another method that must not arrive twice, without a header `Idempotency-Key`, is never sent again by the client itself and takes a new connection each time, also after a redirect; over https that is a new handshake each time. A kept connection with unread bytes is not used again. Resolved names are kept for a minute.
- The default time limit is 30 seconds. `http_timeout(0)` waits without a limit.
- `https` checks the server's certificate: on Windows SChannel does it against the system's trusted roots; on Linux the client in std/tls does it against the system's bundle (see [LINUX.md](LINUX.md)).
- The client asks for gzip and unpacks it, 100 MB at most; `content-encoding` and `content-length` are then gone from `headers`. A request that sets `Accept-Encoding` or `Range` itself gets the bytes as they came.
- There is no HTTP/2 and no proxy support.

An answer that comes bit by bit, such as the words of a language model, is read with `http_stream`:

```
s := http_stream("POST", url, headers, body)?
if s.status != 200 { fail "status ${s.status}" }
while e := http_event(s)? { print(e.data) }        // or: while piece := http_piece(s)? { print(piece) }
```

It is a request like that of `http_fetch`, redirects included, but the call returns when the headers are here. Pieces have any size and may end inside a UTF-8 character. Read them to the end, and the connection is kept for the next request, or end with `http_stop`; one that is only forgotten stays open. An answer that breaks off is an error, never a short body. The time limit is for each wait, so set `http_timeout` above the longest silence of the server. The client does not ask for gzip here. `http_event` follows the rules of `text/event-stream`: comments are skipped, several `data` lines are joined with a line break, `name` is `message` when there is none, and an event is at most 16 MB. An event that the server did not end with an empty line before the end of the answer is given too.

Also for servers: `http_write(conn int, data str)` sends raw bytes on a connection from `http_accept` and leaves it open, for answers that `http_send` cannot give (streaming, chunked bodies, several answers on one connection).

### Other programs

In the core library:

```
struct RunResult { code int, out str, err str, timed_out bool }
run(["git", "log", name]) !RunResult      runs a program with these arguments and waits for it
run("git log | sort") !RunResult          gives a line to the shell and waits for it
run_input(cmd, input str) !RunResult      either form, with input on its standard input
start(cmd) !int                           either form, without waiting; returns a process number, for any thread; it ends with this program
wait_proc(p int) int                      waits for a started process; its exit code
kill(p int)                               ends it and the processes it started
exe_path() str                            path of this program's executable
```

**Give a list to anything that comes from outside.** `run(["git", "log", name])` starts the program itself with exactly these arguments: no shell sees them, so `name` can hold spaces, quotes, `;` or `$(...)` and is still one argument. It can still be an option of that program when it starts with `-`: put `"--"` before it where the program knows that. The first element is a path, or a name looked up in the directories of `PATH`; the current directory is not searched. On Windows `.exe`, `.com`, `.bat` and `.cmd` are tried when there is no extension. A batch file always goes through `cmd.exe`, which reads the line again: the arguments are written so that they arrive unchanged there too, and one with a line break, which cannot be, is an error. So is an argument with a zero byte.

A text goes to the shell: `cmd.exe /d /s /c` on Windows, `/bin/sh -c` on Linux, so pipes, redirections and built-in commands work. `run` gives the command an empty standard input and collects standard output and standard error separately. The call fails only when the program cannot be started, which with a list includes a program that does not exist; for the shell, a command that does not exist is exit code 127 on Linux (1 on Windows) with the shell's message in `err`. There, a process ended by a signal on Linux has code 128 plus the signal number.

**Options** go in a second argument, for a list and for a text: `run(["server"], RunOptions{env: vars, timeout: 5000})`.

```
struct RunOptions {                       every field may be left out
	input str                             its standard input
	env map[str]str                       variables added to its environment, or replaced
	without []str                         variables of this program that it does not get
	shared bool                           it uses this program's input and outputs; nothing is collected
	timeout int                           milliseconds until it is stopped; 0 for no limit
	keep int                              bytes of each output that are kept; 0 keeps all
	dir str                               the directory it runs in; "" is this one
	output str                            a file for both outputs, in place of collecting them
	memory int                            the most bytes of memory; 0 for no limit
	detached bool                         only for proc_start and pty_open of std/proc
	leaves bool                           only for proc_start and proc_open: what it leaves running goes on until this program ends
	joined bool                           its errors come where its output goes, in order
	lines bool                            only for proc_open of std/proc: a line per message
}
```

- At the time limit the program is stopped, with the programs it started when its outputs are collected (on Windows, always), and `timed_out` is true. What it had written by then is in `out` and `err`.
- With `keep`, a longer output keeps its first three quarters of that many bytes and the last quarter, with the line `[... 1234 bytes left out ...]` between them. An endless program then costs no more memory than that, about 1 MB and what arrives at once.
- `dir` is for the program: a relative path of the program itself or of `output` is meant from the directory of this one. `output` is made anew each time, and `out` and `err` are then empty.
- `memory` holds on Windows for the program and all it starts together, on Linux for each process. An allocation past it fails.
- With `shared`, Ctrl+C reaches both programs, as with a program started from a script.
- For a list, `code` is a signed 32-bit number, minus the number of the signal when one ended the program on Linux, and the error has the reason of the system: `cannot run gti: No such file or directory (os error 2)`.

`os_name()` gives the system the program was built for: `"windows"`, `"linux"`, `"macos"`, `"wasm"` or `"chip"`. The answer is known when the program is built, so what stands behind it for other systems is left out, after it was checked like the rest: `if os_name() == "windows" { dll_call() }` may be in a program for every system, and so may everything after `if os_name() != "windows" { fail "for Windows only" }`. That goes for `==` and `!=` with a text, with `!`, `&&` and `||` around them, in `if`, `else` and `while` and as a value; not for a name kept in a variable first.

To write to a program and read its output while it runs, to ask how it is doing, what it uses, or to leave one running, see [std/proc](modules/proc.md).

`start` shares this program's standard input and outputs. A started process and what it starts end when this program ends: Windows puts them in a job object, Linux in their own process group, which `exit` and `kill` end.

```
r := run(["git", "rev-parse", branch])?
if r.code != 0 { fail r.err }
commit := trim(r.out)
server := start([exe_path(), "serve", "8080"])?
...
kill(server)
```

### Files inside the program

```
page := embed("page.html")                the contents of the file, as a str
```

A constant may be one too: `const PAGE = embed("page.html")`. `embed("path")` is read by the compiler and the text is part of the executable, so the program needs no file beside it. The path is plain text in quotes, relative to the source file that has the call; a file that cannot be read is error E002. The value is a literal like any other: it costs nothing at run time, and any bytes are kept as they are (`bytes(embed("logo.png"))` for a list). Compile again after changing the file. A program's own function named `embed` wins over it.

### Cryptography

`import "std/crypto"`: SHA-384 and SHA-512, HMAC, HKDF, ChaCha20-Poly1305, AES-GCM, X25519, ECDH, ECDSA and RSA-PSS signatures and their checks, `random_bytes(n)`, and password hashing with scrypt, all written in Lychee. The functions are listed in [MODULES.md](MODULES.md).

```
h := password_hash(pw)              // store h: "$scrypt$ln=15,r=8,p=1$<salt>$<hash>"
if password_check(pw, h) { }        // constant-time; false for a malformed hash
same_text(a, b) bool                 // compare secrets in constant time; same_bytes for []byte
```

## HTTPS server

```
fn main() ! {
	http_tls("fullchain.pem", "privkey.pem")?     // before the server starts
	http_to_https(80)                             // optional: plain http on port 80 is sent to https
	http_serve(443, handle)?                      // or web_serve: the handlers stay the same
}
```

`http_tls` makes the servers started after it speak https by themselves, with no proxy in front: keep-alive, files, uploads, WebSockets (`wss://`), the time limits and the stop work as over plain http. `req.https` is true, and std/web sets its `https` option by itself, which gives cookies `Secure` and answers HSTS. It fails when a file cannot be read, when the key does not belong to the certificate, and for keys it cannot use, and says what to do.

- **Files.** The first is the certificate followed by the ones that signed it, in PEM, as certbot writes `fullchain.pem`; the second is the private key, PKCS #8 or SEC 1, without a password. Keys are P-256, P-384, or RSA of 2048 to 4096 bits. P-256 is the best choice (`certbot --key-type ecdsa`): a handshake with an RSA key costs the server many times as much. For a try-out on this machine `openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout key.pem -out cert.pem -days 30 -subj /CN=localhost -addext subjectAltName=DNS:localhost`.
- **Renewal.** The files are looked at every 5 seconds. New ones that fit together are used for new connections without a restart; otherwise the old certificate stays, and standard error says why. The process must still be allowed to read the key.
- **Several sites.** Each call of `http_tls` adds a certificate, and the name that the client asks for (SNI) chooses among them. The first is used for unknown names.
- **Free ports.** `http_serve(0, ...)` and `http_port()` work the same over https.
- **Plain http.** `http_to_https(80)` answers each request there with a 308 to the same address under https, on the port of the server that starts next. Someone who speaks plain http to the https port gets the same answer.
- **Clients** need TLS 1.3 with X25519 or P-256 for the key exchange, which browsers, curl, Windows and the usual libraries have had since about 2018 to 2021. Older ones are refused with the alert `protocol_version`.
- **Ports.** On Linux, ports below 1024 need root or `sudo setcap cap_net_bind_service=+ep ./app` after each build.
- **Not here:** TLS 1.2, HTTP/2, client certificates, and https for `http_listen` with `http_accept`.

**The TLS code has not been audited.** It is written in Lychee for this library ([std/tls13](modules/tls13.md)) and tested against OpenSSL, SChannel, curl and damaged input, but no outside expert has reviewed it. Where a mistake would be costly, put a proxy with an established TLS library in front, such as Caddy or nginx.

### Certificates by themselves

```
fn main() ! {
	http_tls_auto(AutoTls{names: ["example.com", "www.example.com"], email: "owner@example.com", agree_terms: true})?
	http_serve(443, handle)?                      // or web_serve
}
```

In place of `http_tls`: the server asks Let's Encrypt for a certificate, proves on port 80 that the names are its own, and renews it when a third of its time is left, without a restart (ACME, RFC 8555, with HTTP-01). What it needs:

- **The names lead to this machine**, and ports 80 and 443 are open to the world. Port 80 is opened by itself and sends everything else to https; `http_to_https(8080)` after the call chooses another one, for a machine where port 80 arrives at 8080. Lychee servers listen on IPv4 only: a name that also has an IPv6 address (AAAA) of this machine is looked for there first, which costs time or fails, so leave that record out. On Linux the trusted authorities of the system must be installed (`ca-certificates`), which small container images leave out.
- **`agree_terms: true`** says that the owner of the site has read the [terms of service](https://letsencrypt.org/repository/) of the authority and agrees. Without it the call fails and says so. A program, or an agent that writes one, cannot agree in the place of the owner: ask first.
- **`folder`**, `.certs` when left out, is kept between starts, also when the program runs in a container. It has the key of the account and one file for each site with its key and certificates, readable only by the user of the program (on Windows, by whoever may read the folder above). Without it each start asks for new certificates, and Let's Encrypt gives only five a week for the same names. Keep it out of version control. `std/web` never serves it, because its name starts with a dot.

The server answers at once. Until the first certificate is there, usually some seconds, port 80 answers 503 and https is refused; with a certificate from an earlier start, https works from the first moment. What happens is written to standard error:

```
http_tls_auto: asking acme-v02.api.letsencrypt.org for a certificate for example.com, www.example.com
http_tls_auto: example.com has a certificate; it is renewed in 59 days
```

**Try with `staging: true` first.** The trying-out side of Let's Encrypt has generous limits; browsers do not trust its certificates, which are kept apart and never used once `staging` is gone.

**When it fails**, the site goes on with the certificate that it has, and the reason is in standard error, as in `DNS problem: NXDOMAIN looking up A for www.example.com`. The next attempt is after 5 minutes, then 10, 20 and so on up to half a day, or as long as the authority says. This survives a restart, so that a program that is started again and again does not use up the limits of the authority: after a repair, delete the `.wait` file that the message names and start again.

`email` may be left out. `ca` is the directory of another authority that speaks ACME; accounts made by hand (external account binding) are not supported. Nor are certificates for `*.example.com`, which need a proof in the DNS, and for IP addresses. Several calls add several sites, one certificate each; one call takes up to 100 names. Two servers behind one name cannot both get certificates this way, since the proof arrives at either.

### With certbot

Take the first certificate before the server runs (`certbot certonly --standalone --key-type ecdsa -d example.com`), and for renewals answer the challenge in the handler and use `--webroot -w acme`:

```
if starts_with(req.path, "/.well-known/acme-challenge/") {
	token := req.path[28..]
	if contains(token, "/") || contains(token, "\\") { return Response{status: 404} }
	return Response{status: 200, type: "text/plain", file: "acme/.well-known/acme-challenge/${token}"}
}
```

## Packed answers

`http_serve` packs an answer with gzip when the client takes it, the type is text (HTML, CSS, scripts, JSON, SVG and the like), it has 1,000 bytes to 4 MB, and gets at least a tenth smaller. Files are packed once and kept in memory while they do not change; larger ones and `Range` requests are sent as they are. Such answers have `Vary: Accept-Encoding`, and an `ETag` of their own for the packed form.

An answer to a request with a cookie or an `Authorization` header, or one that sets a cookie, is not packed unless it is a file. When a page holds a secret, such as a CSRF token, and also text that somebody else can choose, such as a search in a link, the packed length tells the secret letter by letter to whoever sees the encrypted connection (the BREACH attack). For an answer that has not both, set `gzip: true` in its `Response`. To keep an answer from being packed, set the header `Cache-Control: no-transform`.

## Files and WebSockets

`Response{status: 200, file: "intro.mp4"}` from a handler of `http_serve` or `web_serve` sends the file in pieces, with its content type and `Range` requests. `import "std/ws"` adds WebSockets on the same port: `return ws_accept(req, chat, state)` runs `fn chat(ws Ws, state T) !` on a thread of its own, with `ws_read`, `ws_send` and rooms for `ws_broadcast`. Both are described in [MODULES.md](modules/ws.md); a chat with its page is [examples/chat.lych](../examples/chat.lych).

`http_max_body("/upload", 500 * 1048576)`, before the server starts, lets that path and those below it take larger bodies than the 16 MB of the others. The files of a form then go to disk while they arrive, and are deleted after the handler unless it keeps them. `http_max_conns(n)` changes how many connections may be open; one client address gets a quarter of them. See [MODULES.md](modules/web.md#large-uploads).

## Websites: std/web

`import "std/web"` builds on std/http and makes the safe way the short way: cookies, encrypted sessions, CSRF protection, forms and uploads, static files and security headers. It also brings std/template, std/crypto, std/db and std/url. The full description, the settings and the limits are in [MODULES.md](modules/web.md); a complete app is [examples/app.lych](../examples/app.lych).

```
fn handle(req Request, w Web) !Response {
	c := web(req, w)                    // cookies, session, query, form, files, checks, static files
	if r := c.stop { return r }         // the answer web() decided: a file, 304, 400, 403, 413
	if route(c, "GET", "/notes/:id") { return web_page(c, NOTE, db_fields(["id", c.params["id"]])) }
	if route(c, "POST", "/login") {
		user := c.form["name"] or ""
		if web_limit(c, "login", 10, 600) { return web_text(c, 429, "too many attempts; wait ten minutes") }
		if password_check(c.form["password"] or "", hash_of(user)) { web_login(c, user) }
		return web_redirect(c, "/")
	}
	if route(c, "POST", "/upload") { f := c.files["photo"]  ... }   // Upload{name, type, size, ...}; web_save(f, path)? keeps it
	return web_text(c, 404, "not found")
}

fn main() ! {
	w := web_setup()?                   // key from WEB_KEY or the file web.key
	w.files = "public"                  // static files: public/app.css is /app.css
	http_serve(8080, handle, w)?        // web_serve(8080, handle, app): one request after the other, app may hold a Db
}
```

- `web(req, w)` refuses every POST, PUT, PATCH and DELETE that lacks the session's CSRF token (form field `csrf` or header `X-CSRF-Token`) or comes from another site, with 403 in `c.stop`. HTML answers add the hidden field to their POST forms, so forms need nothing written. `w.no_csrf` lists path prefixes to skip, for APIs with their own tokens.
- Answers: `web_html(c, html)`, `web_page(c, template, values)`, `web_json(c, status, body)`, `web_text(c, status, text)`, `web_redirect(c, path)` (paths of this site only), `web_file(c, path)`, and `web_done(c, r)` for a `Response` made by hand. They add `X-Content-Type-Options`, for HTML a `Content-Security-Policy`, `X-Frame-Options` and `Referrer-Policy`, HSTS with `w.https`, `Cache-Control: no-store`, and the cookies. Return them, not a bare `Response`, or the session changes are lost.
- `route(c, method, pattern)`: `:name` is one path segment, `*name` the rest; both go to `c.params`. GET also matches HEAD.
- `web_form[T](c)` reads the form fields (urlencoded or multipart) into a struct, with the rules of `form_decode`: `s := web_form[Signup](c)?`.
- `c.session` is a `map[str]str` kept in an encrypted cookie (or in a Db with `w.store`); `web_login(c, user)` starts a new session for the user, `web_logout(c)` ends it. `set_cookie(c, name, value)` sets HttpOnly, SameSite=Lax and Path=/ by itself.
- `web_limit(c, what, most, seconds)` counts one more `what` from this client address and is true above `most` in that time: call it before a password is checked. `w.rate` limits all requests of one address per minute. `c.ip` is that address, also behind a proxy.
- Static files under `w.files` get their content type, ETag, Last-Modified and 304, and paths with `..`, encoded dots or slashes, backslashes, drive letters, dot files or device names never reach the disk.
- Tests need no server: `ann := guest(handle, app, w)` is a visitor who keeps the cookies, sends the CSRF token and follows redirects, with `guest_get(ann, path)`, `guest_post(ann, path, form)` and `guest_files(ann, path, form, files)`; `ann.at` is the path it ended on. `guest_send(ann, request)` adds only the cookies, for a test of the 403, and `guest_token(ann)` gives the token.

std/template escapes each `{{value}}` for its place in the HTML: text and attributes, the start of a URL (`javascript:` is blocked), script strings, event attributes, styles and unquoted attributes. `{{url:x}}`, `{{js:x}}`, `{{attr:x}}`, `{{css:x}}`, `{{enc:x}}` and `{{html:x}}` choose by hand. A value where no escaping helps, such as the name of a tag or part of a `javascript:` address, is an error that says what to write. Details in [MODULES.md](modules/template.md).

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

**Cycles.** A literal may be stored inside a value it captures, as in `s.on_click = () => s.n`: such values are freed as well ([Memory](#memory-04)).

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

**Compilation.** Each set of type arguments gives a separate copy of the function, struct or enum, so generic code runs as fast as code written for the types, with no boxing. The body of a generic function is checked for each set of types it is used with: `fn largest[T](xs []T) T` that compares with `>` works for int, float and str. Nobody writes down what `T` has to be able to do; the compiler finds it in the body and in the generic functions that the body calls. A call with a type that lacks it is the error, with the line that needs it: ``T = Order needs `>`, used in line 4 of largest``. `lychee summary`, `lychee doc` and the editor show the same after the signature: `fn largest[T](xs []T) T  // T needs <`. There `<` stands for all four comparisons, `.id` for a field, `map key` for a key of a map, and `int` for a T that has to be an int. `==` and printing work for every type and are not listed. Errors inside a generic function of the standard library are reported at the program's call, with the function's name. A generic function that is never called is not checked beyond its signature.

Optionals of a type parameter work for every type argument: `first([1, 2])` with `fn first[T](xs []T) ?T` is a `?int`.

**Helpers in the core library:**

```
map(xs []T, f fn(T) U) []U               a new list of f(x)
filter(xs []T, keep fn(T) bool) []T      the elements for which keep is true
fold(xs []T, init A, f fn(A, T) A) A     f(f(init, xs[0]), xs[1]) and so on
any(xs []T, f fn(T) bool) bool           all(xs []T, f fn(T) bool) bool
sum(xs []int) int
sort_by(xs []T, key fn(T) K)             sorts in place by a key (int, float, byte, bool, str, or a list of them), stable; nan last
sort(xs []T, before fn(T, T) bool)       sorts in place, stable
```

On large lists of structs, `sort_by` is several times faster than `sort` with a comparison, because each key is read once.


## Threads and channels

A program can run functions on several threads at once. Threads share nothing: each one has its own memory, and a value goes from one thread to another only as a copy. Two threads can never change the same list, map or struct, so there are no data races and no locks to write.

```
spawn(f, a, b) int       runs f(a, b) on a new thread and returns its number; the values are copied
spawn(f) int             the same for a function without parameters
wait(t)                  waits until thread t has finished; once for each thread
make(chan T) chan T      a channel that carries values of type T
make(chan T, n) chan T   the same with room for n values: send waits while n are waiting
send(c, value)           puts a copy of value into the channel; does not wait without that n
recv(c) !T               takes the oldest value, waiting until there is one; fails "channel closed"
                         once the channel is closed and empty
recv(c, ms) !T           waits for ms milliseconds at most, then fails "timeout"; 0 only looks
select(a, b, ...) int    waits until one of the channels has a value or is closed, and returns
                         its position: 0 for the first; the first ready one in the order written
select(a, b, ..., ms)    the same for ms milliseconds at most, then -1
close(c)                 no more sends; receivers get what is left, then the error
for v in c { }           receives until the channel is closed and empty
cpus() int               number of processors the program may use
```

- `f` must return nothing. It may be fallible: an error that leaves it is printed as `error in thread: ...` and ends only that thread. To get results back, pass a channel: `spawn(work, Job{lo: 0, hi: 100, out: results})`, then `recv(results)?`.
- After `f` comes one value for each of its parameters, checked as in a call of `f`. They travel as one value, as a struct of them would.
- The copy is deep: lists, maps, structs, enums, optionals and strings inside the value are copied too. Changing the copy never changes the original. Two references to the same list inside one value arrive as two separate lists.
- A channel is the one thing threads share. Copying a value that contains a channel copies a handle to the same channel, so `send` on one side reaches `recv` on the other.
- Named functions and function literals that capture nothing cross threads unchanged, as `f` and inside values. A literal that captures values keeps them in the memory of its thread and cannot cross: written in the `spawn` call it is a compile error, and reached through a variable or a value it stops the program. Pass the values as arguments instead.
- **A runtime error in a thread** (an index, a missing key, an overflow) ends the whole program, as anywhere. [`attempt`](#errors-that-the-program-survives) turns it into an error, and the thread goes on.
- `send` on a closed channel stops the program with a located message.
- A channel made without a size takes any number of values, so a producer that is much faster than its consumers fills memory: give it a size, `make(chan T, 100)`. A thread that sends to its own full channel waits for ever.
- `select` takes nothing out: call `recv` on the channel it names. The channels may carry different types. Where several threads receive from the same channel, another may be faster: use `recv(c, 0)` there, which does not wait.
- The process ends when `main` returns, even if other threads are still running. Their unflushed output is lost; `wait` for them first.
- `wait` takes each number once. Waiting for a number that `spawn` did not return in this thread stops the program.
- In `lychee test`, objects that a thread never freed are added to the `leaked:` count.
- A thread costs a system thread and its own heap (about 200 KB together on Windows and less on Linux; given back when the thread ends). To start one takes about 0.1 ms, or a microsecond or two when another has just ended, whose system thread it gets. (Not in programs that call DLLs or C libraries, in libraries, under `profile`, `--record` and `replay`, and not in WebAssembly or on chips: there each one is new.) Start a few per processor, not one per item: split the work into slices and use a channel of jobs.

### Errors that the program survives

`attempt(f)` runs a function and gives a runtime error in it as an ordinary error, for a thread, a plugin, a job that must not take the rest of the program down:

```
fn worker(jobs chan Job, out chan str) {
	for job in jobs {
		result := attempt(() => work(job)) catch e {
			send(out, "failed: ${e}")
			continue
		}
		send(out, result)
	}
}
```

- `f` takes nothing and returns anything or nothing: write a literal around the call. An error that `f` returns comes as it is; that of a runtime error starts with `trap: ` and has the trace, as the program would have printed it: `split(e, "\n")[0]` is its first line.
- It covers indexes, slices, missing keys, division by zero, overflow, `assert` and stack overflow (the last not in WebAssembly). It does not cover `exit`, a lack of memory, a fault inside a DLL, and an error in a function that the system calls, unless `attempt` stands in that function. On a chip it covers a lack of memory as well, but with a heap that is completely full it cannot start: an `attempt` around it catches that.
- **What others see stays as it was at that moment.** A list or struct that `f` was changing is half changed; channels stay open, and nobody who waits for a message is told: send one in the `catch`. A database transaction is rolled back.
- What `f` held in its variables is not freed before the thread ends; function literals that stand in a call, as in `map(xs, x => ...)`, are, with what only they captured. Where many attempts fail, run them on threads that end. In a program for a chip that starts no threads it is found and freed from time to time (see [EMBEDDED.md](EMBEDDED.md)).
- Without an error it costs some 50 ns.

`http_serve` and std/jobs do the same around each handler.

Waiting for two things at once, with a time limit:

```
fn log(j Jobs) {
	while true {
		i := select(j.lines, j.stop, 5000)
		if i == 0 { println(recv(j.lines) or "") }
		if i == 1 { return }
		if i == -1 { println("nothing for 5 seconds") }
	}
}
```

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

`spawn`, `wait`, `send`, `recv` and `close` are builtins; a program may still define functions with these names, and its own then win. Other programs are started with `start` and waited for with `wait_proc` (see above).

## Parallel loops

`parallel` before a `for` runs the turns on all processors. The turns read what is around the loop where it is, without a copy, and the loop ends when all of them have.

```
fn mandelbrot(wide, high int) []int {
	out := make([]int, wide * high)
	total := 0
	parallel for y in 0..high {
		for x in 0..wide {
			n := steps(x, y)
			out[y * wide + x] = n
			total += n
		}
	}
	println(total)
	return out
}
```

It goes over a range or a list: `parallel for i in lo..hi`, `parallel for x in xs`, `parallel for i, x in xs`. `parallel_map(xs, f)` gives `[f(xs[0]), f(xs[1]), ...]`.

- **What a turn may change:** its own variables and what it made itself; `out[i]`, where `i` counts the turns; `out[i * w + j]`, where `w` stays the same and `j` lies in `0..w` (another `j` stops the program).
- **What turns may put together:** `+=`, `-=`, `*=`, `x = min(x, v)`, `x = max(x, v)`, `ok = ok && v`, `ok = ok || v`, for an int, a float or a bool from outside. No turn can read that variable; it is there after the loop.
- Everything else is a compile error that names the value: assigning to another variable from outside, changing a list, a map or a struct that comes from outside, also in a function that the turn calls; printing, channels, threads, databases, writing files, random numbers. Collect at `out[i]`, and do the rest in a plain loop after it.
- A turn may call functions by name, and give them function literals. A function value that comes from a variable or a field cannot be followed, and is refused. So is `attempt` inside a turn: put it around the loop, which passes a runtime error on.
- `continue` ends a turn. `break`, `return x`, `?` and `fail` end the loop, and so does a runtime error, with its usual report. **The first turn that does, in their order, counts**, also when a later one was quicker: all turns before it are done in full, sums hold those and what that turn added before it, and errors and values of later turns are dropped. So `parallel for i, x in xs { if fits(x) { return i } }` finds the first that fits, as a plain `for` does. Turns after it may have run, and those that run already are waited for. A loop with `break` or `return` may not write to `out[i]`, and `return` cannot leave two parallel loops at once.
- **The result does not depend on the machine.** Turns are cut into at most 512 blocks by their number alone, and a sum of floats is added up inside the blocks, then block by block. So it can differ in the last digits from the sum of a plain `for`, but is the same with 1 or 64 processors.
- Short loops stay on one thread: the loop measures its turns. A loop inside a turn runs on the thread of the turn. So do all of them in WebAssembly and on microcontrollers, with the same results.
- When the list that a loop writes to is also read under another name, which only shows while the program runs, the loop runs on one thread, in order.
- Objects that turns leave at `out[i]` are made once more in the memory of the thread that has the loop. Numbers go there directly, so `out` as a list of numbers is the fastest. When a turn replaces an element (`xs[i] = ...`), the old one is freed after the loop, so both take memory until then. That goes for each value the element had on the way: build a text or list in a variable of the turn and store it once, not `xs[i] = ...` again and again.

## Lists are shared objects (0.9)

A list is one object for as long as it lives. `append(xs, v)`, `remove(xs, i)`, `push(buf, s)` and the sort functions change that object, and every variable, field or parameter holding it sees the change, including the caller of a function that received the list. `append(xs, v)` as a statement is the normal form; `xs = append(xs, v)` still works and `ys := append(xs, v)` makes `ys` the same list as `xs`. Use `xs[..]` to get an independent copy.

`for x in xs` visits the positions the list had when the loop began: elements appended during the loop are not visited, and the loop stops early if the list becomes shorter than the position reached. The function given to `sort` must not change the list.

## Numbers

The exact rules. `tests/numbers.lych` holds one test for each, and `tests/tools/difftest.py` compares random expressions and programs with a Python model of these rules.

**int** is a 64-bit signed whole number, from -9223372036854775808 to 9223372036854775807. The smallest one cannot be written in decimal digits: write the smallest one as `0x8000000000000000`. Hex literals fill the 64 bits, so `0xFFFFFFFFFFFFFFFF` is -1. Digits may be grouped with `_`.

| Operation | Result |
|---|---|
| `a + b` `a - b` `a * b` `-a` | exact, or the program stops with `integer overflow` |
| `a / b` | the quotient rounded toward zero: `-7 / 2` is -3. `b == 0` stops with `division by zero`; the smallest int divided by -1 stops with `integer overflow` |
| `a % b` | the remainder of that division, with the sign of `a`: `-7 % 2` is -1, `7 % -2` is 1. `a == a / b * b + a % b` always holds. The smallest int `% -1` is 0 |
| `a << n` | bits moved left, those that leave the 64 are lost: `1 << 63` is the smallest int. A count below 0 or above 63 stops with `shift count out of range` |
| `a >> n` | bits moved right, the sign kept: `-8 >> 1` is -4. Same limits on the count |
| `a & b` `a \| b` `a ^ b` | bit by bit on the 64 bits |
| `wrapping_add(a, b)` `wrapping_sub` `wrapping_mul` | the low 64 bits of the result, never stopping |
| `abs(a)` | stops with `integer overflow` for the smallest int |
| `byte(n)` | the low 8 bits: `byte(300)` is 44, `byte(-1)` is 255 |
| `parse_int(s)` | optional `-`, then decimal digits only; fails on anything else and on a number outside the range |

`mod(a, m)` in std/math is the remainder that takes the sign of `m` (what Python's `%` gives). A constant expression follows the same rules as one computed at run time: the compiler folds `2 + 3`, and leaves `9223372036854775807 + 1` to stop the program when it is reached.

The compiler removes an overflow check where it can prove the result fits (see [Integer overflow](#integer-overflow)), and for a left side that is never negative it divides by a power of two with one shift.

**float** is a 64-bit IEEE 754 number. `+ - * /` round to the nearest float; dividing by zero gives `inf`, `-inf` or `nan` and never stops the program. Comparisons with `nan` are false, except `!=`, which is true. A list, map, struct or enum with a `nan` inside equals no other one, but it does equal itself: `xs == xs`. `-0.0 == 0.0`.

| Operation | Result |
|---|---|
| int where a float is expected | converted, rounding to the nearest float above 2^53 |
| `int(x)` | the fraction dropped: `int(-2.7)` is -2. `nan` and values outside the int range stop with `integer overflow` |
| `floor(x)` `ceil(x)` | the whole number below or above, as an int; same stop |
| `round(x)` | the nearest whole number, a half going away from zero: `round(2.5)` is 3, `round(-2.5)` is -3 |
| `sqrt(x)` | correctly rounded; `nan` for a negative x |
| `str(x)`, `"${x}"`, `println(x)` | the shortest text that reads back as the same float: `0.1 + 0.2` prints `0.30000000000000004`. Always with a point: `3.0`. Plain decimals from 0.0001 up to 10^15, and an exponent outside that: `1.0e21`, `2.5e-7`. `inf`, `-inf`, `nan`, `-0.0` |
| `fmt(x, d)` | d decimals, from the exact value of x, a tie going away from zero: `fmt(0.125, 2)` is `0.13`, `fmt(2.5, 0)` is `3`, and `fmt(1.005, 2)` is `1.00` because the float nearest to 1.005 is below it. No minus sign on a result of zero |
| `parse_float(s)` | the float nearest to the text, ties to the even one. Accepts a sign, digits with an optional point, an exponent (`1e-9`, `2.5E+3`), `inf` and `nan`; no spaces, no `_`. A number too large gives `inf` |
| `min(a, b)` `max(a, b)` | by `<`; with a `nan` the result depends on the order of the arguments |

`json_encode` writes floats with the same shortest digits (in JavaScript's layout: `1e21`, `3` for 3.0) and `json_decode` reads them with the same correct rounding.

A float is not a map key, and neither is a struct with one in it. `==` on floats is exact: compare with a tolerance where rounding matters.

`random(n)` gives each int from 0 to n-1 with the same probability (0 for n <= 0), from xorshift64* started differently in each run and in each thread; `random_seed(s)` makes the sequence repeat; `random_float()` is in [0, 1). None of it is for secrets: use `random_bytes` of std/crypto.

An int value becomes a float automatically wherever a float is expected: in arithmetic and comparisons with a float, as an argument, in an assignment, in a return, inside a list literal where a list of floats is expected (`solve(a, [1, 2])`), beside a float in a list literal (`[1, 2.5]` is a `[]float`), and beside a float in a generic call (`max(1, x)`). A variable that holds a `[]int` does not change: `map(xs, x => float(x))`. Going from float to int is always explicit. Float constants are allowed: `const RATE = 0.25`. A list literal of small numbers is a `[]byte` where one is expected: `hex_encode([0, 255])`.

## Functions as values (0.6)

A function named without a call is a value. Its type is written `fn(int, str) bool`, with `!` before the result for a fallible function and nothing after the parentheses when it returns nothing.

```
fn apply(f fn(int) int, n int) int { return f(n) }
fn double(n int) int { return n * 2 }

apply(double, 21)                       // 42
var op fn(int) int = double             // in a variable
fs[0](5)   adder(3)(4)   t.ops[0].run(1, 2)   // a call of any value that is a function
handlers := [double, square]            // in a list
struct Route { path str, handler fn(str) str }
r.handler("x")                          // called through a field
table := make(map[str]fn(str) str)      // in a map
```

Function values compare with `==`: a named function is always the same value, and each evaluation of a capturing literal is a new one. Function literals are described above. Library and `extern` functions whose names start with `__`, and builtins such as `len`, cannot be used as values.

`sort(xs, before)` sorts any list in place and keeps the order of equal elements. `before` is a `fn(T, T) bool` that tells whether its first argument goes before the second.

## Library added in 0.5

Core, always available:

```
args() []str                  command line arguments, without the program name
read_line() ?str              one line of standard input, none at the end
read_all() str                all that is left of standard input
read_bytes(n int) []byte      the next n bytes of standard input, as a protocol with lengths needs; fewer only at its end
eprintln(a, b)                like println, to standard error
env(name str) ?str            environment variable
time_ms() int                 milliseconds since system start, for measuring; unix_ms() of std/time is the time of day
time_us() int                 microseconds on the same clock, for what takes less than a millisecond
unix_time() int               seconds since 1970-01-01 UTC
sleep(ms int)
random(n int) int             0 to n-1, not for cryptography
floor(x) ceil(x) round(x)     float to int
fmt(x float, decimals int) str
repeat(s str, n int) str      pad_left(s, width) str      pad_right(s, width) str      pad_left(s, width, "0") with another character
live_objects() int            heap objects alive now
```

`import "std/fs"` gained `append_file(path, data) !`, `move_file(from, to) !` (replaces a file that is there, also from another disk), `delete_dir(path) !` (an empty one), `make_dir(path) !bool` (with those above it; true when it was not there) and `list_dir(path) ![]str` (sorted names).

`import "std/http"`: `Request` gained `headers map[str]str` with lower-case names, and `http_json(conn, status, body)` sends a JSON body.

`import "std/json"`:

```
enum Json { JNull, JBool(bool), JNum(float), JStr(str), JList([]Json), JObj(map[str]Json) }
json_parse(text str) !Json    errors name the position
json_text(j Json) str         compact text
json_get(j Json, key str) ?Json
json_quote(s str) str         a string as a JSON literal
json_encode(v T) str    json_encode_some(v T) str    json_decode[T](text str) !T    form_decode[T](text str) !T    typed, see the first section
```

A program may define a function, a type or a constant with the same name as one of the library, in any of its files. Its own code then calls its version, and the library keeps using the original.

## Memory (0.4)

Memory is freed automatically when the last reference to a value goes away. Nothing is written for it. `live_objects()` returns the number of heap objects alive, for tests that check a piece of code frees what it allocates.

Values that refer to each other in a cycle are freed too, but not at once: a search goes through them in small steps when the heap grows, and `live_objects()` and the end of `lychee test` finish it first. The compiler decides from the types and the assignments of a program whether a cycle is possible at all. Where it is not, the program has no code for this. A cycle through a message that waits in a channel is not found.

## Changes in 0.3

This long form describes the canonical language. Since 0.3 the compiler also accepts these forms and treats them as the canonical one:

| Accepted | Meaning |
|---|---|
| `let x = 1`, `let mut x: int = 1`, `var x = 1`, `const x = 1` inside a function | `x := 1` |
| `fn f(a: int) -> int`, field `name: str` | `fn f(a int) int`, `name str` |
| `i64 u64 usize`, `f64 double`, `u8 char`, `string`, `boolean` | `int`, `float`, `byte`, `str`, `bool` |
| `x.f(a)` | `f(x, a)`; also `x.len()`, `xs.push(v)` (that of the list, unless the first parameter of your own `push` can be a list), `s.contains(t)`, `n.to_string()` |
| `for cond { }`, `for { }` | `while cond { }`, `while true { }` |
| `x++`, `x--` | `x += 1`, `x -= 1` |
| `a and b`, `not a`, `a or b` between booleans | `a && b`, `!a`, `a \|\| b` |
| `nil`, `null` | `none` |
| `"n=" + n` | `"n=${n}"` |
| `Shape.Circle(1.0)`, `Shape.Dot` | `Circle(1.0)`, `Dot` |
| `A, B { }` in a `match` | `A \| B { }` |
| `[]` | an empty list of the type the context expects |
| `return f()` where `f` is fallible | `return f()?` |
| `append(xs, v)`, `remove(xs, i)`, `push(buf, s)` as a whole statement | `xs = append(xs, v)` and so on |
| `println(a, b)` | values separated by spaces |
| a struct literal with fields left out | those fields are zero, empty or `none` (an enum, a function or a channel must be given, and a struct that has one) |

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
- Top level allows only: `fn`, `struct`, `enum`, `const`, `import`, `extern`, `test`. A `const` is a number, string, bool, `embed("file")` or a list of them, and a list may name other constants, wherever they stand: `const ALL = [FIRST, 2, 3]`. Empty lists in it have the type of the others, `const G = [[1], []]`; where all are empty it is written: `const G = [][]int{[], []}`. No global variables (the standard library has `global` declarations; each thread has its own copy of them).
- Declaration order does not matter. `import` adds the public names of another file; see [Files, imports and packages](#files-imports-and-packages).
- `name := value` declares a variable (type inferred). `name = value` assigns. `var name Type = value` declares with an explicit type. Also `+= -= *= /= %=`, and for bits `|= &= ^= <<= >>=`.
- No classes, macros, exceptions, null, pointers or inheritance. Functions are plain: write `f(x)`; `x.f()` is accepted and means the same.

## Types

| Type | Meaning | Literals |
|---|---|---|
| `int` | 64-bit signed integer; `+ - *` stop the program on overflow | `42` `-7` `0xFF` `1_000` `'a'` (byte value) |
| `float` | 64-bit floating point | `1.5` `2.0` `1e9` |
| `byte` | 0..255, converts to `int` automatically | `byte(n)` to convert from int |
| `bool` | | `true` `false` |
| `str` | immutable byte string (UTF-8 text) | `"text"`, may span lines |
| `[]T` | growable list | `[1, 2, 3]`, `[]`, `make([]T, n)` |
| `?T` | optional | `none` or a plain `T` value. For int, float, byte and bool the value is a small object of its own, so a long list of `?int` takes more memory than one of int |
| `map[K]V` | hash map, K is `str`, `int` or a [struct of plain fields](#structs-and-enums-as-keys), keeps insertion order | `{"a": 1}`, `make(map[str]int)` |
| `chan T` | channel between threads, carries copies of `T` values | `make(chan T)` |
| `Name` | struct, names start uppercase | `Name{field: value, ...}`; fields left out are zero, empty or `none`, an enum, a function or a channel must be given, and a struct that has one. `struct Look { rough float = 0.5 }`: [a value of its own](#fields-with-a-value-of-their-own) |
| `Name` | enum: one of several variants | `Red`, `Circle(1.5)` |

Names in a row may share the type behind the last of them, in the parameters of functions and function literals and in the fields of a struct: `fn area(w, h int, unit str) str`, `(a, b int) => a * b`, `struct Point { x, y int }`. `lychee fmt` writes the parameters of functions so. They stand on one line, so a name whose type was forgotten is an error at that name. A function type lists types only: `fn(int, int) int`.

### Fields with a value of their own

```
struct Look {
	rough float = 0.5
	mode Mode = Plain                          // an enum has no empty value: with this the field may be left out
	tags []str = ["new"]
	warn fn(str) = text => eprintln(text)
	seed int                                   // 0, as before
}

fn main() {
	println(Look{seed: 3}.rough)               // 0.5
	println(Look{rough: 0}.rough)              // 0.0: what is written counts
}
```

Behind `=` stands any expression with names of the file that has the struct: constants, functions, other structs. It is worked out each time that a literal leaves the field out, so every struct has a list of its own. It holds wherever the compiler fills in a field: `Stage{}` with a field `look Look`, `Look{...other}` for what `other` does not have, and `json_decode`, for which a field with a value may be missing in the text. Rows of a database do not ask for it. One value stands for one field, not for `x, y int`, and the fields of a generic struct and of an `extern struct` have none. A value that makes the same struct again, `struct Node { next ?Node = Node{} }`, itself or by way of other structs and functions, would never end and is an error (E022); `next ?Node` is `none`.

A field may be named like a keyword, as fields in the JSON of others are: `struct Rule { for str  in int }`, `Rule{for: "a", in: 1}`, `r.for`. Other names may not.

Structs, enums, lists, maps and strings are references: assigning or passing them does not copy, so a function can modify the caller's struct fields and list elements.

String escapes: `\n \t \r \0 \\ \" \$`. Character literals take the same escapes: `'\n'`, `'\\'`, `'\''`. Interpolation: `"x=${expr}"` accepts any value.

## Operators

Arithmetic `+ - * / %`, bitwise `& | ^ << >>`, comparison `== != < <= > >=`, logic `&& || !`. `+` also joins two `str`. `==` and `!=` compare any two values of the same type by content, structs, lists and maps too. `< <= > >=` work on int, float, byte and str (byte order). Division by zero, out-of-range indexes and int overflow stop the program with a message, the line number and the calls that led there; `wrapping_add`, `wrapping_sub` and `wrapping_mul` wrap around instead (see [Runtime errors](#runtime-errors-overflow-and-stopping-after-010)).

Floats support `+ - * /` and comparisons. An int next to a float becomes a float: `x * 2`, `x + n`. `/` on ints rounds toward zero and `%` takes the sign of its left side; [Numbers](#numbers) has every rule.

Indexing: `xs[i]`, `s[i]` (a byte). Assigning: `xs[i] = v`, `p.field = v`, `xs[i].field += 1`. Copies of a range: `xs[a..b]`, `s[a..]`, `s[..b]`.

`xs[a..b] = ys` puts the elements of a list in the place of as many others: `row[..4] = [1, 2, 3, 4]`, `cells[to..to + n] = cells[from..from + n]`. The length of `xs` stays the same, and another number of elements stops the program. Where the right side is a range itself, no list is made of it, and the two may overlap in one list: the elements arrive as they were before. For numbers, bytes and bools it is one copy of memory. A `[]byte` takes a text too: `buf[4..8] = "RIFF"`.

Operands, arguments, the fields of a struct literal and the elements of a list are evaluated from left to right, and each has its value before the next one is evaluated. A map literal evaluates all of its keys first, then all of its values. `&&`, `||` and `or` evaluate the right side only when it is needed. In `place = value`, the parts of the place come first, then the value.

## Control flow

```
if cond { } else if other { } else { }
while cond { }
while x := maybe { }                until the optional is none: while line := read_line() { }
for i in 0..n { }          // i from 0 to n-1
for x in list { }          // each element; for a str, each byte
for i, x in list { }       // index and element
break    continue    return value
```

Conditions must be `bool` (write `n != 0`, not `n`).

### Types of your own over a number or a text

```
type Cents int
type Meters float
type Email str

const FEE = Cents(250)

fn total(prices []Cents) Cents { return sum(prices) + FEE }
```

`type Name base` makes a type of its own over int, float, byte or str. A Cents is no int and no Meters: where one is expected, the other is an error (E012) that says how to convert. Nothing of this is left when the program runs; a Cents takes what an int takes.

- **In and out:** `Cents(n)` takes an int, and `int(c)`, `float(c)` and `str(c)` give what is in it. A literal needs no word: `var price Cents = 250`, `price + 5`, `Item{price: 250}`, `total([100, 250])`.
- **`+` and `-`** work on two of the same type and give that type, and so does `-c`. **Comparisons** work on two of the same type. On the other side there may be a literal.
- **`*`, `/` and `%`** work with a plain number of the base: `price * 3`, `3 * price`, `price / 2`. Two Cents multiplied are no Cents, so that is an error; for how often one goes into the other write `int(a) / int(b)`. There is no `%` over float.
- **Over byte and str** there is no arithmetic. `"to " + email` is a str, as with every other value. `len`, `[i]`, slices and the functions for text take `str(email)`.
- **Generics, lists and maps** keep the type: `max(a, b)`, `sum(prices)`, `sort_by(prices, c => c)`, `map[Email]Cents`. `fold` starts from `Cents(0)`. `sort_ints` and `sort_strs` want ints and strs: write `sort_by`.
- **Everything that prints or stores a value** sees the base: `"${c}"`, JSON, forms, rows of a database, templates, options of a program, messages to other threads, a library made with `build --lib`.
- **A JSON value** (`Dyn`) becomes one by its name only: `Cents(d.price)`. A map literal with values of two such types is a `Dyn`, as with other types: `{"id": o.id, "total": o.total}`. In a generic function that is called for several such types one literal has to be the same for all: where `{"a": a, "b": b}` would be a map for one call and a `Dyn` for another, it is an error, and `var m Dyn = {...}` says which.
- The base is one of those four and no other type: for a list or several values make a struct. There are no second names for a type.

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

Several variants share an arm with `|`: `Circle(w) | Rect(w, _) { println(w) }`. Each of them names the same values, of the same types, in any order; `Dot | Empty { }` names none.

`match` also works on an `int`, a `byte` and a `str`:

```
match word {
	"add" | "new" { add() }
	HELP { help() }            // const HELP = "help"
	else { println("what?") }
}
match b {
	'\n' | '\r' { line() }
	0 | 255 { }
	else { push(out, b) }
}
```

- An arm is a literal or a constant, also one of another file, `limits.TOP`. A variable, a range or a text with `${ }` is an error: compare those with `if`.
- `else` is a must, since no list of arms names every number or text; an empty `else { }` says that the rest is left alone. It is the rule of enums: a `match` always runs exactly one arm.
- The same value in two arms is an error, also when it is written in two ways (`'a'` and `97`, or a constant and its number).
- Texts are the same when their bytes are, as with `==`. The value after `match` is worked out once. The code is that of the chain of `if` and `else if` which says the same.
- At most 1,000 arms, and 1,000 values in one; more belong into a map.
- Not for `float`, `bool`, optionals and lists: use `if`, and `if v := maybe { match v { } }`.

`match` is a statement; use `return` inside the arms to produce a value. Enums may contain themselves: `enum Json { Num(int), List([]Json), Object(map[str]Json), Null }`. Enums compare with `==`: `if color == Red { }`.

## Maps

```
m := make(map[str]int)      // empty; also `m := {}` where the first use shows the types, see below
m = {"a": 1, "b": 2}        // with pairs; the types come from them, or from where the map goes
m["a"] = 1
n := m["a"]                    // stops the program if the key is missing
n := m["zz"] or 0              // default when missing
m["a"] = (m["a"] or 0) + 1     // counting
if has(m, "a") { }
delete(m, "a")
for k, v in m { }              // insertion order; keys only: for k in m { }
ks := keys(m)                  // []K
```

### Structs and enums as keys

```lychee
struct Cell {
	x int
	y int
}

fn main() {
	seen := {Cell{x: 0, y: 0}: 1}
	seen[Cell{x: 2, y: 1}] = 5
	seen[Cell{x: 2, y: 1}] += 1
	c := Cell{x: 2, y: 1}
	println(seen[c] or 0)          // 6
	c.x += 1
	println(has(seen, c))          // false: the map has a copy of the key
	for k, v in seen { println("${k.x} ${k.y} ${v}") }
}
```

- A key is an `int`, `str`, `bool`, `byte`, an enum without values, or a struct with fields of these types, also in structs inside of it, 16 in all at most. Anything else is an error (E014) that says which field it is: a float, a list, a map, an optional.
- Two keys are the same when their contents are, as with `==`.
- The map keeps the contents of the key, not the struct. Changing the struct afterwards does not move the entry, and what `for k in m` and `keys(m)` give are copies too.
- `m[Cell{x: 2, y: 1}]` makes no object: the numbers go to the search as they are. Counting into 99,300 cells took 15 ns a step, 83 ns with the text `"${x},${y}"` as the key, and 5 ns with one `int`.
- `sort_by(ks, k => [k.x, k.y])` puts the keys in order.
- `json_encode`, `json_decode` and std/wire refuse such a map: names in JSON are texts.

[examples/map_keys.lych](../examples/map_keys.lych) has a flood fill, a memo of two numbers and a count of pairs of words.

### An empty list or map without its type

```
out := []                      // []str: the first use shows it
for w in words { append(out, w) }
count := {}                    // map[str]int
count["a"] = 1
```

A variable that begins as `[]` or `{}` gets its type from its first use in the text of the function: `append(xs, v)`, `append(xs, ys...)`, `push(buf, "abc")` and `append(buf, 'a')` (both make a `[]byte`: for a list of texts write `append(xs, "abc")`), `contains(xs, v)`, `m[k] = v`, `xs = other`, an argument, a field or a `return` that wants a list or map. `m[k] or 0` shows the type of a map as well, where a number, a text, `true` or `false` stands after `or`: `count[w] = (count[w] or 0) + 1` counts, and a sum of floats begins with `or 0.0`. `len(xs)`, `has(m, k)` and `delete(m, k)` may come before it, as in `if has(seen, x) { continue }` with `seen[x] = true` below. From there on the type is fixed, as if it had been written: `append(xs, 1)` makes a `[]int`, which takes no 1.5 later. A map takes the type of the value as it is used there: after `o := {}`, `o["k"] = m["b"]` makes a `map[str]str` from a `map[str]str` in `m`, and as everywhere a missing key in `m` stops the program; `m["b"] or ""` does not.

Where the first use shows none, the compiler says so (E018) and the type is written: `make([]T, 0)`, `make(map[str]T)`. That is so for a first use that reads (`if v := m[k]`, `for x in xs`, `xs[0]`), for a function literal that uses the variable before anything else does, and for `append(xs, [])`.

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
f() catch { }                  // without the message; `lychee fmt` writes `catch _ { }`
v := f() or continue           // also break, return, return x and fail "message": leave when there is no value
v := f() or g() or 0           // the first that has a value
```

`return f()` in a fallible function passes the error of `f` up without needing `?`.

`error_of(f())` is the error text as a `?str`, or `none` when the call succeeds; tests use it: `assert error_of(find("x")) == "no x"`.

**What must happen at the end** stands where it was begun:

```
fn copy(from, to str) !int {
	h := open(from)?
	defer close(h)                     // at the end of the block, however it is left
	tmp := create(to)?
	errdefer remove_file(tmp)          // only when an error leaves the block
	defer {
		flush(tmp) catch e { println(e) }
		close(tmp)
	}
	return send_all(h, tmp)?
}
```

- A `defer` takes a call or a block. It runs when the block around it ends, not the function as in Go: at its `}`, by `return`, `break` or `continue`, and by `?` or `fail`. In a loop it runs in every turn. `errdefer` runs only for `?` and `fail`. One that was not reached does not run.
- The last one written runs first. The result is computed before they run.
- Variables in it have the value that they have at the end; so that this is no other than the one at the `defer`, they cannot be assigned to after it. A field of a struct is read at the end.
- An error in it cannot leave it: a call that can fail needs a `catch` or an `or`. Neither can `return`, `break`, `continue` and `fail`.
- **After a runtime error it does not run**, not even when `attempt` or a server goes on, and neither after `exit`: Go would run it, so what it was to close or unlock stays as it is.
- In `main` it runs before the message about the error is printed. In the turns of a `parallel for` it is not allowed; a function that the turn calls can have one.

`fn main()` or `fn main() !` is the entry point. An error leaving `main` prints `error: message` and exits with code 1.

## Optionals

A `?T` holds a `T` or `none`. Use it with:

```
if v := maybe { use(v) } else { }     // v is the plain T inside the block
if v := m[k] { use(v) }               // the value of a key that is there; one look into the map
show(m[k])                            // for a parameter ?T, as for a return, field, element or variable of type ?T: none without the key (up to 0.38 a missing key stopped the program there)
v := maybe or default_value
line := read_line() or break          // also continue, return, return x and fail "message"; the same for m[k]
if maybe == none { }
var cur ?Node = none
```

## Builtins and core library (always available)

```
print(x) println(x)                 any value; structs, enums, lists and maps print in literal form
len(x)                              str, list or map
append(xs, v)                       adds v at the end, in place; xs = append(xs, v) works too
append(xs, ys...)                   adds every item of the list ys; append(xs[..], ys...) is a new list of both
remove(xs, i)                       removes the item at index i, in place
pop(xs) T                           removes the last item and gives it; an empty list stops the program
clear(xs)   clear(m)                empties a list or a map in place, which keeps its memory for what comes next
make([]T, n) []T                    n items set to 0 / false / none; for str, list or struct items only n = 0
make([]T, n, v) []T                 n times v, which is no list, map or struct: that would be the same one in every place
str(x) str                          text form of any value ([]byte becomes its text)
int(x) int   byte(x) byte   float(x) float      conversions
sqrt(x float) float   parse_float(s str) !float
floor(x float) int   ceil(x float) int   round(x float) int     round: a half goes away from zero
fmt(x float, decimals int) str      fixed decimals: fmt(3.14159, 2) is "3.14"
random(n int) int                   0 to n-1, each as likely     random_float() float in [0, 1)     random_seed(n int)
call or none                        an optional: `if n := parse_int(s) or none { }`; `m[k] or none` too, and a ?T stays as it is
error_of(call) ?str                 the message of the error of a call, or none
has(m, key) bool   delete(m, key)   keys(m) []K     maps
bytes(s str) []byte                 mutable copy of a string
chr(b int) str                      one-byte string; std/encoding has from_code_points([233]) for "é", and code_points(s)
push(buf []byte, s str) []byte      append text to a byte buffer: buf = push(buf, s)
parse_int(s str) !int
find(s str, sub str) int            index or -1
find_from(s str, sub str, start int) int     find_last(s str, sub str) int    the last one, or -1
starts_with(s str, p str) bool      ends_with(s str, p str) bool
split(s str, sep str) []str         join(xs []str, sep str) str
lines(s str) []str                  the lines of a text without \n or \r\n; a final line ending adds no empty line
trim(s str) str   trim_start(s str) str   trim_end(s str) str   lower(s str) str   upper(s str) str
is_digits(s str) bool               one or more characters, all of them digits
is_utf8(s str) bool                 whether its bytes are UTF-8, which those of a file or a program may not be
is_digit(c byte) bool   is_letter(c byte) bool (ASCII)   is_space(c byte) bool
replace(s str, old str, new str) str
min(a, b)   max(a, b)   abs(a)          two ints or two floats (min and max: also two texts)
min_of(xs) max_of(xs)               smallest and largest element of a list of ints, floats or texts; the list must not be empty
sort_ints(xs []int)   sort_strs(xs []str)      sort in place, ascending
sort(xs, (a, b) => a.n < b.n)       stable, in place     sort_by(xs, x => x.n)     stable, by an int, float, bool or str key, or a list: x => [x.a, x.b]
reverse(xs)   swap(xs, i, j)        in place
bisect(sorted, v) int               in a sorted list, the first position whose element is not smaller than v
exit(code int)   flush()
spawn(f, a, b) int   wait(t)   send(c, value)   recv(c) !T   recv(c, ms) !T   select(a, b, ms) int   close(c)   cpus() int     threads, see above
```

Building long text: collect into `buf := make([]byte, 0)` with `push`, finish with `str(buf)`.

## Modules

`import "std/fs"`:

```
read_file(path str) !str      write_file(path str, data str) !
file_exists(path str) bool    also true for one that cannot be read    delete_file(path str) !
is_dir(path str) bool         false for a link to a directory     delete_dir(path str) !   an empty one
make_dir(path str) !bool      with those above it; true when it made this one, false when it was there, also as a link
copy_file(from str, to str) !      over one that is there, with the permissions of the old one when it is new
copy_dir(from str, to str) !       all that is in it, into a directory that is made when missing; links stay links
files_below(dir str) ![]str        the files in it and below, sorted, as paths from it with `/`; links to directories are not followed
                                   on Windows a path with a name that ends in a dot or a space opens only when dir is `\\?\C:\dir`
delete_tree(path str) !       a directory with all that is in it; links in it go, what they lead to stays; no error when
                              there is none; refuses a root, "", `.`, `..` and a link
make_temp_dir() !str          a new directory for this user alone, in TMPDIR or /tmp, on Windows in TEMP
path_join(a str, b str) str   a/b; an absolute b stands alone        path_normalize(path str) str   without `.`, `..`, `//`
path_parent(path str) str     "." for a plain name      path_name(path str) str      path_ext(path str) str   ".gz"
full_path(path str) !str      with links and `..` resolved; the path_ functions look at the text alone
current_dir() !str            where the program was started; path_join(current_dir()?, p) for a p that is not there yet
chmod(path str, mode int) !   permission bits, 493 is rwxr-xr-x; on Windows only the owner's write bit (128) counts
file_size(path str) !int      in bytes     file_time(path str) !int    of the last change, in ms since 1970
read_dir(path str) ![]DirEntry         what list_dir names, each with its kind (as path_kind), size and time: `for e in read_dir(p)? { println(e.name, e.size) }`;
                              one question to Windows, where file_time for each name takes a hundred times as long; on Linux
                              all are `other` with size 0 where the directory may be listed but not entered
replace_file(path str, data str) !     readers find the old contents or the new, never a part, also after a power cut; the new file has the
                              permissions of the old, on Windows also its attributes and the time it was made. Who opens the file on
                              Windows in the very moment of the change may be told that there is none (os error 2): ask again before
                              taking it as missing
create_file(path str, data str) !bool  makes a file for this user alone, whole or not at all; false when something was there, which stays: for
                              keys and all that must be made once, also with several programs at once
path_kind(path str) str       "file", "dir", "link", "other" (a pipe, a device), "" for nothing       file_mode(path str) !int    as in chmod
lock_file(path str, ms int) !int      for this program alone; fails when another has it for longer than ms     unlock_file(lock int)
last_error() str              why the call that just failed did, in the system's words: "Permission denied (os error 13)"
print_err(text str)           to standard error, as it is, without a line break
```

`import "std/http"` (blocking server, one request per connection; the client is described above, the parallel server below):

```
struct Request { method str, path str, query str, body str }    path has no query string; query is the text after '?'
http_listen(port int) !int                      server handle
http_accept(server int) !int                    connection handle
http_read(conn int) !Request                    on failure the connection is already closed
http_send(conn int, status int, content_type str, body str)    sends and closes
http_redirect(conn int, url str)                303 redirect, closes
http_close(conn int)                            closes without answering; every wait for data on a connection ends after 30 s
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

`import "std/db"` (an embedded database in one file, crash safe; details in docs/modules/db.md):

```
db_open(path str) !Db                  creates the file when missing; the log is path-wal; one program at a time, any thread of it
db_close(db Db)                        writes everything, removes the log
db_compact(db Db) !                    gives the space of deleted data back at once; it also happens by itself when most of the file is free
db_check(db Db) []str                  reads the whole file and says what is wrong in it; [] when it is sound
db_put(db Db, key str, value str) !    keys up to 999 bytes, values of any length; any bytes
db_get(db Db, key str) ?str
db_delete(db Db, key str) !bool        false when absent
db_scan(db Db, from str, to str, limit int) []DbItem     from <= key < to in byte order; to "" is no end; limit 0 is all
db_prefix(db Db, prefix str, limit int) []DbItem        struct DbItem { key str, value str }
db_begin(db Db)    db_commit(db Db) !    db_rollback(db Db)     group changes; they nest, the outer commit writes
db_transaction(db, () => { ... return x }) !T     the same as one call: rolls back when a step fails
db_snapshot(db, () => { ... return x }) !T        threads share one Db (spawn copies it); all reads in here see one state

db_fields(pairs []str) map[str]str                  db_fields(["title", t, "user", u])
db_insert(db Db, table str, row T) !int   row: map[str]str or a struct; returns the new id (1, 2, 3...) and sets row["id"]
db_row(db Db, table str, id int) ?map[str]str
db_update(db Db, table str, id int, changes T) !bool    map or struct; false when there is no such row
db_select_as[T](db Db, q Query) ![]T    db_row_as[T](db Db, table str, id int) !?T    rows as structs
db_remove(db Db, table str, id int) !bool
db_index(db Db, table str, field str) !             call at start for the fields that queries test
db_select(db Db, q Query) []map[str]str
db_count(db Db, q Query) int
db_remove_rows(db Db, q Query) !int
db_json(rows []map[str]str) str                     JSON array of objects, every value a JSON string

struct Query { table str, where str, eq ?str, min ?str, max ?str, prefix ?str, order str, desc bool, limit int, offset int, also ?Query, join str, on str, to str, group str, sum str }
```

A row is a `map[str]str` and always has an `"id"`. Tables need no declaration. A `Query` tests the field `where` against the given `eq`, `min` and `max` (both included) and `prefix`; with `where` empty every row passes. Rows come sorted by `order` (the id when empty), largest first with `desc`, then `offset` rows are skipped and at most `limit` returned (0: all). Values written as `str(n)` compare as numbers and before other text; other text compares by bytes. `where` on `"id"` or on a field with `db_index` reads only the matching rows. `also` is one more condition. `join: "users", on: "user"` adds to each row the row of `users` with the id in `user`, its fields named `users_name`, usable in the whole query; `join: "posts", to: "user"` goes the other way. `group: "user", sum: "total"` gives one row for each value, with `"count"` and `"sum"`; `sum` alone, one row for all. Each change outside `db_begin`/`db_commit` waits for the disk, so put many changes in one transaction. A damaged page is a runtime error, like an index out of range, and closes the database.

```
db := db_open("blog.db")?
db_index(db, "posts", "author")?
id := db_insert(db, "posts", db_fields(["title", "Hello", "author", "ann"]))?
latest := db_select(db, Query{table: "posts", desc: true, limit: 10})
mine := db_select(db, Query{table: "posts", where: "author", eq: "ann"})
db_update(db, "posts", id, db_fields(["title", "Hello again"]))?
http_json(conn, 200, db_json(latest))
```

`import "std/http"` also has a parallel server:

```
struct Response { status int, body str, type str, headers map[str]str }    the same struct as the client's; status defaults to 200, type to "text/plain"
http_serve(port int, handler fn(Request) !Response) !
http_serve(port int, handler fn(Request, T) !Response, state T) !
http_open(host str, port int) !int       opens a server on an address; the number goes in the place of the port
http_port_of(server int) int             the port it listens on; 0 once it has ended
http_shutdown(server int)                ends this server alone, from any thread
http_pieces(type str, c chan str) Response    an answer whose body is what comes over c, until c closes
http_gone(req Request) chan int          closes when the client has left, or has its whole answer
```

`http_serve` returns after a request to stop ([Stopping](#stopping)) and fails when the port cannot be opened. It runs one worker thread per processor (on Windows four, and more as connections come), answers every request with the handler and keeps connections open (HTTP/1.1 keep-alive, several requests per connection, also sent back to back). The handler runs on many threads at once and shares nothing with them. With a third argument, each worker gets its own copy of `state` as the handler's second argument (a copy may end with its worker after a second of rest: keep caches in it only for speed, counters in a thread, a database or shared memory, and open files and connections outside of it, since nobody closes them); channels inside it are shared, which is how handlers reach a thread that holds shared data. Extra response headers go in `headers`.

```
fn handle(req Request) !Response {
	if req.path == "/" { return Response{status: 200, type: "text/html", body: "<h1>hi</h1>"} }
	return Response{status: 404, body: "not found"}
}

fn main() ! {
	http_serve(8080, handle)?
}
```

**A server on one address, and several in a program.** `http_serve(8080, ...)` listens on every network that the machine is in, unless `LYCHEE_HOST` is set. For programs of this machine alone, open the server first:

```
local := http_open("127.0.0.1", 0)?              // port 0: a free one
println("http://127.0.0.1:${http_port_of(local)}")
spawn(serve_local, local)                        // calls http_serve(local, handle, state) or web_serve(local, ...)
http_serve(http_open("", 8080)?, public)?        // "" or "0.0.0.0": every network
...
http_shutdown(local)                             // in any thread, or in a handler
```

- Clients can connect from `http_open` on, and wait until `http_serve` runs. It fails when another server has the port.
- `http_shutdown` takes no more connections, lets the requests that have arrived and those under way end (10 seconds at most), gives a new connection about a second for its whole first request, TLS handshake included, closes WebSockets, and `http_serve` returns; the other servers go on. Its port, threads and memory are given back. Ctrl+C ends all of them.
- `http_tls` and `http_to_https` count for the servers opened after them, so a local one opened before them speaks plain http.
- `http_max_body`, `http_max_conns` and `web_limit` count for all servers of the program. What else differs is in the handlers.
- The address is an IPv4 address of this machine, or `localhost`.

**Answers bit by bit, and clients that leave.** For events in a page, the words of a model as they come, a long export:

```
fn work(c chan str, gone chan int) {
	for i in 1..11 {
		if select(gone, 1000) == 0 { break }     // a second for each step, or the client has left
		send(c, "data: step ${i}\n\n")
	}
	close(c)
}

fn handle(req Request) !Response {
	c := make(chan str, 100)
	spawn(work, c, http_gone(req))
	return http_pieces("text/event-stream", c)   // in the page: new EventSource("/events").onmessage
}
```

- Each piece goes out as soon as it is there, those that wait together in one go. Send from another thread and close the channel at the end, also after an error. An answer takes no worker while it lasts, but a thread of its own, and its connection closes after it.
- When the client leaves or takes nothing for 30 seconds, when the server ends, and when the handler fails after `http_pieces`, `send` drops what it gets from then on, so it never waits for ever. To stop the work then, look at `http_gone(req)`. When nobody holds the channel any more without having closed it, the connection ends without the mark of a whole answer, so a client can tell.
- `http_gone` is for handlers that wait or compute for long too: `if select(result, gone) == 1 { fail "the client has left" }`. Call it in the thread of the handler; the channel may go to any other. It closes within about half a second, and in any case when the answer is out. A client that closes only its sending side counts as gone. On Windows, one that sends its next request ahead and then leaves is not noticed before the answer is sent.
- The other side of it is `http_stream`, which reads such an answer.

Port 0 asks the system for a free port, which is what a test wants. `http_port() !int` returns it once the server accepts connections, and forgets it, so each server is reported once; it waits 10 seconds at most and fails if no server was started on port 0 or none could open a port. The server runs on a thread of its own, and the test asks for its port before it starts the next server. It works the same with `web_serve`, with a state and with `ws_accept`:

```
fn serve() { http_serve(0, handle) catch e { println(e) } }

test "hello" {
	spawn(serve)
	r := http_get("http://127.0.0.1:${http_port()?}/hello")?
	assert r.status == 200
}
```

With `LYCHEE_HOST` set, port 0 listens on that address only, like any port. A program that runs the server as a separate process has it write `http_port()` to a file for the test, from a thread started before `http_serve` (see `tests/http_serve.lych`).

On Linux each worker has its own listening socket (SO_REUSEPORT) and serves all its connections from one epoll loop, and a handler that takes long (a database, a model, a slow computation) holds up none of the others: when it has not returned after 5 to 10 ms, another thread takes over the loop, with a copy of the state of its own, and the first thread ends the request. Up to 512 more threads are made for that, one for each request that waits; beyond them a slow handler delays its worker. On Windows each worker serves one connection at a time, and a new worker starts when all are busy.

The request body may be up to 16 MB, the request head up to 64 KB with at most 100 header lines; `http_max_body(path, bytes)` allows larger bodies below a path. `http_serve` answers a larger request with 413 or 431, one with `Transfer-Encoding` with 411 and one with two different `Content-Length` headers with 400, and closes the connection; [web.md](modules/web.md#limits-of-the-server) has every limit. A connection that sends nothing for 30 seconds is closed, and so is one that takes nothing of the answer for 30 seconds. Header values of a `Response` cannot break the answer: a value with line breaks becomes several header lines with the same name (several `Set-Cookie`), CR and NUL are dropped. A HEAD request gets the headers without the body.

### C libraries

`extern "kernel32.dll" fn Sleep(ms int)` declares a function of a C library: a DLL on Windows, a shared library on Linux, a `.dylib` on macOS. A program names each where it runs on more than one, and a second text is the name of the function in C when the program calls it otherwise:

```
extern "winsqlite3.dll|libsqlite3.so.0" "sqlite3_libversion" fn sqlite_version() int
extern "msvcrt.dll|libm.so.6" "pow" fn c_pow(x float, y float) float
```

- **Parameters** are `int`, `i32` (an int of C, which matters only on macOS from the ninth parameter on), `float` (a double of C), `f32` (a float of C; a `float` in the program), `ptr` and functions, see below. A `ptr` takes a str or a list and passes the address of its data, or an `int`. For a function that writes there, make the list first, `buf := make([]byte, 260)`: a text that stands in the program cannot be written. Every str has a zero byte behind it.
- **The result** is `int`, `i32` (an int of C, with its sign), `float`, `f32`, `bool` (of C, one byte, on Linux) or nothing. A pointer is an `int`; `memcpy` with a `ptr` and an `int` copies what is there into a list.
- **Functions with `...`**, such as `snprintf`, are declared with the parameters that the call has, once for each kind of call.
- **A structure** is an `extern struct`, see below; one that C takes as a value of its own, not by its address, cannot be passed.
- **Several functions of one library** stand in a block that names it once: `extern "kernel32.dll" { fn GetTickCount64() int  "Sleep" fn pause(ms int) }`, each on its line.
- Give texts to functions of Windows whose names end in `W` as UTF-16 with two zero bytes at the end; those in `A` read UTF-8 only while the program keeps the manifest that the compiler writes.
- **Where a library is looked for.** Beside the program, then where the system looks. On Linux a name with a `/` is a path. All libraries that the program reaches are opened before `main`; when one, or a function in it, is missing, the program says which and ends with code 127.
- **On macOS** (`libz.1.dylib`, `libSystem.B.dylib` for the C library) functions of the program can be called back like elsewhere, one with `...` is declared otherwise, and the system itself reports a library that is missing: [MACOS.md](MACOS.md).
- **On Linux** such a program is no longer a file that stands alone: it runs with the C library of the system, glibc or musl, whichever it finds, and its threads are threads of that library. Programs without `extern` stay as they are. The interpreter and `--record` cannot do it.

**Structures and `out`.** An `extern struct` has its fields where C has them, gaps included. An `out` parameter is one that the function only writes:

```
extern struct SYSTEMTIME { year, month, weekday, day, hour, minute, second, ms u16 }
extern struct ENTRY {
	size u32
	usage u32
	id u32
	heap int
	module, threads, parent u32
	priority i32
	flags u32
	name [260]wchar
}

extern "kernel32.dll" {
	fn GetLocalTime(out now SYSTEMTIME)
	fn CreatePipe(out read int, out write int, security ptr, size int) i32
	fn CreateToolhelp32Snapshot(flags, id int) int
	fn Process32FirstW(snapshot int, entry ENTRY) i32
}

fn main() {
	println(GetLocalTime().year)
	p := CreatePipe(0, 0)
	println(p.result, p.read, p.write)
	e := ENTRY{size: size_of[ENTRY]()}
	if Process32FirstW(CreateToolhelp32Snapshot(2, 0), e) != 0 { println(e.name) }
}
```

- **Fields** are `u8 i8 u16 i16 u32 i32 int bool f32 float`, in the program an `int`, `bool` or `float`. `int` has 64 bits and is also what holds an address; C's `long` has 32 bits on Windows and 64 on Linux. `bool` is the one byte of C's `bool`, also as a result; the `BOOL` of Windows is an `i32`. `[8]u32` is an array, a `[]int` in the program, and `[16]u8` a `[]byte`. `[260]wchar` (UTF-16, as Windows has it) and `[64]char` are a str, up to its zero, or all of it where a text fills the field, like the tag `RIFF`. The name of another `extern struct` stands for all its fields.
- In the program it is a struct like any other. A number that does not fit into its field, a list or a text too long for it end the call with a trap; a shorter one is filled up with zeros. After a call or a read, arrays have their full length.
- **As a parameter**, `entry ENTRY` gives C the address of a copy, and after the call the struct has what C left there. `?ENTRY` takes `none` for a null pointer, `[]ENTRY` passes one behind the other. A struct has one address also when it stands in the call twice, by itself and inside of another one, so `IntersectRect(r, r, s)` does what it does in C; the same struct twice in a list is a trap, and so is one that two lists of the call share. A struct inside of another one is a new one after the call. C must not keep the address: for what it reads after the call, use memory that the library gave, or a `[]byte` that lives long enough.
- **`out n T`**, with a number, `bool`, `float` or an `extern struct`, is not given in the call, but comes back from it: a function with a result, or with several `out`, gives a struct with `result` and the names of the parameters; one with a single `out` and no result gives the value itself. It starts as zero, so where C wants to find a size in it, use a plain parameter.
- `size_of[ENTRY]()` is the size in bytes, `struct_at[ENTRY](address)` reads one from an address that C gave, `struct_put(address, e)` writes one there. Both believe the address.
- Not for these: structures packed without gaps, unions and fields of single bits. They stay a `[]byte` with the fields at their places. In a function that also takes a function (below), structures are `ptr` too.

**Functions that the system calls.** A parameter may also be a function, for `EnumWindows`, a window procedure, a timer:

```
extern "msvcrt.dll" "qsort" fn qsort(p ptr, n int, size int, f fn(int, int) int)
extern "kernel32.dll" "RtlMoveMemory" fn copy_from(to ptr, from int, n int)

fn number_at(p int) int {
	b := [0]
	copy_from(b, p, 8)
	return b[0]
}

fn by_value(a, b int) int { return number_at(a) - number_at(b) }

fn main() {
	xs := [5, 3, 9]
	qsort(xs, len(xs), 8, by_value)
	println(xs)
}
```

- It takes any number of `int` and `float` and returns `int`, `float`, `bool` or nothing (E014). Where C has a `float` of 32 bits, the declaration says so, `extern "x.dll" fn each(f fn(f32, int) f32)`; the function itself has `float`. A pointer arrives as its address. Of an argument that has 32 bits in C only those are certain: `x & 0xFFFFFFFF`, and for one with a sign `((x & 0xFFFFFFFF) ^ 0x80000000) - 0x80000000`.
- In the call stands the name of the function, or a literal that captures nothing. A variable, a parameter or a field that holds a function is an error (E012), since it may hold a literal with captured values, which the system cannot call.
- It may do what any function may: make objects, send to channels, call the system again, which may call it again. What it needs beyond its numbers comes from the system (`SetWindowLongPtrW` keeps a number for a window), or from another thread over a channel.
- **It runs on the thread that called the system**, inside that call. On a thread that the system made (timer queues, `CreateThread`, `pthread_create`, handlers for the console) it cannot run: the program ends with exit code 2 and says so. Start the thread with `spawn`, and call from there what calls back.
- **A runtime error inside ends the program**, with its trace, also below the handler of a server: going back over the frames of the system would leave its locks held. The trace ends where the system begins.
- **A fault inside a library** ends the program with exit code 2: what was read or written at which address, in which file, and the trace of the calls that led there. A DLL that looks after the fault itself is left to do so. Some ends leave no time for a word, such as a damaged heap (0xC0000374) or `__fastfail` (0xC0000409).
- For a structure that holds the address of a function (`WNDCLASSEXW`, a table of COM), get it as a number: `EncodePointer` and `DecodePointer` of kernel32.dll, one after the other, give back what they get.

```
extern "kernel32.dll" "EncodePointer" fn encoded(f fn(int, int, int, int) int) int
extern "kernel32.dll" "DecodePointer" fn decoded(p int) int
address := decoded(encoded(window_proc))        // lpfnWndProc
```

### Libraries for other languages

`lychee build --lib fruit.lych` writes a library that C, Python and others load: `fruit.dll` on Windows, `libfruit.so` with `--target linux` or `--target linux-arm64`, `libfruit.dylib` with `--target macos-arm64` ([MACOS.md](MACOS.md) says how a program finds it), or the name given with `-o`. Beside it stand `fruit.h` for C and `fruit_ctypes.py`, a module for Python that needs nothing else.

```
// fruit.lych
import "std/json"

struct Item { name str  price float }

fn total(items str) !float {
	sum := 0.0
	for x in json_decode[[]Item](items)? { sum += x.price }
	return sum
}

fn label(name str, n int) str { return "${_nice(name)}: ${n}" }

fn _nice(s str) str { return upper(trim(s)) }
```

```python
import fruit_ctypes as fruit
print(fruit.label(" fig ", 3))        # FIG: 3
fruit.total("[{}]")                   # raises fruit_ctypes.Error
```

```c
#include "fruit.h"                    /* cc main.c -L. -lfruit */
char *s = label(" fig ", 3);
if (s) puts(s); else fprintf(stderr, "%s\n", fruit_error());
fruit_free(s);
```

- **What is given:** every public function of that file. There is no word for it in the language: a name with `_` in front stays inside already, and so does all that the file imports. `main` and tests are left out. For a program whose public functions are not for others, write a file with those that are, which imports it.
- **Types:** `int` (`int64_t`), `float` (`double`), `bool`, `str` and `?str` (`char *`, UTF-8 with a zero at the end; NULL is `none`), `[]byte`, `[]int` and `[]float` (an address and a length), structs whose fields are `int`, `float`, `bool`, `str` or `?str` (a struct of C with the same name, by its address), and lists of those structs. Others are an error (E014), and so are generic functions; pass them as JSON. A function cannot have a name that C uses (E015).
- **Lists of numbers go in without a copy:** the function works in the memory of the caller, who sees what it changes there, so a function can fill or change an array that it is given. After an `append` that needs room the list is the function's own, and changes no longer show. A thread that it starts gets a copy, as always. Memory that cannot be written is fine as long as the function only reads. Two arrays may overlap: each step then reads what the steps before it wrote, also in loops that use vectors, and a `parallel for` in that call runs on one thread.
- **In Python** an `array.array` or NumPy array of 64-bit numbers without gaps goes in like that. Anything else, a list or an array of `float32`, is copied, and changes do not come back. Results are `array.array`, which `numpy.asarray` takes without a copy. A struct becomes a dataclass.
- **Who frees:** what goes in stays with the caller, and the library copies all but lists of numbers. What comes out as an address belongs to the caller, who gives it back with `fruit_free`, on any thread, a list of structs with its texts at once. The Python module does that itself.
- **Errors:** after `fail`, a failed check, an overflow or a stack that is full, the function returns 0, NULL, false or not a number, and `fruit_error()` has the text, until the next call on that thread. It is NULL when the call went well, so ask it wherever 0 is a result too. The host goes on. `exit` is such an error as well. Only memory that runs out ends the process. As with [`attempt`](#errors-that-the-program-survives), what a function held when a check failed is not freed before the thread ends; after `fail` it is.
- **Threads:** any thread of the host may call, several at once. Each has global state and a heap of its own, made at its first call and gone with the thread: about a microsecond for a call, some 100 for the first. A thread that the library starts with `spawn` and that fails writes to standard error, and the next function that ends reports it, whichever thread that is on.
- **`parallel for`** works as in a program, also from several threads of the host at once. The threads that help stay asleep between calls. In the child of a `fork` new ones are started.
- **Start and end:** nothing to call. The library stays in memory until the process ends, also after `dlclose` or `FreeLibrary`. What it prints is written when the function ends. `args()` is empty on Linux and has those of the host on Windows.
- **Callbacks:** the library may call C with functions that C calls back, on any thread. After an error in one C gets 0, and the function of the library reports the error at its end; on a thread that is in no function of the library, it is like the error of a thread that the library started.
- **A stack that is full** is caught where the library's own code finds it, not inside a C function that the library calls. On Linux and macOS that needs the handler for `SIGSEGV` that the library installs at its first call: a host that installs one of its own later (`faulthandler.enable()` in Python) takes its place, and then the process ends. Install it first; the library passes on what is not its own.
- **A program in Lychee** loads it like any C library: `extern "fruit.dll|libfruit.so" fn label(name ptr, n int) int`. For parts of one program use `import`.
- For Visual C++, which wants an import library, use `LoadLibrary` and `GetProcAddress`, or make one from the names in the header; gcc for Windows links the DLL itself.

## Files, imports and packages

`import "other.lych"` loads a file; the path is relative to the importing file. A file is loaded once however many files import it.

**A file for one system.** Beside `page.lych` may stand `page.windows.lych`, `page.linux.lych`, `page.macos.lych` or `page.wasm.lych`. `import "page.lych"` then reads the one for the system that the program is built for, and `page.lych` for all others; the importing file does not change. `linux` and `macos` hold for every processor, and `page.linux-arm64.lych` or `page.macos-arm64.lych` goes before them. The same is true for the files of a package. Each of them must have the names that the program uses; `lychee check --target wasm main.lych` looks at the program as another system gets it. `page.windows.lych` may import `page.lych` itself, for what all systems share; in a package both then belong to the package. The file that was named on the command line is always read itself, also when its name is for another system. A directory `page/` goes before `page.windows.lych` when there is no `page.lych`. A file of a package that has `main` is no part of it, and neither is then the one that it stands in for. `lychee test DIR` leaves out tests for other systems, such as `a_test.linux.lych` on Windows. `page.lych` may be missing when every system that is built for has its own.

What a file sees:

- Its own names, private ones included.
- The public names of the files it imports, and the public names those files import in turn without `as`. A library split into several files therefore shows all of them through its main file.
- Every name of the standard library, in every file.

Private names: a function, struct, enum or const whose name starts with `_` is seen only in its own file (`fn _clean(s str) str`, `struct _Cursor { }`). Variants of a private enum are private too. Two files may each have their own `_clean`. Using one from another file gives E052 with the file that has it. `__` stays reserved for the standard library (E050).

Aliases: `import "csv.lych" as csv` makes the public names of csv.lych available only as `csv.name`:

```
import "lib/csv.lych" as csv

fn total(r csv.Row) int {                // a type
	n := 0
	for c in r.cells {
		match c {
			csv.Num(v) { n += v }        // or just Num(v): the subject decides the enum
			else { }
		}
	}
	return n
}

fn main() {
	r := csv.parse("1,2")               // a function; generic ones too: csv.first(xs), csv.first[int](xs)
	x := csv.Row{cells: [csv.Num(3)]}   // a struct literal and a variant; csv.Pair[int, str]{...}
	f := csv.parse                      // a function as a value
	println(total(r) + total(x), csv.SEP, r.width())
}
```

`r.width()` calls `width(r)`. The name is looked for among this file's names first, then among the public functions of the file that defines the type of `r`, so methods of a type imported through an alias need no prefix. A standard module cannot be imported with `as`; two imports cannot share an alias (E015). Type arguments may name types through an alias: `json_decode[csv.Row](text)`, and `json_encode` and `json_decode` work on private structs as well.

Clashes:

- A file's own definition wins over an imported name of the same spelling, as it does over a standard library name. The imported file keeps using its own.
- When two imported files define the same name, using that name is an error (E015) that names both imports; the fix is to import one of them with `as`. Defining the same name in two files is not an error by itself, so a library that adds a name never breaks a program that does not use it.
- A file imported through two paths (a imports c, b imports c) gives one definition, not a clash.
- A name of a file that this file does not see (not imported, or imported only with `as`) gives E010, E011 or E014 with a fix that says `csv.name` or which file to import.

Inside the compiler a name defined in several files is called `name@k` (k is the file number); messages and printed values show it as written.

### Directories as packages

`import "shop/stock"` with a directory in place of a file makes the `.lych` files of that directory one package:

```
shop/stock/item.lych        struct Item { name str, left int }
                            fn _low(i Item) bool { return i.left < 3 }

shop/stock/take.lych        fn take(i Item, n int) int {       // Item and _low need no import
                                i.left -= n
                                if _low(i) { println("order more", i.name) }
                                return i.left
                            }

main.lych                   import "shop/stock"

                            fn main() {
                                i := stock.Item{name: "tea", left: 4}
                                println(stock.take(i, 1), i.take(1))
                            }
```

- The name is the last part of the path; `import "shop/stock" as s` chooses another. A directory whose name is no name in Lychee, such as `my-box`, needs `as`. The path is relative to the importing file. When `shop/stock.lych` exists, the import is that file.
- Files of a package see all of each other's names, private ones too: `_name` stays inside the package. A name is defined once in a package (E015).
- An import counts for the file that writes it. A package gives away only the names of its own files, not those it imports.
- `i.take(1)` finds `take` in the package that defines the type of `i`, and a match arm needs no prefix, as with `as`.
- A variable with the name of the package hides it where it is visible.
- A file that defines `main` is a program and no part of the package beside it. Files named `*_test.lych` or `*_tests.lych` are left out of an import.
- `lychee test shop/stock` runs the test blocks of the package, those files included; `lychee check` and `lychee summary` take a directory too. A single file of a package can be given to `check` and `test`: when it lacks a name that a file beside it defines, it is read with its package.
- Packages may import each other.

A directory is a package only where something imports it, so a directory of separate programs stays that. A program of a few files is shorter with file imports; packages pay when names begin to need prefixes or import lists grow. [PACKAGES.md](PACKAGES.md) has the reasons.

### Packages from git

A package is a git repository of Lychee files. `import "github.com/user/repo"` loads `lib.lych` at the root of the repository; `import "github.com/user/repo/sub/x"` loads `sub/x.lych`, or the directory `sub/x` as a package named `x`; without a `lib.lych` the root is a package named `repo`. The path is a plain one: `repo/k/.`, `repo/./k`, `repo//k`, a part with a dot or a blank at its end and one with `:` are errors, and so is a path that leaves the repository (`repo/../x`); a `/` at the end may stay. An import is a package when its first part is a host name (it contains a dot and does not end in `.lych`). The same rules apply: `as`, private names and clashes work as with any file, and the package's own imports of other packages are found the same way.

```
lychee add github.com/user/repo@v1.2.0                downloads it and pins it
lychee add example.com/team/lib@v0.3.0 --from ../lib  a git URL or a local directory instead of https://<path>.git
lychee get                                            downloads what lychee.lock pins, on a new machine
lychee summary github.com/user/repo                  its public signatures
```

`lychee add` writes two files next to the main program:

```
lychee.mod
	name example.com/me/app
	version 0.1.0
	lychee 0.10                                       the oldest compiler that builds it; an older one says so and stops
	require github.com/user/repo v1.2.0
	require example.com/team/lib v0.3.0 from ../lib

lychee.lock
	github.com/user/repo v1.2.0 <commit> sha256-<hex>
	example.com/other/dep v0.1.0 <commit> sha256-<hex>   a package that repo needs
```

The version is a tag, a branch or a commit; the lock records the exact commit and the SHA-256 of the files of the package (each file in path order: its path, a line break, its length, a line break and its bytes; `.git` left out). A package's own `lychee.mod` lists what it needs; those packages are added to the lock too, and when two packages need different versions of a third, the newer one is kept. A package that needs a newer compiler is refused.

Packages are kept in a cache: `%LOCALAPPDATA%\lychee\pkg` on Windows, `~/.lychee/pkg` elsewhere, or `$LYCHEE_PKG`. Only `add` and `get` use the network: with `git` when it is installed, otherwise, for github.com, as an archive over HTTPS with curl or PowerShell. Nothing in a package runs when it is downloaded. A build reads only the cache and checks the hash of every package it imports, so it is the same on every machine; a package that is missing or was changed gives E002 with the fix `lychee get`.

### What a program and its packages may do

`lychee can main.lych` prints what a program can do at all, and each package in it: files, network, programs, variables of the environment, libraries of other languages. The lines go into `lychee.mod` as they are, and then they are limits:

```
allow read data                               the program: files in data, no others
allow net api.example.com *.example.org
allow github.com/user/repo nothing            this package
```

What goes beyond is E055 when the program is compiled, and an error of the call when a path or a host is only known while it runs. `lychee add` of a version that can do more than the one before says what and changes nothing, unless it gets `--accept`. `allow time 60s` and `allow memory 500MB` end the program. `lychee run --only "read . time 5s" main.lych` sets such limits for one run, and `lychee can --since HEAD` prints what a change lets the program do that it could not before (exit code 1). `lychee review HEAD` adds to that the changed interface, altered tests, and the changed lines that no test ran ([REVIEW.md](REVIEW.md)). [CAPABILITIES.md](CAPABILITIES.md) has the words, the rules, and what this does not protect from.

## Tests

`test "name" { ... }` blocks sit next to the code. `assert cond` fails the test; `?` is allowed inside. Outside tests, a failed `assert` stops the program. A failed comparison shows both values; for `assert a && b` the message names the part that failed (with its values if it is a comparison), and two texts that print alike but differ are shown with escapes (`\r`, `\t`, `\xff`).

`assert_stops(words, f)?` tests that a call stops the program: it runs `f`, a function without parameters, and wants a runtime error whose message has `words` in it, the same errors that [`attempt`](#errors-that-the-program-survives) covers. The program and the other tests go on.

```
test "a wrong name" {
	assert_stops("did you mean 'door'", () => thing(game, "dor"))?
}
```

Without the `?` it is a compile error. When `f` does not stop, or stops with other words, the test fails, and the message says what happened. An error that `f` returns with `fail` is no stop: for that there is `error_of`.

`lychee test main.lych` runs the tests of the file and of the files it imports, `lychee test shop/stock` those of a package. An operand of an `assert` is evaluated once, and the message shows the value that was compared. Options, before or after the files and directories:

- `--only TEXT` runs the tests whose name contains the text, in upper or lower case, and compiles only what they reach.
- `--own` runs only the tests written in the files and directories named, not those of the files they import, and ends with what it left out: `tests: 1 passed, 0 failed; 102 of imported files not run`. For many test files of one library: the tests of the library then run once, with `lychee test src`. A file without tests of its own is an error.
- `--changed COMMIT` runs the tests that reach what changed since a commit, the nearest first, and names the changed functions that no test reaches. No file is needed; those given limit the choice. It takes up to 60 seconds, or `--within N`, and ends with 1 when a test failed or a function had no time for any of its tests, and with 2 when there is no such commit. More: [REVIEW.md](REVIEW.md).
- `--coverage` ends with the lines that no test ran, by function, and the functions that were never called:

  ```
  coverage: 20 of 25 lines ran; these did not:
  shop.lych: price 14 20-22, load 31, never called: main report
  ```

  A line counts only when every statement on it ran, so `if n < 0 { fail "negative" }` is listed until a test makes it fail. The lines of the tests themselves are not counted, nor is a program that stops before its end. With several files or directories there is one report for all: a statement ran when a test of any of them ran it.
- `--slow` lists the five slowest tests with their milliseconds.
- A test may start its own program, with `run([exe_path(), "child"])`: then the first test has to end the child, `if len(args()) > 0 { ...; exit(0) }`, on an error as well (`or`, `catch`, not `?`). A child that goes on runs every test, and that one too. So that this cannot go on without end, a test program that has started itself 5 times stops with exit code 2.
- `--bench` runs each test again and again and prints the median and the best time of one run: a benchmark is a test, chosen with `--only`. The checks inside it are timed too.
- `--seed N` repeats the random numbers of a failed test. Every run starts `random()` somewhere else, and a failure of a test that used it ends with the `--seed` to give. So a test with random inputs is a loop:

  ```
  test "sorting keeps every element" {
  	for round in 0..200 {
  		xs := map(make([]int, random(20)), x => random(100))
  		ys := xs[..]
  		sort_ints(ys)
  		assert sum(ys) == sum(xs)
  	}
  }
  ```

## Commands

```
lychee run file.lych a -b   compile and run with these arguments; a `--` right after the file is dropped
lychee profile file.lych    run it and say which lines take the time
lychee run --record bug.rec file.lych     run it and write down all that comes from outside (Linux x86-64)
lychee replay bug.rec       run it again exactly; --why, --at LINE EXPR, --changes LINE EXPR, --lines
lychee test file.lych       run the test blocks; prints failures and a summary line
lychee check file.lych      errors only
lychee fmt [path...]        put files, or the .lych files of directories, in the canonical layout; the current
                            directory without a path, `-` for standard input to standard output
lychee fmt --check          only report the files that are not, with the first line; exit code 1 if any
lychee build file.lych      write file.exe
lychee build --lib file.lych   write file.dll, libfile.so or libfile.dylib for other languages, with a header and a Python module
lychee summary file.lych    public signatures of a file without bodies, with the names it passes on
lychee summary std/http    signatures of a standard module: std/http, std/fs, core
lychee summary github.com/user/repo   public signatures of a package
lychee context late_fee Rental        what a change of these definitions needs to know, up to --tokens 800
lychee edit [file]                    changes definitions by name, all or nothing: `lychee spec edit`
lychee doc sort_by csv "child process"   how to use functions, modules and what fits plain words, in one answer: heads,
                                      errors, limits, a line of example, nothing twice; --tokens 1800 is its length
lychee doc file.lych [name...]        public names of a file with the comments above them; also std/http, a
                                      directory or github.com/user/repo
lychee add path@version     download a package and pin it in lychee.mod and lychee.lock
lychee get                  download the packages lychee.lock pins
lychee lsp                  language server for editors (LSP on stdin and stdout); setup in editors/README.md
lychee new site mysite      start a project from a template: app, site, api, cli or worker
lychee version              print the version
lychee upgrade              replace this lychee with the latest release
```

`lychee new` writes `main.lych` (a working program with tests), `AGENTS.md` (how a coding agent should work on it, in about 150 tokens), `CLAUDE.md` (which points to `AGENTS.md`), `.mcp.json` (which offers `lychee mcp` to a client that reads it) and `.gitignore` into a new or empty directory. The templates: `app` is server, page and Android app in one ([std/app](modules/app.md)), in `shared.lych`, `server.lych` and `page/page.lych` in place of `main.lych`; `site` is a page with a form stored in std/db and rendered with std/template; `api` is a JSON API over std/db; `cli` reads arguments and files; `worker` is a pool of threads fed by channels.

`lychee replay` answers questions about a run that was recorded, without a change to the program: the variables that led to its error, the values of an expression each time a line ran, the lines that changed a list. A recording holds what the program read. [RECORDING.md](RECORDING.md) has all of it.

`lychee profile [--memory] [--for SECONDS] file.lych [args...]` runs a program and then reports, on standard error, where its time goes: about a thousand times a second it notes where the program is. Each of the first lines of the report is a line of your own files, with the time of everything that the library and the runtime do for it, what that was, and the calls that led there; below are the functions, with and without what they call:

```
profile of log.lych: ran 0.23 s, of the processor 0.22 s in the program and 0.00 s in the system

   time  line, with all that the library does for it
  59.9%  log.lych:6 in main:  p := split(line, " ")
         split 59.5%, growing lists 0.4%
  12.4%  log.lych:5 in main:  while line := read_line() {
         read_line 11.6%, cutting and joining texts 0.4%, searching 0.4%
```

- `--memory` counts the objects that are made (texts, lists, structs, maps) instead of the time. A program makes few of them where it is fast.
- `--for 10` stops a program that does not end by itself, such as a server, after ten seconds. Ctrl+C does the same.
- Only the time of the processor counts, in all threads: a program that waits for the network or the disk shows in the first line, where "ran" is much more than the rest. The lines are those of the optimized program, so a line may get a part of its neighbour's time.
- On Linux the counters of the kernel take the samples, and nothing is added to the program. Where the system forbids them (`kernel.perf_event_paranoid` above 2, most containers) a timer inside the program does it, some 250 times a second; with `LYCHEE_PERF=0` too. On Windows a thread inside the program does it, without the rights of an administrator. The report says which one it was. The counters start anew in each thread, so threads that end within a millisecond are not in their samples; the timer sees them.
- `--target wasm` runs the program in node and takes the samples of node's own profiler. These name functions and not lines, so the report is one of functions: what each took itself, what it took with those it calls, and what the library did for it. A small function counts in those that call it. `--memory` and `--for` are not for it.
- It works for programs on Windows, on Linux with x86-64 and on macOS, each on its own system, and for WebAssembly on all of them. Programs that yours starts are left out, unless they are the same file.

Errors come one per line as `file:line:col CODE message | fix: what to change`. Apply the fix text and run again.

`lychee fmt` prints the names of the files it changed. It changes layout, and spellings carried over from other languages (`let x = 1`, `a and b`, `-> int`), never what a program means: the new text is parsed and compared with the old before it is written, and a file with errors is reported and left alone. Comments stay, a run of blank lines becomes one, a struct or enum written on one line stays on it, and lists keep their line breaks. Files whose name starts with a dot are left out. There are no settings.

### JSON diagnostics

`--json` right after the command (`lychee check --json file.lych`, also for `test` and `run`) writes each compile error to standard error as one JSON object per line:

```
{"file":"a.lych","line":3,"col":10,"code":"E010","message":"unknown name 'cout'","fix":"did you mean `count`?","edits":[{"line":3,"col":10,"end_line":3,"end_col":14,"text":"count"}]}
```

| Member | Meaning |
|---|---|
| `file`, `line`, `col` | where the error is; lines and columns count from 1, columns in bytes |
| `code` | the error code, such as `E010` |
| `message` | what is wrong |
| `fix` | what to change, as text; may be empty |
| `edits` | present only when the fix is mechanical: replace the text from `line:col` up to `end_line:end_col` (exclusive) with `text`. An empty `text` deletes, and equal start and end inserts. Edits of one error do not overlap and refer to the file as it was read |

The edits are the quick fixes of the language server: a "did you mean" name, a missing `?`, a stray `?`, `elif`, a second `:=`, a type name like `number`, a lowercase struct name, a visibility word, an `import` that is missing, a byte compared with `"a"`, and the forms of other languages that can be turned into Lychee where they stand: `c ? a : b`, list comprehensions, default values and receivers of functions, `0..=n`, comments with `#`, texts in backticks or single quotes, `\u0041`, and lines that start with a dot or an operator. The text of an edit may have line breaks. Apply the edits of several errors from the last one in the file to the first, so earlier positions stay valid. Everything else is printed as without `--json`: the `ok` of `check`, the test results and the output of the program.

## Common mistakes

Forms of other languages with one obvious meaning are accepted; [the table](#changes-in-03) lists them. These are not:

| Wrong | Right |
|---|---|
| `if x { }` with x int | `if x != 0 { }` |
| `for (i = 0; i < n; i++)` | `for i in 0..n { }` |
| `loop { }` | `while true { }` |
| `switch x { case 1: }` | `match x { 1 \| 2 { } else { } }`, for enums, numbers and texts |
| `v := if a { 1 } else { 2 }` | declare `v`, then assign it in each branch |
| `a, b = b, a` | `swap(xs, i, j)` for elements, or a third variable |
| `xs + ys` on lists | `for y in ys { append(xs, y) }`, on a copy `xs[..]` when xs has to stay as it is |
| `make([][]int, n, row)` | `map(make([]int, n), _ => row[..])`: a list for each place, not one n times |
| `x := 1` twice in one block | second time `x = 2` |
| ignoring a fallible call | add `?`, `or default`, `or none`, or `catch e { }` |
| `maybe?` on an optional | `maybe or default`, or `if v := maybe { }` |
