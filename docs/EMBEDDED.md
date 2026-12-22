# Lychee on microcontrollers: design plan

Status: the first stage, native code for the ESP32-C3, is being built (`lyc build --target esp32c3`). [How values map to a 32-bit chip](#how-values-map-to-a-32-bit-chip) is decided; the rest of this page is the plan and the reasoning behind it.

The target is a board like the ESP32-S3: two 240 MHz cores, about 512 KB of internal RAM of which a large part is taken by the radio stack, and 4 to 16 MB of flash that the CPU can execute directly.

## Where the memory of a firmware actually goes

Before promising savings it helps to list what consumes RAM on these boards today:

1. **Radio and network stacks.** Wi-Fi, Bluetooth, lwIP and TLS take tens of kilobytes each. They are closed binary libraries from the chip vendor. No language can shrink them, and Lychee will link against them like every other toolchain.
2. **Task stacks.** Every RTOS task reserves a fixed stack, usually 2 to 8 KB, sized by guesswork because nobody knows the real worst case. Ten tasks can waste more RAM than the whole application logic uses.
3. **Heap fragmentation.** `malloc` and `free` of objects with different sizes and lifetimes (strings above all) leave holes. A board with 80 KB free can fail a 4 KB allocation after running for a week.
4. **Language runtimes.** Interpreted options (MicroPython, Lua, JavaScript engines) add a garbage collector, a header on every object, and a copy of the program structure in RAM.
5. **Constants copied to RAM.** Text, tables and web pages end up in RAM unless the programmer marks every one of them by hand.

Points 2 to 5 are decided by the language and its compiler. That is where Lychee can do better.

## How values map to a 32-bit chip

An `int` has 64 bits and every field, element and variable a slot of 8 bytes. On a chip with registers of 32 bits there were three ways to go:

| | Results | Code | RAM |
|---|---|---|---|
| **A. Pairs of registers, narrowed where the compiler proves that 32 bits are enough** (chosen) | the same as everywhere | middle | slots of 8 bytes |
| B. `int` of 32 bits on chips | other results: `time_ms()` in seconds since 1970, hashes, `random`, products and sums above 2^31 change or stop the program | smallest | slots of 4 bytes |
| C. Results as in A, fields and elements that need only 4 bytes packed into 4 | the same | as A, but the library and the type table must know two sizes of slot | between the two |

Counted on the optimized form of four typical programs ([examples/chip](../examples/chip), with the runtime they reach), as instructions of RV32IM, before the code generator existed:

| Program | Values that always fit in 32 bits | Pairs for all | A | B |
|---|---|---|---|---|
| `blink` | 50% | 2,567 | 1,999 | 1,176 |
| `button`, with time and text | 51% | 2,789 | 2,168 | 1,282 |
| `thermostat`, with floats | 48% | 6,857 | 5,405 | 3,408 |
| `console`, with a map and parsing | 43% | 9,359 | 7,660 | 4,651 |

So A costs about 65% more instructions than B, and narrowing already saves a fifth. In flash that is a few kilobytes of 4 MB. B was refused for what it does to correctness: a program tested on a computer would compute something else on the chip, without an error where wrapping functions are used, and the library (maps, random numbers, parsing and printing of floats) would need a second version with its own tests. The rule is that **a program never silently computes something else on a chip**: it gives the same results, or it does not compile (`E051`).

RAM is the real price of A: a list of 100 ints takes 800 bytes instead of 400. Bytes are packed already (`[]byte`, `str`), and lists of samples can be kept in them. C is the next step for RAM if programs need it; it changes neither the language nor the results.

**How the narrowing works** (`compiler/rv_range.lych`): the compiler sees the whole program, so it computes the range of every variable, parameter, result and global over all calls, starting from nothing and adding until nothing changes. Addresses, lengths, bytes and bools are known from their types. Everything that stays between -2^31 and 2^32 takes one register.

**Floats** have 64 bits as well. The chip has no hardware for them, so each operation is a function of `std/os_chip_float.lych`, with the results of a computer, bit for bit.

## The strategy: let the compiler see everything

Lychee has no function pointers, closures, dynamic dispatch, recursion through interfaces or runtime code loading in native code. That restriction was chosen so that an AI can reason about a function locally, and it has a second payoff on small devices: **the compiler knows the complete call graph and every allocation site of the program.** Five techniques follow from that single property.

### 1. Exact stack sizes

With a complete call graph and no indirect calls, the worst-case stack depth of every task is a number the compiler can compute. Stacks are sized to the byte instead of the usual 4 KB guess, and a program whose recursion cannot be bounded is rejected with the cycle named in the error. This analysis exists in tooling for safety-critical C and Ada. It is rarely available in the toolchains people use for ESP32 hobby and product work.

### 2. Tasks without stacks

A task that waits (for a timer, a socket, a pin) can be compiled into a state machine whose memory is only the variables alive across the wait, often a few dozen bytes. Rust does this with `async`, at the cost of marking every function in the chain. Because Lychee sees the whole program, it can infer which functions may suspend and transform them automatically, with no annotation in the source. Hypothesis to measure: hundreds of concurrent tasks in a few kilobytes of RAM, where an RTOS design fits a dozen.

### 3. One arena per event

> Revised after the review in [RESEARCH.md](RESEARCH.md): the general memory model will be reference counting placed by the compiler, because long-lived state such as a table of sessions changes one entry at a time and does not fit a scope. Arenas remain for what this section describes, the temporary values of one event that never escape it, and the compiler will choose them without any annotation.

Each event handler (one HTTP request, one sensor reading, one loop turn) allocates from its own arena, and the arena is reset when the handler ends. Freeing costs nothing and fragmentation cannot happen, because no long-lived hole is ever created. The compiler checks that no reference to arena memory is stored somewhere that outlives it. The peak size of each arena is reported at build time where it can be bounded, and measured at run time where it cannot.

This requires replacing the 0.1 memory model (a single allocator that never frees), which is acceptable for short desktop programs and unusable on a device that runs for months.

### 4. Two code formats in one firmware

Most of a firmware is cold code: setup, configuration, menus, error paths, protocol glue. A small part is hot: signal processing, drivers, inner loops.

- **Hot functions** compile to native machine code.
- **Cold functions** compile to a compact bytecode, executed directly from flash by an interpreter of a few kilobytes that is itself written in Lychee.

Bytecode for a typed language without a garbage collector needs no type tags and no object headers, so it can be considerably denser than native code for these CPUs. The expected gain is flash space, which matters because over-the-air updates keep two copies of the firmware. The size ratio has to be measured on real programs before any number is claimed.

The second benefit is the one that makes a complex system practical: **bytecode modules can be replaced while the device runs**, over Wi-Fi or serial, without reflashing. The fixed native part holds drivers and the radio stack. Applications live on top as small modules that install in seconds.

### 5. Constants stay in flash by default

`str` is immutable by definition, so every string literal, table and embedded file can stay in flash with no copy in RAM, automatically. Web assets can be compressed at build time and served straight from flash.

## What Lychee does not carry

No garbage collector, no object headers, no virtual tables, no exception tables, no runtime type information, no format-string interpreter (interpolation is compiled to direct appends). These are not optimizations to add later. They are absent from the language.

## Honest limits

- **Radio libraries are closed.** Wi-Fi and Bluetooth on ESP32 need the vendor's binary libraries and their RTOS. Lychee firmware with networking will link against them. A firmware with no radio can be fully self-contained.
- **Two CPU families.** The ESP32-C3 and C6 are RISC-V. The ESP32-S3 is Xtensa LX7. Each needs its own code generator. RISC-V comes first because the instruction set is simpler and publicly specified.
- **The savings are hypotheses.** Every claim above comes with a measurement to run against the same program written with ESP-IDF in C, with Rust, and with MicroPython: free heap after boot, RAM per task, flash size, and behavior after days of uptime.

## Order of work

1. Introduce an intermediate representation between the checker and the code generators. Version 0.1 goes from the syntax tree straight to x86-64.
2. Scoped arenas with escape checking, on the desktop target first, where they are easy to test.
3. RISC-V (RV32IMC) code generator, producing objects that link with the vendor SDK. First target: ESP32-C3.
4. Stack depth analysis and stackless tasks.
5. Bytecode format and its interpreter, then live module replacement.
6. Xtensa LX7 code generator for the ESP32-S3.
