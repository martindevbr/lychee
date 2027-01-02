# Changelog

Each release on GitHub takes its notes from the section of its version here. Before tagging `vX.Y.Z`, rename "Unreleased" to `X.Y.Z` and set the same version in `VERSION`.

## 0.53.0

New:

- **Types of your own over a plain one:** `type Cents int` makes a type over `int`, `float`, `byte` or `str` that mixes with no other, so cents and metres cannot be added by mistake. It costs nothing at run time and is its base in JSON, in databases and for `build --lib`. A `Dyn` becomes one only by name: `Cents(d.price)`.
- **Apps for iPhone:** `lychee build --target ios` makes an app from a program with pages, on any system and without Xcode. It was tried in the simulator only (iOS 18.5, 26.2 and 26.5), not yet on a real iPhone. `-o NAME.ipa`, `LYCHEE_IOS_KEY` and `LYCHEE_IOS_PROFILE` sign it for a phone. An app without `app allow internet` reaches nothing but its own files, with the exceptions that `docs/IOS.md` names, and opens a link only after a touch or when the user agrees to the address shown. `docs/IOS.md` names what is missing.
- **`std/phone`**, for apps on Android, and in part on iOS: share a text or a file, where the phone is, a screen that stays on, a touch that the hand feels, and whether the app is in front. On Android also what other programs share with the app, and work now and then while it is closed. Tried on emulators of Android 13 and 16, not yet on a real phone.
- **New lines of `lychee.mod`:** `app screen full landscape`, `app receive text images files`, `app text fixed`, and `app allow location`, `camera`, `microphone` and `background`. `docs/IOS.md` says which iOS has. An app with a camera also installs on a phone without one.
- `notify_touched` tells which notification brought the user to the app. `peer_hear` listens to what servers in the network of the phone send to everybody.
- **`std/pdf`** writes PDF files with text, tables and images.
- **A file for one system:** `name.linux.lych` stands in for `name.lych` on Linux, and likewise for the other systems and chips.
- `is_utf8(s)` says whether a text is whole UTF-8.
- `lychee spec ios` and `lychee spec tests`.

Changed:

- **`lychee add` looks at a package for every system**, each file alone and as part of its directory. What it can do only on Linux or only on a chip is shown on Windows too. What could not be looked at is `unknown`, with the reason. It ends in a bounded time. What the `main` of a package's file does has lines of its own. It is a first look: what counts for a program is `lychee can`.
- `lychee get` looks again at locked packages that have files for one system. It does so once and notes that in the last line of `lychee.lock`, until the lock or the version of Lychee changes. After adding a package to others, run `lychee get` once and commit the lock. `can --since` and `review` compare the other systems too.
- **Chips:** what a function held when `attempt` caught its error is found and freed, also after a call that filled the memory. It takes up to 37 ms in the worst order tried; `LYCHEE_LOST=0` when building leaves it out. `LYCHEE_LOST=check lychee test --target esp32c3` lets memory requests fail one after another and stops at the first use of an object that was freed.
- `xs.push(x)` adds to the list also in a program with a `push` of its own, unless the first parameter of that one can be a list.
- A generic function called with a type that lacks what it needs is reported at the call. `mut x := 0` and `list << x` get a message that says what to write.
- The editor shows what is wrong with `lychee.mod` in that file.
- The first page of `lychee spec` is clearer.
- **Android apps:** sound begins without a touch. A page that asks for the place without `app allow location` gets a no at once. More kinds of key files stay out of an app, on iOS too.

Needs a change in some programs:

- A file whose name already ends in the name of a system, such as `name.linux.lych`, now belongs to that system only.
- Imports from a package need a plain path: `x/k/.`, `x/./k` and `x//k` are errors.
- A `lychee.mod` that asks for a newer compiler is refused, with the version and `lychee upgrade`. So is a line that holds no version.
- An `app name` with control characters or broken UTF-8 is refused.

Fixed:

- **Security, Android apps: build them again and give out the update.** In an app without `app allow internet`, `app server` and `app allow peers`, a page could open another program, such as the browser, with an address of its choice and without a touch. Now that needs a touch in the last three seconds, or a yes to the address shown.
- **Security, apps with `app allow peers`:** when the app was stopped at a bad moment, when the phone was full, or when the app had two screens, the page of a new server could find what the page of the one before had kept. After the update users sign in to their server again.
- An Android download that broke off no longer stops the later ones.
- `std/wire`: a call right after an answer is no longer refused.
- The check for pins used twice no longer gives up early.

## 0.52.1

**A security release. If a program of yours makes pages with `std/template` or `std/web`, or serves files with `std/web`, build it again with this version and put it in the place of the old one.** Most programs need no other change. A few kinds of templates are refused from now on, as said below: the compiler finds them in constants, and the others, such as templates read from files, fail when they are rendered, so render each of those once before you go online. Programs without these modules are not concerned.

Security:

- `std/template`: in some templates a value from a user could leave its place in the page, and so run a script there. What a value may write in scripts, addresses and attributes without quotes is stricter now.
- `std/web`: on Windows a request could reach files of the public directory that are kept back, those whose name begins with a dot. Names that Windows takes for devices are refused in more spellings, in `std/zip` too.
- `std/web`: the CSRF field goes only into forms that can send to no other site. A form with a `formaction` or a page with a `<base>` elsewhere gets none.

Changed:

- A template with a value where no escaping can make it safe is refused: by the compiler when it is a constant, and with an error when it is rendered otherwise. The message says what to write instead. These are a value as the name of a tag (`<{{tag}}>`; `<h{{level}}>` stays right) or of an attribute that has a value (`{{name}}="{{x}}"`; `data-{{name}}=` stays right), as the scheme of an address (`{{scheme}}://`, `{{base}}:{{port}}`), in a `javascript:` or `data:text/html` address, as the type of a `data:` address (`data:{{mime}};base64,`; write `data:image/png;base64,`), in `srcdoc`, and behind a section that opens a quote, a comment or a script which it does not close. [All of them](docs/modules/template.md), with what to write.
- An address that begins with a section around a value and falls back to one with a scheme of its own, as in `src="{{#photo}}{{photo}}{{/photo}}{{^photo}}https://example.com/none.png{{/photo}}"`, is refused too, although it was right. Write the `{{^photo}}` part first, or a section around each whole `src="..."`.
- The CSRF field goes only into forms that are part of the page itself. A form with the method post inside a `<script type="text/template">` or in a text of JavaScript gets none any more, and is answered with 403 when it is sent: write `{{{field}}}` with `csrf_field(c)` into it.
- Two things are looked at when the page is written, and give an error there: the level in `<h{{level}}>`, which must be 1 to 6, and a `{{{value}}}` in the name of a tag, which may not make it `script`, `style` or `textarea`.
- A page with a `<base>` that names another host than the request gets no CSRF field, also when a proxy has changed the `Host` header. Let the proxy pass it on, or write `{{{field}}}` with `csrf_field(c)` into those forms.
- In scripts, values are written with `\u00HH` for spaces and signs, which JavaScript and JSON read as before. A program that compares the text of a page may see the difference, and an empty attribute without quotes is now `""`.
- A program with pages of `std/web` or `std/template` is about 30 KB larger.

## 0.52.0

New:

- `lychee test --own FILE...` runs only the tests written in the files and directories named, not those of what they import. The last line says how many it left out, and a file without tests of its own is an error.

## 0.51.0

New:

- `std/net` has the server side of TLS: `net_tls_accept(c, id)` turns a connection of `net_accept` into one with TLS 1.3. `net_identity` makes the `id` from a certificate and its key, `net_self_signed` makes both, and `net_fingerprint` gives the SHA-256 of a certificate, to compare.
- `net_cert(c)?.version` is 13 on a connection with TLS 1.3 and 12 with 1.2, for clients that want nothing older.

Changed:

- Windows: connections to a host named with `net_trust`, also `https://` and `wss://`, go through Lychee's own TLS client and no longer through SChannel. So they have TLS 1.3 on Windows 10 too, which a Lychee server needs. With TLS 1.2 that client takes only the ciphers that it takes on Linux (ECDHE with AES-GCM or ChaCha20-Poly1305). All other hosts stay with the TLS of the system and its certificates.

Repaired:

- A program with `std/db` and `std/wire` could stop for ever when a database came back after an error of the disk: both used the same words of shared memory.

## 0.50.0

New:

- A field of a struct may have a value of its own: `struct Look { rough float = 0.5 }`. A literal that leaves it out gets it, `json_decode` too, and an enum or a function in such a field need not be given any more. A value that would make itself again without end is an error.
- `xs[a..b] = ys` puts the elements of a list in the place of as many others, with one copy of memory where they are numbers. The two may overlap in one list.
- `clear(xs)` empties a list or a map and keeps its memory for what comes next.
- `|= &= ^= <<= >>=` change bits in place.
- `std/pack`: `f32_at`, `f32_set`, `i32_at` and `i32_set` read and write one 32-bit number of a `[]byte`: a list of them in half the memory of a `[]int` or `[]float`.
- `lychee profile --target wasm` names the functions that take the time in a WebAssembly program, run by node.
- `lychee doc` answers for several names, modules and plain words in one call.

Faster:

- `std/db`: queries without an index prepare their conditions once and test a row where it lies, and an order with a limit keeps only the best rows.
- P-256 signatures take a quarter less time.
- `http_get` of the same URL again needs a third fewer instructions.
- `json_decode` into structs takes the short way for texts with spaces behind `,` and `:` too, and `std/web` does not open a session cookie again that it has just seen.

Repaired:

- An http server that is asked to end no longer loses a request that has already arrived, and a client that is connected and has asked nothing yet gets a second for it on every system. One that begins its request slowly after that holds the end up for a second, not ten.
- macOS: `proc_start` and `proc_open` in a program with limits in `lychee.mod`: the started program sometimes ended with code 2 before it began.

## 0.49.0

New:

- `std/pack`: `pack_f32(out, at, xs, from, to)` writes a part of a `[]float` as 32-bit floats into a `[]byte`, for WebGPU, sound and files; `pack_i32` and `pack_u16` do it for ints. 100,000 matrices take 1 ms.
- `time_us()` is in the core, on every system: the clock of `time_ms()` in microseconds. Until now only `std/chip` had it.
- `assert_stops("index out of bounds", () => { f(xs) })?` tests that a call stops the program with the right message.
- `std/regex_full`: patterns with lookahead, lookbehind, `\1`, names for groups and the letters of all languages. A search that would take too long is an error, never a wrong "no match".
- `lychee review COMMIT` says in at most 40 lines what somebody who approves a change should look at: what the program can reach now, what is new or gone, which tests fail or are missing.
- `lychee test --changed COMMIT` runs the tests that reach what changed, and names the changed functions that none reaches.
- `f() or none` makes an optional of a call that may fail.
- `proc_run(args, options)` in `std/proc` runs a program in the place of this one: Ctrl+C and the end of this program go on to it. `lychee run` and `lychee test` do that, so a server that they started no longer stays behind.
- `std/args`: options may stand before the command, and after a mistake only the usage that matters is shown. `pad_left` takes the character to fill with.
- The first page of `lychee spec` shows the whole library in one look.

Changed:

- On Linux `lychee test` ends with code 137 when the program under test was killed; it was 1.
- A built program whose `main` ends with an error prints only the error. The line below it that says where stands under `lychee run`, `test` and `dev`, or with `LYCHEE_TRACE=1`.
- A mistake in the syntax no longer hides the other errors, and more messages carry the exact repair.
- `lychee edit` refuses a step that leaves its definition open.
- `[]f32` is an error that names `[]float` and `pack_f32`. It was taken without a word as a list of 64-bit floats.

Faster:

- Loops over many large lists: up to 25 times, natively and as WebAssembly, because the lists no longer push each other out of the caches.
- A matrix in a list times a small vector in a loop makes no objects: 7 to 12 times as fast.
- ARM64 (Linux and macOS): the sum of a list of ints takes less than half the time, and several other loops over lists of numbers 12 to 74 % less. Measured on a Neoverse N2.
- Functions that call themselves are expanded deeper, and walking a tree counts far fewer references.
- `std/db`: queries, and rows that become structs, with fewer copies and no sort where all rows share the value. Pages that keys fill in order stay full, so such a database is smaller.
- A page of `std/app` looks up its session again only after something was written.
- More slices and loops over the pieces of a `split` make no texts.
- Programs leave out fields that nobody sets: one with a database that never groups or sums is 10 KB smaller.

Repaired:

- `std/db` takes keys of 992 to 999 bytes with short values.
- `make_dir` in several programs at once: a parent directory that another one makes at the same moment is no error.
- macOS: programs started while SIGCHLD or SIGUSR2 was blocked are told of the end of their own programs, and a terminal is no longer emptied after its program has ended.
- macOS: when the stack is full inside a function of the system, such as the clock, the error says so and names the calls. One time in four it said "invalid memory access in ?".

