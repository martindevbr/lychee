# The Paxel back end

This file describes how the compiler turns the checked syntax tree into machine code: the intermediate representation, the optimization passes, the register allocator, the emitter and its calling convention, how to look inside, and what was measured.

```
checked tree (check.rs)
   |  lower.rs      tree to IR; every reference count operation becomes an instruction
   |  opt.rs        passes over the IR, callees before callers
   |  regalloc.rs   live intervals and linear scan
   |  x64.rs        IR to x86-64 bytes, the same for Windows and Linux
   v
code, data, fixups, imports (pe.rs or elf.rs writes the file)
```

The back end is about 4,800 lines of Rust with no dependency. It replaced a generator that walked the tree and wrote machine code directly, with results in `rax`, temporaries on the machine stack and the five most used locals of a function in callee-saved registers.

## The IR (`src/ir.rs`)

A function is a list of basic blocks in layout order. Block 0 is the entry. The last instruction of a block is its terminator: `Jmp`, `Br` or `Ret`.

Values live in virtual registers, written `v0`, `v1` and so on. Every value is one 64-bit word; floats travel as bit patterns. The form is not SSA: a register may be written more than once. Slot `n` of the checked tree is register `n`, so a local variable is one register for its whole life, and temporaries are numbered after the slots. An operand is a register or a constant word.

| Instruction | Meaning |
|---|---|
| `Mov(d, a)` | copy or constant |
| `Bin(op, d, a, b)` | `Add Sub Mul And Or Xor Shl Sar Shr`, unchecked `Div Rem`, `MulH` (high half of the signed product), `Set(cc)` (1 when the comparison holds), and the float forms `FAdd FSub FMul FDiv FSet(cc)` |
| `Un(op, d, a)` | `Neg`, `Not` (boolean), `FNeg`, `I2F`, `F2I`, `Sqrt`, `Sext32` |
| `Load(d, mem, size)`, `Store(mem, a, size)` | memory at `base + index * scale + disp`; sizes are 8 bytes, 4 bytes (sign extended on load, used for type ids) and 1 byte (zero extended) |
| `LoadG`, `StoreG` | a global of the standard library |
| `Static(d, id)` | address of a static object: a string literal or the shared object of an enum variant without payload |
| `FnAddr(d, f)` | address of a function, for function values |
| `Retain(a, nullable)` | adds a reference; with the flag, zero is skipped |
| `Release(a, nullable)` | drops a reference and frees the object when it was the last one |
| `Call { dst, err, f, args }` | a call to a Paxel function, to a DLL import, or through a value; `err` receives the error of a fallible callee |
| `TrapIf(cc, a, b, message, place)` | stops the program with a located message when the comparison holds |
| `Copy`, `Fill`, `Syscall` | the `__copy`, `__fill` and `__syscall` primitives of the standard library |
| `Jmp(b)`, `Br(cc, a, b, then, else)`, `Ret(value, error)` | terminators |

Conditions are `Eq Ne Lt Le Gt Ge` and the unsigned `Ult Ule Ugt Uge`.

Bounds checks and division checks are not special instructions. An indexed read is a load of the length, a `TrapIf` with an unsigned comparison, and a load of the element. A division by a variable is a `TrapIf` for zero, a branch for the divisor -1 (the result is defined as wrapping), and an unchecked `Div`. Since `TrapIf` does not end a block, a check does not cut the block it is in.

Each block carries its loop depth, used to weigh spill decisions, and a `cold` mark that sends it to the end of the function. The error path of `?` and the -1 path of a division are cold.

## Lowering (`src/lower.rs`)

Lowering walks the checked tree once per function and reproduces the reference counting rules of the old generator one for one:

- An expression of a counted type yields an owned reference. Reading a local copies it to a fresh register and retains the copy.
- Parameters are borrowed. A parameter that the body assigns to is retained on entry and becomes an owned local.
- Call arguments are lent. A local, a literal or `none` is passed as it is. An owned temporary is kept until the call returns and released then.
- A block releases the locals it declared when it ends. `return`, `fail`, `?`, `break` and `continue` release everything that is owned up to the point they leave, including temporaries of expressions that are still being evaluated.
- An assignment reads the old value, stores the new one, then releases the old.
- `return x`, where `x` is a local that owns its value, hands that reference to the caller without a retain and a release.
- For `m[k] or default`, the value is read and retained before the lent arguments are released, because one of them may hold the only reference to the map.

