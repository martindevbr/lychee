---
name: lychee
description: Work with Lychee, the small compiled programming language of .lych files. Use it to write, read, fix, test, debug or run Lychee code, in any project with .lych files or a lychee.mod, when the `lychee` command is mentioned, and for questions about the language. Not for lychee the fruit.
---

# Lychee

You were not trained on this language, and need not be: it reads like Go with Rust's `?` and `match`, and the compiler corrects the rest.

## Work loop

1. Run `lychee spec` once and read all of it: it is the whole language, with std/fs and std/json. If the program needs another module, ask in the same command: `lychee spec; lychee spec http db`. For the modules it only names, `lychee summary std/time` lists the functions. Do not search `lychee spec full`: it is long and adds nothing you need to start.
2. Write the whole program in one go, without deliberating over syntax: a wrong guess costs one line of error with its `fix:`.
3. Try it with a single command: `lychee test main.lych && printf 'input\n' | lychee run main.lych args`. Both compile first, so `lychee check` before them is a wasted call.
4. Apply every `fix:` as written, all in one edit, and run again. Stop when the output is right.

No `lychee` command: see [setup.md](setup.md).

## What goes wrong

The compiler catches most habits from other languages. These it explains badly or cannot see:

- `s[i]` is a byte: compare it with `'a'`, not `"a"`. As text it is `chr(s[i])`.
- Slices and indexes do not clamp or count from the end: `s[0..9]` of a shorter text and `xs[-1]` stop the program. Write `s[..min(9, len(s))]` and `xs[len(xs) - 1]`.
- `m[k]` stops the program when the key is missing, also in `append(m[k], v)`: before it, `if !has(m, k) { m[k] = [] }`.
- There are no map literals (`m := make(map[str]int)`), no `xs + ys` for lists, no tuples, no `step` in `for`, no `while x := ...`.
- `sort`, `sort_strs` and `reverse` change the list and return nothing.
- `parse_int(s) or 0 == 0` needs parentheses: `(parse_int(s) or 0) == 0`.
- A `catch` block gives a value or leaves, and calling your own function that exits does not count: put `exit(2)` in the block.
- An error that leaves `main` prints a trace and exits with 1. For a clean message or another code: `eprintln(...)`, then `exit(n)`.
- `s += part` in a long loop is quadratic. Use `b := make([]byte, 0)`, `push(b, part)`, `str(b)`.
- JSON: declare structs and use `json_decode[T]`; it checks every type and names the wrong field. Do not walk `Json` by hand when the shape is known. A field that may be missing or null is `?T`.
- `http_serve(port, handle, state)` gives each worker its own copy of `state`. For data in memory use the `http_accept` loop, or `web_serve` of std/web, which runs one handler at a time.

## More, only when the task needs it

- [programs.md](programs.md): patterns for command-line tools, data files, JSON, threads.
- [servers.md](servers.md): patterns with tests for JSON services, websites, a database, WebSockets.
- [debugging.md](debugging.md): reading a trace, failed tests, slow programs.
- [limits.md](limits.md): what Lychee cannot do. Read it before promising a platform, a protocol or a library.
