# How the compiler works

There are two compilers with the same stages, and they write the same executables byte by byte. The one in `src/` is about 20,500 lines of Rust with no external crates; it is the one released, and it also holds the language server, the package commands and an interpreter. The one in `compiler/` is written in Lychee and builds itself; its files have the same names with the ending `.lych` ([SELFHOST.md](SELFHOST.md)). [ARCHITECTURE.md](ARCHITECTURE.md) says which file to open for what.

```
source.lych
   |  lexer.rs      text to tokens; newlines end statements
   |  parser.rs     tokens to syntax tree; recognizes foreign syntax and suggests the Lychee form;
   |                after an error it resumes at the next top-level item
   |  check.rs      names and types; lowers interpolation, string operators and builtins to calls
   |  lower.rs      typed tree to an intermediate form with explicit reference counting (ir.rs)
   |  opt.rs        constant and copy propagation, dead code, inlining, strength reduction,
   |                removal of redundant count operations
   |  regalloc.rs   linear scan register allocation
   |  x64.rs        machine code for x86-64
   |  pe.rs, elf.rs write the executable for Windows or Linux
   v
program.exe
```

The one in Lychee also writes WebAssembly modules ([WASM.md](WASM.md)); compiled that way itself, it is what the [playground](https://martindevbr.github.io/lychee/play/) runs. Programs with threads go to `interp.rs` there, which runs the optimized intermediate form instead of machine code. `LYCHEE_INTERP=1 lychee run` does the same on any system; see [PLAYGROUND.md](PLAYGROUND.md).

## Facts about the generated programs

- **No linker and no C runtime.** On Windows the executable imports only the system functions it calls (`kernel32.dll`, plus `ws2_32.dll` when `std/http` is used and `secur32.dll` for https). On Linux it is a static ELF file that talks to the kernel with system calls. `lychee build --target linux` and `--target windows` work from either system.
- **Only reachable functions are emitted.** Code that the program never calls, including unused parts of the standard library, is left out of the executable.
- **The standard library is written in Lychee.** `std/prelude.lych`, `std/fs.lych` and `std/http.lych` are embedded in the compiler. Of the library, only the functions that a program reaches are parsed, checked and compiled; `LYCHEE_CHECK=all` checks every one, for work on the library itself. Only a handful of memory primitives are built into the code generator.
- **One word per value.** Integers, floats, booleans and bytes are stored in 64-bit slots. Strings and lists are references to an object laid out as `[length][capacity][address of the elements]`, and structs to a sequence of fields. A list keeps its identity when it grows, so every variable holding it sees the change. Strings always carry a terminating zero byte, so they can be passed to C APIs unchanged.
- **Memory safety without a collector.** There is no way to take the address of a local, no pointer arithmetic, no null, no uninitialized variable, and every index is checked. Every heap object carries a reference count, and the compiler inserts the code that releases a value when its last reference goes away: at the end of a block, on overwrite, and on every early exit including error propagation. The programmer writes nothing for this.
- **A small allocator written in Lychee.** Blocks come in power-of-two sizes with one free list per size. `lychee test` counts live objects and reports any that were never released.
- **Fallible functions cost one register.** The error string travels in `rdx` beside the normal result in `rax`. Checking it is a single test instruction.

The Rust implementation is a bootstrap stage: it will be retired once the compiler in Lychee has the remaining commands.