## 0.48.0

New:

- **Programs for macOS on Apple silicon:** `lychee build --target macos-arm64 main.lych`, from any system, without Xcode: the compiler writes the file and its signature. `lychee` itself runs there too. C libraries (`extern "libx.dylib"`), callbacks, `build --lib`, serial ports and `lychee profile` work there. New and little tried; docs/MACOS.md has what differs from Linux.
- **Exact amounts:** a `Decimal` goes wherever a number goes: `b.total += r.amount`, `x > 0`, fields of database rows, JSON, forms and `bind` in pages, where people type `1.234,50` or `1,234.50` as their language writes it.
- `T{...e, x: 1}` takes the other fields from e, a value of any struct.
- Database rows hold enums without values. `db_for_test()?` is a database for one test.
- `app_functions[Desk](db, user)` fills the functions of an app by their names, `app_rows(rows, "Nothing here yet.")` shows a list or a sentence. New: examples/booking.
- `lychee can main.lych` says what a program and its packages can reach: files, network, programs, C code, pages and pins, each with its place. `lychee can --since COMMIT` says what a change added; it ends with code 1 if there is something new, 2 if it cannot tell.
- Limits for a run: `lychee run --only "read data net api.example.com time 10s memory 200MB" main.lych`, or `allow` lines in lychee.mod. What the compiler can see is refused before the start (E055); otherwise the program stops at the first thing outside (code 4) or when the time is over (124). There is no limit of memory on macOS, in WebAssembly and on chips. See docs/CAPABILITIES.md for what they do not promise.
- `extern struct` describes a struct of a C library, and `out` parameters bring values back.
- `pty_open` starts a program in a terminal of its own; `RunOptions{leaves: true}` lets go of what a program leaves running.
- Before `or`, a JSON value of another kind counts as missing: `d.title or ""` is a text whatever the sender wrote.
- `html("...")` inside another may have several lines.
- A map literal can be the value of a `catch` block: `f() catch e { {"a": 1} }`.
- A `parallel for` inside a turn may read what all turns see. On the ESP32-S3 it uses both cores.
- Apps for Android: files and the camera, `std/notify`, bundles for Google Play (`.aab`), signing with RSA keys of other tools, `app server`, `app link`, `app allow downloads`. Nothing of an app goes into backups.
- `std/peer` with `app allow peers`: servers whose certificate a person has accepted, and the search for them in the same network.
- `http_try(tries, method, url, headers, body)` asks again after an error that may pass, and waits as long as the server says.
- `files_below(dir)` lists the files of a directory and all below it; `read_dir` gives kind, size and time of the entries.
- `date_parse` reads names of months and offsets (`%b`, `%z`), as in the logs of web servers.
- `db_transaction` takes functions that return nothing.

Faster:

- `check`, `build`, `run` and `test` start faster: the compiler carries the standard library already read and mostly checked. The first answers in an editor take about half the work.
- Loops without the checks that a compiler can prove, and small loops written out: nested loops over lists and tables.
- Walking tables by column, `xs = filter(xs, ...)`, comparing a slice of a text, sorting texts that begin alike or with a comparing function, loops over maps.
- `split` by one character, `trim` and `parse_int`.
- Sending structs and enums between threads, for values with many types several times.
- Programs with `parallel for` are smaller.
- The HTTP client needs a third fewer instructions and half the objects for each request.
- Freeing lists and structs, and comparing texts.
- `split` whose pieces are only read makes no texts.

Repaired:

- After `attempt` has caught an error, function literals written in a call and what only they captured are freed; a failed `parallel for` leaves nothing of its own behind.
- `heap_push` and `heap_pop` were refused inside `parallel for`.
- `std/regex`: patterns that are too long or too deep, or whose parts are repeated too often, are an error at once instead of taking seconds. A pattern has at most 100 groups.
- On Windows, `sleep` and `RunOptions.timeout` ended early when they were longer than 49 days.
- The HTTP client never sends a POST or PATCH a second time by itself, unless it has an `Idempotency-Key`. It uses a kept connection again only when nothing is left on it, and refuses a `Content-Length` that does not fit the body.
- `replace_file` keeps who may read the file. On Windows, paths longer than 260 letters and names that end in a dot or a space work.

## 0.47.0

New:

- `std/app`: server, page and Android app in one project, with typed calls, accounts, live data and changes that wait for a connection (`app_later`). examples/shopping is a household list in 2,100 tokens, examples/expenses has the money of a group in 1,570.
- `http_body[T](req)?` reads JSON or a form into a struct, `http_query[T](req)?` the query; what does not fit answers 400 with the name of the field. `fail http_error(404, "...")` answers that status from any function below the handler.
- On Linux, https, `wss://` and std/net also reach servers that speak only TLS 1.2 (ECDHE with AES-GCM or ChaCha20-Poly1305), and P-384 key exchange works. An incomplete certificate chain names the missing certificate and its address.
- A key of a map may be a struct of plain fields, an enum without values, a bool or a byte: `seen[Cell{x: 1, y: 2}] = true`.
- ESP32-S3: `spawn`, channels, `select` and `wait` use both cores. Tried in the simulator only.
- Libraries in Lychee (`build --lib`) also for Linux on ARM64.
- `break` and `return x` work in `parallel for`: the first turn that ends the loop counts, on any number of processors.

Faster:

- `out += text` in a loop takes time in proportion to the text, not to its square; also for fields, elements, keys and functions that get and return the text.
- `spawn` and `wait` take about a microsecond when a thread has just ended, instead of 85: the next one takes over its system thread.
- Small structs, optionals and enums that stay in their function live in registers: code with small vectors is up to 5 times as fast.
- Float code with many constants keeps what it computes in float registers.
- A struct of numbers that replaces another in a field or a list uses its memory when nothing else holds it.

Repaired:

- Windows on newer processors (with AMX): a thread that did something forbidden, or whose DLL did, could end the program without a word, also inside `attempt`. In 0.46.0 only. A thread that waits takes about 50 KB for it instead of 35.
- `parallel for` over a list went over too few elements where a variable of the program was called `len`.
- A function that got a list of constants, changed it and also read the length of one of its texts kept the changes for its next call; in `parallel for` two threads could change the same list. Since 0.30.0.
- Linux: a program begun with `start()` in a thread is no longer killed when that thread ends.
- `xs[...] += v` and `m[...] += v` run a call inside a struct, a built text or a list in the place once, not twice.
- A `parallel for` that ends with an error no longer leaves that error's text in memory.
- Linux: when several threads wait for one program, or one kills it, each `wait_proc` gives its exit code.
- After `attempt` caught a stack overflow, a text that was being made longer could end in wrong bytes.
- The editor showed an enum of another file with a number of the compiler behind its name.
- JSON without declared types: `d := json_decode[Dyn](text) or return` went on with null when the text was no JSON, `json_decode[Dyn](text) or "x"` and `m["key"] or "x"` on a `map[str]Dyn` stopped the program instead of giving the default (since 0.46.0, the first release with `Dyn`).
- `d.title or ""` gives the default also when the title is a number or anything but a text, where it stopped the program (since 0.46.0): a request of any shape is read with a default for each field. So does `d.title or return` where a text is needed.

## 0.46.0

New:

- `parallel for` and `parallel_map`: loops on all processors without copies; the compiler refuses data races. Sums of floats are the same on any number of processors.
- `lychee build --target android` makes a signed Android app of a program with `std/ui` or `std/js`, about 45 KB for a small one, without the Android SDK or Java. Its name, picture, colour, files and internet access are `app` lines in `lychee.mod`; by default it has no permissions. Tried on emulators, not on a phone; `lychee spec android` has the rest.
- Programs for Linux (x86-64 and ARM64) call C libraries with `extern "libx.so.1" fn ...`, with glibc or musl. One declaration may name the library of each system. Programs without `extern` stay static. `f32` works in `extern` declarations and in the callbacks they take.
- `lychee build --lib x.lych` makes a `.dll` or `.so` for C and Python, with a header and a ctypes module. Its functions take and give numbers, texts, bytes, lists of numbers, structs of plain fields and lists of those.
- `std/serial`: serial ports on Windows and Linux. `lychee flash` and `lychee monitor` put programs onto an ESP32-S3 or ESP32-C3 without esptool and show what they print; so far tried against a simulated chip only. A chip with a program that is not from Lychee is left alone unless told otherwise.
- Chips: `on_pin`, `on_button`, `every`, `after` and `wait_events` run functions while the program waits, and the compiler warns of a loop that never lets them. A watchdog, deep and light sleep, `woke_by`, and `chip_mhz` up to 240 MHz on the ESP32-S3. All of this was tried in the simulator only.
- `Dyn` of `std/json`: JSON without declared types. `d := json_decode[Dyn](text)?`, then `d.user.name`, `d.rows[0]`, `d.size or 10`; each value is checked where it is used. `{"id": 5, "tags": ["a"]}` makes one.
- `a or b`, where b is an optional too, gives the first that has a value: `when(x, "a") or when(y, "b") or "c"`.
- `create_file(path, data)` of `std/fs` makes a file only if nothing is there, in one step also with many programs at once, and only for this user on Linux. `path_kind` and `file_mode` say what is at a path.
- `lychee map --target wasm FILE` says which functions take the bytes of a module.

Changed:

- Loops over `split` and `lines` make no list, short texts take half the memory, and cutting a long text from the front no longer copies the rest each time: counting the words of many files on all processors is about twice as fast.
- Writing JSON takes a third of the time.
- A thread that waits takes about 32 KB of private memory on Windows, where it took 160.
- Pages of `std/ui` load a third to a half less: a small loader of their own, traces in a file that is fetched only after an error, shorter code, and JSON read by the browser. `bind` works on fields of a `Dyn`.
- On Linux x86-64 reading the clock needs no system call.
- Freeing trees of small objects and dividing large numbers of `std/big` are faster.
- `file_exists` is true for a file that is there and cannot be read. It was false, so that a program could write over it.
- The smallest programs for Windows are 1 KB larger.

Corrected:

- `std/web`: two servers that started together for the first time could each make a key for sessions, and a key that could not be read was replaced.
- `std/ws` on Windows no longer ends a connection over a slow line while a large message is still arriving.
- `std/fs` refuses names with a zero byte, which used to open another file.
- `lychee dev` keeps a `.wasm` beside a page that it did not write.
- Chips: the watchdogs of the boot code are really turned off on the ESP32-C3.

## 0.45.0

New:

- The compiler checks pins, buses, memory and the board of a chip before anything is flashed (`E053`): a pin used for two things, one the flash memory needs, a bus speed that cannot be. `build` names the pins and the deepest stack. New: `chip_board`, `pin_allow`; none of it adds a byte.
- `lychee start "words of a task"` prints a tested example close to it, with the signatures it needs, in at most about 500 tokens. `lychee spec` is 46% shorter: what a clear error teaches anyway is left to the error. Whether whole sessions cost less has not been measured yet.
- `lychee dev main.lych` runs a program and starts it anew when its files change: requests wait instead of failing, the last good version goes on while there is an error, and pages load again by themselves and show the error. `lychee dev --wait` tells scripts and agents when a change is built, with its errors. Programs with `std/ui` are built and served too. It answers only under localhost (other devices: `LYCHEE_HOST`) and never overwrites a `NAME.js` that it did not write.
- **`std/ui`, interactive pages without JavaScript,** for programs built with `--target wasm`. A view is a function of the state, written as HTML with values in it: `html("<button onclick=${() => { s.count += 1 }}>${s.count}</button>")`. The compiler checks the tags, the places of the values and the types of the handlers; texts are escaped; after an event only what changed goes into the page. With requests, streams, timers and calls to and from JavaScript, under a Content-Security-Policy without `unsafe-eval`. `lychee spec ui`, `examples/ui`.
- `lychee run --record FILE` (also `test` and `build`) writes down all that a Linux program gets from outside; `lychee replay FILE` repeats the run exactly, on any system, without its files or network. On Windows the program runs in WSL. A recorded server is 3 to 6 times slower, since its threads take turns.
- `lychee replay` answers questions about that run: `--why`, `--at LINE EXPR`, `--changes LINE NAME`, `--lines`, `--last N`; `--edited` tries changed files on it. A recording holds what the program read: treat it as secret. Values of environment variables are left out unless the name is known to be harmless; `--keep NAME` records them, and `replay` names what is missing.
- `m := {}` can begin a set or a count: `has(m, k)` and `delete(m, k)` may come before the first value, and `m[k] or 0` shows the type.

Changed:

