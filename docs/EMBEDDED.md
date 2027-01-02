# Lychee on microcontrollers

Status: native programs without an operating system for two chips. `--target esp32s3` (two Xtensa LX7 cores) **was tested on a real board**, its second core only in the simulator so far; `--target esp32c3` (RISC-V, RV32IMC) works in a simulator and **has never run on a chip**: see [Not tested on hardware](#not-tested-on-hardware). `lychee run` uses a simulator for both. The first sections describe what exists. From [The strategy](#the-strategy-let-the-compiler-see-everything) on, the page is the plan and the reasoning behind it; what is open is in [the list](todo/20-devices-and-radio.md).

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

`std/chip` has the pins (`pin_out pin_in pin_set pin_get`) and any 32-bit register of the reference manual (`reg_read reg_write`, one access each, in the order written). The serial port is standard input and output, so `println` and `read_line` work, and so do `sleep`, `time_ms` and `time_us` (from the start), `random` and channels. I2C and SPI are in [std/bus](modules/bus.md), which was tried with devices on the ESP32-S3 only. The rest of the standard library works too when it needs only memory: text, maps, JSON, regular expressions, hashes, math. Threads, files, sockets, other programs, the date and secret random numbers are compile errors, `E051`, with a `fix:`.

### What the compiler checks

`lychee check`, `build` and `run` with `--target` follow the calls from `main`, with constants through parameters, struct fields and loops over lists, and hold what they find against the chip:

```
main.lych:12:10 E053 pin 8 is the data pin of I2C (line 9) and also LED, an output | fix: move one of them to a free pin: 4, 5, 6; on purpose: pin_allow(8)
main.lych:7:10 E053 pin 27 belongs to the flash memory of the ESP32-S3 | fix: use a free pin: 4, 5, 6
main.lych:9:22 E053 I2C cannot run at 4000000 clocks a second here: 1000 to 400000 | fix: write 400000
```

Not an error: `pin_out` and `pin_in` of one pin under one name (sensors with one wire), several devices on one SPI or I2C, a bus pin that is moved by hand before the bus opens (to free a device that hangs), and uses in the two ways of one `if`. Two names for one pin with the same job are a warning. A pin that is chosen while the program runs is checked then. The program does not grow by any of this, nor by `chip_board("...")` and `pin_allow(pin)`.

`build` says what it found, and the most stack that the calls can take:

```
pins: 8 LED, 9 BUTTON
stack: at most 320 of 16384: main > pressed > pin_get
```

Pins that the chip reads at reset are marked there: something wired to them can keep it from starting. The table of chips and boards is `compiler/hardware/boards.lych`.

There is no operating system in between: the image holds the program and the part of the library that it uses. A trap prints its message and the calls that led to it over the serial port, then the program stops:

```
trap: index out of bounds at main.lych:3
  at f (main.lych:3)
  at main (main.lych:7)
```

Besides the traps of every program there are `out of memory`, `stack overflow`, `invalid memory access` and `memory access at an odd address`, each with the function and the calls.

| | Flash | RAM: globals and heap | RAM: stack used |
|---|---|---|---|
| `examples/hello.lych` | 11,840 | 456 | 192 |
| `examples/chip/blink.lych` | 10,512 | 48 | 64 |
| `examples/chip/button.lych`, handlers for a pin and a time | 15,644 | 2,072 | 288 |
| `examples/chip/thermostat.lych`, floats and text | 29,848 | 1,096 | 336 |
| `examples/chip/console.lych`, a map and parsing | 40,108 | 1,368 | 400 |

Bytes; about 8 KB are the start, the heap, the traces and the serial port, which nearly every program has. One that only prints constant texts needs neither heap nor traces and takes 672 bytes. The stack gets 16 KB and the heap what is left of the 368 KB, 360 KB. `LYCHEE_STACK` and `LYCHEE_RAM` change the two when building.

### What it costs

Instructions, without the start of the program, for the pieces of `tests/tools/chip_bench.lych`. Those of x86-64 were counted one at a time in Linux:

| | ESP32-C3 | x86-64 | |
|---|---|---|---|
| `crc`, 4,000 bytes bit by bit | 383,458 | 416,760 | 0.9 |
| `sort`, insertion into 400 ints | 842,083 | 521,722 | 1.6 |
| `sieve`, up to 20,000 | 382,809 | not counted again | |
| `words`, 1,400 updates of a map | 1,415,680 | 609,888 | 2.3 |
| `fib(18)` | 157,780 | 77,811 | 2.0 |
| `trees`, 4,095 objects | 1,922,332 | 740,359 | 2.6 |
| `texts`, numbers to text and back | 2,483,810 | 628,078 | 4.0 |
| `floats`, 10,000 operations | 4,705,361 | 42,050 | 112 |

A float sum or product takes about 220 instructions and a division 1,000. Instructions are not time: reading code from the flash memory, loads and jumps take several cycles on the chip, and nothing here measures that.

### The memory

```
0x3C000000  flash, for reading: 16 bytes of header, arguments, texts and the type table,
            (the code), the table for traces
0x42000000  the same flash, for running
0x3FC80000  RAM: the stack, growing down: writes to its last 128 bytes are caught
            globals, reached from the register gp
            the heap, up to 0x3FCDC000
```

No constant is copied to RAM. An object at or above `gp` is counted; what is below is a constant and is not.

The heap (`std/os_chip_heap.lych`) has blocks in steps of 16 bytes, with their size in the header that every object has anyway, and a list of free ones per size. Free memory is used again before memory that was never used, a larger free block is split when needed, and neighbours are joined each time that half of the memory in use was given back. That keeps what stays in one part of the memory. A block that stays where it is can still keep a large one from fitting: nothing is ever moved.

### Not tested on hardware

Everything about the board comes from the reference manual and from memory of how its boot code works, and only the simulator has seen it:

- **The start.** The image begins with the two words `0xAEDB041D`, which the boot code of chips from revision 1.1 on takes as "run this from the flash memory" (direct boot): no second loader and no partition table. The code after it sets the stack, `gp`, the place for exceptions, and turns off the watchdogs of the timers and of the sleep clock (`riscv.board` in `compiler/riscv/riscv.lych`).
- **The clock** stays as the boot code leaves it until `chip_mhz`, probably at 40 MHz as on the ESP32-S3, where the chip can do 160.
- **The serial port** is written on both UART0 and the USB of the chip, with the speed that the boot code has set.
- **A full stack.** On the ESP32-S3 writing below the RAM does nothing and is no error, and the C3 may be the same. So a trigger of the processor watches the last 128 bytes of the stack, set up as the libraries of the maker do it, and the simulator loses writes below the RAM.
- **Values that refer to each other** are found by a search in one go, when as much again is in use as after the last one, an eighth of the memory at least, and earlier where the search would need the rest: up to 1,280 bytes for each 2 KB with objects, and its lists. With too little memory or less than 1,536 bytes of stack the program goes on without it. A program with such types catches the errors of the search, so the 1,024 bytes of the next point are kept for it too.
- **A full stack never ends a change of the heap half done.** Before the heap hands out memory it asks for 512 bytes of stack, and before a value is freed with what it leads to for 896; with less it reports the full stack and changes nothing. Lists and maps inside others wait to be freed while less than 704 are left. `out += x` on a text asks for 192 more than freeing does (`__ONTO_DEPTH`), since it frees the old text while the variable still names it. After `attempt` has caught a full stack, searches for rings go on, unless it ended in the middle of another function of the runtime.
- **Interrupts for pins.** `on_pin` and `on_button` of std/chip turn on one interrupt: number 1 of the C3, number 23 (level 3) of the S3. Its code (`edge` in `compiler/riscv/stubs.lych`, the same for both chips) takes about 50 instructions, uses neither stack nor heap, and writes the pins, their levels and the time into a block of 1,088 bytes, 32 entries. The handlers run later, in the thread of the program, where it waits (`__event_due` in `std/chip.lych`). A program that uses none of this has no byte of it: its interrupts stay off. `compiler/events_tests.lych` runs 2,000 interrupts through a computation on both simulated chips and compares the results.
- **The report of a trap** has its stack at the end of the memory, since that of the program may be full. A program that catches traps (`attempt`) goes on afterwards, so its heap ends 1,024 bytes earlier. The text of the error is made there, without a search for rings, which could need more; both simulators stop a program whose report goes below its 1,024 bytes, and `LYCHEE_SIM=report` tells how many it took. For other programs the heap has everything.
- **What a caught error left behind is found.** A runtime error under `attempt` ends functions in the middle, and what only their variables knew stays in memory. Once this may be a fourth of the free memory, at least 1 KB, when much more is in use than after the last search, and after 10,000 errors at the latest, the program reads its stack, its globals and every block that they lead to, and frees the rest. It does not ask what a block holds: a number that looks like an address keeps the block there and all that this one leads to, and nothing in use is missed. With a few such numbers that is some garbage for a while. Large lists of them, such as tables of addresses or random numbers in that range, can keep nearly everything that errors leave: with lists full of addresses of the heap the memory was full after 40 to 190 errors that each lost 4 KB on the C3, and after 90 to more than 3,000 on the S3. Without the search nothing at all would come back. The search needs no memory, so a call that filled all of it gives it back. It comes once in many errors. In the simulator it took up to 11 ms with 2,000 texts in memory, 16 ms (C3) and 29 ms (S3) with a nearly full heap of small objects, and 37 and 36 ms in the worst order that was tried: 35 lists of 131 structs, each with the next list at a lower address as its last item. The time grows with the number of long lists chained like that, and only the size of the heap limits it. Calls without an error cost nothing. A program that must answer faster than that should not let errors happen there. It does not happen in programs with threads, for which `parallel for` is enough on the ESP32-S3, after an invalid access or a stack that ran full inside the library, and while the stack has almost no room left; there the memory stays taken until the next start. `LYCHEE_LOST=0` when building leaves it out. For tests of the search itself, `LYCHEE_LOST=check lychee test --target esp32c3` lets requests for memory fail at many places, and stops when something is used that the search had given up. Where no search comes any more, as after a full stack or a fault that `assert_stops` waits for, it says so and names the tests that follow.
- **Interrupts and sleep.** There are none: `sleep` and `read_line` wait by asking again.

No program of `lychee flash` was ever written into a C3 either; see [below](#onto-the-board).

### How it is tested

`compiler/chip_sim/riscv.lych` runs an image: the processor with exact exceptions (odd addresses, no memory there, writing to flash, unknown instructions), the RAM, the flash at its two addresses, and the serial port, timer, pins and random numbers as far as the library uses them. `LYCHEE_SIM="9=0@100"` puts pin 9 to 0 V from 100 ms on, and interrupts for the edges of pins come between any two instructions. It does about 100 million instructions a second. `LYCHEE_SIM=report` prints how many a run took and how much RAM, `LYCHEE_SIM=pins` every change of a pin with its time; `LYCHEE_SIM=1000000` stops the program after that many (`"1000000 report"` does both).

- `compiler/rv_tests.lych`: 45 encodings known from elsewhere, the decoder against others, the two against each other on 60,000 random instructions, arithmetic at the edges, exceptions, traces, a full heap, the pins, the ELF file.
- `compiler/chip_stack_tests.lych`: the stack that the heap asks for before it changes anything is still enough with 128 bytes less.
- `tests/tools/chip.py`: the suites and examples that need no threads, files or network, and numbers around the limits of 32 bits, compared with native programs. `--plant` breaks the generator and the system layer in two dozen ways, one at a time, and checks that this is noticed.
- `fuzz_loops.lych`, `fuzz_floats.lych` and `fuzz_refs.lych` with `--against chip`: random programs.

### What is missing

Radio (Wi-Fi and Bluetooth need the closed libraries of the maker and their system), the other devices as library functions (ADC, PWM: only through registers), threads on the ESP32-C3, floats of 32 bits, lists with elements smaller than 8 bytes other than `byte` and `bool`, and other chips.

## Programs for the ESP32-S3

```
lychee run --target esp32s3 examples/chip/rainbow.lych                       in the simulator
lychee build --target esp32s3 examples/chip/rainbow.lych -o rainbow.bin      the flash memory from address 0
lychee build --target esp32s3 examples/chip/rainbow.lych -o rainbow.ram      a file for the boot code, which loads it into RAM
lychee flash --target esp32s3 examples/chip/rainbow.lych --monitor           onto the board, and show what it prints
esptool --port COM4 --no-stub load-ram rainbow.ram                           once, without touching the flash memory
```

**A board that no longer answers**, because its program sleeps, starts anew all the time or turned the USB port off, comes back like this: hold BOOT (pin 0 on the ESP32-S3, the key G0 on a Cardputer, pin 9 on the ESP32-C3), press and release RESET or plug in the USB cable while holding it, release BOOT, and write the flash memory again. Press RESET or unplug the board once afterwards: the part of the chip that stays awake in sleep keeps its registers through every other start.

The language, the library, `std/chip` and what is left out are those of the C3, with pins 0 to 21 and 33 to 48 (`pin_out` refuses 26 to 32, which belong to the flash memory; on boards with eight-wire PSRAM 33 to 37 are taken too). A name that ends in `.elf` gives a file for debuggers and disassemblers. Output goes to the USB port of the chip when a computer is there, and to UART0 (115200 baud) otherwise; when both are connected, UART0 gets what it has room for. Input comes from both. When a program ends it sends the byte 4 and its exit code, which terminals do not show.

`examples/chip/cardputer` has a program for a whole device, the M5Stack Cardputer ADV: a calculator with formulas, names, functions and curves, with its own screen, keyboard and letters. `formula.lych` in it knows nothing of the device and is tested on any computer. That the picture and the keys work was confirmed by the owner of the device in general; its command `keys` shows the whole keyboard for a check of each one.

### Onto the board

```
lychee flash --target esp32s3 main.lych          builds, writes, checks, starts it
lychee flash main.lych --monitor                 for the chip that is there, and shows what it prints
lychee flash                                     only says which chip there is
lychee flash --save old.bin                      a copy of the whole flash memory; lychee flash old.bin writes it back
lychee monitor --for 10                          what the chip prints, for 10 seconds
```

No other tool is needed. The port is the one with a chip or with a converter that such boards have; with several, `--port COM3` says which. A chip that is not the one of `--target` is refused, and so is one that is locked (secure boot, encrypted flash memory). A program that `lychee` did not make stays until `--replace` is given.

The memory is compared and written in pieces of 64 KB: the chip reckons the MD5 of each, those that differ are sent packed (deflate), and the MD5 is asked again. What the program does not cover is not erased. A piece that was disturbed is sent again, four times at most. All of it is done by the boot code in the ROM of the chip; nothing is loaded into its RAM.

`monitor` shows text as it comes, with the lines and calls that a trap prints itself, and sends each line that is typed. It ends with Ctrl+C, after `--for` seconds, or with the program, whose exit code it takes over. When the board is unplugged it waits for it.

If no chip answers, hold the button BOOT (G0) while plugging the board in: then the boot code waits for a program. A port without the lines DTR and RTS cannot reset the chip, so press RESET after writing. `compiler/flash` has the protocol, with a false chip (`false_chip.lych`) that loses bytes and gives wrong answers for the tests.

### What it costs there

Cycles at 160 MHz, measured on the board by its timer (`tests/tools/board.py --bench`), beside the same pieces in C (`tests/tools/board/bench.c`, gcc 14.2, `-O2`, no checks of bounds or overflow, memory that is never freed):

| | Lychee | C, `long long` | C, `int` |
|---|---|---|---|
| `fib` | 189,120 | 266,880 | 84,320 |
| `sieve` | 597,600 | 715,040 | 421,920 |
| `crc` | 539,040 | 292,000 | 200,160 |
| `sort` | 945,920 | 937,760 | 510,080 |
| `words` | 2,127,520 |  |  |
| `texts` | 3,574,720 |  |  |
| `trees` | 2,855,680 | 199,840 | 150,880 |
| `floats` | 6,411,200 | 1,933,760 | 1,892,000 |

`trees` is where reference counts and a heap that takes blocks back cost most. A float operation takes about three times as many cycles as in the library of gcc, which is written by hand in assembler; the hardware does floats of 32 bits only, and Lychee has none.

### What the board taught

Facts tried on two ESP32-S3, a board with a serial converter and a Cardputer ADV on its own USB port, some of them other than expected. The suites pass on both:

- **Direct boot works**, and its marks are not where the C3 has them: the two words `0xAEDB041D` stand 1,024 bytes after the start of the flash memory, and the code follows them. The boot code reads the flash memory slowly then (20 MHz, one wire); programs whose loops fit into the 16 KB cache hardly notice.
- **The boot code leaves the processor at 40 MHz** and has the oscillator of 480 MHz running, so the start only switches to 160 MHz. 240 MHz needs a higher voltage for the core first: switching without it stopped the chip until a reset. `chip_mhz(240)` sets that voltage itself (`__core_volt` in `std/os_chip_s3.lych`), in the way of the functions in the ROM of the chip. Those cannot be called: they go through addresses that the boot code left in RAM, where the heap is. This has not run on a board yet.
- **Addresses next to the RAM are no error**: reads give 0 and writes do nothing. So a full stack is found with the two watchpoints of the processor, which cover its last 128 bytes, and large frames write once every 128 bytes so that they cannot step over them. Address 0 is an error.
- **Words may start at any address**, so there is no `memory access at an odd address` here.
- **The cache takes the upper half of the last 64 KB of RAM** when code runs from the flash memory; a program in RAM has all of it.

### The memory there

```
0x3C000000  flash, for reading; 0x42000000 the same, for running
0x3FC88000  RAM: 16 KB of stack, growing down; with .ram the program; globals; the heap,
            up to 0x3FCF8000, or 0x3FD00000 with .ram
```

`examples/hello.lych` takes 11,184 bytes, `examples/chip/console.lych` 36,928. A program that only prints constant texts takes 2,080: the first kilobyte lies before the place where the boot code looks for its mark, and the code for exceptions has to stand 640 bytes above a multiple of 1024. As a `.ram` file it is 1,056.

### How it is tested

`tests/tools/board.py` builds a program, loads it into RAM through the boot code (`tests/tools/rom_serial.py` speaks its protocol, without esptool), and compares output and exit code with the native program. It only touches the board whose port and MAC address are in `LYCHEE_BOARD`. The suites run there, without the test blocks that need more than the RAM of the chip; the fuzzers have `--board`, and `tests/tools/board/endure.lych` replaces and checks records for minutes. `chip.py --target esp32s3` does the same in the simulator (`compiler/chip_sim/xtensa.lych`), which is stricter than the chip beside the RAM, and counts instructions, not cycles.

### Threads on two cores

`spawn`, channels, `select` and `wait` work as on a PC (`std/os_chip_threads.lych`, `compiler/xtensa/threads.lych`); so far they have run in the simulator only; `tests/tools/board/devices.lych` asks a board about them (questions 18 to 32). The main thread stays on core 0 with the handlers of pins and timers, the others run on either core, and a core changes to the next thread every millisecond or when its thread waits. A core without work sleeps until an interrupt.

- **Memory.** A thread has a stack of about 12 KB, watched like the main one, and a heap of its own in pages of 4 KB, which all come back when it ends; the smallest thread takes 16 KB, about 12 of them for its stack. A program with threads is about 18 KB larger. One without them has nothing of this.
- **`parallel for`** runs on both cores (`std/os_chip_parallel.lych`), with the results, errors and first `break` of a plain loop. In the simulator a fractal takes half the time. A helper costs 58 microseconds and 16 KB, both only while the loop runs, so a loop with less than about 200 microseconds of work stays on its core, as does one for which 32 KB in one piece are not free. A loop that one core can do never fails for the second one: turns for which the helper lacks memory or stack are done again by the thread that has the loop, when the helper has ended. Turns that change numbers of a list by their old value (`xs[i] = xs[i] * 2`) could not be repeated, so where they also need memory or call themselves the loop stays on its core. Handlers of `every`, `on_pin` and the like wait while a loop has a helper. The first such loop makes a program about 17 KB larger, threads included. On the ESP32-C3 the turns run one after the other.
- **Handlers** run in the main thread, so `on_pin`, `every` and the like are refused in others. While threads run, a handler may be up to a millisecond late.
- **`light_sleep`, `deep_sleep` and `chip_mhz`** stop the other core first. An error in a thread ends the program with its trace, as everywhere.
- **The simulator** gives the two cores turns whose lengths come from a seed: `LYCHEE_SIM="seed=7"` tries another order, and the same seed repeats a fault.

### What is missing there

Radio, faster reading of the flash memory, floats of 32 bits, and:

- **The PSRAM** (8 MB on many boards). The controller must be told the timing of the memory, in the way of its kind (four or eight wires), and the pages of the cache mapped behind those of the flash memory. Then it could be a second part of the heap for large blocks. It is slower than the RAM, and pins 33 to 37 are gone with eight wires.

The target is a board like the ESP32-S3: two 240 MHz cores, about 512 KB of internal RAM of which a large part is taken by the radio stack, and 4 to 16 MB of flash that the CPU can execute directly.

## Where the memory of a firmware actually goes

Before promising savings it helps to list what consumes RAM on these boards today:

1. **Radio and network stacks.** Wi-Fi, Bluetooth, lwIP and TLS take tens of kilobytes each. They are closed binary libraries from the chip vendor, which no language can shrink. Lychee does not link them: the plan is a second chip as radio ([20.4 and 20.5](todo/20-devices-and-radio.md)).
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

**How the narrowing works** (`compiler/riscv/range.lych`): the compiler sees the whole program, so it computes the range of every variable, parameter, result and global over all calls, starting from nothing and adding until nothing changes. Addresses, lengths, bytes and bools are known from their types. Everything that stays between -2^31 and 2^32 takes one register.

**Floats** have 64 bits as well. The chip has no hardware for them, so each operation is a function of `std/os_chip_float.lych`, with the results of a computer, bit for bit.

## The strategy: let the compiler see everything

The compiler sees the whole program at once, with the library, and no code is loaded while it runs. **So it knows every function, every allocation site and nearly every call.** Calls of a function kept in a value are the exception: there it knows only the functions that were made into values. This section was written before function values existed; the techniques below are plans, except the fifth, and the first two have to deal with those calls.

### 1. Exact stack sizes

Where the call graph is complete, the worst-case stack depth of every task is a number the compiler can compute. Stacks are sized to the byte instead of the usual 4 KB guess, and a program whose recursion cannot be bounded is rejected with the cycle named in the error. This analysis exists in tooling for safety-critical C and Ada. It is rarely available in the toolchains people use for ESP32 hobby and product work.

### 2. Tasks without stacks

A task that waits (for a timer, a socket, a pin) can be compiled into a state machine whose memory is only the variables alive across the wait, often a few dozen bytes. Rust does this with `async`, at the cost of marking every function in the chain. Because Lychee sees the whole program, it can infer which functions may suspend and transform them automatically, with no annotation in the source. Hypothesis to measure: hundreds of concurrent tasks in a few kilobytes of RAM, where an RTOS design fits a dozen.

### 3. One arena per event

> Revised after the review in [RESEARCH.md](RESEARCH.md): the general memory model will be reference counting placed by the compiler, because long-lived state such as a table of sessions changes one entry at a time and does not fit a scope. Arenas remain for what this section describes, the temporary values of one event that never escape it, and the compiler will choose them without any annotation.

Each event handler (one HTTP request, one sensor reading, one loop turn) allocates from its own arena, and the arena is reset when the handler ends. Freeing costs nothing and fragmentation cannot happen, because no long-lived hole is ever created. The compiler checks that no reference to arena memory is stored somewhere that outlives it. The peak size of each arena is reported at build time where it can be bounded, and measured at run time where it cannot.

Today every object is counted and freed on its own, and the heap joins free neighbours.

### 4. Two code formats in one firmware

Most of a firmware is cold code: setup, configuration, menus, error paths, protocol glue. A small part is hot: signal processing, drivers, inner loops.

- **Hot functions** compile to native machine code.
- **Cold functions** compile to a compact bytecode, executed directly from flash by an interpreter of a few kilobytes that is itself written in Lychee.

Bytecode for a typed language without a garbage collector needs no type tags and no object headers, so it can be considerably denser than native code for these CPUs. The expected gain is flash space, which matters because over-the-air updates keep two copies of the firmware. The size ratio has to be measured on real programs before any number is claimed.

The second benefit is the one that makes a complex system practical: **bytecode modules can be replaced while the device runs**, over Wi-Fi or serial, without reflashing. The fixed native part holds drivers and the radio stack. Applications live on top as small modules that install in seconds.

### 5. Constants stay in flash by default

`str` is immutable by definition, so every string literal, table and embedded file can stay in flash with no copy in RAM, automatically. Web assets can be compressed at build time and served straight from flash.

## What Lychee does not carry

No garbage collector, no virtual tables, no exception tables, no format-string interpreter (interpolation is compiled to direct appends). Every object does have a header of one word, and a table of types for freeing, copying and printing values is in the flash memory.

## Honest limits

- **Radio libraries are closed.** Wi-Fi and Bluetooth on the ESP32 itself need the vendor's binary libraries and their RTOS. A firmware with no radio is self-contained; one with radio is to speak to a second chip that runs them.
- **Two CPU families.** The ESP32-C3 and C6 are RISC-V. The ESP32-S3 is Xtensa LX7. Each has its own code generator.
- **The savings are hypotheses.** Every claim above comes with a measurement to run against the same program written with ESP-IDF in C, with Rust, and with MicroPython: free heap after boot, RAM per task, flash size, and behavior after days of uptime.

## Order of work

1. An intermediate form between the checker and the code generators: done.
2. Scoped arenas with escape checking, on the desktop target first, where they are easy to test.
3. RISC-V (RV32IMC) code generator, first for the ESP32-C3: done for programs without radio. Not yet run on a chip.
4. Stack depth analysis and stackless tasks.
5. Bytecode format and its interpreter, then live module replacement.
6. Xtensa LX7 code generator for the ESP32-S3: done, with one core and without radio.