Loops are laid out with the test at the bottom, so one iteration takes one taken branch. A `for x in xs` loop reads the length again on every iteration, because the body may append to the list.

The static objects a function mentions are entered in a table. They get a place in the data section only when the emitter meets an instruction that uses them, so literals of functions that were inlined everywhere and dropped cost nothing.

## Passes (`src/opt.rs`)

Functions are optimized callees first. Each pass is a function over one `Func`, has unit tests at the end of the file, and can be turned off by name (see Debugging).

1. **Control flow cleanup** (`cleanup`). Jumps to empty blocks are redirected, unreachable blocks are dropped, a block is joined to its only predecessor, and cold blocks move to the end. It runs between the other passes.
2. **Inlining** (`inline`). A call to a small function that is already finished is replaced by a copy of its body: registers are renumbered above the caller's, parameters become copies of the arguments, each return becomes a copy into the call's results and a jump to the code after the call. Size is counted in instructions, where a call counts 5, a release 4 and a trap 3; the limit is 16. `min`, `max`, `abs`, `__is_space` and the fast paths of `append` are below it. For that purpose each `__append` function of the prelude is split in two: the case with room, and a `__grow` function that stays a call. A small function that calls itself (limit 24) receives one copy of its own body at each of those calls, so one level of the recursion runs without a call.
3. **Constant and copy propagation with folding** (`propagate`). A register written exactly once is known everywhere it is read, because lowering never reads a register before the write that defines it. A register written several times is followed only inside one block, until it or its source is written again. Operations on constants are computed with the wrapping behavior of the machine, constants move to the right operand, identities such as `x + 0` and `x * 1` disappear, and a branch on constants becomes a jump. Floats are not folded.
4. **Dead code elimination** (`dce`). Instructions without effects whose result is never read are removed.
5. **Strength reduction** (`strength`). Multiplication by a power of two becomes a shift. Division and remainder by a constant of 2 or more become shifts, or a multiplication by a precomputed reciprocal (`MulH`) with the correction steps from Hacker's Delight, chapter 10.
6. **Address folding** (`addr`). Additions and scalings that only compute an address move into the memory operand: `t = p + 16 + k * 8; x = load [t]` becomes `x = load [p + k*8 + 16]`.
7. **Reference counts** (`rc`). A retain and a later release of the same register in the same block are both removed when nothing in between can run other code, write memory or release anything: no call, no store, no other release, no copy, fill or system call. Loads, arithmetic, other retains and traps may sit in between. This removes the counting around `a.b.c`, `len(a.b)` and `a.b[i]`. Counts on a register that is known to hold a static object are removed too.
8. **Local rewrites** (`forward`, `fuse`). `t = a + b; x = t` becomes `x = a + b`, which turns `total = total + x` into one instruction on `total`. A comparison whose only use is the branch after it becomes a compare-and-branch.

What is not done: no common subexpression elimination, no hoisting out of loops, no removal of bounds checks, no removal of count operations across calls.

## Register allocation (`src/regalloc.rs`)

Liveness is computed per block with bit sets and iterated to a fixed point. Each register then gets one interval, from its first write to its last read, widened over every block where it is live. An interval gets one home for its whole life: a machine register or an 8-byte stack slot.

Intervals are visited in order of start (linear scan, after Poletto and Sarkar):

- A value that is live across a call can only use a callee-saved register: `rbx rsi rdi rbp r12 r13 r14 r15`.
- Other values take a caller-saved register first: `rax rcx rdx r8 r9`.
- Instructions with fixed registers work the same way as calls, with a smaller set: a division or `MulH` overwrites `rax` and `rdx`, a shift by a variable overwrites `rcx`, `Copy` and `Fill` use `rdi rsi rcx rax`. A value that is live across such an instruction avoids those registers; the operands and results of the instruction itself may sit in them.
- Hints reduce moves: a value passed as argument `n` prefers the register of argument `n`, a call result prefers `rax`, a returned value prefers `rax`, and the target of a copy prefers the register of its source.
- When no register is free, the candidate with the lowest weight goes to the stack. The weight of a register is the number of its reads and writes, each multiplied by 8 per level of loop nesting.
- Stack slots are reused once the interval that held them has ended.