- Maps of up to 8 entries are one block of memory: making and freeing one takes 30% less time. In `std/db`, reading rows through an index takes 40% less time and inserting into a table with an index 17% less.
- Loops check less: comparisons and list bounds that the compiler can prove are left out in more cases, also when the length of a list is known from `make`. The rules were found by a search and are proven for all values (`tools/superopt`).
- `make([]T, n, v)` with a negative n stops the program, as `make([]T, n)` does; it gave an empty list.
- The compiler is built and mostly tested by programs in Lychee, without Python: `lychee run tools/build.lych`.
- On Windows, servers of a program started with `lychee run` listen on this machine only, as with `lychee test`, so the firewall no longer asks. `LYCHEE_HOST=0.0.0.0` lets other machines in. Built executables are as before.
- The bytes of texts and lists of numbers in a program can no longer be overwritten, by a DLL or by a fault: such a write ends the program with a report. A text literal given to a DLL as a buffer to write into stops the program now; use `make([]byte, n)`. The report names the repair.
- Windows: a thread begins with 16 KB of its stack in place of 64; 200 waiting threads take 33 MB in place of 43.

Corrected:

- Windows: a second stack overflow near the end of the stack no longer ends the program silently on processors with AVX-512 or AMX, nor in a function called by a DLL.
- After `attempt` had caught a stack overflow near the end of the stack, the next one could end a program on Windows without a message, or leave one on Linux running for ever. Also in earlier versions.
- `[]` inside a constant list, and beside elements that show its type.
- `dec_of_units` with negative places.
- A type that is missing is one error now, and not one more for each of its fields.
- In the interpreter, the trace of an error caught by `attempt` went on to `main`.
- Windows: arguments, environment variables, file names and directories keep all their letters also in a program whose manifest was replaced, for example by a tool for icons. Before, letters outside the code page of the system became "?" without an error.

## 0.44.0

New:

- `std/wire`: functions of another program (a server, a page, a chip) are called like one's own, with their types checked, streams both ways, cancelling and time limits. The format is in docs/WIRE.md. `wire_max_conn` and `wire_max_all` limit what the calls of one connection and of all may hold. Over a line (a chip) the values are numbered, so a lost one fails the call, and `w.silence` limits how long a stream may say nothing.
- `lychee wire release` keeps the types of an interface, and a build reports E054 when released programs would no longer fit. `lychee wire read` shows recorded calls.
- The simulator of the chips shows an answer before it waits for the next line.
- `lychee context NAME` prints what a change of a function or type needs: its source, types, signatures, users and tests, cut at `--tokens`.
- `lychee edit` changes, adds, deletes and renames definitions by name, all or nothing, and checks the result. `--test` runs the tests that reach the change. An edit cut off by a crash is finished by the next one.

Corrected:

- A thread that nobody waits for leaves nothing behind in the thread that started it; before, 8 bytes each. A second `wait` for a thread that has long ended may now return instead of being an error.
- E022 for a left-out function or channel no longer speaks of enums only.
- On chips, all data is whole after `attempt` has caught a stack overflow, and the program goes on collecting values that refer to each other. Before, the heap could be damaged. It costs about 1.5% in loops that do little but allocate, and 160 to 200 bytes of flash.
- On chips, objects that point at each other were no longer freed after a peak of memory, and the search for them could itself end a program that had enough memory. It counts first what it needs, runs only where it fits, and asks for 1,536 bytes of stack. Firmware of programs with such types is some 4 KB larger; others are unchanged.

Known: on Windows, a program that has caught a stack overflow with `attempt` near the end of its stack can end without a message at the next one, also in earlier versions. The repair is under way.

## 0.43.0

New:

- A struct literal may leave out a field that is a struct, when all fields of that struct may be left out.
- `lychee fmt` leaves out directories named `target`.
- `catch { ... }` without a name for the error, as `catch _ { ... }`.
- `current_dir()` in std/fs.

Corrected:

- On chips, a trap that `attempt` caught could damage live data when the heap was full, on the ESP32-S3 with every kind of trap. The report of a trap now has 1,024 bytes of its own, only in programs that use `attempt`; their firmware is 200 to 500 bytes smaller.
- On the ESP32-S3, `attempt` ended the program when it caught an error with not one free block left.
- On the ESP32-S3, the report of a caught trap could start the search for rings and need more than its place. It does not search any more, and `run --target` stops a program whose report needs more.
- Threads that nobody waits for give back their handle and their memory.
- A server that is asked to end answers the requests that have already arrived, on Windows also the connections that wait to be accepted.
- A function literal that captures values and goes to another thread is a compile error where the text shows it.
- A public function named `close`, `send`, `recv`, `spawn`, `wait` or `contains` in a package no longer hides the call of the language in other files, and a function named like a method of another language (`add`) is no longer called in files that do not see it.
- A list of 32 GB or more could be laid over other data of the program when the heap had been large before. It is made in memory of its own now, or the program ends with "out of memory".
- Traces show function names as written, also when two files define the same name.

Known: on chips, data may be damaged after `attempt` has caught a stack overflow, also in earlier versions. End such a program and let it start again, rather than go on.

## 0.42.0

New:

- **Names in a row may share a type:** `fn f(a, b int)`, `struct P { x, y int }`. In `(a, b int) => ...` the type now counts for both names.
- **`match` also works on int, byte and str,** with literals and constants as arms and an `else`: `match n { 1 | 2 { … } else { … } }`.

Faster and lighter:

- **An empty list costs the same in every spelling.** `[]`, `make([]T, 0)` and a list field left out are made in place, and `{}` is as cheap as `make(map[K]V)`.

Corrected:

