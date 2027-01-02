# Lychee Lang

A small compiled language, statically typed: Go without its ceremony. What is not said here works as in Go, or the compiler says what to write. Files end in `.lych`; `lychee run f.lych a b` compiles and runs, `lychee test f.lych` runs the `test` blocks.

This page is enough for most programs of one file. Write the whole file and run it early on a sample input: every slip comes back at once, each in one line with its `fix:`.

```
import "std/fs"
import "std/json"

const FILE = "library.json"

struct Book { id int  title str  tags []str  reader ?str }    // ?str: a str or none

struct Library { next int  books []Book }

enum Order { Add(str), Lend(int, str) }

fn load() !Library {                                      // `!`: may fail
	if !file_exists(FILE) { return Library{next: 1} }     // fields left out are zero, "", [], none
	return json_decode[Library](read_file(FILE)?)         // `?` passes the error up; a field missing in the text fails, unless it is ?T
}

fn parse(line str) !Order {
	w := split(trim(line), " ")
	if w[0] == "add" && len(w) > 1 { return Add(join(w[1..], " ")) }
	if w[0] == "lend" && len(w) == 3 { return Lend(parse_int(w[1])?, w[2]) }
	fail "bad line: ${line}"
}

fn main() ! {                                             // an error leaves main: `error: ...` on stderr, exit code 1
	lib := load()?
	for line in lines(read_all()) {                       // all of stdin; args() are the arguments
		order := parse(line) catch e {                    // or: `or default`, `or none`, `or return`, `or continue`
			eprintln(e)
			continue
		}
		match order {
			Add(title) {
				append(lib.books, Book{id: lib.next, title: title})
				lib.next += 1
			}
			Lend(id, who) {
				for b in lib.books { if b.id == id { b.reader = who } }    // changes the one in the list
			}
		}
	}
	count := {}
	for b in lib.books {
		if r := b.reader { count[r] = (count[r] or 0) + 1 }
	}
	names := keys(count)
	sort_by(names, n => [-count[n]])                      // changes names; most first, ties stay in order
	for n in names { println("${pad_right(n, 10)} ${fmt(float(count[n]) / 7, 2)}") }
	write_file(FILE, json_encode(lib))?
}

test "parse" {
	assert error_of(parse("x")) == "bad line: x"
}
```

## What would surprise you

- Structs, lists and maps are references: `b := a` is the same one. `S{...a, x: 1}` is new, with the other fields of a, of any struct. `xs[a..b]` is a copy; `xs[a..b] = ys` replaces as many.
- `m[k]` without the key stops the program, as an index out of range, a division by zero, an int overflow and a failed `assert` do (exit code 2). Write `m[k] or 0`, `if v := m[k] { }`, `has(m, k)`.
- `s[i]` and `'a'` are bytes, and text takes a byte as its number: `t += chr(s[i])`. For long texts `push(buf, s)` on a `[]byte`, then `str(buf)`. `"${x}"` takes any value: floats as `1.0`, an optional text with quotes.
- Maps keep the order of insertion. A key is an int, a str or a struct of such fields: `seen[Cell{x: 1, y: 2}] = true`. `==` compares lists and structs by content.
- There are no globals but `const`, and one result per function: return a struct. `if` and `match` give no value.
- `defer close(h)` runs when its block (not the function) ends; `errdefer undo(h)` only on an error.
- Types: `int float byte bool str []T map[K]V ?T chan T fn(int) str`; generic `fn first[T](xs []T) ?T`, `struct Pair[A, B] { a A  b B }`. A field may have its own value: `n int = 3`. `type Cents int` mixes with no other type: `Cents(n)`, `int(c)`; `c + 5`, `c * n`, `c < d` work.
- A default or an exit follows `or` without braces: `or 0`, `or none`, `or return`, `or continue`, `or fail "no ${x}"`. Several statements need `catch`: `x := f() catch e { eprintln(e); return }`, whose block leaves or ends with a value.
- `if v := x or none { }` always works: for a `?T`, for `m[k]` and for a call that may fail. Before a comparison use parentheses: `(m["a"] or "") == s`.
- A variable with its type: `var n ?int = none`, `var xs []Row = []`; `[]` and `{}` alone take their type from the first use.
- `fail "text"` works only in a function declared with `!`. For an exit code other than 1: `work() catch e { eprintln(e); exit(3) }`.
- Names of variants are global and differ from those of structs: `enum Command { Add(AddArgs), List }`.

## Core functions

```
print println eprintln (any values, a space between)   read_line() ?str   env(name) ?str   exit(code)
parse_int(s) !int   parse_float(s) !float   fmt(x, decimals) str   int float byte str round floor ceil   random(n)
is_digits(s) is_utf8(s)   is_digit is_letter is_space (c byte)   min max abs sqrt   sum min_of max_of (xs)
append(xs, v)  append(xs, ys...)  remove(xs, i)  pop(xs)  clear(xs or m)  reverse(xs)  swap(xs, i, j)  sort_ints(xs)  sort_strs(xs)
sort_by(xs, x => x.key)  sort(xs, (a, b) => a < b)   map(xs, f) filter any all  fold(xs, init, (acc, x) => ...)
make([]T, n, value)  make(map[K]V)  contains(xs, v)  bisect(sorted, v)   keys(m)  delete(m, k)
split(s, sep) join(xs, sep) trim lower upper  replace(s, old, new) repeat(s, n) pad_left(s, width) or (s, width, "0") pad_right
contains starts_with ends_with (s, part)  find(s, part) int, -1 if absent  find_from(s, part, start) find_last   bytes(s) []byte
sleep(ms)  time_us() (microseconds)
```

## The library in one look

Each line needs `import "std/NAME"`; `?` and `!` say what may be missing or fail.

