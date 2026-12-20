# Lychee on Linux

The compiler can write a Linux x86-64 executable as well as a Windows one. The result is a static ELF64 file with no libc, no dynamic loader and no other file at run time: the program talks to the kernel through system calls only. A hello world is about 8 KB.

## What works

Everything the Windows target does:

- The whole language and the core library, with reference counting and the leak report of `lychee test`.
- `std/fs`, `std/json` and `std/http`, with the same functions and the same error messages.
- `args()`, `read_line()`, `env()`, `time_ms()`, `unix_time()`, `sleep()`, `random()`, `exit()`.
- Runtime traps with the file and line, and the same exit codes (1 for an error out of `main` or a failed test, 2 for a trap, 4 when the system gives no memory).

The six suites in `tests/` and the programs in `examples/` give the same results on both systems.

## Building and running

The compiler itself builds on Linux with `cargo build --release` and has no dependencies there either.

```
lychee build prog.lych                    for the system the compiler runs on
lychee build --target linux prog.lych     writes prog (no extension)
lychee build --target windows prog.lych   writes prog.exe
lychee run --target linux prog.lych a b
lychee test --target linux tests/core.lych tests/types.lych
lychee check --target linux prog.lych
```

`--target` goes right after the command, before the file. `--target=linux` is accepted too. Without it the target is the system the compiler runs on, so on Linux every command works as the README describes, with `lychee` in place of `lychee.exe`.

Building for the other system always works: the compiler writes either file format on either host.

Running is different:

- On Linux, `run` and `test` execute the program directly.
- On Windows with `--target linux`, `run` and `test` execute the program inside WSL: `wsl.exe -d <distro> --exec /mnt/c/...`. The distribution name comes from the environment variable `LYCHEE_WSL_DISTRO` and is `parrot` when the variable is not set. The program starts in the current directory, seen through `/mnt`.
- On Linux with `--target windows`, `run` and `test` report that the program cannot run there. Use `build` and copy the file.

`build` on Linux marks the output as executable. Built on Windows, the file has no permission bits of its own; WSL shows files under `/mnt/c` as executable, and after copying the file elsewhere `chmod +x prog` may be needed.

The output of `build --target linux` has no extension, so the `*.exe` line of `.gitignore` does not cover it.

## How it is made

- `src/elf.rs` writes the file: one read and execute segment with the headers and the code, one read and write segment with literals and globals, loaded at the fixed address `0x400000`. The code reaches the data relative to `rip`, so there are no relocations. The stack is marked as not executable.
- Functions still call each other with the convention used on Windows (arguments in `rcx`, `rdx`, `r8`, `r9`, then the stack). Only Lychee code calls Lychee code, so nothing outside has to agree.
- The code generator has one more primitive for the library: `__syscall(number, a, b, c, d, e, f)`. It always takes the number and six arguments and returns what the kernel returned, which is a negative error number on failure.
- The entry code stores the initial stack pointer in the library global `__sp0`. The arguments and the environment are read from there.
- The part of the standard library that talks to the system lives in two files with the same functions: `std/os_windows.lych` (DLL calls) and `std/os_linux.lych` (system calls). The compiler loads one of them after `std/prelude.lych`. `std/prelude.lych`, `std/fs.lych` and `std/http.lych` call only the `__os_` functions and are the same for both systems.

## What differs from Windows

- `extern "x.dll" fn ...` cannot work. A program that calls such a function gets error `E051` when built or checked for Linux. A declaration that is never called is accepted.
- The Windows functions that the prelude declares for its own use (`GetStdHandle`, `WriteFile`, `ExitProcess`, `VirtualAlloc`, `GetFileType`) do not exist in a Linux build. Calling one is an unknown function there.
- `env(name)` is case sensitive, like the system. A variable that is set to the empty string returns `""`; on Windows it returns `none`. There is no length limit; on Windows a value of 4096 bytes or more returns `none`.
- `args()` receives the arguments exactly as the kernel passes them. On Windows they are split from the command line by spaces and double quotes.
- Paths use `/` only. `\` is an ordinary character in a file name.
- `write_file` and `append_file` create files with mode 644, and `make_dir` creates directories with mode 755, both reduced by the process umask.
- `std/http` sets `SO_REUSEADDR` on the listening socket, so a server can be restarted at once on the same port. A client that closes the connection early does not end the server: sending uses `MSG_NOSIGNAL`.
- Threads are made with the `clone` system call, each with an 8 MB stack mapped by the program and a guard page. The FS base of each thread points at its own copy of the library's globals. `exit()` from any thread ends the whole process (`exit_group`).
- `http_serve` gives each worker its own listening socket with `SO_REUSEPORT` and an `epoll` loop; Windows uses a thread per connection instead. A handler that takes long therefore delays the other connections of its worker on Linux only.
- `cpus()` counts the processors in the affinity mask of the process, so it follows `taskset`.
- Writing to a closed pipe on standard output ends the program with `SIGPIPE`, as for any Linux command (`prog | head -1`).
- `time_ms()` reads `CLOCK_MONOTONIC`. On both systems only differences are meaningful.

## Known limits

- x86-64 only. No ARM64 output, and no macOS.
- `read_file` asks the system for the file size first, as on Windows. Files that report size 0 but have content, such as those under `/proc`, read as empty.
- No signal handling: Ctrl+C ends the program without flushing buffered output. Output to a terminal is flushed at every line, so this matters only for redirected output.
- Memory comes from `mmap` in blocks of 1 MB or more and is never returned to the system, the same policy as on Windows.
- Reading standard input takes one system call per byte, as on Windows.
- The main thread stack is the 8 MB the system gives by default. Very deep recursion ends with a segmentation fault instead of a Lychee trap.
- So far the Linux programs were built on Windows and executed in WSL 2. The compiler running on a Linux host is exercised by the `linux` job of the continuous integration, which builds it and runs the suites natively.
