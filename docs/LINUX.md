# Lychee on Linux

The compiler can write a Linux x86-64 executable as well as a Windows one. The result, unless the program calls C libraries itself, is a static ELF64 file with no libc, no dynamic loader and no other file at run time: the program talks to the kernel through system calls only. A hello world is about 0.34 KB (342 bytes), a small program with numbers, texts and traces 18 KB.

## What works

Programs for ARM64 are made with `--target linux-arm64`; [ARM64.md](ARM64.md) has what differs. Everything the Windows target does:

- The whole language and the core library, with reference counting and the leak report of `lychee test`.
- The whole standard library, with the same functions and the same error messages, https included.
- `run`, `run_input`, `start`, `wait_proc`, `kill` and `exe_path`, and std/proc.
- `lychee profile` and [`--record`](RECORDING.md), on x86-64.
- `args()`, `read_line()`, `env()`, `time_ms()`, `unix_time()`, `sleep()`, `random()`, `exit()`.
- Runtime traps with the file and line, and the same exit codes (1 for an error out of `main` or a failed test, 2 for a trap, 4 when the system gives no memory).

The suites in `tests/` and the programs in `examples/` give the same results on both systems.

## Building and running

The compiler is a program like any other and has no dependencies on Linux either; [INSTALL.md](INSTALL.md#building-from-source) says how to build it.

```
lychee build prog.lych                    for the system the compiler runs on
lychee build --target linux prog.lych     writes prog (no extension)
lychee build --target windows prog.lych   writes prog.exe
lychee run --target linux prog.lych a b
lychee test --target linux tests/core.lych tests/types.lych
lychee check --target linux prog.lych
```

`--target` goes right after the command, before the file. `--target=linux` is accepted too. Without it the target is the system the compiler runs on, so on Linux every command works as [INSTALL.md](INSTALL.md#commands) describes, with `lychee` in place of `lychee.exe`.

Building for the other system always works: the compiler writes either file format on either host.

Running is different:

- On Linux, `run` and `test` execute the program directly.
- On Windows with `--target linux`, `run` and `test` execute the program inside WSL: `wsl.exe -d <distro> --exec /mnt/c/...`. The distribution name comes from the environment variable `LYCHEE_WSL_DISTRO` and is `parrot` when the variable is not set. The program starts in the current directory, seen through `/mnt`.
- On Linux with `--target windows`, `run` and `test` report that the program cannot run there. Use `build` and copy the file.

`build` on Linux marks the output as executable. Built on Windows, the file has no permission bits of its own; WSL shows files under `/mnt/c` as executable, and after copying the file elsewhere `chmod +x prog` may be needed.

The output of `build --target linux` has no extension, so the `*.exe` line of `.gitignore` does not cover it.

## How it is made

- `compiler/native/elf.lych` writes the file: one read and execute segment with the headers and the code, one read and write segment with literals and globals. The file is position independent (`ET_DYN` without an interpreter), so the kernel loads it at a random address. The code reaches the data relative to `rip`; the few words of the data that hold an address, for string literals and function values, are corrected by 39 bytes of code that run before the program, from a list of 4 bytes per word. The stack is marked as not executable.
- Functions still call each other with the convention used on Windows (arguments in `rcx`, `rdx`, `r8`, `r9`, then the stack). Only Lychee code calls Lychee code, so nothing outside has to agree.
- The code generator has one more primitive for the library: `__syscall(number, a, b, c, d, e, f)`. It always takes the number and six arguments and returns what the kernel returned, which is a negative error number on failure.
- The entry code stores the initial stack pointer in the library global `__sp0`. The arguments and the environment are read from there.
- The part of the standard library that talks to the system lives in two sets of files with the same functions: `std/os_windows*.lych` (DLL calls) and `std/os_linux*.lych` (system calls). The compiler loads one of them. The rest of the library calls only the `__os_` functions and is the same for both systems, https clients aside.

## What differs from Windows

- `extern` names shared libraries, `extern "libz.so.1" fn ...`, and `"x.dll|libx.so.1"` names one for each system ([REFERENCE.md](REFERENCE.md#c-libraries)). A program that calls a function of a DLL alone gets error `E051` when built or checked for Linux. A declaration that is never called is accepted, and so is a call that only another system reaches: `if os_name() == "windows" { ... }`.
- The Windows functions that the prelude declares for its own use (`GetStdHandle`, `WriteFile`, `ExitProcess`, `VirtualAlloc`, `GetFileType`) do not exist in a Linux build. Calling one is an unknown function there.
- `env(name)` is case sensitive, like the system. A variable that is set to the empty string returns `""`; on Windows it returns `none`.
- `args()` receives the arguments exactly as the kernel passes them. On Windows they are split from the command line by spaces and double quotes.
- Paths use `/` only. `\` is an ordinary character in a file name.
- `write_file` and `append_file` create files with mode 644, and `make_dir` creates directories with mode 755, both reduced by the process umask. `copy_file` and `copy_dir` give what is new the permissions of the old, without setuid; `make_temp_dir` makes a directory with mode 700.
- `std/http` sets `SO_REUSEADDR` on the listening socket, so a server can be restarted at once on the same port. A client that closes the connection early does not end the server: sending uses `MSG_NOSIGNAL`.
- Threads are made with the `clone` system call, each with an 8 MB stack mapped by the program and a guard page. The FS base of each thread points at its own copy of the library's globals. `exit()` from any thread ends the whole process (`exit_group`).
- `http_serve` gives each worker its own listening socket with `SO_REUSEPORT` and an `epoll` loop; Windows uses a thread per connection instead. When a handler takes long, another thread takes over the loop of its worker ([http_seats.lych](../std/http_seats.lych)).
- `cpus()` counts the processors in the affinity mask of the process, so it follows `taskset`.
- Writing to a closed pipe on standard output ends the program with `SIGPIPE`, as for any Linux command (`prog | head -1`).
- `time_ms()` reads `CLOCK_MONOTONIC`. On both systems only differences are meaningful.
- Names are resolved without libc: `/etc/hosts` first, then a DNS query over UDP to each `nameserver` of `/etc/resolv.conf` (127.0.0.1 when there is none), for A records and, when there are none, AAAA records. Each server gets two tries of 2 seconds. `search` and `options` lines are ignored, and an answer too long for UDP is not retried over TCP.
- https uses a TLS client written in Lychee (`std/tls_own.lych` and `std/tls_client.lych`, with `std/crypto.lych` and `std/x509.lych`): TLS 1.3, and 1.2 for servers that know no better; X25519, P-256 or P-384; ChaCha20-Poly1305 or AES-GCM; certificates with RSA, ECDSA P-256 or P-384 keys. The trusted roots come from the first of `/etc/ssl/certs/ca-certificates.crt`, `/etc/pki/tls/certs/ca-bundle.crt`, `/etc/ssl/ca-bundle.pem`, `/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem` and `/etc/ssl/cert.pem` that exists, or from the file named by `SSL_CERT_FILE`. They are read once per program.
- Of TLS 1.2 only ECDHE with AES-GCM or ChaCha20-Poly1305 is accepted, signed with SHA-256 or longer. A server that offers only TLS 1.1, CBC ciphers, the RSA key exchange or another curve fails with `TLS with host: no TLS version or cipher in common`, and one without secure renegotiation (RFC 5746) with an error that says so.
- The chain must be complete: missing intermediates are not fetched, as Windows does. The error names the certificate that is missing and the address that the certificate below it gives. Nobody has vouched for that address yet: the operator of the server should add the missing certificate, or look at what is there before trusting it. Revocation is not checked on either system.
- An end of the connection without `close_notify` is an error, on Windows too: somebody on the way could have cut the answer. It only shows with answers that give no length.
- `run` and `start` use `fork` and `execve`: through `/bin/sh -c` for a text, directly for a list. Standard output and standard error of `run` are read with `poll`, so neither can fill up and block the command. A started command gets its own process group; `kill` and the end of the program send `SIGKILL` to that group.
- While `run_input` writes to the command, `SIGPIPE` is ignored, so a command that stops reading does not end the program.
- `std/db` uses `pread64`, `pwrite64`, `fdatasync`, `fsync` and `ftruncate`, and takes an exclusive `flock` on the database and its log. On Windows it uses `ReadFile` and `WriteFile` with an offset, `FlushFileBuffers`, `SetEndOfFile` and a `LockFileEx` lock on one byte far past the end of each file. Either lock only keeps a second `db_open` out; other programs can still read the files. After a new database file its directory is synced too.

## Known limits

- Another system: macOS has [a page of its own](MACOS.md).
- `lychee build --lib --target linux x.lych` makes a shared library ([REFERENCE.md](REFERENCE.md#libraries-for-other-languages)).
- Programs that call C libraries, and libraries made by `build --lib`, run as the same files with musl (Alpine 3.12 and 3.20) and with glibc from 2.28 (Debian 10 to 13, Ubuntu 20.04, Fedora), also as an ordinary user without rights and where `clone3`, `rseq`, `membarrier`, `getrandom` and others are refused: `.github/workflows/c-libraries.yml` tries it. Programs for ARM64 that call C libraries ran there on a real processor, with Alpine 3.20, Debian 10, 12 and 13 and Ubuntu 24.04.
- Ctrl+C and SIGTERM end the program without flushing buffered output, unless it has called `stopping()`, which `http_serve` does. Output to a terminal is flushed at every line, so this matters only for redirected output.
- Addresses are not memory: a list of 3 MB reserves 192 MB of them, so that it can grow in place, and `VmPeak` (`VIRT` in top) is then large while `RES` is what is used. Containers count what is used, and so does `vm.overcommit_memory=2`, where reserved pages without access are free. Only `ulimit -v` counts addresses, and under it much less is reserved.
- A program that the system gives no memory ends with exit code 4 and `out of memory, MB asked for: 0000514` on standard error.
- Memory comes from `mmap`, 1 MB at a time until the heap has 4 MB, and then by a quarter of what it has, at addresses that are multiples of 2 MB and with `madvise(MADV_HUGEPAGE)`. It is not returned to the system before the thread that owns it ends; blocks above 512 KB have pages of their own and are. [BACKEND.md](BACKEND.md#where-linux-and-short-texts-lost-time) has the reason. A kernel without huge pages, or set to `never`, gives ordinary ones.
- The stack of the main thread is the 8 MB the system gives by default. Going over it stops the program with `trap: stack overflow` and the calls.
- Tested in WSL 2 (Parrot) and on the Ubuntu of the continuous integration, whose `linux` job builds the compiler and runs the suites natively.