- With `LYCHEE_INTERP=1` a program could end with "out of memory" although half of its memory had been given back: regions beside each other are now joined.
- `lychee add` wrote empty `version` and `lychee` lines into a `lychee.mod` that had none, and the next command refused the file. It now writes only the lines that have a value.
- The programs in C, Rust, Go, Java, JavaScript and Python that Lychee is measured against moved to a repository of their own, [lychee-comparisons](https://github.com/martindevbr/lychee-comparisons).
- Lists of empty lists without a type, such as `println([[]])` or `id([[]])`, compiled and printed a memory address. They are an error now (E018) unless their place or another item gives the type; `var x [][]int = id([[]])` and `[[[]], [[1]]]` are accepted. `len([[]])` with no type anywhere is refused too.
- A struct with the same field twice is an error (E017).
- On chips, a list that grows takes a smaller block when there is none for twice as much: up to 20,479 whole numbers on the ESP32-C3 and 24,575 on the ESP32-S3. Several lists that grow side by side with texts between them still run out of memory sooner than in 0.41.0 (3,050 rounds against 4,000 on the C3).

Known: on a chip whose heap is full, data may be damaged after `attempt` has caught a stack overflow. The new lists fill the heap further, so it can show more often than in 0.41.0. The repair is under way.

## 0.41.0

New:

- **std/web has a visitor for tests:** `ann := guest(handle, app, app.web)`, then `guest_get`, `guest_post` and `guest_files` keep the cookies, send the CSRF token and follow redirects without a server. `guest_send` sends a request without the token. Programs that do not use it stay the same.

Faster and lighter:

- **A server at rest gives its memory back.** About a second after large requests, a worker with a large heap hands its place to a fresh one: in the examples measured, 104 MB became about 6 MB on Linux and 53 MB became about 7.5 MB on Windows. Connections, uploads, WebSockets and answers that have begun go on. A worker that keeps a lot in its copy of the state stays as it is.
- **std/regex keeps compiled patterns** for each thread, up to 4 KB of pattern text, and follows simple searches along one path. A pattern used again and again in a loop went from 553 to 11 ms in one measurement. Nothing changes in what matches: 60,000 patterns gave the same as Python.

Corrected:

- An empty list `[]` whose first use wants a list that may be missing (`?[]T`) takes that type; 0.40.0 refused it with a compile error.
- An empty list or map without a type has one message, which shows the line to write.

For work on Lychee itself: the checks on GitHub run beside each other (11 minutes in place of 14 to 17), and servers in tests take a port from the system.

## 0.40.0

**Less to write, and JSON is read strictly.**

New:

- **`xs := []` and `m := {}` get their type from the first use:** an `append`, an assignment, an argument, a field or a `return`. Where the first use shows none, the error gives the text to write.
- `append(xs, ys...)` adds every item of a list.
- `regex_escape(s)` makes a text safe to put into a pattern, `json_encode_some(v)` leaves out the fields that are `none`, and a constant may take a file: `const PAGE = embed("page.html")`.
- An `if` in the place of a value, `c ? a : b` and `a if c else b` are answered with the lines to write.

**Changed:** `json_parse` and `json_decode` refuse what is not JSON: numbers such as `01`, raw tabs and line ends in a text, and escapes that JSON does not have. A configuration file with a raw tab in a text was read until now and is an error from now on.

Fixed: the checker ran out of stack on `f() += 1`.

## 0.39.0

**Servers use far less memory, and answer bit by bit.**

New:

- **A server at rest takes 3 MB on Windows instead of 17.** Threads come with the connections and end after a second of rest; the memory of a thread begins with 64 KB.
- **`http_pieces` sends an answer bit by bit,** such as the text of a model while it is written, a long export or events. Who sends never waits for ever: when the client leaves, the server ends or the handler fails, `send` drops what it gets.
- **`http_gone(req)` is a channel that closes when the client has left,** so that costly work can stop. On Windows it does not see a client that sends its next request and then leaves.
- **`m[key]` where an optional is expected is one:** `none` without the key, in arguments, returns, fields, elements and assignments. In these places it was a runtime error before.
- A file of a package may define a type, constant or function whose name a neighbouring file imports from the library.
- The site and api templates say where they listen.

Know when you update:

- A thread's copy of the state of a server may end with it after a second of rest. Caches in it are only for speed; counters belong into a thread of their own, a database or shared memory, and nobody closes files or connections that the copy opened.

## 0.38.0

**Update a site or service that runs for a long time: from version 0.19.0 on, channels were never freed.** Each one took its block with it, and the messages still inside. A site whose requests go to one thread lost about 130 bytes for each request (22 MB in 180,000), and a program that made 300,000 channels with a text of 1 KB left in each took 642 MB. It takes 4 MB now, and a site stays level over a million requests. The size of a program that makes channels goes up by about 200 bytes.

New:

- **`proc_open` talks to a program while it runs:** its input and outputs are channels, by pieces or by lines, for language servers, shells and other tools that answer.
- **`attempt(f)` gives a runtime error as an ordinary error,** so that a thread, a plugin or a job does not take the program down. It does not cover `exit`, a lack of memory or a fault inside a DLL; stack overflow is covered except in WebAssembly.
- **`http_open` and `http_shutdown`:** servers on an address of your choice, several in one program, each with an end of its own.
- `lychee fmt` keeps a comment inside the brackets of an empty typed list.

## 0.37.0

**std/regex matches letters now, not bytes: look at your patterns if they or their texts go beyond ASCII.** The [table in its page](docs/modules/regex.md) has each change with an example.

- **`[é]` no longer matches `è`**, which shares a byte with it, and `.`, `é+`, `[^a]`, `\W` and `{n}` count whole letters. Offsets stay bytes.
- **`\x80` to `\xff` in a pattern is an error** that says what to write instead: `[^\x00-\x7f]` for everything beyond ASCII, the letter itself or `\u{e9}` for a letter. A filter such as `[\x80-\xff]` would otherwise have let most of the world's letters through without a word. The same holds for such bytes in the pattern itself, which is what `"[\x80-\xff]"` with single backslashes gives.
- **New:** `(?i)`, `(?m)`, `(?s)`, `\b`, `\B`, `\u{...}`. Matching stays linear in the text, also for hostile patterns.

Programs that call DLLs with `extern` (the port of a large desktop program found these; released versions have them):

- **Functions given to `extern` must be named in the call.** One given through a variable or a field crashed; now it is an error of the compiler (E012), and other types than `int` are E014. The reference has a section on callbacks.
- **A callback keeps the float registers of its caller,** works while a thread ends, and on a thread that the system made it ends the program with a clear message. A runtime error in a callback ends the program with a trace; below a handler of `http_serve` that ends the server.
- **`f(b, grow(b))` handed Windows the old, freed block of `b`.** Addresses are taken after all arguments are worked out.
- **A fault inside a DLL is reported** with the address, the DLL and the line of the program that called it. Before, the program ended without a word.

Other changes:

- **`random()` and the secret that protects maps against prepared keys start from the processor or the system,** no longer from clock and addresses. Secrets were and are made with `random_bytes`.
- **`lychee test` names the test that was running when a program ended,** and a test that calls `exit(0)` fails. It hid the tests after it.
- **The playground makes the repairs that the compiler names:** each mistake has a button "Apply", and one for all. The program on the home page can be changed and run in place.
- The search of the website is a Lychee program now, compiled to WebAssembly; its source is in `site/browser`.
- Tests that let one thing fail at each step of a `db_rollback`, a `db_compact` and a `db_close` (repaired in 0.36.0).

## 0.36.0

**Please update a site that uses std/web with a database: in versions 0.31.0 to 0.35.0 a request could be written twice.** Both ways need a rare error in one very short moment.

- **A group of requests ran again although it was saved.** `web_serve` on many threads commits the writes of several requests together. When a runtime error, such as a page of the database that cannot be read, came after that commit had reached the disk, all its requests were run again. Now a request is run again only when nothing of it can be in the database; when only the disk knows, it gets 500.
- **Changes of a failed commit could be saved later.** When a handler that calls itself without end ran out of stack in the middle of its last commit, it got 500, but its changes stayed in the memory of the thread, and the next commit there wrote them. Whoever looked, found nothing and asked again had them twice. Now they are dropped with the error.
- An error in the same short moment of a `db_compact` or `db_close` that only gives pages back left the program with a wrong picture of the file: writes after it could make a file that `db_open` refuses. It was found by review and seen only with an error put there on purpose.
- **503 now means that nothing of a request was done.** A request that has already committed or sent something and then meets a conflict gets 500, no longer 503 with `Retry-After`, which asked for it to be repeated.
- When `db_commit` fails and the database had to be closed, the error says that only the next `db_open` shows whether the change was saved.
- **Programs with many loops build faster.** The check that compares each loop with vectors against the loop as written does a third less work, and runs on up to four threads beside the rest of the compiler. A program that uses std/linalg builds in 0.09 s instead of 0.20, `lychee test` of one takes 0.12 s instead of 0.21, and the compiler itself builds in 8 to 11% less time. The check tries the same inputs as before, and the programs that come out are the same, byte for byte. `LYCHEE_OPT=threads` turns the threads off.
- **RSA is as fast as OpenSSL's** on processors with mulx, adcx and adox: checking a 2048-bit signature takes 12 us instead of 50, and making one 0.46 ms instead of 1.17. A new connection between a client and an https server in Lychee with an RSA key takes 0.87 ms instead of 1.63. Programs without RSA do not change by a byte. An independent review tried to forge signatures and to make the arithmetic wrong, and found nothing.
- **`rsa_verify` and `rsa_pss_verify` refuse more when a program calls them itself:** the exponent 1, with which anyone can write a signature, a hash name they do not know (it counted as sha256), and a digest of another length than the hash. Certificates, https and `oauth` were never affected, since they check this before.
- **`lychee spec chip`** describes firmware for the ESP32-S3 and C3 and std/chip; until now it answered "no module". `--target` may stand behind the file in `check`, `build` and `test`, where it was taken for another file. Both came out when Claude Opus 4.8 wrote nine firmwares; [all nine passed the hidden tests](docs/measurements/models.md#firmware-for-the-esp32-s3-by-claude-opus-48) in the simulator.

## 0.35.0

- **Loops over `[]byte`, texts and `[]bool` use vectors again, on x86-64 (AVX2, SSE2) and now on ARM64 (NEON).** They were wrong in 0.33.0: some loops gave false results without a message, so 0.33.1 and 0.34.0 had them off. Who is still on 0.33.0 should update. `LYCHEE_OPT=bytes` turns them off, should a program of yours seem wrong with them: please report it. What is different now:
  - Everything that the pass takes for granted stands in one place and is asked before the loop.
  - The compiler runs every loop that got vectors against the loop as written, on some hundred inputs, among them some made for each way that a condition can go, and leaves it as written when anything differs. That holds for loops over ints and floats too. `LYCHEE_OPT=+proof` prints the loops that were turned down.
  - Every operation is tested over all pairs of bytes on each kind of processor, and an independent review tried to break the pass on x86-64 with more than 70 million calls. It found no wrong result in this version. On ARM64 the tests of the project ran on real processors and in a simulator.
  - Short texts run in the loop as it was written, after one question: so few turns take about what they took before, up to 1.3 ns more. A search that ends 16 to 19 bytes away in a long text takes longer: up to 2.6 ns on x86-64, up to 7.6 on ARM64. There, counting the words of 16 to 40 bytes takes up to 3 ns more.
  - Compiling takes a little longer, since every loop with vectors is checked: the compiler itself about 5 to 10%, a program with 270 such loops 1.5 s instead of 0.8.

## 0.34.0

- **Values that refer to each other are freed.** Parents and children, graphs, lists linked in both directions and handlers that capture their own object no longer stay in memory for good. A search in small steps finds them when the heap grows; nothing is written for it, and the compiler no longer refuses such code (that part of E030 is gone).
  - A program whose types cannot form a cycle has no search in it.
  - Of the others, most programs measured take 0 to 8% longer. The dear case is a linked list of small nodes that grows beyond 64 MB: about twice the time.
  - 1,000,000 requests that leave 5 objects each in a cycle: 11 MB instead of 617, and 0.6 s instead of 0.2.
  - The longest pause measured was 20 ms, for one group of a million objects.
  - What stays: a thread that caught a stack overflow frees no more cycles, and a server replaces that worker once its heap has grown. See [LIMITS](docs/LIMITS.md#memory).
- **A thread that caught stack overflows while nested lists were being freed goes on freeing lists.** In 0.33.0 and 0.33.1 it stopped after a few of them, and a server that met such errors kept growing.
- **A site with several databases comes back sooner after an error of the disk.** Each database now waits for itself before it is opened again. Before, opening one made the next one wait up to a minute longer, with 503 for every request meanwhile.
- The vectors for loops over bytes, texts and flags are repaired and exist for ARM64 too (NEON). They stay off unless `LYCHEE_OPT=+bytes`: short texts are still slower with them.

## 0.33.1

**Please leave 0.33.0 at once: some of its programs give wrong results.**

- **Loops over bytes and texts no longer use vectors.** 0.33.0 brought them, and some loops came out wrong without a message: a flag that depends on the byte before, such as `if c[i] == last { f = false } else { f = true }`, could have the wrong value behind the loop, and the overflow of a sum that nobody reads afterwards was not noticed. Such loops are as fast as in 0.32.2 again. The vectors come back when they are proven better.
- **A loop that looks for the largest or the smallest float and also stores into a list stores once.** When the result was zero it began again and stored everything twice: `m = max(m, x[i])` and `x[i] = x[i] + 1.0` in one loop added 2. In all versions from 0.25 to 0.33.0, maybe older ones.
- The overflow of a sum of ints that nobody reads, in a loop that does nothing else, ends the program again.

## 0.33.0

- **Loops over `[]byte`, texts and `[]bool` use AVX2 or SSE2:** counting, searching, comparing, sums, changing case, replacing, copying, filling. A turn may have conditions, `break` and `return`; every stop and message stays where it was, and nothing is read behind the end of a list. Counting a byte takes 0.01 ns instead of 0.32, the words of a text 0.02 instead of 0.36. A loop of fewer than some 30 turns can take a few nanoseconds more. `LYCHEE_OPT=bytes` turns the new pass off.
- Freeing a long chain of values nested through lists or maps (`struct N { kids []N }`, a million deep) no longer overflows the stack.
- Running sums are a quarter faster, and the product of matrices no longer depends on where its code lies.

## 0.32.2

**Please update: this repairs a memory fault and wrong results of loops.**

- **A loop over a list that begins above 0 and whose end is close to the smallest int makes no turn.** With vectors it could write or read behind the list, although the program was right: `i := 2`, `while i < n { a[i] = 1.0; i += 1 }` with an `n` of about -9223372036854775807. A program that takes such an end from outside could be made to crash or worse. It is in all versions from 0.19 to 0.32.1.
- **A loop that gathers two values or more, such as the smallest and the largest, and also stores into a list that it reads by another name (or eight places back) gives the right result.** It saw the list as it was before the loop, without a message. Seen in 0.25 to 0.32.1; a loop that gathers one value was right.
- The compiler no longer stops with "integer overflow" for an index to which the smallest int is added.

## 0.32.1

- Playground: a run no longer waits for ever when a file of the page fails to load or its connection stops in the middle. The file is asked for again, and after some tries the output says what is wrong.
- WebAssembly: a thread that cannot start, for want of memory or because the browser never starts its worker, ends the program with `error: a thread cannot run` and exit code 1. Before, the program could wait for ever.

## 0.32.0

- **Changed:** `make_dir` also makes the directories above, is content when the directory is there, and returns whether it made it; a program that used its failure as a lock has to use the result. `make([][]int, n, row)` with a list, map or struct is an error, because every place would hold the same one. `lychee run f.lych -- args` drops the `--`.
- **New:** `copy_file`, `copy_dir`, `delete_tree`, `make_temp_dir`, `path_join`, `path_parent`, `path_name`, `path_ext`, `path_normalize` in std/fs; `trim_start`, `trim_end`, `find_last`; `code_points`, `from_code_points` in std/encoding; `A(n) | B(n) { }` in `match`; `[1, 2]` where a `[]?int` is expected.
- **Messages:** forms of other languages (ternaries, comprehensions, default values, receivers, `0..=n`, `#`, backticks, `\u0041`, lines that start with a dot, `+` on lists, `s[0] == "a"`) say what to write, many as edits; an unknown function, type or constant of the library names its module.
- **Fixed:** `list_dir("")` listed the root of the disk on Windows; `is_dir`, `file_size`, `full_path` and `delete_dir` in the playground; `move_file` to another disk keeps the permissions.
- The website has a new look: a half-peeled lychee whose flesh holds a program that the compiler refuses, corrects and runs, lanes that show how threads share the work, and documents that are easier to read. It works without JavaScript and without motion.
- **The website is built by a Lychee program**, `lychee run site/build.lych`, with a Markdown reader of its own, in half the time of the Python program that it replaces: about 3 seconds for 116 pages.
- The skill for agents (`SKILLS/lychee`) is written anew: one page that is enough for a small program, and a page for each larger subject. What an agent reads before a typical task went down by 9 to 40%. CI compiles and runs every example in it.

## 0.31.0

- **Sites use all processors.** `web_serve` answers requests beside each other when its handler changes nothing but databases, with the answers that one after the other would give. The compiler decides it; other sites stay on one thread as before. A handler may start again, once, when another request changed what it had read and it has done nothing outside yet. After that the answer is 503. On such a site a runtime error in a handler answers 500 instead of ending the program.
- **A site opens its database again** after an error of the disk, with everything the log has. While the disk refuses, requests get 503.
- **Repaired in std/db with several threads:** after an error had closed a database, `db_open` or the threads after it could wait for ever, and the files could stay open when the last reader ended in a runtime error. Two requests that each held one of two failing databases waited ten seconds for each other.
- The compiler reports a `?` between `db_begin` and `db_commit` in a handler, which left the transaction open.

## 0.30.0

- `x or fail "message"`, for optionals, map lookups and calls that can fail.
- `pop(xs)` takes the last element off a list and gives it. A function of your own with that name still wins.
- `if v := m[k] { } else { }` and `while v := m[k] { }` look a key up once. For a map of optionals, a missing key goes to `else`.
- A list of constants that is only read is part of the program's data and no longer built at each use: `contains(WORDS, x)` is five times as fast. A `const` list may name other constants: `const ALL = [FIRST, 2, 3]`.
- `sort_by` takes a bool or a list as key, `x => [-x.age, x.id]`, and names the allowed keys in one message.
- Loops that carry a flag or a small state from turn to turn (scanners, parsers, tokenizers) get a copy for each state and no longer ask for it: counting words takes 0.39 ns per byte instead of 0.64, a text with escapes less than half of what it took.
- Products of matrices written with `i * n + j` step their addresses and take four turns at a time, with every overflow check: 0.42 ns per step instead of 0.59.
- Loops that cut or join texts read the length of a list once.
- Clearer messages for `for x in a or b` without parentheses, and for a file that imports itself in place of the directory of the same name.
- Three applications in `tests/apps` (a spreadsheet, a scripting language, a text search with threads), each compared with a second version in Python.
- The random programs now use `select`, `recv` with a time limit, imports with `as`, packages of two files, `nan` and infinity, generic enums, and errors through function values.

## 0.29.3

**Please update if a program of yours sorts by a byte, such as the first letter of a text.**

- **`sort_by` with a key of one byte works.** `sort_by(names, n => n[0])` left short lists in a wrong order without a word and wrote behind the end of its own memory for longer ones, which usually ended the program. Every version that we tried does that, from 0.12 to 0.29.2. Keys of other types were not affected.
- **A `catch` whose block ends with another `catch` that gives no value is an error (E023).** `v := f() catch e { g() catch e2 { println(e2) } }` was accepted, and `v` was whatever the machine had there: using it could end the program with an invalid memory access, at least since 0.13. Such a program no longer compiles.
- `sort_by` with a key that is a float takes about a third of the time (40 instead of 110 ms for a million structs) and puts nan at the end; before, a nan could leave the list unsorted. A comparison or a key function that changes the list while it is sorted no longer damages memory, as it did at least from 0.25 to 0.29.2.
- Changed: a `?float` that holds nan is not equal to itself, like a `float`.
- `sort` takes a `[]byte`. `a() or b() or c` works where the first two may fail and give booleans or optionals, and `Good("a")` fits where an `Outcome[?str, int]` is expected.

## 0.29.2

**Please update if a program of yours keeps data in `std/db`.**

- **A program that is killed, opened again, and then loses its power keeps its commits.** `db_open` took what it read for safe, but after a program was killed the system may show data that is not on the disk yet, and after a write that the disk refused it never will be. A power failure shortly after such an opening could then lose commits that had returned, or leave a file that did not open. In simulated rows of such accidents 0.29.0 went wrong in 12 of 300; now 0 of 2,500. It takes both accidents, one soon after the other, so it is rare; it concerns programs with one thread too, and older versions have it as well. `db_open` now writes the log anew and syncs it before it builds on it, which takes 1 to 5 ms more.
- A commit that was refused because the disk failed cannot come back later.
- Windows: a connection to the same machine is no longer given up when one packet has to be repeated for a second.

## 0.29.1

**Please update if a program of yours gives a `std/db` database to the handlers of `http_serve`.** Sites with `web_serve` and programs with one thread are not affected.

- When the stack ended, through deep recursion, in the very first use of a shared `Db` by a worker of `http_serve`, that worker read old data from then on, and its writes could take back what others had committed. It now joins at its next use. The fault came with shared databases in 0.26.0. `db_check` cannot find its traces: the file is sound, only the content is older.

## 0.29.0

Loops that were behind C and Rust, and WebAssembly programs that lose no output.

- **Loops keep fewer index checks:** those that count down, binary searches, and loops that fill a new list. In our table a binary search takes 25 ns instead of 35 (gcc 30), an insertion sort 0.32 instead of 0.51 a step (gcc 0.36), the smallest and largest of a list 0.13 instead of 0.44 (Rust 0.29).
- Short loops with vectors start without a wait of some 60 ns: a grid with rows of 12 numbers took 6.9 ns a step and takes 0.9.
- WebAssembly in node: a program with threads no longer loses output when whoever reads it is slow.

## 0.28.0

Forms that models write first and that now simply work.

- **Forms that models write first now work:** list literals as in Go (`[]int{1, 2}`), constants that are lists, several values for `append`, a call in the target of `+=` (it runs once), `{}` where the types are known from its use, `_ = f()`, `'\x41'`, `make([]str, n)` and a type in parentheses.
- An error that ends a test says where in the test it came from. Several messages say more plainly what to write.

## 0.27.1

Repairs in `std/db` for the rare moments when the system refuses something. Please update if a program of yours keeps data.

- **`db_check(db)`** gives one line for each thing that is wrong in a database, and `[]` when it is sound. If several threads shared a database under 0.26.0 and wrote inside `db_snapshot`, run it once: `for line in db_check(db) { println(line) }`. A commit that was lost without leaving a trace cannot be seen this way. A damaged file is repaired by copying what can be read into a new database.
- **A disk error while `db_open` reads the log after a crash no longer loses commits.** The read that failed was taken for the end of the log. Now `db_open` fails, and the next one has everything. This fault is older than 0.26.
- A database that closed itself after an error can be opened again at once, and `db_open` says which error the system gave. On Windows it tries again for up to a second when another program holds the file.
- When the disk refuses to take the main file, the database closes and keeps its log. Before, the program went on, and data could be lost later.
- A commit that failed and could not be cut from the log can no longer come back after a crash.
- An error inside `std/db`, or the end of the stack, no longer leaves other threads waiting.

## 0.27.0

Servers on Windows that take a crowd at once, programs that say when memory is short, and faults that whole random programs found.

- `lychee profile` on Windows could wait for ever when the program ended just as a sample was taken. Repaired.
- **Servers on Windows take many new connections at once:** the system let only 200 wait, whatever was asked for, and one thread after the other had to start. Of 1,000 connections on a busy machine 954 to 976 got through, some after 7 to 15 seconds; now all do, and none waits longer than 0.2 seconds to connect.
- `json_encode` and `json_decode` of an enum compile also when another package has a variant of the same name.
- Texts and characters inside `${ }` are read rightly when they hold quotes or braces: `"${"${"k\"q"}"}"` was called unterminated.
- **A program that ends for want of memory says so,** with the size it asked for. Before, it ended without a word with code 4.
- Under a limit on addresses (`ulimit -v`) large blocks reserve less room to grow: a server with 40 uploads at once needs 670 MB of addresses instead of up to 3.9 GB.
- `http_serve` says in the answer what was wrong with a bad request.

## 0.26.1

**Please update from 0.26.0 if several threads of a program share a `std/db` database.**

- Repairs a mistake of 0.26.0 that could damage a database: when one thread wrote inside `db_snapshot` after another had changed the database, the write was refused, but a program that went on running, as a server does, gave the turn back with old values, and later commits could overwrite others. Programs with one thread, and programs that never write inside `db_snapshot`, were not affected.

## 0.26.0

A database that all threads of a program share, a lighter `lychee check`, and a repair of the profiler.

- `lychee profile` could stop a program with many threads on Linux where the counters of the kernel are forbidden, as in most containers. Repaired.
- **The threads of a program share a `std/db` database:** open it once and pass the `Db` on. Reads do not wait for writers, and `db_snapshot` gives several reads one state. The format of the file is the same, and so is what a single thread writes.
- `lychee check` takes an eighth to a quarter less work, and builds about a twentieth less. Names in zip files and texts in spreadsheets are checked for UTF-8 by the full rules.

## 0.25.0

A profiler that names the lines of your program, and what it found in our own.

- Building takes a tenth less work. Programs that look at texts character by character are quicker: a chain of tests such as `is_space(c)` in an `if` is a few comparisons now, and `split` of long lines takes a fifth fewer cycles.
- **`lychee profile file.lych`** runs a program and says which of its lines take the time, with the calls that lead there; `--memory` says which make the objects, `--for 10` stops a server. On Windows and on Linux x86-64.

## 0.24.0

Servers that stay quick beside slow requests, and wrong page templates found by the compiler.

- **A wrong constant template is an error of the compiler,** with its line: a tag or section that is not closed, and, when the values are a struct, a name that is nowhere in it. A program with such a template that it never rendered compiled before and does not now.
- Pages render in a third fewer instructions, since a template is read once per thread. Printing and comparing structs takes a third of the work.
- **On Linux a slow handler of `http_serve` no longer delays other connections:** another thread takes over meanwhile. Beside 32 requests that wait 200 ms, the slowest fast answer took 52 ms instead of 1,399. `log_metrics` shows connections, threads, live objects, and the paths whose requests leave values behind.

## 0.23.0

Sign-in with other providers and passkeys, pages in half the time, and lighter gzip.

- **Pages of `std/template` and `std/web` render in half the time:** values go to them directly and not through JSON. A site with sessions and a database gives 24% more pages per second. `read_line` and `split` take about a third less time on a large log.
- **New module `std/oauth`:** sign in with an OpenID provider or GitHub, and passkeys. Tested against false providers and the virtual device of a browser, not yet against a real provider.
- **gzip, zlib and zip pack in a third to almost half less time,** with files as large as zlib's for logs and text, smaller for JSON and 3% larger for programs.

## 0.22.0

Two repairs, one of them of security, and a compiler in packages. Please update if a web program of yours redirects to an address that a visitor can choose, or if two of its packages have types of the same name.

- **Security: `web_redirect` in `std/web` could lead to another site.** It keeps redirects on the site itself, but let a tab through: browsers drop it, so `/<tab>/evil.example` became `//evil.example`. Any control character now leads to `/`.
- **Types with the same name in two packages** were compared and printed wrongly, and a program could hang. Each has a name of its own inside the program now.
- The compiler is divided into 20 packages that only use those below them, and a test keeps it so. The programs it writes are the same byte for byte. The language server checks a file again in about 53 ms instead of 125.

## 0.21.0

CSV files of any size in a few megabytes, commits level with SQLite, and small programs built in 16 ms on Windows.

- The compiler does a fifth less work for a small program and a third less when it checks a large one. On Windows `lychee build` over an existing program no longer waits for the old file: the new one is written beside it and put in its place in one step.
- A function literal that captures values is an error of the compiler, with the fix, when it is given to `http_serve`, `ws_accept` or `jobs_new`, and `spawn` refuses one that is held in a variable. Before, the program stopped when it started. `fn(chan int)` is accepted as a type.
- `std/db`: a commit on its own takes about a sixth less time on Linux, level with SQLite in WAL mode.
- Very small and very large floats are written 8 to 15 times faster.
- **`std/csv` reads row by row:** `csv_open`, `csv_from`, `csv_row`, and `csv_row_as` for structs. The totals of a 100 MB file take 4 MB of memory instead of 1,303, and half the time.

## 0.20.0

Mail, HTTPS connections in half a millisecond, JSON a third faster, and programs that stay as fast after weeks as in the first minute.

- **New HTTPS connections take about a third less time:** key exchange and signatures use the wide multiplications of newer processors, and an X25519 key pair a table that is read whole each time. Programs that use TLS are about 24 KB larger.
- Floats with an exponent, such as `1.5e-7`, are read from text about 12 times faster.
- `http_serve` reads requests with a third fewer instructions. On Windows an unchanged program starts again without being written anew.
- **JSON into structs** takes about a third less time than in 0.17, writing it about half.
- Sums of `[]int` and `numbers`-like code are faster: many numbers are added at a time, with AVX2 where the processor has it.
- Searching long texts and changing their case takes 16 bytes at a time.
- On ARM64, ChaCha20-Poly1305 runs in machine code, `fma` is one instruction, and loops over lists use vectors.
- **Programs that run for long stay fast:** memory of small things is given back in order, so building and freeing 100 MB of structures eight times takes half the work. A program that frees memory is about 1.5 KB larger.
- The compiler does less for each program: checking a small one takes a fifth less work, building it a tenth. `std/regex` is twice as fast on lines of a log.
- On ARM64, key exchange and signatures (X25519, P-256, P-384, RSA) run in machine code: 12 to 37 times fewer instructions for X25519 and P-256.
- **New module `std/mail`** sends mail: SMTP with TLS always and the certificate checked, text and html, files and pictures, DKIM, and a directory in place of a server for tests. Checked against false servers only, not yet with a real provider. Example: `examples/reset.lych`, passwords set anew by mail.
- `rsa_sign` in std/crypto makes PKCS #1 v1.5 signatures, for protocols that ask for them.

## 0.19.0

The version of speed: programs that carry only what they use, texts and loops at the pace of C, matrices at that of NumPy, and Linux on ARM64. It also repairs a leak of secrets: please update if your programs send API keys in headers of their own.

- `lychee test` stops a test program that has started itself five times over, with a message, before it can fill the machine. gzip packs with 31% less work.
- **Security: the http client no longer carries headers such as `X-Api-Key` to another host, port or scheme** when it follows a redirect; before, only `Authorization` and `Cookie` stayed behind.
- **New module `std/ai`:** language models of any provider or on this machine: conversations, answers in pieces, answers as checked structs, tools with a say of the program, pictures, retries and a time limit for the whole. Tested against false providers of both forms, not yet against real ones.
- A function literal can stand where an optional function is expected without writing its types.
- **std/db:** rows go straight into structs, with a seventh of the work and less than half the memory; queries for a few rows through an index and ordered lists take a third or less; single commits take about half the time on Linux. File formats are unchanged, and every commit still waits for the disk.
- `lychee check` and the language server read only what a program reaches: checking a small program takes a third of the work, and 151 files in one command 1.7 s in place of 12.5. On Windows, `run` and `test` of an unchanged program start several times faster.
- **Texts and memory:** the `words` benchmark takes about the time of C, building and freeing trees and writing reports less. Repaired: freeing a chain of a million structs no longer overflows the stack.
- A web server is about half its former size: a field that no code ever sets is read as empty, and what only it needs is left out.
- **Loops over `[]float` and `[]int` use vectors** where the result stays the same to the last bit: `y[i] += a * x[i]` takes a quarter of the time. AVX2 is chosen when the program runs, SSE2 always works. `fma(a, b, c)` in std/math, which is never used by itself; `floor`, `ceil` and `round` without jumps; loops on Linux are really aligned; a loop that tests for primes is level with Rust's.
- **Linux on ARM64** (`--target linux-arm64`, and `lychee` itself): the test suites pass on an ARM64 server. Not yet tried on a Raspberry Pi or on kernels with pages of 16 or 64 KB; AES-GCM and SHA-256 use the instructions of the processor where it has them, matrices and the other ciphers do not yet.
- `minimize_grad` and `curve_fit_grad` take the derivatives from the program and check them. `curve_fit` is about 3 times as fast, `convolve` with few weights 2 to 3 times.
- Servers and commands are smaller too: checks carry no text for their place, and tables list only what is used. See [size.md](docs/measurements/size.md) for a table next to C, Rust and Go.
- **JSON, floats and channels:** long texts are written into JSON with a fifth of the work, lists of numbers read with half, nested values written with 44% less. A million floats of 17 digits are read in 97 ms in place of 219. On Linux, 200,000 messages through 12 workers take 119 ms in place of 1,527.
- **Hello world is 342 bytes on Linux** (it was 21 KB) and 1,024 on Windows, the least that an ordinary executable has there; 357 as WebAssembly. No option is needed and no protection is given up: the start of a program, its handlers and tables are left out where the compiler proves that nothing can reach them. The table for stack traces takes a fifth of the room, so larger programs shrink too: `examples/notes` from 248 to 203 KB, the compiler by a tenth.
- `lychee map FILE` prints what is in a program and why, byte by byte.
- **`std/solve`:** stiff differential equations, stopping at an event, linear programming, curve fitting with errors, splines, minima with bounds, double integrals. Unknown names such as `mean`, `erf` and `rfft` say which module has them.
- **Texts and maps are faster:** the `words` benchmark takes a fifth fewer cycles, and sorting texts or by a text key 40% less time. Repaired: 60,000 int keys that differ only in their highest bits made a map take seconds (now 4 ms). A map holds up to 2^31 entries.
- **`std/linalg`:** `eig` and `eigvals` for matrices that are not symmetric, `matrix_rank`, `cond`, `pinv`, `null_space`, `expm` and `lsq_linear`. Solving is level with NumPy on one thread; QR, LU, Cholesky and SVD work in blocks, and large products use several threads. `Complex` is in `std/complex`. Changed: `svd` is several times faster, but very small singular values are no longer exact to their own last digit, only relative to the largest, as with LAPACK.
- `cpus()` on Windows counts only the processors that the program may use.
- `svd` and `eigh` of large matrices take about as long as NumPy's. `mean`, `stdev` and `correlation` are about twice as fast, with the same bits on every system; `fft` of 1,000 to 65,000 numbers is up to a quarter faster.
- **New module `std/sparse`:** matrices that are mostly zeros, with SciPy's names: `csr`, `spmv`, `cg`, `gmres`, `spsolve`.

## 0.18.0

Ten new modules: PostgreSQL, spreadsheets, statistics, logs, jobs, processes and devices. And the forms that models try first now simply work.

- **`std/stats`, `std/special`, `std/fourier`:** means, percentiles, regression, histograms, nine distributions with random numbers, tests and confidence intervals; erf, gamma, beta and their incomplete forms; Fourier transforms of any length, convolution, power spectra and filters. All with the names of NumPy and SciPy, and compared with them.
- PostgreSQL rows into structs take 117 ms in place of 205 for 200,000 rows, level with libpq. Reading floats of up to 18 digits is twice as fast.
- **New module `std/postgres`:** a client for PostgreSQL with a pool, values always apart from the SQL, rows as maps or structs, transactions, SCRAM and checked TLS.
- **New module `std/xlsx`:** spreadsheets read as text or structs, and written with widths, formats and a bold header.
- **New modules `std/log` and `std/jobs`:** log lines as text or JSON with request ids and hidden secrets, counters and times for Prometheus; work for later in a `std/db` table, done at least once, with retries and daily or repeating times.
- **New module `std/proc`** starts programs in the background, watches and limits them, and ends them with all they started. `run` takes `dir`, `output` and `memory`. `std/fs` has `file_size`, `file_time`, `replace_file` and `lock_file`, and `read_file` reads `/proc`. Fixed: `run` with input in several threads could end a Linux program.
- **`std/bus`:** I2C and SPI on the ESP32-S3 and Linux, with recordings that take the place of a device; `std/st7789` and `std/bmi270`, drivers for a color screen and a motion sensor (motion needs a file of the maker).
- What models write now works: `x := f() or break` (also `continue`, `return`, `return x`); `f() or g() or 0` is the first that has a value; a function in a field is called at any depth, `t.ops[0].run(1, 2)`; fields may be named like keywords; `spawn(f, a, b)` takes one value for each parameter; `send(c, Nothing)` takes its type from the channel.
- Clearer messages for functions that return nothing, and for `str` or `len` used as values.
- Fixed: a `catch` that assigns to a variable read earlier in the same expression, and a function that could end without a value after `catch e { break }`.
- `check_docs.py` runs what the documents claim, in CI.
- `std/chip`: I2C on any two pins, with errors that name the wire or the address, and SPI up to 80 MHz.
- ESP32-S3: output and input over the chip's own USB port, chosen when the program runs.
- `examples/chip/cardputer`: a calculator with formulas, functions and curves for the M5Stack Cardputer ADV.

## 0.17.0

Connections for every protocol, programs for the ESP32-S3, and a repair that servers should have: a text sent by a stranger could keep `regex_find_all` busy for seconds.

- **A regex can no longer hold a server up.** `regex_find_all`, `regex_replace` and `regex_split` read the text once, however many matches there are: `a*b|a` on 20,000 bytes takes 4 ms in place of 9.8 s. No pattern or text makes a search take more than the length of the text times the size of the pattern. Searches with groups are about 5 times as fast.
- **Calls and arithmetic are faster:** small recursive functions run several levels without a call, and values share registers better. Sums of long lists use vectors, with the same stop at an overflow. A native hello world is 2 KB larger.
- Stack traces show every call, also those the compiler expanded in place (not yet on chips).
- **New module `std/net`:** TCP, TLS (also on an open connection) and UDP, and numbers of 2, 4 and 8 bytes in both orders, for programs that speak any protocol. Certificates are always checked; `net_trust` names an authority of one's own for one host.
- `ws_connect` opens `wss://`. `http_stream`, `http_piece` and `http_event` read an answer as it comes. `http_timeout` limits the headers of an answer as a whole.
- **Windows:** `write_file` and `append_file` work while another program or thread has the file open for reading, and two that append to one file do not overwrite each other. Before, the call failed with "used by another process", as it does not on Linux.
- **New target `esp32s3`:** native programs for the ESP32-S3, tested on a real board, started from flash or RAM (`-o name.ram`), with a simulator for `run` and `test`. The compiler writes every byte; no other tools are needed to build. No radio, no second core and no extra memory yet.
- `std/chip`: pins above 31, `rgb_led` and `time_us`. Chips have shorter 64-bit arithmetic and a heap that keeps room for large blocks; the ESP32-C3 notices a full stack even where writing below the RAM is no error.
- AES-GCM is about three times as fast on processors with VAES, and ChaCha20-Poly1305 up to 1.8 times with AVX2 and BMI2; https uses both. The https client on Linux decrypts in place. The http client keeps its receive buffer between requests.

## 0.16.0

More of what a website needs, and a repair: WebAssembly programs of 0.15.0 and before could count wrong, so build them again.

- **WebAssembly programs could count wrong.** `if x != 0 { n += 1 }` with a byte `x`, and tests such as `flags & 8 != 0` kept as a value, gave the number itself where 1 was meant. Programs built with 0.15.0 and before have it; native programs do not.
- A `[]bool` takes one byte for each element instead of eight: a sieve to 5 million takes a third of the time and a sixth of the memory. Large lists grow in place, without old copies: 100 million appends need 765 MB instead of 1,806.
- **The database joins, counts and shrinks.** A `Query` can name a second table (`join`, `on`, `to`) and count and add up by group; the file gives back the space of what was deleted (`db_compact`, or by itself); a transaction may be larger than memory and goes to the log when it takes a quarter of the machine's. Inserts in a table with an index are faster. Files of older versions open as they are.
- `http_serve` gives one client address at most a quarter of its connections.
- A file or package that defines a function with a name such as `size`, `add`, `length` or `error_of` no longer takes the built-in form of that name away from the files that import it (E011 in 0.15.0).
- **A failed `assert` no longer runs its expression a second time.** Effects happen once, and the message shows the values that were compared. All versions since at least 0.13 had this.
- `lychee fmt` puts files and directories in the canonical layout, `--check` only reports; `lychee doc` prints functions with their comments; `lychee test` takes `--only`, `--coverage`, `--slow`, `--bench` and `--seed`.
- **Certificates by themselves.** `http_tls_auto(AutoTls{names: ["example.com"], email: "...", agree_terms: true})?` in place of `http_tls`: the server asks Let's Encrypt for its certificate, proves the names on port 80, and renews it without a restart (ACME, RFC 8555). `staging: true` is for trying out. The owner of the site has to agree to the authority's terms. It was tested against an authority of our own, not yet against Let's Encrypt.
- `http_tls` takes RSA keys of 2048 to 4096 bits. `rsa_pss_sign` and `rsa_key` in std/crypto; `pem_rsa_key`, `pem_key`, `pem_encode` and `x509_request` in std/x509.
- New modules `std/big` (integers of any size and exact fractions) and `std/decimal` (exact decimals for money, with the rounding named). `std/time` has time zones with daylight saving time, ISO 8601 and RFC 2822 in both directions, patterns such as `%d/%m/%Y`, sums, differences and ISO weeks. All three give the results of Python over 330,000 compared cases.
- The website has a new design, a search over the documentation, and a home page whose programs are checked by the compiler when it is built.
- The checking interpreter needs a fifth of the memory it did (2.1 GB instead of 9.9 for the tests of the database), and refuses memory that was set aside but not made usable.
- New modules: `std/compress` (gzip, zlib and deflate, in pieces too, with a limit on what unpacks), `std/zip`, and `std/args`, which reads the arguments of a command into a struct or an enum from its usage text.
- `http_serve` and files are sent with gzip when the client takes it, it pays and it is safe: an answer to a request with a cookie or `Authorization`, or one that sets a cookie, is left alone (BREACH). `Response{gzip: true}` allows it. The http client unpacks answers.

## 0.15.0

The first version made without Rust: this compiler was built by 0.14.0, and then by itself.

- **Packages:** `import "shop/stock"` takes a directory as a namespace, used as `stock.take(x)`. The files of a package see each other without imports, and names that start with `_` stay inside. Programs of one or a few files need none of it and are unchanged. It costs nothing at run time. See [docs/PACKAGES.md](docs/PACKAGES.md) and [examples/shop](examples/shop).
- A new logo: a half-peeled lychee, in flat shapes ([assets](assets/README.md)).
- **The compiler is written in Lychee alone.** The one in Rust is gone; its last commit has the tag `last-rust`.
- The https server also exchanges keys on P-256, so programs that use the TLS of Windows Server 2022 and 2025 can connect to it. The https client on Linux connects to servers that lack X25519. `ecdh` in std/crypto.
- Programs with threads run as WebAssembly: every thread is an instance of its own in a Web Worker, with nothing shared, so a page needs no special headers. Programs without `spawn` are byte for byte what they were. The playground compiles them too and has no interpreter any more: a count of primes on many threads takes under a second instead of 83.
- The interpreter behind `LYCHEE_INTERP=1` and `LYCHEE_INTERP=check` is written in Lychee, with the verdicts of the one in Rust and in less time (288 s instead of 397 for all suites under the check).
- The compiler is built from the last release of itself by `tools/build.py`; CI, releases and the website no longer need Rust.
- Inner loops that count up and index lists, grids or tables look once before they start whether any check can fail, and run without checks when none can; otherwise the loop runs as written, with the same stop and message. A mean of four grid neighbors takes a third of the time, a matrix product by hand half ([docs/bench/loops.lych](docs/bench/loops.lych)). Smallest, largest and counts with a condition no longer jump.
- Map literals: `{"a": 1}`, and `map[str]int{}` as in Go. `error_of(f(x))` gives the message of a failed call, for tests. `for k, v in f()` works on the result of a call, and `[]` goes where an optional list is expected.
- Whole sessions that change a program of 1,240 lines were measured: they cost 1.4 to 1.6 times those in Python with Claude Haiku and about 1.13 times with Sonnet, with no difference in defects or regressions ([docs/trials](docs/trials/README.md)).
- The compiler in Lychee and the library are in files of at most 600 lines, one responsibility each; [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) says which to open. `TODO.md` lists only what is open.
- **Microcontrollers, first stage:** `lychee build --target esp32c3` makes programs for the ESP32-C3 without an operating system, as a flash image or ELF file, and `lychee run` and `lychee test` run them in a simulator. Results, checks and traces are those of a computer; ints stay 64-bit. `std/chip` has pins and registers. A blink takes 11.8 KB of flash. **Not yet tested on hardware.** See [docs/EMBEDDED.md](docs/EMBEDDED.md).
- Linux: from 4 MB on, the heap uses huge pages: `pipeline` takes 76 ms instead of 110 and peaks at 151 MB instead of 138. Programs with little memory use what they did.
- Text and maps: comparing, hashing and joining short texts work on whole words, and `m[k] = (m[k] or 0) + 1` and `m[k] += x` look the key up once. `words` went from 105 to 61 ms on Windows and from 90 to 57 on Linux.
- Division: tests of a divisor for 0 and -1 go away where its range rules them out, and the slow 64-bit divide is out of line. The primes are within 3 to 7% of Rust.

## 0.14.0

**Security.** The parts that meet hostile input were reviewed ([docs/SECURITY-REVIEW.md](docs/SECURITY-REVIEW.md)), by the project itself and not by an outside party. Programs built with an earlier version should be built again. Fixed:

- The https client on Linux could be stopped by a server, or by someone on the way to it, with messages cut short in the handshake.
- A damaged or hostile std/db file could make the program read and write outside a page, or go in circles. It is now a runtime error that names the file.
- Certificates on Linux: name constraints, path length, unknown critical extensions and key usage are respected (RFC 5280), and the TLS 1.3 client follows RFC 8446 strictly.
- The https client took an answer that was cut off as complete. Bytes after an answer were read as the next one, and line breaks in a URL or header were sent as they were.
- The HTTP server refuses the forms of a request that a proxy in front of it may read in another way.
- Ciphers read outside a key or nonce of the wrong length. AES without the processor's instructions no longer uses tables; it is slower there (38 MB/s instead of 64).
- On Windows, `run` and `start` find `cmd.exe` in the system directory only.

**Changes to notice.** Visitors of sites on std/web log in again once, because session cookies are encrypted now.

- **HTTPS servers.** `http_tls("fullchain.pem", "key.pem")?` before `http_serve` or `web_serve` serves TLS 1.3 with nothing in front, on Windows and Linux: WebSockets, files, uploads, resumed sessions, several sites by name, and renewed certificates without a restart. `http_to_https(80)` redirects plain http, `req.https` tells them apart. Keys are P-256 or P-384. Not audited. Programs on Windows Server that use the TLS of the system cannot connect to it yet: they do not offer X25519.
- `run`, `run_input` and `start` take a list, which starts the program without a shell and is the way for text from users: `run(["git", "log", x])?`, with `RunOptions{input, env, timeout}` when needed.
- `web_limit(c, "login", 5, 60)` limits what one address may do, `Web.rate` all its requests, `c.ip` is the address.
- `LYCHEE_INTERP=check` runs a program with every raw memory access verified. All suites pass under it, and every parser of the library is fuzzed under it.
- The speed rows of the README chart are measured again, on one desktop with C, Rust, Go, Java, JavaScript and Python: on Windows Lychee is ahead in three, level in one and behind in two; on Linux level in two and behind in four.
- `python tools/build.py` builds the compiler from an existing one, without Rust, and repeats until two results in a row are the same file. The compiler in Lychee is as fast as the build from Rust (`examples/app.lych` in 82 ms against 81, itself in 353 against 386) and its executable is 2.55 MB instead of 4.36.
- **WebAssembly:** `lyc build --target wasm f.lych -o f.wasm` makes programs for browsers and node with the results, checks and traces of native ones, at 1.2 to 2.7 times the native time; a hello world is 2 KB. `std/js` calls JavaScript and back. Threads, sockets and other programs are compile errors there. See [docs/WASM.md](docs/WASM.md). Only the compiler in Lychee has this target.
- The playground of the website compiles programs in the page instead of interpreting them: `numbers` takes 0.4 s instead of 17, and the first visit loads 559 KB instead of 1,032.
- **The compiler in Lychee is complete:** `lyc lsp` is the language server, with the same answers as the one in Rust in 116,300 compared requests, also on broken and half-typed files. `read_bytes(n)` in the core. Completion shows the values of constants and no internal names, in both.
- Objects have a header of one word instead of two: a struct of three fields takes 32 bytes instead of 48. `pipeline` takes 13% less time (Rust now takes 0.88 of it, from 0.78), `words` 9% and `trees` 8%, and `pipeline` uses 142 MB instead of 172. Recursive functions start on a 32-byte boundary, so their speed no longer depends on where they land.
- A failed `assert a && b` says which part failed, with its values, and texts that differ only in what cannot be seen are shown with escapes.
- `http_serve(0, ...)` and `web_serve(0, ...)` take a free port, and `http_port()?` waits until the server answers and gives it: tests of servers need no random port and no retries.
- `lychee spec` is 2,375 tokens instead of 3,150: it starts from what a model knows of Go and says where Lychee differs. Threads, packages and every module are printed on demand, also those without a section (`lychee spec time`). With equal prompts, a session costs 1.5 to 2 times one in Python ([measurements](docs/measurements/models.md#whole-sessions-of-a-model)).
- `while x := maybe { }`, and Go's `for i, x := range xs`. New in the core: `lines`, `is_digits`, `is_digit`, `is_letter`, `is_space`. A function that always ends in `exit` counts as leaving a `catch` block. Clearer errors for an unfinished `${` and for a `for` with a step.
- Windows: a program started by `lychee run` ends when `lychee` is stopped, instead of living on and holding its port.
- **std/db:** the log is tied to its database file by a number in both, so a log left behind no longer brings a deleted database back. Opening a database that failed to open could delete a log that was still needed, and a small file that is not a database was overwritten; both are fixed. `tests/tools/db_power.py` loses any part of the writes not yet synced, at thousands of moments, and finds no wrong state. Files of the previous version open as they are.
- Request handlers may fail (`fn handle(req Request, app App) !Response`): the visitor gets a 500 without the text of the error, which goes to standard error. `http_serve` with a state takes a function literal.
- Templates take a struct or a map, with lists inside lists at any depth. Queries take more conditions: `Query{table: "cards", where: "board", eq: id, also: Query{where: "column", eq: "todo"}}`.
- The compiler in Lychee has every command of the one in Rust except the language server, with the same output, exit codes and files in 206 compared commands: packages, `new`, `summary`, `spec`, `--json`, `mcp` and `upgrade`.
- `embed("file")` puts the contents of a file into the program when it is compiled. `is_dir`, `delete_dir`, `full_path`, `chmod` and `last_error` in std/fs; `os_name()`.
- Far fewer reference counts: locals that read a field, an element or a value of a `match` borrow it, arguments are lent, and the last use of a value hands it over. In the compiler itself 73% of the count-ups are gone and the executable is 15% smaller. A program that reads many objects ([docs/bench/objects.lych](docs/bench/objects.lych)) takes 25% less time; `pipeline` hardly changes.
- `[1, x]`, `max(1, x)`, `Range{low: 0, high: x}` and `[[], [1.0]]` work with a float `x`. Where an int variable gets a float, the error names the declaration to change. `clamp` takes floats.
- Both compilers read and check only the functions of the library that a program reaches: a hello world compiles in 18 ms instead of 28.
- A file that imports the main file back no longer loads it twice ("expected A, got A").
- The README is short, and what it had is in small documents: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) maps the repository.
- [SKILLS/lychee](SKILLS/lychee): a skill in the open Agent Skills format that teaches an AI agent how to work with the language. With it in the prompt, a session of Claude Haiku costs 21% less ([docs/trials](docs/trials/README.md)).
- `select(a, b, ms)` waits for the first of several channels that can receive, or gives -1 when the time is over; `recv(c, ms)?` fails with "timeout"; `make(chan T, n)` makes `send` wait while n values are waiting (before, `n` was accepted and ignored). `ws_messages(ws)` gives the messages of a WebSocket as a channel.
- `db_transaction(db, () => { ... })?` keeps all of its changes or none. Before, an error between `db_begin` and `db_commit` lost every later write. A `Db` used in another thread stops with a message; before, it was copied without a word and could damage the file.
- Templates accept `{{#error}}...{{/error}}` for a plain value. `unix_ms()` in std/time. An unknown function names the import that has it, and a failed `assert contains(...)` shows both texts.
- [docs/TUTORIAL.md](docs/TUTORIAL.md) builds a shared shopping list step by step, checked by CI, and [examples/board](examples/board) is a team board of about 800 lines.

## 0.13.0

- **Linux, serious:** a program that had used `spawn` sent SIGKILL to other processes of the same user when it ended, often to all of them. The table of threads and the table of child process groups were two globals with one name. Versions 0.11.0 and 0.12.0 have it; programs built for Linux with them should be built again. Windows programs are not affected.
- `lychee spec` prints the language and the core library in 3,150 tokens instead of 4,450, and `lychee spec http db` the sections of the modules named; `lychee spec all` prints everything, and the `spec` tool of `lychee mcp` takes a `topic` in place of `full`. The rules that models had doubts about are stated.
- `eprintln(a, b)` prints like `println` to standard error, and `read_all()` gives all of standard input.
- `lower` and `upper` change letters with accents and Greek, Cyrillic and Armenian ones, where they left everything beyond ASCII as it was.
- Whole sessions of a model are measured against Python with hidden tests ([docs/trials/sessions](docs/trials/sessions)): one in Lychee costs 2.7 times as much. The earlier figure of 11% more came from a harness whose own instructions hid the difference.
- AES-GCM, ChaCha20-Poly1305 and SHA-256 use the instructions of the processor made for them (AES, PCLMULQDQ, SHA, AVX2) where it has them, found with CPUID, and the code in Lychee elsewhere. On a Ryzen 5 5600GT, in 16 KB messages: AES-128-GCM from 74 to 3,250 MB/s, ChaCha20-Poly1305 from 156 to 1,950, SHA-256 from 119 to 2,070. With the instructions AES and GHASH also read no tables, so their time does not depend on the key. The machine code is made by `src/stubs/gen.py`; 38,240 cases of `tests/tools/diff_crypto.py` agree with Python and OpenSSL.
- Floats stay in the float registers of the processor between operations, and a comparison of floats jumps directly. Before, every operation moved its operands from general registers and its result back. A matrix product went from 290 to 109 ms, a simulation of five bodies from 107 to 31, the Mandelbrot set from 110 to 32, and `exp`, `ln`, `pow`, `sin` and `atan` take less than half the time. `tests/tools/fuzz_floats.py` compares random float programs with the interpreter.
- New modules `std/linalg` (matrices: product, `solve`, `inv`, `det`, LU, Cholesky, QR, least squares, symmetric eigenvalues, SVD) and `std/solve` (roots of equations, systems and polynomials, integrals, differential equations, minima), with the names of NumPy and SciPy. A product of two 1000 x 1000 matrices takes 35 ms, 33 in NumPy on one thread.
- Large uploads go to files as they arrive: `http_max_body(path, bytes)` allows them for a path, `web_save` keeps one. Six uploads of 500 MB at once use 17 MB of memory. `http_max_conns(n)` limits open connections. Requests over a limit get 413, 431, 411, 408 or 503 instead of a closed connection, and a client that never reads, or sends one byte a second, no longer holds memory or a connection.
- `?int`, `?float`, `?bool` and `?byte` fields in database rows and forms; an empty form input is `none`.
- An int becomes a float inside a list literal where a list of floats is expected: `f([1, 2])` with a `[]float` parameter.
- `move_file(from, to)` and `print_err(text)` in std/fs.
- A function value can be called wherever it is: `fs[0](x)`, `handlers[name](req)`, `adder(3)(4)`, `(op.run)(a, b)`.
- The compiler no longer crashes on deeply nested code: brackets nested more than 200 deep, or more than 1,000 operators in one expression, are an error that says what to do. It no longer crashes either on a struct read from JSON that has a field of an unknown type. `1e999` is an error instead of infinity. `tests/tools/fuzz_check.py` damages programs of this repository and checks that both compilers answer with the same diagnostics.
- New module `std/ws`: WebSocket servers in a handler of `http_serve` or `web_serve` (`ws_accept(req, chat, state)`, `ws_read`, `ws_send`, rooms with `ws_join` and `ws_broadcast`), with the checks of RFC 6455, an Origin check, limits on size and on slow clients, and pings. See [docs/MODULES.md](docs/MODULES.md) and `examples/chat.lych`.
- Files are sent in pieces, with Range requests: `Response{file: path}`, static files and `web_file` no longer read the file whole. Eight downloads of 600 MB at once took 10.8 GB of memory and take 7 MB. Such an answer has an empty `body`, which a test that calls a handler directly will notice.
- `web_serve` returns after Ctrl+C or SIGTERM, so that a program can close its database; it did not.
- Checks of ECDSA signatures are 16 to 20 times faster, X25519 13 times, RSA 5 and SHA-384 2.5 times. An HTTPS request with a new handshake on Linux went from 5.0 to 0.88 ms, against 1.34 ms for Python with OpenSSL.
- `?int`, `?float`, `?byte` and `?bool`: optionals work for every type. `return none`, `if v := x`, `x or 0`, `x == 5`, lists, maps, JSON, threads and generic functions such as `fn first[T](xs []T) ?T` all take them. A list literal of optionals may mix values and `none` where its type is known: `var xs []?str = ["a", none]`.
- **The compiler in Lychee builds programs, and itself.** `compiler/lyc.lych` has every stage now, from the source text to Windows and Linux executables, with the commands `build`, `run`, `test` and `check`. Its executables are the same, byte by byte, as those of the compiler in Rust, for every program of this repository and thousands of random ones, and the compiler that it builds from its own source is the same file again (`tests/tools/bootstrap.py`, run by CI on both systems). The compiler in Rust is still the one that is released: it also has the language server, packages, the MCP server and the playground.
- Programs are loaded at a random address, over the whole address space (ASLR): with base relocations on Windows, and as position-independent executables that correct their own addresses on Linux. No benchmark got slower.
- `lychee mcp`: a Model Context Protocol server with the tools `spec`, `summary`, `check`, `test` and `run`, for coding agents. `check` can apply the mechanical fixes to the file and check again. `lychee new` writes an `.mcp.json` that offers it.
- **Windows, text beyond ASCII:** arguments, file names, environment variables and command lines of started programs are UTF-8 (Windows 10 since version 1903). Before, `args()` gave damaged text for `ç`, and `write_file("ação.txt", ...)` made a file with another name on the disk; a program that wrote such names before will not find them by the right name. What is printed to a console and typed into it is right in any code page of the console.
- Windows: `args()` follows the usual rules for quotes and backslashes, so `"say \"hi\""` is one argument with quotes in it.
- `read_line` reads ahead in blocks instead of asking the system for every byte: 300,000 lines went from 1,574 to 55 ms. A program started by this one does not see input that was already read ahead, and only one thread should read standard input.
- The variable of `for x in xs`, and `b := xs[i]`, use the reference that the list holds instead of taking and dropping one of their own, when nothing the code can reach takes an element out of a list. The `pipeline` benchmark went from 96 to 86 ms. `tests/tools/fuzz_refs.py` compares random programs over shared lists with a build that borrows nothing (`LYCHEE_OPT=borrow`), with freed memory overwritten.
- Loops over lists do less work: a length or an element address that the loop cannot change is read once before it, a value already computed or loaded in the same stretch of code is reused, and the bounds check goes away where the loop or an `if` already keeps the index inside (`for i in 0..len(xs)`, `j + 1` below `len(xs) - 1 - i`). A bubble sort went from 83 to 47 ms. `tests/tools/fuzz_loops.py` compares random loops built with and without these passes; `LYCHEE_OPT=reuse` turns the new ones off.
- Functions with loops start on a 32-byte boundary, as their loops do. Before, the loops were aligned only from the start of a function that was not aligned itself, so the speed of a short loop depended on the size of the code before it.
- PBKDF2 hashes the padded password once instead of in every round.
- Structs of three or four words take 48 bytes instead of 64, and `main` no longer releases its objects one by one right before the program ends. The `pipeline` benchmark went from 133 to 100 ms and `trees` from 59 to 54 ms.
- `lychee build` reports arguments it does not know after the file; `lychee build app.lych --target linux` ignored the target and built for the current system.
- A website with the documentation and a playground: https://martindevbr.github.io/lychee/. The playground runs the real compiler in the browser, built for `wasm32-wasip1`, and interprets the optimized intermediate form in place of the machine code (`src/interp.rs`). Diagnostics, runtime errors with their trace, test blocks, threads and channels, and `std/fs` on files in memory work as in a native program; the network and other programs do not. `LYCHEE_INTERP=1 lychee run` and `lychee test` use the interpreter on any system, and CI runs 27 test suites with it. See `docs/PLAYGROUND.md`.
- The site is made by `site/build.py` from the Markdown files of the repository and published by `.github/workflows/pages.yml` on every push to `main`.

## 0.12.0 (2026-12-21)

- Numbers were checked against Python on 400,000 random cases (`tests/tools/difftest.py`) and the differences fixed. `str(x)` of a float is now the shortest text that reads back as the same float (`0.1 + 0.2` prints `0.30000000000000004`; it was six decimals), `parse_float` gives the nearest float and accepts `1e+5`, `inf` and `nan`, and `fmt(x, d)` rounds the exact value, a tie going away from zero. `round` also sends a half away from zero: `round(-2.5)` is -3, it was -2. The smallest int divided by -1 stops the program instead of wrapping. `docs/REFERENCE.md` has a Numbers section with every rule.
- std/math is rewritten on the fdlibm methods: every function is within 1 unit in the last place of the exact result (2 for `sinh` and `tanh`), measured against mpmath by `tests/tools/math_accuracy.py`, and 2 to 3 times faster. `sin`, `cos` and `tan` are right for any size of argument. New: `expm1 log2 asin acos sinh cosh tanh hypot cbrt is_nan is_inf float_bits float_from_bits`, and for whole numbers `lcm mod ipow isqrt mul_mod pow_mod inv_mod is_prime choose`.
- New modules `std/heap` (a priority queue: `heap_push(h, key, item)`, `heap_pop(h)`) and `std/deque`.
- Core: `min`, `max` and `abs` take floats (and `min`, `max` texts), `join` and `sum` take lists of any numbers, `make([]T, n, value)` makes a filled list, and there are `reverse`, `swap`, `min_of`, `max_of`, `bisect`, `random_float` and `random_seed`. `%=` is accepted. `random(n)` no longer favours small results for a very large n.
- Faster library, same results: text search (8 bytes at a time, Horspool for long patterns, linear in the worst case), `split`, text comparison, `upper` and `lower`, int and float to text, string interpolation (one allocation for up to four parts), sorting (radix sort for `sort_ints` and for int keys of `sort_by`, merge sort for `sort_strs`). `delete` on a map takes constant time; it rebuilt the table before. Map hashes are seeded differently in each run.
- The standard modules were compared with Python too (`tests/tools/diff_time.py`, `diff_encoding.py`, `diff_crypto.py`, `diff_csv.py`, `diff_url.py`, `diff_template.py`, `diff_regex.py`: a million cases). Fixed: `date_from_unix` of the lowest int stopped the program and `date_to_unix` of a huge year returned a wrong number; in std/regex `{2}` with nothing to repeat was read as text and `(?:^)*` was refused; `url_text` wrote `file:a/b` as `file://a/b`; `url_parse` accepted any bytes between IPv6 brackets.
- std/regex is about 3 times faster and skips to the bytes a match can start with; `hex_encode`, `base64_encode` and their decoders are 5 to 9 times faster, `date_iso` 3 times, RSA-2048 verification 3 times, `db_count` up to 20 times. `tests/tools/regex_linear.py` shows the time of one search growing in line with the text on patterns such as `(a*)*b` and `(a|aa)+$`.
- The compiler divides a value that is never negative by a power of two with one shift, and takes its remainder with one mask.
- Accepted now: `xs[f(a)] = xs[g(b)] + 1`, `m[parse_int(k) or 0]`, `9_223_372_036_854_775_807`. Clearer messages for `a, b = b, a`, a return type `(int, int)`, `~x`, and a math or heap function used without its import.

## 0.11.0 (2026-12-21)

- Windows: a second stack overflow in an `http_serve` handler on the same worker could end the server process. After a recovered overflow the stack is reset as the C runtime's `_resetstkoflw` does, so every later overflow has the room of the first one. Building the trace of a stack overflow takes about 15 ms instead of about 100 ms.
- The HTTP client gives a kept connection the time limit of the request that uses it, not the one it was opened with, and no longer sends a request again after its time limit ran out.
- Windows: `kill` returns once every process of the started command has ended, not only the shell that ran it.
- Servers started by `lychee test` listen on 127.0.0.1 only, so the system firewall does not ask about them; `LYCHEE_HOST` sets the address a server listens on. `lychee run` uses one executable path per source file, so the Windows firewall asks about a server once.
- Releases: tagged versions are built by GitHub Actions for Windows and Linux (x86-64), with SHA-256 sums.
- Install scripts: `install.ps1` for Windows (no administrator rights) and `install.sh` for Linux, both checking the SHA-256 sum.
- `lychee upgrade` replaces the compiler with the latest release, after checking its sum.
- `lychee new <template> <dir>` starts a project from the `site`, `api`, `cli` or `worker` template. Each comes with tests, an `AGENTS.md` for coding agents and a `CLAUDE.md` that points to it.
- `--json` diagnostics use `message` instead of `msg` and carry `edits`: the fix as text replacements when it is mechanical, the same as the quick fixes of the language server.
- `llms.txt` at the repository root lists the documents a model should read.
- Benchmarks and token counts against C, Go, Java and JavaScript, with SVG charts in the README.
- Typed JSON: `json_decode[T]` and `json_encode` convert structs, lists, maps, optionals and enums, with errors that name the field. `form_decode[T]` reads form text into a struct. Floats print exactly.
- Any generic call may give its type arguments: `f[T](...)`. `?` works on fallible calls that return optionals.
- std/db: `db_insert` and `db_update` take a struct; `db_select_as[T]` and `db_row_as[T]` read rows as structs.
- std/web: routes, cookies, signed sessions, CSRF checks, forms (`web_form[T]`), uploads, static files and security headers.
- std/template escapes each value for its place in the HTML. std/crypto has scrypt, PBKDF2, `password_hash` and `password_check`.
- std/http limits request size and header count, closes connections that stay silent for 30 seconds and refuses unsafe response headers.
- Modules: names starting with `_` are private to their file, `import "x.lych" as x` gives names only as `x.name`, and a name defined in two imports is an error only where it is used.
- Packages: `lychee add` pins a package from a git repository in `lychee.mod` and `lychee.lock`, `lychee get` downloads what the lock file pins, and `lychee summary` works on packages.
- Structs and enum variants with more than 64 fields no longer leak.
- Integer overflow stops the program instead of wrapping; `wrapping_add`, `wrapping_sub` and `wrapping_mul` wrap on purpose. `LYCHEE_OVF=log` reports each overflow and goes on.
- Runtime errors and stack overflows print a stack trace. `parse_int` fails on numbers outside 64 bits.
- A runtime error in an `http_serve` handler answers 500 and the server goes on. `stopping()` reports Ctrl+C or SIGTERM, and `http_serve` then finishes the requests under way and returns.

## 0.10.0 (2026-12-20)

- The project is now Lychee Lang; source files end in `.lych`.
- HTTP client with keep-alive, and HTTPS: SChannel on Windows, a TLS 1.3 client written in Lychee on Linux.
- Run other programs: `run`, `run_input`, `start`, `wait_proc`, `kill`, `exe_path`.
- `std/db`: a crash-safe B+tree database in one file, with a write-ahead log, tables, indexes and queries.
- `std/crypto`: SHA-2, HMAC, HKDF, ChaCha20-Poly1305, AES-GCM, X25519, RSA and ECDSA checks.
- Function literals with captures, and generic functions, structs and enums.
- Threads and channels (`spawn`, `wait`, `send`, `recv`, `close`, `chan T`) and `http_serve`, a server with a worker on every processor.
- A language server, `lychee lsp`, with setup for VS Code and Neovim.
- Sort by key and by comparison function.

## 0.9.0 (2026-12-18)

- Lists are shared objects with a stable identity: changes made inside a function are seen by the caller.

## 0.8.0 (2026-12-18)

- A new back end: an intermediate form, optimization passes, linear scan register allocation and a new x86-64 emitter.
- `std/regex`, `std/template` and `std/url`.
- Editor support for VS Code and Vim.
- A front end and type checker written in the language itself, tested against the Rust checker.

## 0.7.0 (2026-12-18)

- A Linux x86-64 target that writes a static ELF executable with no libc.
- An int widens to a float wherever a float is expected.
- Float constants, byte list literals and hex byte escapes.

## 0.6.0 (2026-12-18)

- Functions as values, and sorting with a comparison function.
- `std/math`, `std/time`, `std/encoding`, `std/hash` and `std/csv`.

## 0.5.0 (2026-12-18)

- JSON, command line arguments, standard input, environment variables, time, random numbers, number formatting and directory functions.
- A program may define a function with the name of a library function.

## 0.4.0 (2026-12-18)

- Memory is freed automatically by reference counting; `lychee test` reports leaks.
- Some reference cycles are reported at compile time.

## 0.3.0 (2026-12-18)

- Common forms from Go, Rust, Python and JavaScript are accepted when they have one obvious meaning.
- `==` compares any two values by content.
- Locals and arguments are kept in registers; struct fields left out of a literal get default values.

## 0.2.0 (2026-12-18)

- Enums with `match`, maps and floats.
- Several syntax errors reported in one run, and dead code removed.
- `println` prints any value; `lychee summary` works on standard modules.

## 0.1.0 (2026-12-18)

- First version: the compiler, the standard library, the specification and the documentation.
- Windows x86-64 executables written directly, with no linker or C runtime.
