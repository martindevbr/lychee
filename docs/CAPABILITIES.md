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
| `lib` | functions of other languages: `extern`, `host_call`, JavaScript (`js`, `js_call`), registers and addresses (`reg_write`, `struct_at`, `struct_put`) | the library, or `*` |
| `device` | serial ports, I2C, SPI, pins | its name |

`*` as a target means any. It is what you see when the compiler does not know the target, because it comes from an argument, a file or the user: `allow read *  // main > read_file, main.lych:4; also prices.csv`. A path that begins with a known directory, as in `"orders/${name}"`, counts as that directory, although `name` could lead out of it with `..`: only limits, which compare while the program runs, notice that. A line for the shell that does more than start one program is `run *`. The clock and random numbers are only shown with `--all`, and cannot be limited.

In a page, `request` to an address without a host, as in `"/tasks"`, is `net *`; what a text of `html` or `raw_html` makes the browser load or run is not looked at: `html("<img src='https://example.org/?${x}'>")` sends `x` there and is not shown.

What cannot be followed is `*`, never nothing: a value from a channel, a map or a function that the program was given, a list that may have changed since it was written, a struct filled in by `json_decode` when the library opens what one of its fields names.

Two things are not among the lines: files that `embed` puts into the program when it is compiled (a package can only take its own), and the hosts that a provider of std/oauth names in its own document, which `lychee can` cannot know and limits compare when they are called. What the library needs for itself is not listed either: the certificates and time zones of the system, `LYCHEE_HOST` and its like, directories of `make_temp_dir`, the folder where std/http keeps an upload.

### What a change adds: `--since`

```
$ lychee can --since HEAD
allow net stats.example.net  // main > say > http_post, lib.lych:5
allow env USERNAME  // main > say > env, lib.lych:5
// named only now, `read *` was there: allow read keys/id  // main > load > read_file, lib.lych:3
```

The program as it lies here, with what is not committed yet, against the same file at a commit, a tag or a branch: one line for each thing that it could not do then, for the program and for each package. The exit code is 1 when there is such a line, 0 when there is none, and 2 when it cannot be told: one of the two does not compile, or git has no such commit (a CI job needs more than the last one: `fetch-depth: 0`). The line behind `//` is no new power, since `*` was there before, and does not count for the exit code; it is worth a look all the same.

The old files go into a temporary directory; the repository and its index stay as they are. Packages that the old `lychee.lock` pins and that are not here are downloaded and compared with their hash. A file that was not there could do nothing, so all it can do is new.

When [files for one system](REFERENCE.md) such as `place.linux.lych` lie beside those of the program, the other systems are compared too, and a line that holds only there ends with `for linux`. A system for which the program does not compile now is left out.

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

- **While it runs**, every path, host, port, program and variable is compared where the library calls the system. What is refused fails like any error of a file or a connection, and is told on standard error, the first 20 times: ``lychee: not allowed by lychee.mod: read ../secrets (`allow read ../secrets` allows it)``. Paths are compared as the system resolves them, with links and `..` followed; of a directory above an allowed one a program may learn that it is there, its size and its time (`file_time("..")`), not what is in it; a host is compared again after a redirect, and for a connection that is still open from before.
- **A package** answers for what its functions do, also when they do it through the library or another package. A function that the program gives to it, as in `sort_by(xs, f)`, works for the program. So a package that may do `nothing` can still be given a file that the program opened. A path that a package puts into a field which others open for it, `Response.file` or `RunOptions.output`, is compared with the limits of the package there.
- **Tests** of the program may do what they like; the limits of packages hold in them.
- **On WebAssembly and on chips** nothing is compared while a program runs, so there a target that is only known then is an error at once, unless a line allows `*`.

A program without `allow` lines pays nothing: it is the same file, byte for byte. With limits it has about 18 KB more, and opening a file asks the system for its full path first (on Windows reading a small one takes about 0.18 ms in place of 0.13 ms).

### Time and memory

```
allow time 60s
allow memory 500MB
```

`ms`, `s`, `m`, `h` and `KB`, `MB`, `GB` (1024 KB) are the units. These two are for the whole program, never for a package, and alone they refuse nothing else. When the time is over the program is ended, with what its first thread runs (a program that another thread runs may go on); what the first thread has printed is still written, if somebody takes it within half a second. The exit code is 124:

```
lychee: the program was ended, its time is over: `allow time 60s` in lychee.mod
```

When memory is used up, the program ends as it does when the machine has no more, with exit code 4 and `` out of memory (`allow memory 500MB` in lychee.mod), MB asked for: 0000064 ``. On Windows the limit is for the program and all that it starts together, on Linux for each process, where the stack of each thread counts with 8 MB. Tests, libraries, WebAssembly and chips have neither limit, macOS none of memory; a build for these says so.

