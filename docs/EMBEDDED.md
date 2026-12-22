# Lychee on microcontrollers: design plan

Status: the first stage works in a simulator: `lychee build --target esp32c3` writes native code for the ESP32-C3 (RISC-V, RV32IMC, no hardware for floats) and `lychee run --target esp32c3` runs it. **It has never run on a real chip**; what that leaves open is listed in [Not tested on hardware](#not-tested-on-hardware). The next two sections describe what exists. From [The strategy](#the-strategy-let-the-compiler-see-everything) on, the page is the plan and the reasoning behind it.

## Programs for the ESP32-C3

```
lychee run --target esp32c3 examples/chip/blink.lych             in the simulator
lychee test --target esp32c3 file.lych                           its test blocks, in the simulator
lychee build --target esp32c3 examples/chip/blink.lych -o blink.bin    the bytes of the flash memory from address 0
lychee build --target esp32c3 examples/chip/blink.lych -o blink.elf    the same as ELF, with the names of the functions
lychee code --target esp32c3 file.lych                           the instructions of each function
```

```
import "std/chip"
fn main() {
	pin_out(8)
	on := false
	while true {
		on = !on
		pin_set(8, on)
		sleep(250)
	}
}
```

`std/chip` has the pins (`pin_out pin_in pin_set pin_get`) and any 32-bit register of the reference manual (`reg_read reg_write`, one access each, in the order written). The serial port is standard input and output, so `println` and `read_line` work, and so do `sleep`, `time_ms` (from the start), `random` and channels in one thread. The rest of the standard library works too when it needs only memory: text, maps, JSON, regular expressions, hashes, math. Threads, files, sockets, other programs, the date and secret random numbers are compile errors, `E051`, with a `fix:`.

There is no operating system in between: the image holds the program and the part of the library that it uses. A trap prints its message and the calls that led to it over the serial port, then the program stops:

```
trap: index out of bounds at main.lych:3
  at f (main.lych:3)
  at main (main.lych:7)
```

Besides the traps of every program there are `out of memory`, `stack overflow`, `invalid memory access` and `memory access at an odd address`, each with the function and the calls.

| | Flash | RAM: globals and heap | RAM: stack used |
|---|---|---|---|
| `examples/hello.lych` | 11,692 | 328 | 192 |
| `examples/chip/blink.lych` | 11,880 | 64 | 48 |
| `examples/chip/button.lych` | 12,996 | 232 | 144 |
| `examples/chip/thermostat.lych`, floats and text | 31,008 | 968 | 384 |
| `examples/chip/console.lych`, a map and parsing | 41,628 | 1,112 | 448 |

Bytes; about 9 KB are the start, the heap, the traces and the serial port, which every program has. The stack gets 16 KB and the heap what is left of the 368 KB, 360 KB. `LYCHEE_STACK` and `LYCHEE_RAM` change the two when building.

### What it costs

Instructions, without the start of the program, for the pieces of `tests/tools/chip_bench.lych`. Those of x86-64 were counted one at a time in Linux:

| | ESP32-C3 | x86-64 | |
|---|---|---|---|
| `crc`, 4,000 bytes bit by bit | 391,666 | 416,760 | 0.9 |
| `sort`, insertion into 400 ints | 850,972 | 521,722 | 1.6 |
| `sieve`, up to 20,000 | 701,705 | 411,773 | 1.7 |
| `words`, 1,400 updates of a map | 1,504,717 | 609,888 | 2.5 |
| `fib(18)` | 166,174 | 77,811 | 2.1 |
| `trees`, 4,095 objects | 1,980,339 | 740,359 | 2.7 |
| `texts`, numbers to text and back | 2,655,178 | 628,078 | 4.2 |
| `floats`, 10,000 operations | 4,747,973 | 42,050 | 113 |

A float sum or product takes about 220 instructions and a division 1,000. Instructions are not time: reading code from the flash memory, loads and jumps take several cycles on the chip, and nothing here measures that.

### The memory

```
0x3C000000  flash, for reading: 16 bytes of header, arguments, texts and the type table,
            (the code), the table for traces
0x42000000  the same flash, for running
0x3FC80000  RAM: the stack, growing down: past its end is no memory, so an overflow is caught
            globals, reached from the register gp
            the heap, up to 0x3FCDC000
```

No constant is copied to RAM. An object at or above `gp` is counted; what is below is a constant and is not.

The heap (`std/os_chip_heap.lych`) has blocks in steps of 16 bytes, with their size in the header that every object has anyway, and a list of free ones per size. Memory that was never used is taken first; when it ends, a larger free block is split, and if there is none, free neighbours are joined. Only then is it `out of memory`. A block that stays where it is can still keep a large one from fitting: nothing is ever moved.

### Not tested on hardware

Everything about the board comes from the reference manual and from memory of how its boot code works, and only the simulator has seen it:

- **The start.** The image begins with the two words `0xAEDB041D`, which the boot code of chips from revision 3 on takes as "run this from the flash memory" (direct boot): no second loader and no partition table. The code after it sets the stack, `gp`, the place for exceptions, and turns off the watchdogs of the timers and of the sleep clock (`rv_board` in `compiler/rv.lych`).
- **The clock** stays as the boot code leaves it, which is slower than the 160 MHz that the chip can do.
- **The serial port** is written on both UART0 and the USB of the chip, with the speed that the boot code has set.
- **Addresses past the end of the RAM**, of which the stack overflow check needs an exception.
- **Interrupts and sleep.** There are none: `sleep` and `read_line` wait by asking again.

`lychee` never opens a serial port and does not write flash memories; that takes a tool such as `esptool`.

### How it is tested

`compiler/rv_sim.lych` runs an image: the processor with exact exceptions (odd addresses, no memory there, writing to flash, unknown instructions), the RAM, the flash at its two addresses, and the serial port, timer, pins and random numbers as far as the library uses them. It does about 100 million instructions a second. `LYCHEE_SIM=report` prints how many a run took and how much RAM, `LYCHEE_SIM=pins` every change of a pin with its time; `LYCHEE_SIM=1000000` stops the program after that many (`"1000000 report"` does both).

- `compiler/rv_tests.lych`: 45 encodings known from elsewhere, the decoder against others, the two against each other on 60,000 random instructions, arithmetic at the edges, exceptions, traces, a full heap, the pins, the ELF file.
- `tests/tools/chip.py`: the suites and examples that need no threads, files or network, and numbers around the limits of 32 bits, compared with native programs. `--plant` breaks the generator and the system layer in 21 ways, one at a time, and checks that this is noticed.
- `fuzz_loops.py`, `fuzz_floats.py` and `fuzz_refs.py` with `--chip`: random programs.

### What is missing

Radio (Wi-Fi and Bluetooth need the closed libraries of the maker and their system), interrupts, sleep modes, setting the clock, the other devices as library functions (SPI, I2C, ADC, PWM: only through registers), threads, floats of 32 bits, lists with elements smaller than 8 bytes other than bytes (a `[]bool` of 20,000 takes 160 KB), and other chips.

### What the ESP32-S3 would need

The ESP32-S3 has two Xtensa LX7 cores, another instruction set. What stays: the ranges, the choice of instructions on halves of 32 bits (`rv_range`, most of `rv_select` and `rv_arith`), the passes on them, the heap, the floats, the trace table, `std/chip` with other addresses. What is new:

1. **An encoder and a decoder for the simulator**: instructions of 24 bits, 16 bits in the short forms, so code is not aligned; constants of 32 bits come from tables before the code (`l32r`), within 256 KB behind; branches reach 128 bytes against a constant or register and 2 KB against zero, so long ones need a jump more often.
2. **Calls.** With the simple convention (`call0`) it is close to RISC-V: 16 registers, 4 of them kept by the called function, and a frame. That is the way to start. The window of registers (`call8`), which the libraries of the maker use, needs handlers for its overflow and another way to read the stack, and becomes necessary with the radio.
3. **Selection**: no comparison that gives 0 or 1 (a branch or a conditional move instead), so carries take a different form; shifts take their count from a special register, but `src` shifts a pair of registers in one instruction, which helps 64-bit values; products of 32 bits have both halves (`mull`, `muluh`).
4. **Floats**: the hardware does 32 bits only. A `float` of Lychee has 64, so software stays unless the language gets a second type.
5. **The board**: the image needs the format that the boot code of this chip loads (whether it can start code in the flash directly, as here, has to be found out), and the caches must be set up before the flash can run code; other addresses for the watchdogs, serial ports, timer and pins; and the second core stays off.
6. **The window vectors and exception vectors**, at fixed distances from a base address.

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

So A costs about 65% more instructions than B, and narrowing already saves a fifth. The code generator came out near that: `blink` has 9,600 bytes of code. In flash that is a few kilobytes of 4 MB. B was refused for what it does to correctness: a program tested on a computer would compute something else on the chip, without an error where wrapping functions are used, and the library (maps, random numbers, parsing and printing of floats) would need a second version with its own tests. The rule is that **a program never silently computes something else on a chip**: it gives the same results, or it does not compile (`E051`).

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
3. RISC-V (RV32IMC) code generator, first for the ESP32-C3: done for programs without radio. Objects that link with the vendor SDK are still to do.
4. Stack depth analysis and stackless tasks.
5. Bytecode format and its interpreter, then live module replacement.
6. Xtensa LX7 code generator for the ESP32-S3.
