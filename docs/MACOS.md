# Lychee on macOS

`lychee build --target macos-arm64 prog.lych` writes a program for macOS 11 or later on Apple silicon. Any computer that runs `lychee` can make one: no Xcode, linker or signing tool is used. Macs with an Intel processor are not supported.

**It is new.** It has only run on the servers of GitHub (`macos-latest`), where `.github/workflows/macos.yml` repeats the tests. Nobody has tried it on a Mac on a desk yet. On a branch `macos/try-NAME` only the first program, the examples and the files `tests/macos/*.lych` run, each with the `.c` of its name as `/tmp/libNAME.dylib`; what the tools of Apple made and said is the artifact `apple-tools`.

## What works

The language and the library as on Linux: threads and channels, files, `std/db`, `http_serve` and https, WebSockets, running other programs, traps with their traces, the stop signals. `lychee` itself runs there, builds for macOS without `--target`, and makes the same bytes as on Linux and Windows. `os_name()` is `"macos"`.

`extern "libNAME.dylib" fn ...` calls a function of a library in `/usr/lib`; with a `/` in the name it is the path of the library. `extern "x.dll|libx.so.1|libx.dylib"` names one for each system. Numbers, floats of 64 and 32 bits (`f32`), texts, lists and a `bool` as the result go as on Linux. What is different:

- **Functions with `...`** (`snprintf`) want everything behind the `...` on the stack: declare as many unused `int` parameters as it takes to make the first of those the ninth, and those behind them as `ptr`, which takes an `int` too. Give a float as `float_bits(x)`.
- **Whole numbers from the ninth on** lie on the stack, where an int of C has 4 bytes and others 8. So the declaration has to say which: `i32` for an int of C, `ptr` for a `long`, a `size_t` or a pointer. Where an `int` there leaves it open, the program does not compile (`E051`).
- **Functions of the program that C calls back**, as `qsort` does, work as on Linux. One with several whole numbers beyond the eighth does not compile (`E051`), for the same reason.
- dyld opens the libraries before the program starts, and reports one that is missing itself.

## The file, and its signature

The kernel of Apple silicon starts only programs with a signature. `lychee` writes an ad-hoc one: it holds the SHA-256 of every piece of the file and names nobody. That is enough for a program that you build, copy with `scp` or install with `curl`. A file that a **browser** has downloaded is marked, and macOS then refuses programs that are not signed by a registered developer and checked by Apple. `xattr -d com.apple.quarantine prog` takes the mark away. To give programs to others that way, sign them again with `codesign` and an identity of Apple; `lychee` does not do it.

A program that has run must not be written over in place: macOS remembers its signature, and would end the new one at once. `lychee` writes a new file and renames it.

## What differs from Linux

- **What a program leaves behind.** On Linux `proc_stop` and the end of a program end everything that a program has started, however it hides. Here they find it by its parents, its session and a variable `LYCHEE_KEEPERS` in its environment. What makes a session of its own, loses its parent and is a program of macOS itself (such as `/bin/sleep`), whose variables the system hides, goes on. That goes for `leaves` too: the end of what a program left running is noticed within a second.
- **A program killed** with a signal that cannot be caught ends what it had started with `std/proc`, as on Linux. One started with `start` goes on: Linux ends it, and macOS has nothing like that.
- **The limit of memory** for a program that is run (`RunOptions`) is checked 50 times a second by the program that waits for it, for it and what it started together, and ends it with code -9. What it takes in between is not noticed.
- **`http_serve` with several workers** takes connections from one shared socket; on Linux each worker has its own.
- **A thread that waits** takes about 66 KB of memory, since pages have 16 KB; on Linux it is less than 40.
- **Serial ports** are `/dev/cu.NAME`; `/dev/tty.NAME` is the same port and opens as that. **I2C and SPI** (std/bus) are not there; opening one is an error that says so.
- **`lychee build --lib`** writes `libNAME.dylib`. A C program that is linked with it needs to be told where it lies: `cc main.c -L. -lfruit -Wl,-rpath,@executable_path`. One in Lychee names the place itself: `extern "@executable_path/libfruit.dylib" fn ...`.
- **`--record` and `replay` with native code** are not there. `lychee replay` of a recording made elsewhere works, for it interprets.
- **The checking mode of the interpreter** (`LYCHEE_INTERP=check`) has a small system of its own in place of the real calls, as on Windows.
- **Certificates** of authorities are read from `/etc/ssl/cert.pem`, which comes with the system. Those that somebody added to the keychain are not known; `SSL_CERT_FILE` names another file.

## How it is made

The code is that of [ARM64.md](ARM64.md); `x18` was already left alone. New are the file and the system layer.

| File | Contents |
|---|---|
| `compiler/arm64/macho.lych` | the Mach-O file: segments, what dyld fills in, the signature |
| `std/os_macos.lych` | faults, threads, the machine, names in directories |
| `std/os_macos_calls.lych` | the system calls of Linux as functions of libSystem |
| `std/os_macos_net.lych` | sockets, names of hosts, kqueue |
| `std/os_macos_proc.lych` | other programs |
| `std/os_macos_lib.lych` | what a library made with `--lib` needs of the system |

**System calls.** Apple keeps only the functions of libSystem as they are, not the calls of the kernel. So the program is linked with that one library. `std/os_linux*.lych` are used as they are: when they are read for macOS, `__syscall(41, ...)` becomes `__sys_41(...)` (`load.named_calls`), and that is a function which takes and gives what Linux does. It translates flags, structures in memory and the numbers of errors. What works in another way altogether, such as `epoll`, has a function `__mac_NAME` in the place of `__NAME`.

**The start.** dyld calls the program as a function, `main(argc, argv, envp)`. The words lie in memory one behind the other as Linux has them, so the rest of the start is the same.

**The globals of a thread** are in `x28`. A signal may come while a function of the system runs, which uses that register for itself, so each thread also keeps the address under a key of `pthread`, and the handler of a fault takes it from there.

**A fault** ends in the handler on a stack of its own. When `attempt` catches it, the handler never returns; `__sigreturn` with `UC_RESET_ALT_STACK` tells the kernel that this stack is free, as `longjmp` does.

**Waiting** for a lock or a channel uses `__ulock_wait` and `__ulock_wake`, on which the C++ library of Apple stands too. Apple does not document them.

**Children.** There is no `signalfd`: a handler of `SIGCHLD` writes into a pipe. `pipe` and the mark that a started program does not get its ends are two calls, so a lock keeps `fork` out in between.