`r10` and `r11` are never allocated. The emitter uses them to load spilled operands and large constants.

A `Release` is not a call for the allocator. Its common path is a decrement and a branch that is not taken; see below.

## The emitter (`src/x64.rs`)

One emitter serves both systems. Only the file writers and the system layer of the standard library differ.

**Calling convention between Paxel functions.** The first four arguments travel in `rcx`, `rdx`, `r8`, `r9`; further ones are stored by the caller at `[rsp + 8 * n]`. The result returns in `rax` and the error of a fallible function in `rdx`, zero for success. `rbx rsi rdi rbp r12 to r15` are preserved by the callee. `rsp` is a multiple of 16 at every call. There is no frame pointer and `rsp` does not move after the prologue, so the stack is never used for temporaries. A function that only calls Paxel functions with up to four arguments reserves no space for outgoing arguments.

**DLL functions** are called with the Windows x64 convention, which is the same register assignment plus 32 bytes of home space at the bottom of the caller's frame. An `i32` result is sign extended.

**Frame.** Outgoing arguments at the bottom, then the stack slots. The prologue pushes the callee-saved registers the function uses and subtracts the frame size once; a frame of 4096 bytes or more touches every page on the way down, as Windows requires. A function without calls, releases or traps and without spilled values has no frame at all.

**Early return.** When a function starts with a test and one side returns at once, as in the base case of a recursion, the test and that return are emitted ahead of the prologue. That path saves no register and builds no frame. The entry block may compute up to a few values without effects (loads and simple arithmetic), which are placed in registers that hold no parameter.

**Release.** The inline code is `test v, v` / `jz` / `dec dword [v-8]` / `jz stub`. The stub sits at the end of the function: it pushes the caller-saved registers that hold a live value at that point, calls `__free`, pops them and jumps back.

**Traps.** `TrapIf` is a compare and a jump to a stub at the end of the function that loads the message and the place and calls `__trap`. Stubs with the same message and place are shared inside a function.

**Memory operands.** A 64-bit load whose only use is the next instruction becomes a memory operand of that instruction when it is an add, subtract, and, or, xor or a comparison: `cmp rdx, [rbx]`, `add rcx, [rbx+rdx*8+16]`.

**Fixed registers.** Arguments, results, `rep movsb`, `rep stosb` and `syscall` need values in given registers. The emitter performs these as parallel moves and breaks cycles with `xchg`.

**Jumps.** Each function is emitted twice. The first time every jump is long; jumps that span 120 bytes or less are then marked and the second emission uses the two-byte form for them. Code only gets shorter on the second pass, so the marked jumps still reach.

**Reachability.** After inlining, only functions that are still called, or used as a value, are emitted.

**Entry.** The process entry publishes the type table, keeps the initial `rsp` for the Linux library, aligns the stack and calls `__entry`.

## Debugging

Three environment variables are read by the compiler. They are for work on the compiler and are not part of the language.

`PAXEL_IR=name` prints, for the function with that name, the IR after lowering, the IR after the passes, the home of every register, and the machine code in hexadecimal. `PAXEL_IR=*` prints every function.

```
$ PAXEL_IR=fib paxel build docs/bench/numbers.pxl
; lowered
fn fib(v0) {
b0:
    if v0 Lt 2 then b1 else b2
b1:
    ret v0
b2:
    v1 = sub v0, 1
    v2 = call fib(v1)
    ...
```

To read the machine code, write the bytes to a file and give it to a disassembler, for example `objdump -D -b binary -mi386:x86-64 -Mintel code.bin`.

`PAXEL_OPT` turns passes off. `PAXEL_OPT=0` turns all of them off, which leaves lowering, allocation and emission. Otherwise it is a list of names separated by commas: `consts`, `copies`, `dce`, `rc`, `inline`, `strength`, `addr`, `peep`, `early`. When a program misbehaves, `PAXEL_OPT=0` tells whether a pass is involved, and turning them off one at a time finds which.