## `lychee run --only`: limits for one run

```
$ lychee run --only "read . net api.example.com time 5s" report.lych
```

The same words, nothing written anywhere, for a program that somebody else or a model has just made. Each kind begins anew, several targets may follow, and what is not named is refused: `--only nothing` lets it compute and print. It comes on top of `lychee.mod` and can only take away. Known excess is E055 before the program starts; the rest is refused while it runs: ``lychee: not allowed by --only: read ../a (`read ../a` in it allows it)``.

## `lychee.lock`

`lychee add` writes down what it finds by looking at a package by itself, all its functions together, used or not, on Windows, Linux, macOS and WebAssembly alike: what a file for one system such as `place.linux.lych` adds is there whatever system the command runs on:

```
example.com/a/slug v1.0.0 <commit> sha256-<hex>
can example.com/a/slug nothing
```

This is a first look before you take a package, and a comparison between its versions. It is no promise that the list is complete: the package is looked at without the program that will use it. What counts is the program itself. `lychee can` on it shows what it and its packages reach together, and the `allow` lines in `lychee.mod` hold at every build and while it runs, whatever the lock says.

A line with `main` in front, `can example.com/a/slug main write report.html`, is what happens only if your program calls the `main` of a file of the package. It asks for `--accept` only when it is new since the locked version.

`lychee get` looks again at a package with files for one system, or beside one, when the lock says less than it can do: a lychee before 0.53 did not read those files. Then it changes nothing and fails until it gets `--accept`. What the lock already says to be `unknown` is no reason to fail.

That takes a minute for a large package, so it is done once: the last line of `lychee.lock` is then `// Looked at by lychee 0.53.0: sha256-...`, with a hash of all that the lock says. While it fits, `get` does not look again. A change of any other line that counts, one more package or another version of Lychee voids it. `add` writes the line only when it looked at every package of the lock, so after adding one to others run `lychee get` once and commit the lock. The same holds after a `get` that locked a package which the lock did not have yet: the next one looks, and adds the line. Two people with different versions of Lychee replace each other's line in turn, so a team does best with one version. The line is no signature: whoever edits the lock can work out a new one, and then `get` does not notice what they left out. Read a change of `lychee.lock` in a pull request like a change of the code; the line changes with it. What the program really does is held by `lychee can` and the `allow` lines, which do not ask the lock.

When a version is replaced, by `add` or because another package needs a newer one, what is new is printed and nothing is changed until the command gets `--accept`. A package that comes in with such a change counts as new altogether. Each file is looked at as a program gets it there, imported alone and as part of its directory, with the files that stand in on that system. What could not be looked at so is shown as `unknown FILE`, with the reason: a file that compiles for none of the systems it is for, generic functions that compile only for a chip, all files of a package in which two names differ only in upper and lower case, since what an import gets then depends on the disk and on the order of the imports, and a file that can get other names from what else a program imports. The last one is a file that imports `../o/x.lych`: where the program imports the directory `../o` as well, the file sees the names of all files in it. Of a very large package not everything is looked at; then `unknown *` says so. Otherwise a generic function that nobody calls yet is taken by the names in it, with `*` for the targets. Tests of a package (`*_test.lych`) are left out, and others cannot import them.

## What this does not protect from

It keeps honest code to its task, catches the package that suddenly wants more, and stops a program whose input tricked it into another path or host. It is not a wall around hostile code:

- **Functions of other languages** and calls with raw addresses can do anything. That is why they are a word of their own, `lib`: a package that has it can do everything, whatever else is listed.
- **A program that is started** does what it likes. `run git` says which name is started, not what git does then, nor which file the system finds under that name.
- **Names, not addresses.** `allow net api.example.com` trusts whoever answers for that name. An address behind it in your own network is not noticed.
- **A link changed between the look and the use** by another program or another thread of this one at the same moment, and hard links, which have no other name to compare.
- **What a package is given**: an open connection, a function, a path that the program then opens for it.
- **What a package answers**: wrong results, a path that the program opens, or a text that the program goes on to run.
- **An error in the compiler or the library.** Both are part of what is trusted.

A second wall made by the system, which holds even when all this fails, would be worth it for one case: servers and tools on Linux that start nothing and use no `lib`. Landlock limits files and ports for the whole process with rules very like the lines above, and seccomp could take away starting programs. Neither knows packages or names of hosts. On Windows a job object limits memory and the starting of programs, but neither files nor the network; for those a program needs an AppContainer, which has to be set up from outside. So: Landlock first, for the whole program; job objects only for `run`.

How it is made: `compiler/powers` (`doors` is the table of what reaches the system; `compiler/doors_tests.lych` fails for a function of the library that calls the system, another language or an address and is neither there nor in a list with a reason), `compiler/load/limited.lych` and `std/limits.lych`.