```
fs     read_file(path) !str (any bytes)   write_file(path, text) !   replace_file(path, text) ! (never half written)   append_file(path, text) !
       file_exists is_dir (path) bool   file_size file_time (path) !int (ms)   list_dir(dir) ![]str
       files_below(dir) ![]str (all, sorted, as "sub/b.txt")   make_dir(path) !bool (with those above; true when new)
       delete_file(path) !   delete_tree(dir) !   copy_file move_file (from, to) !   make_temp_dir() !str
       path_join(a, b)  path_parent(p)  path_name(p)  path_ext(p) ".txt"       `/` works in paths on every system
json   json_encode(v) str   json_decode[Row](text) !Row, also [[]Row], [map[str]int]: checks the types; unknown keys are skipped
       json_decode[Dyn](text)? for unknown shapes: d.name, d.items[0], for x in d.rows { }, d.size or 10
args   o := args_as[Opts]("wc FILES... [--out FILE] [--port N] [-v|--verbose]")      struct Opts { files []str  out ?str  port ?int  verbose bool }     without [ ] an option is required
       match args_as[Command]("todo --db FILE add TEXT | todo --db FILE list") { Add(o) { } List(o) { } }     // struct AddArgs { db str  text str }
       wrong arguments print what is wrong and exit with 2; each command names all its options
http   http_get(url) !Response   http_fetch(method, url, headers map[str]str, body str) !Response      .status .body .headers["retry-after"]
       any status is a result, redirects are followed (to another host without your headers); http_try(5, method, url, headers, body) ! repeats after 429, 5xx and lost connections; http_timeout(ms)
       a server: `lychee spec http`; sites: web
url    url_encode(s) str   query_parse(query) map[str]str
db     db := db_open(path)?     tables of structs with `id int` and int, float, bool, str, ?T of these:
       db_insert(db, "jobs", job) !int (the id, from 1)   db_update(db, "jobs", id, job) !   db_remove(db, "jobs", id) !
       db_row_as[Job](db, "jobs", id) !?Job   db_select_as[Job](db, Query{table: "jobs", where: "state", eq: "due", order: "at", limit: 9}) ![]Job
       db_transaction(db, () => { ... }) !      all or nothing, also when the process is killed
time   unix_time() int (s)   unix_ms() int   time_ms() int (only for intervals)   d := date_from_unix(t) (UTC)   date_to_unix(d) int   .year .month .day .hour .minute .second
       date_format(d, "%Y-%m-%dT%H:%M:%S") str   date_parse(s, "%d/%b/%Y:%H:%M:%S %z") !Date (UTC)   date_parse_iso("2026-01-05") !Date
       iso_to_unix("2026-12-18T17:43:56Z") !int   date_add_days(d, n) Date
csv    csv_parse(text) ![][]str   csv_text(rows [][]str) str (with quotes where needed)
regex  re := regex_compile("^(\\S+) (\\d+)$")?     if m := regex_find(re, s) { m.groups[0] }: the first group; m.text is all of it     regex_replace(re, s, "$1")
hash   sha256_hex(s) str      encoding   base64_encode(bytes(s)) str   base64_decode(s) ![]byte
```

Without an import: `run("cmd | more", RunOptions{input: "", timeout: 5000})?` goes through the shell, `run(["git", "log"])?` does not; `.code .out .err`.

## Modules

For the rest, in one call: `lychee doc regex_find csv "child process" redirect` gives heads, errors and examples for names, modules and plain words; `lychee spec http` a whole module, `lychee start "the task in words"` a tested program close to it. Also: `pack` (32-bit numbers in a []byte), `web` (sites with sessions and forms), `ws`, `wire` (functions of another program), `ui` (pages without JavaScript), `net`, `postgres`, `jobs`, `mail`, `ai`, `oauth`, `log`, `template`, `crypto`, `compress`, `zip`, `xlsx`, `pdf`, `math`, `big`, `decimal` (money), `linalg`, `sparse`, `solve`, `special`, `stats`, `fourier`, `heap`, `deque`, `chip`, `bus`, `extern` (C libraries; libraries for C and Python), `threads` (channels, `select`, signals), `proc`, `packages` (several files).

## Modules in detail

### threads

Threads share nothing; values cross between them as deep copies, so there are no data races.