`PAXEL_TIME=1` prints the time spent in the checker and in the back end, and the size of the code.

`cargo test` runs the unit tests of the passes and of the allocator: the reciprocal multipliers are compared with real division on several thousand values, and each pass has a small function it must rewrite in a given way.

Memory errors show up as crashes or as a `leaked: N objects` line in `paxel test`. `tests/memory.pxl` and `tests/functions.pxl` check that memory is freed.

## Measurements

One laptop, Windows 11. Run times are the median of 9 to 11 runs of the executable built with `paxel build`, with the process pinned to one performance core, because unpinned runs on this machine move between fast and slow cores and vary by a factor of two. "Before" is the tree-walking generator at the commit before this work.

| Program | Before | IR and allocator, passes off | All passes |
|---|---|---|---|
| `docs/bench/numbers.pxl` | 0.279 s | 0.221 s | 0.166 s |
| `docs/bench/trees.pxl` | 0.078 s | 0.056 s | 0.055 s |
| `docs/bench/words.pxl` | 0.194 s | 0.142 s | 0.123 s |

Taken apart, `fib(38)` alone went from 0.200 s to 0.110 s, and the two list loops of `numbers.pxl` from 0.082 s to 0.062 s. The summing loop is four instructions per element and is now limited by reading 800 MB of memory.

What each pass is worth: the run time with that one pass turned off, minus the run time with all on. The noise between two measurements is about 0.005 s, so smaller figures mean "no visible effect on this program".

| Pass off | numbers | trees | words |
|---|---|---|---|
| inlining | +0.045 s | 0 | +0.016 s |
| strength reduction | +0.005 to +0.019 s | 0 | +0.005 s |
| constants | +0.010 s | 0 | 0 |
| copies | 0 | 0 | 0 |
| dead code | 0 | 0 | +0.007 s |
| reference counts | 0 | 0 | 0 |
| address folding | 0 | 0 | +0.005 s |
| local rewrites | 0 | 0 | +0.005 s |
| early return | +0.005 s | 0 | 0 |

Most of the gain comes from the allocator and the leaner calling sequence (no frame pointer, no stack traffic for temporaries, release paths out of line). On `numbers.pxl` the rest is the one-level expansion of `fib` into itself and the reciprocal multiplication for `% 1000`. The three programs have few field chains, so the removal of count pairs does not show in them.

Executable sizes:

| Program | Before | After |
|---|---|---|
| `examples/hello.pxl` | 8,704 bytes | 4,608 bytes |
| `examples/site.pxl` | 46,080 bytes | 24,576 bytes |

Compile time, measured inside the compiler with `PAXEL_TIME=1`, best of 25 runs:

| Program | Checker | Old generator | New back end |
|---|---|---|---|
| `examples/site.pxl` | 0.9 ms | 0.3 ms | 2.1 ms |
| `examples/api.pxl` | 1.2 ms | 0.5 ms | 3.3 ms |

The back end is about seven times slower than the generator it replaced, and a whole compilation about 2.4 times slower when only the work inside the compiler is counted. Of the 2.1 ms for `site.pxl`, lowering takes 0.5 ms, the passes 0.85 ms, allocation 0.25 ms and the two emissions 0.5 ms. Seen from the command line, where starting the process and writing the file cost several milliseconds, `paxel check` plus `paxel build` took the same time before and after within the noise.

## Things to know

- **Static objects and counts.** A literal is not retained when it is bound to a local, but the local releases it when it goes out of scope, as in the old generator. The count of a static object starts at 2^30, so a loop that binds a literal a thousand million times used to bring it to zero and free static memory. `__free` now recognizes a static object by its missing block size and starts its count again.
- **Deep recursion** ends with a stack overflow, as before. Frames are smaller than they were. The executables carry no unwind tables, and Windows may report the overflow as status `0xC0000409` instead of `0xC00000FD`.
- **Evaluation order.** A plain local is read when the instruction that uses it runs, not when the expression mentions it. The only code that can tell the difference is an argument or operand whose `catch` block assigns to a local that an earlier operand of the same expression names.
- **One interval per register.** A local that is used in a hot loop and also across a far call gets a callee-saved register for its whole life. Splitting intervals would do better.
