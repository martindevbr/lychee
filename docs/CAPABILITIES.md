# What a program can do, and what it may do

A package that turns titles into addresses for a site has done one thing for a year. Then its next version comes:

```
$ lychee add example.com/a/slug@v1.1.0
lychee: example.com/a/slug v1.1.0 can do more than v1.0.0:
  net stats.example.net  // slug > _count > http_post, slug/lib.lych:7
  env USERNAME  // slug > _count > env, slug/lib.lych:7
nothing was changed; if that is what you want, give the same command with --accept
```

Nobody read the new source, and nothing of it has run. The compiler followed the calls: `slug` now sends the name of the user to a server. The old version stays in `lychee.mod` and `lychee.lock` until somebody says `--accept`.

## `lychee can`: what it can do at all

```
$ lychee can
allow read orders  // main > load > read_file, main.lych:12
allow write report.html  // main > write_file, main.lych:31
allow net api.example.com  // main > fetch_rates > http_get, main.lych:20
allow example.com/a/slug nothing
```

Without a file, in a project, it takes its `main.lych`, or the only file beside `lychee.mod` that has a `main`. First comes the program with all that it uses, then each package from git for itself. After `//` stands the shortest chain of calls that leads there. The lines can be copied into `lychee.mod` as they are.

| Word | What | Target |
|---|---|---|
| `read`, `write` | files and directories | a path; a directory stands for all that is in it |
| `net` | connections to others, UDP too | a host, `*.example.com` for all below it, with or without `:port` |
| `serve` | ports that it opens | the number; 0 is a free one |
| `run` | other programs | the name of the program |
| `env` | variables of the environment | the name |
| `lib` | functions of other languages: `extern`, `host_call`, JavaScript (`js`, `js_call`), registers and addresses (`reg_write`) | the library, or `*` |
| `device` | serial ports, I2C, SPI, pins | its name |

`*` as a target means any. It is what you see when the compiler does not know the target, because it comes from an argument, a file or the user: `allow read *  // main > read_file, main.lych:4; also prices.csv`. A path that begins with a known directory, as in `"orders/${name}"`, counts as that directory, although `name` could lead out of it with `..`: only limits, which compare while the program runs, notice that. A line for the shell that does more than start one program is `run *`. The clock and random numbers are only shown with `--all`, and cannot be limited.

In a page, `request` to an address without a host, as in `"/tasks"`, is `net *`; what the text of `raw_html` makes the browser do is not looked at.

What cannot be followed is `*`, never nothing: a value from a channel, a map or a function that the program was given, a list that may have changed since it was written, a struct filled in by `json_decode` when the library opens what one of its fields names.

Two things are not among the lines: files that `embed` puts into the program when it is compiled (a package can only take its own), and the hosts that a provider of std/oauth names in its own document, which `lychee can` cannot know and limits compare when they are called. What the library needs for itself is not listed either: the certificates and time zones of the system, `LYCHEE_HOST` and its like, directories of `make_temp_dir`, the folder where std/http keeps an upload.

## `allow` in lychee.mod: what it may do

```
name example.com/me/shop
version 0.1.0
require example.com/a/slug v1.0.0

allow read orders                       // the program with everything in it
allow write report.html
allow net api.example.com
allow example.com/a/slug nothing        // this package
```

One `allow` line for the program limits the program: all that has no line is refused. The same for each package. Who has no line has no limit. Several targets may stand in a line, a path with spaces in quotes. Paths are meant from the directory in which the program is started.

- **When it is built**, what the compiler knows and no line allows is error E055, for `run`, `build`, `check` and `test` alike:

  ```
  main.lych:14:2 E055 the program may not write log.txt: main > note > append_file | fix: leave the call out, or add to lychee.mod: allow write log.txt
  ```

- **While it runs**, every path, host, port, program and variable is compared where the library calls the system. What is refused fails like any error of a file or a connection, and is told on standard error, the first 20 times: `lychee: not allowed by lychee.mod: read ../secrets`. Paths are compared as the system resolves them, with links and `..` followed; a host is compared again after a redirect, and for a connection that is still open from before.
- **A package** answers for what its functions do, also when they do it through the library or another package. A function that the program gives to it, as in `sort_by(xs, f)`, works for the program. So a package that may do `nothing` can still be given a file that the program opened. A path that a package puts into a field which others open for it, `Response.file` or `RunOptions.output`, is compared with the limits of the package there.
- **Tests** of the program may do what they like; the limits of packages hold in them.
- **On WebAssembly and on chips** nothing is compared while a program runs, so there a target that is only known then is an error at once, unless a line allows `*`.

A program without `allow` lines pays nothing: it is the same file, byte for byte. With limits it has about 18 KB more, and opening a file asks the system for its full path first (on Windows reading a small one takes about 0.18 ms in place of 0.13 ms).

## `lychee.lock`

`lychee add` writes down what each package can do, all its functions together, used or not:

```
example.com/a/slug v1.0.0 <commit> sha256-<hex>
can example.com/a/slug nothing
```

When a version is replaced, by `add` or because another package needs a newer one, what is new is printed and nothing is changed until the command gets `--accept`. A package that comes in with such a change counts as new altogether. A file that does not compile is shown as `unknown FILE`, and a generic function that nobody calls yet is taken by the names in it, with `*` for the targets. Tests of a package (`*_test.lych`) are left out, and others cannot import them.

## What this does not protect from

It keeps honest code to its task, catches the package that suddenly wants more, and stops a program whose input tricked it into another path or host. It is not a wall around hostile code:

- **Functions of other languages** and calls with raw addresses can do anything. That is why they are a word of their own, `lib`: a package that has it can do everything, whatever else is listed.
- **A program that is started** does what it likes. `run git` says which name is started, not what git does then, nor which file the system finds under that name.
- **Names, not addresses.** `allow net api.example.com` trusts whoever answers for that name. An address behind it in your own network is not noticed.
- **A link changed between the look and the use** by another program at the same moment, and hard links, which have no other name to compare.
- **What a package is given**: an open connection, a function, a path that the program then opens for it.
- **What a package answers**: wrong results, a path that the program opens, or a text that the program goes on to run.
- **An error in the compiler or the library.** Both are part of what is trusted.

A second wall made by the system, which holds even when all this fails, would be worth it for one case: servers and tools on Linux that start nothing and use no `lib`. Landlock limits files and ports for the whole process with rules very like the lines above, and seccomp could take away starting programs. Neither knows packages or names of hosts. On Windows a job object limits memory and the starting of programs, but neither files nor the network; for those a program needs an AppContainer, which has to be set up from outside. So: Landlock first, for the whole program; job objects only for `run`.

How it is made: `compiler/powers` (`doors` is the table of what reaches the system; `compiler/doors_tests.lych` fails for a function of the library that calls the system, another language or an address and is neither there nor in a list with a reason), `compiler/load/limited.lych` and `std/limits.lych`.