```
t := spawn(f, x, y)    // an int; runs f(x, y) on a new thread; f returns nothing; the values are copied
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

A loop on all processors, without copies: `parallel for i, x in xs { out[i] = work(x) }`, or `out := parallel_map(xs, x => work(x))`. A turn writes to `out[i]` or `out[i * w + j]`, adds with `total += v`, `best = min(best, v)`, and changes nothing else from outside: the compiler checks it.

Return results through a channel that f gets. A runtime error in a thread ends the program; `attempt(() => work(job)) catch e { ... }` gives it as an error instead, here and anywhere, and the thread goes on.

Child processes, and an orderly end (no import needed):

```
start(cmd) !int   wait_proc(p) int   kill(p)   exe_path() str    started processes end with the program
stopping() bool    true after Ctrl+C or SIGTERM; the first call takes them over, so the program ends itself
run(["prog", x], RunOptions{input: s, env: vars, timeout: 5000}) !RunResult    each may be left out; r.timed_out
```

### packages

`import "file.lych"` adds the public names of a file and of the files it imports; files may import each other. `import "file.lych" as f` gives them only as `f.name`, `f.Type{...}`, `f.Variant`, `f.decode[f.Row](t)`. Names starting with `_` stay in their file. A file's own names win; a name that two imports define is an error where it is used: import one with `as`. `x.f()` also finds `f` in the file of x's type.

One system can have a file of its own: `import "page.lych"` reads `page.windows.lych`, `page.linux.lych`, `page.macos.lych` or `page.wasm.lych` when it stands beside it and the program is built for that system. It gives the same names.

`import "shop/stock"`, a directory, is a package: its files share their names without imports, and others write `stock.take(x)`, `stock.Item{...}`. `_names` stay in the package. A few files need no packages.

Packages: `lychee add github.com/user/repo@v1.2.0` pins one in `lychee.mod` and `lychee.lock`; then `import "github.com/user/repo"` loads its `lib.lych`, `"github.com/user/repo/x"` its `x.lych`. `lychee summary github.com/user/repo` prints its public signatures. `lychee can` prints what a program and its packages can do; such lines in `lychee.mod` (`allow net api.example.com`) are limits.

### tests

`lychee test f.lych` runs the `test "name" { }` blocks of a file and of those it imports; `--own` only those of the files named. `?` works in a test too: an error fails it.

```
assert x == 1                                  // prints both sides when they differ
assert error_of(parse("x")) == "bad line: x"   // the text of an error
assert_stops("out of bounds", () => [1][5])?   // the call stops the program with an error that has these words
```

### std/json

`json_encode(v)` gives compact text of any value. `json_decode[Library](text)?`, also `json_decode[[]Book](text)?` or `json_decode[map[str]int](text)?`, reads text into declared types and checks it: a missing or null field fails unless its type is `?T`, a wrong type fails, also a fraction for an int, and unknown keys are skipped. This is all that known JSON needs; do not take it apart by hand.

`Dyn` is JSON without declared types, checked where a value is used:

```
d := json_decode[Dyn](text)?             // also reply_as[Dyn](r)? of std/ui, json_decode[[]Dyn](text)?
for r in d.rows { println(r.name, r["some key"]) }
greet(d.name)   d.age + 1   if d.on { }  // read as what the place needs; int(d.x), str(d.x), float(d.x) say it
d.size or 10    if v := d.note { }       // may be missing or null, before `or` also no number; else that stops the program
send({"id": 5, "tags": ["a"], "deep": {"on": true}})     // fn send(body Dyn); json_encode(d) gives the text
```

As an enum, to walk through any JSON:

```
enum Json { JNull, JBool(bool), JNum(float), JStr(str), JList([]Json), JObj(map[str]Json) }
j := json_parse(text)?       // Json
json_get(j, "key") ?Json     // none too when j is not an object
json_text(j)   json_quote(s)
match j { JObj(m) { for k, v in m { } } JList(xs) { } else { } }
```

Enums encode as `"Name"` or `{"Name": value}`. Errors name the field: `field "[0].age": expected int, found string`. `form_decode[T](body)?` reads form text into a struct: numbers and bools from text, missing fields zero.

### std/time

`import "std/time"`. A moment is an int, seconds since 1970 (`unix_time()`); a `Date{year, month, day, hour, minute, second, weekday}` (weekday 0 is Sunday) is what calendar and clock show.

```
z := zone_load("America/Sao_Paulo")?     // zone_local()?  zone_fixed(-10800)  zone_fixed(0) is UTC
d := zone_date(z, t)                     // the Date there; in UTC date_from_unix(t)
t = zone_unix(z, d)                      // and back, summer time included; in UTC date_to_unix(d)
date_new(2026, 1, 5)  date_add_days(d, n)  date_add_months(d, n)  days_between(a, b)  months_between(a, b)    // t + 3600 is an hour later
date_format(d, "%d/%m/%Y %H:%M")   date_parse("18/Dec/2026 +0200", "%d/%b/%Y %z")?   date_iso(d)   date_parse_iso("2026-01-05")?    // without a zone; with %z in UTC
iso_text(t, z)   iso_to_unix("2026-12-18T17:43:56-03:00")?      // ISO 8601 with an offset
rfc2822_text(t, z)   rfc2822_to_unix(s)?                        // mail, RSS, HTTP
iso_week(d).week   day_of_year(d)   days_in_month(year, month)    weekday_name(n)   month_name(n)
```

### std/big

`import "std/big"`: whole numbers of any size and exact fractions. Operators work on int and float only, so these are functions; `==` compares.

```
f := big(1)                                       // from an int or text; big_parse(s)? for text from outside
for i in 1..101 { f = big_mul(f, big(i)) }        // big_add big_sub big_mul big_div big_rem big_mod big_gcd (a, b)
println(big_text(f))                              // digits; big_int(x)? big_float(x)
big_pow(x, n int)  big_pow_mod(b, e, m)  big_inv_mod(a, m)  big_isqrt(x)  big_cmp(a, b) < 0  big_neg(x)  big_abs(x)
x := frac(1, 3)                                   // frac_of(a Big, b Big); frac_parse("3/4")? "0.75"
println(frac_text(frac_add(x, frac(1, 2))))       // 5/6; frac_sub frac_mul frac_div frac_cmp (a, b), frac_pow(x, n), frac_float(x), x.num x.den
```

`fold(xs, frac(0, 1), frac_add)` sums a list, `sort(xs, big_less)` or `frac_less` sorts one.

### std/decimal

`import "std/decimal"`: exact decimal numbers, for money. 1.5 and 1.50 are the same number, and `==` compares.

```
price := dec(19.90)                               // from text, an int or a float; dec_parse(s)? for text from outside, dec_typed(s)? for "12,50"
total := price * 3                                // + - * and comparisons, exact; a literal where a Decimal is expected is one: Item{price: 19.90}
tax := dec_round(total * 0.175, 2, HalfUp)        // or HalfEven HalfDown RoundUp RoundDown RoundCeil RoundFloor
dec_div(total, 7, 2, HalfUp)                      // no `/`: places and rounding always given
dec_split(total, 3, 2)                            // parts that add up: 100 gives 33.34 33.33 33.33
println(dec_fmt(total, 2), dec_group(total, 2, ".", ","), dec_text(total))     // 59.70 59,70 59.7
dec_of_units(1250, 2)   dec_units(x, 2)?          // 12.5 from 1250 cents and back
```

`"${x}"` is `59.7`. A `Decimal` field works in JSON (as text), database rows (sorted and summed as a number), forms (`12,50` too), CSV, xlsx, std/wire and `bind`.

### std/proc

`import "std/proc"`: programs in the background. They end with this one, and everything they started with them.

```
p := proc_start(["prog", x], RunOptions{dir: d, env: vars, output: "log.txt", memory: 500 * 1048576})?    // each may be left out
c := proc_open(["prog", x], RunOptions{lines: true, joined: true})?    // talks to it while it runs; channels
send(c.input, "text\n")   close(c.input)   for line in c.out { }   recv(c.out, ms)?   c.err   proc_wait(c.proc, -1)
proc_wait(p, ms) ?int       // exit code, none while it runs; 0 only asks, -1 waits for ever
proc_use(p).memory          // bytes; also .peak .cpu_ms
proc_stop(p, 5000)          // asks it to end, then ends it and all it started; 0 at once
RunOptions{detached: true}  // stays when this program ends
exit(proc_run(["prog", x], RunOptions{})?)   // in the place of this program: its terminal and signals, and both end together
proc_id()   proc_born(id)   // own id; when a process started, 0 for none: ids are used again
memory_total()   memory_free()
```

`run` takes `dir`, `output` and `memory` too. Locks between programs: `lychee spec fs`.

### std/fs

```
import "std/fs"
is_dir(path)  file_size(path)?  file_time(path)?      // file_exists is for files; time in ms since 1970
if make_dir(path)? { }                                // with those above it; true when it was not there; of several at once one gets true
copy_file(from, to)?   move_file(from, to)?   append_file(path, data)?
copy_dir(from, to)?    delete_tree(path)?             // with all below; links are copied and removed as links
delete_dir(path)?      d := make_temp_dir()?          // an empty one; a new one, which stays until delete_tree(d)?
replace_file(path, data)?                             // never half written
l := lock_file(path, ms)?  unlock_file(l)             // between programs
path_join("a", "b/c.txt")  path_parent(p)  path_name(p)  path_ext(p)    // a/b/c.txt a/b c.txt .txt
path_normalize("a/./b/../c")                          // a/c, on the text alone; full_path(p)? asks the disk
```

Paths are written with `/` on every system. A name from outside: `path_name(x)`, refused when it is `""` or `".."`. `files_below(dir)?` lists all files, also those deeper: sorted paths from dir, `"sub/b.txt"`.

### std/csv

`import "std/csv"`: `csv_parse(text) ![][]str`, rows of fields, quotes and line breaks handled; `csv_text(rows) str`. Row by row: `c := csv_open(path)?` or `csv_from(() => http_piece(s)?)`, `while row := csv_row(c)? { }`, structs with `csv_row_as[Item](c)?`.

### std/args

`import "std/args"`, options of a command-line tool as a struct: `struct Opts { files []str  out ?str  verbose bool }`, `o := args_as[Opts]("wc FILES... [--out FILE] [-v|--verbose]")`. Commands as an enum: `enum Cmd { Add(str) List Done(int) }`, `match args_as[Cmd]("todo add TEXT | todo list | todo done N") {...}`. Options may stand before the command. `--help` prints the usage; wrong arguments print what is wrong and end the program with code 2.

### std/compress

`import "std/compress"`: `gzip(data) str`, `gunzip(data) !str` (100 MB at most; `gunzip_max(data, n)?` for more), `zlib_compress zlib_decompress deflate inflate` alike, `gzip_file(from, to)?`, `gunzip_file(from, to, max)?`. In pieces: `p := packer("gzip")`, `pack(p, s)`, `pack_end(p)`; `u := unpacker("gzip")`, `unpack(u, s)?`, `unpack_end(u)?`. http_serve and the http client use gzip by themselves.

### std/zip

`import "std/zip"`: `unzip(path, dir)?`, `zip_dir(dir, path)?`, `zip_files(map of name to text)? str`; `z := zip_open(path)?` or `zip_from(data)?`, `z.entries` (`.name .size`), `zip_read(z, name)?`, `zip_close(z)`; `w := zip_create(path)?`, `zip_add(w, name, data)?`, `zip_finish(w)?`.

### std/xlsx

`import "std/xlsx"`: `xlsx_parse(read_file(path)?)?` gives `[]Sheet{name str, rows [][]str}`, dates as `2026-12-22`; `xlsx_rows[Item](sheets[0])?` structs by the header row. `write_file(path, xlsx_text([xlsx_sheet("Items", items)])?)?`, or from text `Sheet{name: "Sums", rows: rows, widths: [20], formats: ["", "#,##0.00"]}`: numbers and dates by their look.

### std/pdf

`import "std/pdf"`, places in points (1/72 inch) from the top left: `d := pdf_new(Pdf{title: "T", foot: "{page} of {pages}"})`, `pdf_text(d, text, PdfStyle{size: 20, bold: true, color: "#1f4e79", align: "right"})`, `pdf_space(d, 12)`, `pdf_table(d, PdfTable{head: ["Item", "Price"], rows: rows, last: ["Total", "9"], align: "lr"})`, `pdf_image(d, read_file("a.png")?, width)` (0: its own), `pdf_page(d)`, `write_file(path, pdf_data(d)?)?`. They go down the page by themselves; `d.y` may be set. At a place: `pdf_text_at(d, x, y, width, text, style)`, `pdf_image_at pdf_line pdf_box`. Letters beyond western Europe: `pdf_font(d, "sans", read_file("x.ttf")?)`, then `font: "sans"`.

### std/chip

Firmware for a microcontroller: `lychee build --target esp32s3 main.lych` (or `esp32c3`) writes `main.bin`; `check`, `test` and `run` take `--target` too. `run` simulates the chip: standard input and output are its serial port, pins and time are there, buses are not (std/bus: tapes). `read_line`, `println`, lists, maps, `sleep`, `time_ms` and `time_us` work as anywhere; there are no threads, files or network.

`import "std/chip"`: `pin_out(pin)`, `pin_in(pin, pull_up)`, `pin_set(pin, on)`, `pin_get(pin) bool`, `rgb_led(pin, r, g, b)` (0 to 255), `reg_read(addr) int`, `reg_write(addr, v)`. Handlers: `on_pin(pin, "falling", () => { ... })` (or `"rising"`, `"change"`), `on_button(pin, f)`, `n := every(ms, f)`, `after(ms, f)`, `stop_timer(n)`, `off_pin(pin)`; they run only while the program waits, in `sleep`, `read_line`, `recv` or `wait_events()` (for ever), never at the same time as other code. `watchdog(3000)` starts the program anew when `watchdog_feed()` does not come in time. `deep_sleep(ms)` and `deep_sleep_pin(pin, high, ms)` do not return: the program starts anew with empty memory, and `woke_by()` says `"timer"`, `"pin"`, `"watchdog"` or `"power"`; `light_sleep(ms)` goes on after it. `chip_mhz(80)` saves current (160; ESP32-S3 also 240). When `main` ends the chip stops, so a device goes on in `while true { ... }` or `wait_events()`. The compiler checks pins, buses and memory (E053): name the board with `chip_board("cardputer")`, a pin with two jobs on purpose with `pin_allow(pin)`.

`lychee flash main.lych` writes a program into the chip on a serial port and starts it; `--monitor` then shows what it prints (alone: `lychee monitor`) until it ends or for `--for 10` seconds.

### std/bus

`b := i2c_open(sda, scl, hz)?` on a chip or `i2c_open_dev("/dev/i2c-1")?`, `i2c_scan(b)?`, `i2c_write(b, addr, bytes)?`, `i2c_read(b, addr, n)?`, `i2c_ask(b, addr, bytes, n)?`; `s := spi_open(sck, mosi, miso, cs, hz)?`, `spi_send(s, bytes)?`, `spi_move(s, bytes)?`. Without the device: `t := tape_read(text)?`, `i2c_replay(t)`, `tape_end(t)?`; the text: `t := tape_new()`, `i2c_record(b, t)`, `tape_text(t)`. Drivers: std/bmi270, std/st7789.

### std/regex

`import "std/regex"`: `re := regex_compile("([a-z]+)=(\\d+)")?`, `regex_match(re, s) bool` (anywhere in s; anchor with `^$`), `regex_find(re, s) ?Match` (`m.text m.start m.end m.groups`), `regex_find_all(re, s) []Match`, `regex_replace(re, s, "$1")`, `regex_split(re, s)`, `regex_escape(s)`. `(?i)` any case, `(?m)` `^` and `$` per line, `(?s)`, `\b`; classes work on letters (`[à-ÿ]`, `\u{e9}`; `[^\x00-\x7f]` for all beyond ASCII), `\w` is ASCII. Lookahead, `\1`, names for groups: `lychee spec regex_full`.

### std/http

`import "std/http"`. A server with state in memory, one request at a time:

```
struct Note { id int  text str }
struct Input { text str }
struct State { next int  notes []Note }

