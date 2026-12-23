---
name: lychee
description: Work with Lychee, the small compiled programming language of .lych files. Use it to write, read, fix, test, debug or run Lychee code, in any project with .lych files or a lychee.mod, when the `lychee` command is mentioned, and for questions about the language. Not for lychee the fruit.
---

# Lychee

You were not trained on it: it reads like Go with Rust's `?` and `match`, and the compiler corrects the rest.

## Work loop

1. Run `lychee spec` once and read all of it: it is the whole language, with std/fs and std/json. For other modules add their names: `lychee spec; lychee spec http`. Where a module has no section, `lychee summary std/hash` lists its functions. Leave `lychee spec full` alone: it is long.
2. Write the whole program at once, without deliberating over syntax: a wrong guess costs one line of error with its `fix:`.
3. Try it with a single command: `lychee test main.lych && printf 'input\n' | lychee run main.lych args`. Both compile first, so skip `lychee check`.
   `--only TEXT` runs the tests with that in their name, `--coverage` lists what no test ran, and `lychee doc sort_by` says what a library function does.
4. Apply every `fix:` as written, in one edit, and run again. Stop when the output is right.

No `lychee` command: see [setup.md](setup.md).

## What goes wrong

The compiler explains most mistakes. These it explains badly or cannot see:

- `s[i]` is a byte: compare it with `'a'`, not `"a"`. As text: `chr(s[i])`.
- Slices and indexes do not clamp or count from the end: `s[0..9]` of a shorter text and `xs[-1]` stop the program. Write `s[..min(9, len(s))]` and `xs[len(xs) - 1]`.
- `m[k]` stops the program when the key is missing, also in `append(m[k], v)`: before it, `if !has(m, k) { m[k] = [] }`.
- An empty map is `make(map[str]int)`; `{}` works only where its types are known. No `xs + ys` for lists, no tuples, no `step` in `for`.
- A literal may leave out fields, except those whose type is a struct or an enum.
- `or` binds less than `==`: `(f(s) or 0) == 4`. In a test write `assert f(s)? == 4`.
- An error that leaves `main` prints a trace and exits with 1. Otherwise `eprintln(...)` and `exit(n)`.
- `s += part` in a long loop is quadratic. Use `b := make([]byte, 0)`, `push(b, part)`, `str(b)`.
- JSON: declare structs and use `json_decode[T]`; it checks every type and names the wrong field. Do not walk `Json` by hand. A field that may be missing or null is `?T`.
- `http_serve(port, handle, state)` gives each worker its own copy of `state`. For data in memory use the `http_accept` loop or `web_serve` of std/web.

## More

The specification is enough for a program that reads input, files or JSON and for a simple server. Open one of these when the task goes beyond that:

- [programs.md](programs.md): complete patterns: command line, data files, JSON of unknown shape, threads.
- [servers.md](servers.md): state shared between requests, a database behind a server, WebSockets.
- [websites.md](websites.md): pages with forms, sessions and a database.
- [debugging.md](debugging.md): reading a trace, failed tests, slow programs.
- [limits.md](limits.md): what Lychee cannot do. Read it before promising a platform, a protocol or a library.
