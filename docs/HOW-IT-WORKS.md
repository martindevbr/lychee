# How the compiler works

The compiler is written in Lychee and builds itself: a release builds the next one ([SELFHOST.md](SELFHOST.md)). It has no dependencies. [ARCHITECTURE.md](ARCHITECTURE.md) says which file to open for what.

```
source.lych
   |  lexer         text to tokens; newlines end statements
   |  parser        tokens to syntax tree; recognizes foreign syntax and suggests the Lychee form;
   |                after an error it resumes at the next top-level item
   |  check         names and types; lowers interpolation, string operators and builtins to calls
   |  lower         typed tree to an intermediate form with explicit reference counting (ir)
   |  opt           constant and copy propagation, dead code, inlining, strength reduction,
   |                loops with vectors, removal of redundant count operations
   |  regalloc      linear scan register allocation
   |  x64           machine code for x86-64 (arm64, wasm, riscv and xtensa for the other targets)
   |  pe, elf       write the executable for Windows or Linux
   v
program.exe
```

It also writes programs for Linux on ARM64 ([ARM64.md](ARM64.md)), WebAssembly modules ([WASM.md](WASM.md)), and programs for two microcontrollers ([EMBEDDED.md](EMBEDDED.md)). Compiled to WebAssembly itself, it is what the [playground](https://martindevbr.github.io/lychee/play/) runs. `LYCHEE_INTERP=1 lychee run` interprets the optimized intermediate form instead of writing machine code, which is how each access to memory can be checked; see [PLAYGROUND.md](PLAYGROUND.md).

## Facts about the generated programs

- **No linker and no C runtime.** On Windows the executable imports only the system functions it calls (`kernel32.dll`, plus `ws2_32.dll` when it uses the network, `secur32.dll` for https and `bcrypt.dll` for random bytes). On Linux it is a static ELF file that talks to the kernel with system calls. `lychee build --target linux` and `--target windows` work from either system.
- **Only reachable functions are emitted.** Code that the program never calls, including unused parts of the standard library, is left out of the executable.
- **The standard library is written in Lychee.** The compiler carries it inside. Of the library, only the functions that a program reaches are parsed, checked and compiled; `LYCHEE_CHECK=all` checks every one, for work on the library itself. Only a handful of memory primitives are built into the code generator.
- **One word per value.** Integers, floats, booleans and bytes are stored in 64-bit slots; a `[]byte` or a `[]bool` takes one byte for each element. Strings and lists are references to an object laid out as `[length][capacity][address of the elements]`, and structs to a sequence of fields. A list keeps its identity when it grows, so every variable holding it sees the change. Strings always carry a terminating zero byte, so they can be passed to C APIs unchanged.
- **Memory safety without a collector.** There is no way to take the address of a local, no pointer arithmetic, no null, no uninitialized variable, and every index is checked. Every heap object carries a reference count, and the compiler inserts the code that releases a value when its last reference goes away: at the end of a block, on overwrite, and on every early exit including error propagation. The programmer writes nothing for this.
- **A small allocator written in Lychee.** Blocks come in fixed sizes with one free list per size. Above 512 KB a block has pages of its own, so that a large list grows in place and its memory goes back to the system. `lychee test` counts live objects and reports any that were never released.
- **Fallible functions cost one register.** The error string travels in `rdx` beside the normal result in `rax`. Checking it is a single test instruction.