fn reply(conn, status int, json str) { http_send(conn, status, "application/json", json) }        // sends and closes

fn handle(conn int, req Request, s State) {
	if req.path == "/notes" && req.method == "POST" {
		got := json_decode[Input](req.body) catch e {
			reply(conn, 400, json_encode({"error": e}))
			return
		}
		note := Note{id: s.next, text: got.text}
		append(s.notes, note)
		s.next += 1
		reply(conn, 201, json_encode(note))
	} else if req.path == "/notes" && req.method == "GET" {
		word := query_get(req.query, "word") or ""        // ?word=x, decoded
		reply(conn, 200, json_encode(filter(s.notes, n => contains(n.text, word))))
	} else {
		reply(conn, 404, json_encode({"error": "not found"}))
	}
}

fn main() ! {
	server := http_listen(8080)?
	s := State{next: 1}
	while true {
		conn := http_accept(server)?
		req := http_read(conn) catch e { continue }
		handle(conn, req, s)
	}
}
```

`req.method`, `req.path` (without the query), `req.query` (`""` if none), `req.body`, `req.headers` (a map with lower-case names). Also `http_redirect(conn, url)`, `html_escape(s)`, `url_decode(s)`, and `query_get` for a form body. `http_serve` below gives each worker its own copy of the state, so data in memory needs this loop.

Client, http and https:

```
r := http_get(url)?                          // r.status r.body r.type r.headers (lower-case names)
r = http_post(url, "application/json", body)?
r = http_fetch("PUT", url, headers, body)?   // headers map[str]str
r = http_try(5, "GET", url, headers, body)?  // up to 5 times
```

Any status is a result, not an error. `http_try` repeats after network errors, 429 and 5xx, with growing pauses or those of `Retry-After` (60 s at most), and gives the last answer or error; a POST without an `Idempotency-Key` header only when it surely did nothing. `http_timeout(ms)` sets the limit for each wait (default 30 s). `s := http_stream("POST", url, headers, body)?` gives the body as it comes: `while p := http_piece(s)? { }`, or `http_event(s)?` with `.name .data` for server-sent events; `http_stop(s)` cuts it off.

Parallel server with keep-alive, one worker per processor:

```
fn handle(req Request) !Response {
	return Response{status: 200, type: "text/html", body: "<h1>hi</h1>"}   // type defaults to text/plain; also headers map[str]str
}
http_serve(8080, handle)?                 // returns after Ctrl+C or SIGTERM
http_serve(8080, handle2, state)?         // handle2(req Request, s T) !Response; each worker gets a copy of state
```

`http_tls("fullchain.pem", "key.pem")?` before it (or `web_serve`) serves https, TLS 1.3 with a P-256 key; `http_to_https(80)` also sends plain http there. `http_tls_auto(AutoTls{names: ["example.com"], agree_terms: true})?` in their place gets and renews the certificate from Let's Encrypt by itself and opens port 80 too; ask the owner of the site before agreeing to its terms.

`s := http_open("127.0.0.1", 8080)?` opens a server for this machine only; `http_serve(s, handle)?` takes it in place of the port, `http_shutdown(s)` ends it from any thread, `http_port_of(s)` is its port. A program may have several.

An answer bit by bit (events, the words of a model): `c := make(chan str, 100)`, `spawn(work, c, http_gone(req))`, `return http_pieces("text/event-stream", c)`; `work` sends `"data: ${x}\n\n"` to c and closes it at the end. `http_gone(req) chan int` closes when the client has left: `select(gone, 0) == 0`.

Port 0 takes a free port; `http_port()?` returns it once the server, running on another thread, accepts connections.

`n := http_body[Note](req)?` reads JSON or a form into a struct and `http_query[Search](req)?` the query; what does not fit answers 400 naming the field. `fail http_error(404, "no such note")` answers that status with `{"error": ...}`. Any other error that leaves a handler answers 500 and goes to stderr; so does a runtime error, and the server goes on. After `http_serve` has ended, `db_close(db)`.

### std/db

`import "std/db"`: a crash-safe database in one file. `db := db_open("app.db")?`, `db_put(db, k, v)?`, `db_get(db, k) ?str`, `db_delete(db, k)?`, `db_prefix(db, p, 0) []DbItem` (`.key .value`). Rows are `map[str]str` with an `"id"`: `id := db_insert(db, "notes", db_fields(["title", t]))?`, `db_row(db, "notes", id) ?map[str]str`, `db_update(db, "notes", id, changes)?`, `db_remove(db, "notes", id)?`, `db_index(db, "notes", "user")?`, `db_select(db, Query{table: "notes", where: "user", eq: u, desc: true, limit: 20}) []map[str]str` (also `min max prefix order offset`, one more condition as `also: Query{where: "done", eq: "false"}`, a second table as `join: "users", on: "user"`, which adds its fields as `users_name`, and `group: "user", sum: "total"`, which gives rows with `count` and `sum`). Structs of int, float, bool, str, enums without values and optionals of them work as rows: `db_insert(db, "notes", note)?`, `db_select_as[Note](db, q)? []Note`, `db_row_as[Note](db, "notes", id)? ?Note`. `db_transaction(db, () => { ...; return id })?` keeps all of its changes or none. In a test `db := db_for_test()?` is an empty one that is deleted after the tests.

### std/postgres

```
import "std/postgres"
db := pg_open("postgres://user:pw@host/db")?  // a pool
pg_query(db, "select id from notes where owner = $1", [name])?  // values only as $1; maps, no NULLs
pg_query_as[Note](db, sql, [])?  pg_one(db, sql, args)? ?map  pg_one_as[Note]
pg_exec(db, sql, args)? int  pg_insert(db, "notes", note)? id  pg_script(db, SCHEMA)?
pg_transaction(db, () => { ...; return id })?
pg_code(e) == PG_UNIQUE
```

### std/ai

```
import "std/ai"
m := ai_open(url, model, key)?  // whole address: .../chat/completions or .../messages; no defaults
c := AiChat{system: s}  // a conversation
ai_ask(m, c, text)?.text
ai_ask_as[Mail](m, c, text)?  // a checked struct
t := ai_tool("weather", "City weather", weather)  // fn weather(p Place) !str, Place a struct
ai_run(m, c, text, AiOptions{tools: [t], allow: q => ok(q.name, q.input), text: s => print(s)})?  // each may be left out
ai_picture(c, bytes)?
ai_code(e) == AI_RATE_LIMIT
```

A model may be led by any text it reads: let tools do only what a stranger may.

### std/mail

```
import "std/mail"
m := mail_open(env("MAIL_URL") or "dir:outbox")?  // smtp://user:pw@host, smtps://; dir: writes Mail as .json
mail_send(m, Mail{from: "Shop <a@b.com>", to: [x], subject: s, text: t, html: h})?  // also cc bcc reply_to headers
	// files: [MailFile{name: "a.pdf", data: d}]
mail_again(e)      // may a second try work?
mail_address(s)?   // checked
```

### std/web

`import "std/web"` (has std/http, std/db, std/template, std/crypto):

```
fn handle(req Request, w Web) !Response {
	c := web(req, w)              // c.form c.files c.query c.session; 403 for a POST without the CSRF token
	if r := c.stop { return r }   // also static files under w.files
	if route(c, "GET", "/n/:id") { return web_page(c, TPL, note) }
	return web_text(c, 404, "no")  // also web_html web_json web_redirect web_done(c, Response)
}
http_serve(8080, handle, web_setup()?)?   // web_serve(port, handle, app): one request after the other, app may hold a Db
```

HTML POST forms get the CSRF field by themselves. `web_form[T](c)?` reads the form into a struct. `web_login(c, user)`, `password_hash(pw)`, `password_check(pw, h)`; before it `if web_limit(c, "login", 10, 600) { return web_text(c, 429, "wait") }`: 10 per client address in 600 seconds. A template gets a struct or map: `{{x}}` is a field, escaped for its place in the HTML, `{{#xs}}...{{/xs}}` repeats for a list or shows when x is not empty, `{{^xs}}` when it is.

Tests, without a server: `ann := guest(handle, app, w)`, `guest_post(ann, "/login", {"name": "ann"}).body` sends the token, keeps cookies and follows redirects; also `guest_get(ann, path)`, `guest_files(ann, path, form, {"photo": Upload{...}})`; `guest_send(ann, Request{...})` adds only the cookies, for the 403.

Uploads: `web_save(c.files["photo"], "photos/${id}")?`. Bodies above 1 MB need `http_max_body("/upload", 500 * 1048576)` before the server starts.

### std/ui

`import "std/ui"`, built with `lychee build --target wasm app.lych`; the page has `<div id="app"></div><script src="app.js"></script>`.

```
struct Task { id int  title str  done bool }
struct State { tasks []Task  title str  error str }

fn row(s State, t Task) Html {
	return html("<li key=${t.id} class=${when(t.done, "done")}><input type=checkbox bind=${t.done}> ${t.title}
		<button onclick=${() => { s.tasks = filter(s.tasks, x => x.id != t.id) }}>x</button></li>")
}

fn add(s State) {
	request("POST", "/tasks", json_encode({"title": s.title}), r => {
		append(s.tasks, reply_as[Task](r) catch e {      // r.ok r.status r.body
			s.error = e
			return
		})
	})
}

fn view(s State) Html {                                  // runs again after every event, reply and timer
	return html("<form onsubmit=${() => add(s)}><input bind=${s.title}><button disabled=${s.title == ""}>Add</button></form>
		${when(s.error != "", html("<p>${s.error}</p>"))}
		${when(len(s.tasks) > 0, html("<ul>${map(s.tasks, t => row(s, t))}</ul>")) or html("<p>None</p>")}")
}

fn main() {
	s := State{}
	mount("#app", () => view(s))
}
```

The text stands in the call of `html`, with every tag closed; values are escaped. `oninput=${v => { s.q = v }}` gets the value of the field, `onkeydown` a name such as `"Enter"`. `given(opt, x => html("..."))` for optionals, `raw_html(s)` for trusted HTML. `every(ms, f)`, `after(ms, f)`, `stop(id)`; `place_now()`, `set_place("/x")` for the address behind `#`; `js_call("app.toast", [text])`, `js_ask(name, args, r => ...)` for a promise, `js_give("app.open", id => { ...; return "" })`. Tests: `html_text(view(s))`.

### std/app

Server, page and Android app in one project: accounts, functions of the server called from the page, live data, the last data offline. `lychee new app DIR` writes it, `lychee dev server.lych` runs it, `lychee build --target android page/page.lych` with `app server https://...` in lychee.mod makes the app.

```
struct Notes { all fn() ![]Note  add fn(str) ! }       // shared.lych, imported by both sides

fn add(db Db, user AppUser, text str) ! { ... }        // server.lych: a function for each field; user.id, user.name are certain
app_serve(App{name: "Notes", db: db}, user => app_functions[Notes](db, user))?   // in main

fn main() {                                            // page/page.lych, with std/ui
	s := State{}
	api := app_open[Notes]()
	app_live(() => api.all()?, x => { s.notes = x })   // now, and again after every change by anybody
	app_show("Notes", () => view(s, api))
}
```

In the view `onclick=${() => app_do(() => api.add(s.text)?)}`, or `app_later("Add ${s.text}", () => ...)` for a change that waits when there is no connection; `app_then(() => api.add(t)?, () => { s.text = "" })`; `app_ask(() => f()?, got)`. The text of `fail` in a function is shown to the user; errors of the library that it passes on with `?` go to the log. Functions run one after another, each in a transaction: slow work goes to a thread that writes its result into the database. `app_rows(map(s.notes, row), "Nothing here yet.")` is a list or the text. Classes that have a look: `bar rows card soft done`, `button.quiet`. Take money as text (`dec_parse`, `dec_text`). Another language: `AppWords`. Fields may be added to shared.lych, not changed: phones have older apps.

### std/oauth

`o := oauth_setup(issuer, id, secret, "https://site/back")?`, `return oauth_start(c, o, "/")?`, at /back `u := oauth_finish(c, o)?`, `web_login(c, u.id)`.

### std/ws

`import "std/ws"`, WebSockets: a handler answers `return ws_accept(req, chat, state)`, which runs `fn chat(ws Ws, state T) !` on its own thread. `ws_read(ws)?` waits for a message (str) and fails once the client is gone; `ws_send(ws, text)?`, `ws_join(ws, "room")`, `ws_broadcast("room", text)` from any thread; `ws_connect("wss://...")?` is a client. `ws_messages(ws)` is a channel of messages for `select`. `Response{status: 200, file: path}` sends a file of any size.

### std/wire

Functions of another program (server, page, chip) called like one's own. Both import the struct:

```
import "std/wire"
struct Api {
	open fn(str) !Opened
	tail fn(str, fn(Line) !) !      // stream to the caller: out(x)?
	shell fn(chan str) !int         // from the caller; he closes it
	more ?fn() !                    // may be left out
}
wire_serve(8080, Api{open: open, tail: tail, shell: shell})?   // or return wire_accept(req, api); chip: wire_answer(api)?
w := wire_connect("ws://127.0.0.1:8080/")?   // wss://; one per thread
api := wire_use[Api](w)?
api.open("a.txt")?.text
api.tail("a.log", x => println(x))?   // failing in it ends the stream
w.limit = 5000  // ms per call
```

`wire_max_conn(bytes)`, `wire_max_all(bytes)` before the server: what calls under way may hold (128, 256 MB). Encrypt with `http_tls`.

`lychee wire release api.lych 1.0` keeps the types; later builds report E054 where old programs would not fit. `LYCHEE_WIRE=file` records, `lychee wire read file` shows.

### extern

`extern "winsqlite3.dll|libsqlite3.so.0" "sqlite3_libversion" fn version() int`: a function of a C library, for Windows and Linux; parameters `int float f32 ptr` (`ptr` takes a str, a list or an int) and functions `f fn(int, int) int`, results also `i32 bool`. A C pointer that comes back is an int. `extern struct`, `out n u32` and `extern "x.dll" { fn ... }`: `lychee spec full`.

`lychee build --lib fruit.lych` makes `fruit.dll` or, with `--target linux`, `libfruit.so`, with `fruit.h` for C and `fruit_ctypes.py` for Python. It gives every public function of that file; they take and return `int float bool str ?str []byte []int []float`, structs of plain fields and lists of those. `[]int` and `[]float` arguments are the caller's own memory (NumPy), without a copy: what the function changes, the caller sees. After an error, also of a check, C gets 0 and `fruit_error()` the text; Python an exception. `fruit_free(p)` for every address that C got.

### std/log

`import "std/log"`: `log_info("paid", {"order": "${id}"})` (or a struct, or `""`), `log_debug log_warn log_error`; `log_setup("debug", true)?` (level, JSON), `log_id(id)` per thread, `log_count("orders", "", 1)`, `log_time("mail", "", start)` with a `time_ms()`, `log_metrics()` for Prometheus.

### std/jobs

`work` can run twice for a job.

```
import "std/jobs"
job_add(db, "mail", m)?
fn work(job Job) !str { }  // no db; job.kind job_data[Mail](job)?
fn done(db Db, job Job, out str) ! { }
j := jobs_new(db, work, done)?
jobs_daily(j, "tidy", "06:00", zone)?  jobs_every(j, "x", 60)?
jobs_run(j)?  // jobs_serve(j, chan, on)?
```

### std/net

```
import "std/net"
c := net_connect(host, port)?  // net_connect_tls; net_tls(c, host)?
net_write(c, data)?  net_read(c, n)?  net_read_line(c)?
net_read_some(c)?  // "" at end
l := net_listen(port)?  net_accept(l)?
id := net_identity(cert_pem, key_pem)?  net_tls_accept(c, id)?  // TLS server, in c's thread
net_self_signed(names, days)?  // .cert .key, PEM; clients: net_trust(name, cert)?
u := udp_open(0)?  udp_send(u, host, port, s)?  udp_recv(u, ms)?.data
put_u32(buf, v)  get_u32(s, at)
```

### std/serial

`import "std/serial"`: `serial_ports()` (`.name .usb .text .number`), `p := serial_open("COM3", 115200)?` (or `"/dev/ttyUSB0"`, or a USB id `"10c4:ea60"`), then as std/net: `serial_write(p, data)?`, `serial_read_line(p)?`, `serial_read(p, n)?`, `serial_read_some(p)?`, `serial_wait(p, ms)? bool`, `serial_timeout(p, ms)?` (30000 at first), `serial_close(p)`. Also `serial_lines(p, dtr, rts)?`, `serial_speed(p, n)?`, `serial_clear(p)?`.

### std/math

`import "std/math"`: `PI E pow(x, y) exp ln log2 log10 sin cos tan asin acos atan atan2(y, x) hypot` on floats; on ints `gcd lcm mod(a, m)` (never negative for m > 0) `ipow(b, e) isqrt pow_mod(b, e, m) inv_mod(a, m) is_prime choose(n, k) clamp(x, lo, hi)`.

### std/heap

`import "std/heap"`: `h := Heap[int, str]{}` (key type, item type), `heap_push(h, key, item)`, `heap_pop(h)` gives the item with the smallest key, `heap_key(h)` that key, `heap_len(h)`. 

### std/deque

`import "std/deque"`: `d := Deque[int]{}`, `push_back push_front pop_back pop_front deque_len`.

### std/pack

`import "std/pack"`: `pack_f32(out, at, xs, from, to)` writes `xs[from..to]` as 32-bit floats into the `[]byte` out from byte `at` on, lowest byte first; `pack_i32`, `pack_u16` the same for `[]int`. out must be long enough. One number: `f32_at(b, i)`, `f32_set(b, i, x)`, `i32_at`, `i32_set`, for a `[]byte` as a list of 32-bit numbers.

### std/linalg

`import "std/linalg"`, NumPy's names: `a := mat([[2, 1], [1, 3]])` is a `Mat{rows, cols, data}`, a vector is a `[]float`; `a.get(i, j)`, `a.set(i, j, v)`, `matmul(a, b)`, `matvec(a, x)`, `transpose(a)`, `dot(x, y)`, `norm(x)`, `solve(a, b)?`, `inv(a)?`, `lstsq(a, b)?`. Also `det solve_mat lu qr cholesky eigh eig eigvals svd pinv matrix_rank null_space cond expm lsq_linear`, and `std/sparse`: `lychee doc eig` says what one returns.

### std/sparse

`import "std/sparse"` (has std/linalg), SciPy's names: `a := csr(rows, cols, row, col, data)` from three lists of the same length, `spmv(a, x)`, `cg(a, b, 1e-10)?` for symmetric positive definite, `gmres(a, b, 1e-10)?` for others, `spsolve(a, b)?` direct, `to_sparse(m)`, `to_dense(a)`, `sp_transpose(a)`.

### std/solve

`import "std/solve"`, SciPy's names: `brentq(f, lo, hi)? fsolve(f, x0)? quad(f, a, b)? minimize(f, x0)? roots(c)?`, `solve_ivp((t, y) => [-y[0]], [0, 5, 10], y0, 1e-6)?` (y at each time), `linprog(c, Limits{a_ub: rows, b_ub: b})?.x`, `curve_fit((x, p) => p[0] * x, xs, ys, p0)?.popt`, `cubic_spline`.

### std/special

`import "std/special"`, SciPy's names: `erf erfc erfinv gamma lgamma beta(a, b) betaln gammainc(a, x) gammaincc betainc(a, b, x) gammaincinv(a, p) betaincinv(a, b, p)`.

### std/stats

`import "std/stats"`, SciPy's names, on []float or []int: `mean(xs)? median stdev variance percentile(xs, 95)? describe(xs)? correlation(xs, ys)? linregress(xs, ys)?` (`.slope .intercept .stderr .pvalue`), `histogram(xs, 10)?` (`.counts .edges`), `ttest_ind(xs, ys, false)?.pvalue mannwhitneyu`, `mean_ci(xs, 0.95)?.low`. `norm_dist(mu, sigma)?.cdf(x)`, `pdf ppf(p) rvs(n)`, also `t_dist chi2_dist binom_dist poisson_dist`.

### std/fourier

`import "std/fourier"`, NumPy's names on []float: `s := rfft(xs)` (`s.re s.im`), `irfft(s, len(xs))`, `fft(Spectrum{re: a, im: b})`, `ifft`, `magnitude(s)`, `rfftfreq(n, d)`, `convolve(a, b)`, `correlate(a, b)`, `welch(xs, fs, 256)?` (`.freqs .power`), `hann(n)`, `firwin(101, cutoff, fs)?`, `lfilter(b, a, xs)?`.
