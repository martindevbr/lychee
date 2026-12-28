# The Lychee back end

This file describes how the compiler turns the checked syntax tree into machine code: the intermediate representation, the optimization passes, the register allocator, the emitter and its calling convention, how to look inside, and what was measured.

```
checked tree (check)
   |  borrow     which references need no count of their own
   |  lower      tree to IR; every other reference count operation becomes an instruction
   |  opt        passes over the IR, callees before callers
   |  regalloc   live intervals and linear scan
   |  x64        IR to x86-64 bytes, the same for Windows and Linux
   v
code, data, fixups, imports (pe or elf writes the file)
```

It has no dependency. It replaced a generator that walked the tree and wrote machine code directly, with results in `rax`, temporaries on the machine stack and the five most used locals of a function in callee-saved registers.

## The IR (`compiler/ir/ir.lych`)

A function is a list of basic blocks in layout order. Block 0 is the entry. The last instruction of a block is its terminator: `Jmp`, `Br` or `Ret`.

Values live in virtual registers, written `v0`, `v1` and so on. Every value is one 64-bit word; floats travel as bit patterns. The form is not SSA: a register may be written more than once. Slot `n` of the checked tree is register `n`, so a local variable is one register for its whole life, and temporaries are numbered after the slots. An operand is a register or a constant word.

The names in the table are those of the constants in `ir/ir.lych`: `Mov` is `ir.IR_MOV`, `Add` is `ir.IB_ADD`, `Neg` is `ir.IU_NEG`.

| Instruction | Meaning |
|---|---|
| `Mov(d, a)` | copy or constant |
| `Bin(op, d, a, b)` | `Add Sub Mul And Or Xor Shl Sar Shr`, unchecked `Div Rem`, `MulH` (high half of the signed product), `Min Max` (signed), `Set(cc)` (1 when the comparison holds), the float forms `FAdd FSub FMul FDiv FSet(cc)`, and `AddO SubO MulO`, which stop the program with "integer overflow" and their place when the result does not fit |
| `Un(op, d, a)` | `Neg`, `Not` (boolean), `FNeg`, `I2F`, `F2I`, `Sqrt`, `Sext32` |
| `Load(d, mem, size)`, `Store(mem, a, size)` | memory at `base + index * scale + disp`; sizes are 8 bytes, 4 bytes (sign extended on load, used for type ids), 1 byte (zero extended). Four kinds of 8 bytes say what is there: `Len` a length or a tag (0 to 2^48), `Buf` the address of elements, `Obj` a plain field of a struct, `Ref` a reference in a field or an element |
| `LoadG`, `StoreG` | a global of the standard library |
| `Static(d, id)` | address of a static object: a string literal, a list of constants that is only read, the shared object of an enum variant without payload, or a named function used as a value |
| `FnAddr(d, f)` | address of a function's code, stored in the environment of a function literal |
| `Retain(a, nullable)` | adds a reference; with the flag, zero is skipped |
| `Release(a, nullable)` | drops a reference and frees the object when it was the last one |
| `Call { dst, err, f, args, at }` | a call to a Lychee function, to a DLL import, or through a value; `err` receives the error of a fallible callee; `at` is the file and line, for stack traces |
| `TrapIf(cc, a, b, message, place)` | stops the program with a located message when the comparison holds |
| `Copy`, `Fill`, `Syscall` | the `__copy`, `__fill` and `__syscall` primitives of the standard library |
| `Jmp(b)`, `Br(cc, a, b, then, else)`, `Ret(value, error)` | terminators |

Conditions are `Eq Ne Lt Le Gt Ge` and the unsigned `Ult Ule Ugt Uge`.

**Overflow.** `+ - *` on `int` in user code and in the public functions of the standard library lower to `AddO SubO MulO`; negation is `0 - x` with `SubO`, and so is a division by -1, the one division whose result may not fit. The internal `__` functions of the library work on addresses and sizes and keep the plain forms; `wrapping_add` and its siblings lower to them too (`__wadd`). `int(x)` of a float is followed by a `TrapIf` on the smallest int (what the machine answers for NaN and out of range values), and a shift by a count that is not a constant from 0 to 63 by a `TrapIf` on `count >= 64` unsigned. The increment of `for i in a..b` is `AddO` too, so that the range pass sees a counter that only grows, and then removes that check.

Bounds checks and division checks are not special instructions. An indexed read is a load of the length, a `TrapIf` with an unsigned comparison, a load of the address of the elements, and a load of the element. A division by a variable is a `TrapIf` for zero, a branch for the divisor -1 (the result is defined as wrapping), and an unchecked `Div`. Since `TrapIf` does not end a block, a check does not cut the block it is in.

Each block carries its loop depth, used to weigh spill decisions, and a `cold` mark that sends it to the end of the function. The error path of `?` and the -1 path of a division are cold.

## Lowering (`compiler/lower/lower.lych`)

Lowering walks the checked tree once per function and reproduces the reference counting rules of the old generator one for one:

- An expression of a counted type yields an owned reference. Reading a local copies it to a fresh register and retains the copy.
- Parameters are borrowed. A parameter that the body assigns to is retained on entry and becomes an owned local. One of a function that makes a text longer takes over the reference of the caller instead (`compiler/lower/onto.lych`).
- A local that only receives values something else keeps holds no reference, a last use hands its reference on, and an argument read from such a place is lent (see [below](#references-that-need-no-count)).
- Call arguments are lent. A local, a literal or `none` is passed as it is. An owned temporary is kept until the call returns and released then.
- A block releases the locals it declared when it ends. `return`, `fail`, `?`, `break` and `continue` release everything that is owned up to the point they leave, including temporaries of expressions that are still being evaluated.
- An assignment reads the old value, stores the new one, then releases the old.
- `return x`, where `x` is a local that owns its value, hands that reference to the caller without a retain and a release.
- For `m[k] or default`, the value is read and retained before the lent arguments are released, because one of them may hold the only reference to the map.

Loops are laid out with the test at the bottom, so one iteration takes one taken branch.

### References that need no count

`compiler/lower/borrow.lych` decides, before a function is lowered, which locals never hold a reference and which uses move one. `LYCHEE_OPT=borrow` turns all of it off.

**What a call can do** (`summarize` in `lower.rs`). For every function, through everything it calls: whether it may make a list give up an element (`ys[i] = v` of a counted type, `remove`), and which fields of which structs it may assign to. A call through a function value may do all of it. Fields that no assignment in the program writes only ever have the value of the literal that made the struct, and the values in an enum never change, so those need no such question.

**Borrowed locals** (`Plan::free`). A value read from a field, an element, the payload of an enum or another local is alive as long as the place it came from keeps it, and that place as long as the one before, up to a parameter or a local that owns its value and is never assigned to: the root. A local is borrowed when every value it receives is of that kind, the function can reach nothing that writes a field or drops an element on the way, and the root's block encloses its own. The set is found by assuming it of every local and removing the ones that fail until none does. This covers `b := xs[i]`, `if l := node.left`, the names bound by `match`, the subject of a `match`, the list a `for` walks, parameters that are assigned to, and the variable of `while cur != none { ... cur = c.next }`, all without a count. A list that only its own local can reach and whose elements are never read into another local may drop elements freely (`hidden_lists`).

**Borrowing for one block** (`keeps`). Where the whole function does something harmful, the same question is asked again for the block of an `if v := ...`, of a loop or of the arms of a `match`, and for one call: the argument of `f(o.name)` is lent when neither `f` nor the other arguments can replace `o.name`.

**Moves** (`Plan::moves`). The last use of a `:=` local gives its reference to whoever receives the value, when that use is in the block that declares the local, is evaluated exactly once and is the only one in its statement. In a `return` or `fail` the first condition falls away, since nothing runs after it. A local that is the root of a borrowed one never moves. A new object, or a local moved this way, enters a list through `__putm`, which is `__putr` without the count.

What stays counted: a value stored in a second place, a value from a map or a global, a field read in a function that may assign to that field.

## Lists and strings

A list is one object that never moves, so every variable, field, element and parameter that holds it sees what any of them appends or removes. Its payload is three words, then the first elements:

```
p - 8    reference count (4 bytes)
p - 4    type id (3 bytes): 0 plain elements or a string, 1 references
p - 1    size class of the block (1 byte), 0 for a static object
p        length
p + 8    capacity
p + 16   address of the elements
p + 24   the elements, as long as they fit in the block the object was created in
```

`make`, a list literal, a slice and every string create the object with its elements inside, in one allocation, and set the capacity to whatever the block has room for (`make([]int, 0)` holds three elements before it needs anything else). When a list outgrows that room, `__grow` of the prelude moves the elements to a raw block (`__raw`, no count, not seen by `live_objects()`), stores its address at `p + 16` and frees the previous raw block. `__free` releases the elements of a list of references and then the raw block, which it recognizes by an address other than `p + 24`.

Elements take 8 bytes, and one byte in a `[]byte` and a `[]bool` (`tree.tt_is_small`). Everything that depends on the size goes through one of five places: the ending of the list functions (`__put1`, `check.list_fn`), the size given to `__mk`, `__substr` for slices, `lower.Cx.bytes` for loads, stores and literals, and the library where it walks lists by a type descriptor (`y` and `b` in `__show`, `__eq`, `__list_has`, `__pack` and `__unpack`). A `bool` is stored as 0 or 1 and loaded with zeros above. Fields, map values and parts of an enum keep words of 8 bytes. A `[]bool` is no text: the conversions ask for `tree.TY_BYTE`.

A `str` and a `[]byte` have the same layout, so `__as_str` and `__as_bytes` stay casts without a copy. A byte buffer has one byte more than its capacity and the bytes from the length on are zero: the address of the elements is a zero-terminated string for a system call or a DLL (`DataPtr` loads `[p + 16]`). A string literal is a static object of the same shape whose third word holds the address of its own bytes; the file writers fill that word in (`Output::data_ptrs`), which is possible because both executables are loaded at a fixed address.

**Blocks.** Every object has this header of one word. Blocks come in 32, 48 and 64 bytes (classes 2 to 4) and in powers of two from 128 (class 5 on), header included, and go back to a free list per class. A struct of three fields, an enum value with two parts and a function literal with two captured values take 32 bytes. The compiler knows the size of such an object and calls `__new32` or `__new48` with the finished header; everything else goes through `__alloc_as`. The header was two words until it held the class in place of the size, and those objects took 48 bytes.

**Pages.** Blocks of up to 512 bytes are cut from pages of 16 KB, whatever their class, one behind the other. A block that is freed goes on the list of its class for the whole heap, and the next one of that class takes it. When something with more than 32 parts is freed, its blocks go on lists in their own pages instead: a page whose blocks are all free is cut anew, others are used up one page at a time. With one list for each class alone, building 100 MB of mixed structures, using and freeing them took 470 million cycles the first time and 1,150 in every later round, with the same instructions: each round left the lists in a worse order. Now later rounds take 520. The price is 1.5 KB in every program that frees something. A heap below 4 MB keeps the plain lists, because its blocks are in the caches in any order: `trees`, with 2 MB, lost 10 to 20% to the pages. Chips and WebAssembly have no pages (`__pages`): their programs are small, and the code would count for more.

**Distance.** New blocks from 1 KB on lie one cache line of 64 bytes further apart than their size. The rows of a table of floats were otherwise exactly 2 or 4 KB apart, and one of its columns had to share a few of the 64 sets of the first cache; with an odd number of lines from row to row it takes part in all of them. A step that changes from block to block was no better, and worse from 1,000 rows on. Chips have a heap of their own without it.

**Large blocks** (`std/prelude_large.lych`). A block for more than 512 KB has pages of its own, at the start of reserved addresses for 64 times as much. When its list grows, `__large_grow` gives it more pages behind the ones it has, so nothing is copied and no old buffer stays; that holds for a list whose elements are still inside its object as well. When the addresses run out the list moves once. Under a limit of addresses (`ulimit -v`) a block reserves only three times more than it needs, or a 256th of the limit when that is more. Its class is 255, and how much it holds stands in front of it (`__large_size`). Freed ones wait for the next list with their memory, up to 64 MB for each thread; what is more goes back to the system, unless the program keeps asking for as much again.

**Lines.** Blocks with pages of their own would all begin at the same place of a page, and large ones at a multiple of 2 MB. Element i of all of them then falls into one set of the first cache and one of the second, which hold 8 lines each, so a loop over more lists than that waits for the third cache or the memory at every step. So each begins at another of the 64 lines of a page, 39 lines after the last one (`__line_at`), and those that `__chunk_new` makes at one that follows from the size of the heap. A loop that copies 7 lists of 100,000 floats into 7 others, best of 7 runs on a Ryzen 5 5600GT: 5.2 ms before and 0.2 to 0.3 after, natively and as WebAssembly; with 50,000 floats, where a native program was fast before, 2.3 and 0.13 ms as WebAssembly. A copy of 800,000 floats takes 0.2 ms in place of 0.4. What it costs: a loop over three lists of 12.8 MB, products of 4 x 4 matrices, takes 2 to 4% longer than when all three cross into their next page in the same turn; with lists that fit into the caches there is no difference. The memory that a program takes and the time to make, free and grow such lists stay the same.

Small blocks pay for this with one comparison where a list is made or grows. `__rawfree` has none: it already tested `__memcheck` for test runs, and the first large block of a thread sets another bit of it. Where addresses cannot be reserved, as in WebAssembly, on chips and under a limit of the address space, large blocks are powers of two like the others.

**Cycles** (`std/prelude_cycles.lych`, `std/prelude_cycles_search.lych`, `std/prelude_cycles_groups.lych`, `std/prelude_cycles_objects.lych`). `compiler/lower/cycles.lych` finds the types that can be part of a cycle. Without any, `__cyclic()` is false, and the program is the same as without a collector: what the heap asks there is written as a value that passes through a function, so that nothing of it is left. Otherwise two things change. A free block keeps the word with its size, and its link stands behind it, so that a search can go through a page from block to block. And where the heap takes another page it lets a search do a part of its work (`__cyc_point`). Retain and release are the same everywhere. What a search relies on (`std/prelude_cycles_objects.lych`, "what may be done with an address") is a rule for every pass and for the library: wherever memory is asked for, each place of a live object that can hold a reference holds 0 or a counted one. So no pass may move a store of a reference past such a call, or drop one because a later store overwrites it. The reasons are in [research/12-cycles.md](research/12-cycles.md). A page of std/ui has a shorter search, `std/ui_heap.lych`, which does all its work at once. `LYCHEE_OPT=cycles` turns it off, and `LYCHEE_CYCLES=1` names the types and, for each group of them, the first write that makes a cycle possible.

What it gives, before and after, on Linux (medians of 9 pairs):

| Program | Time | Peak |
|---|---|---|
| append 100 million ints | 337 to 213 ms | 1,806 to 765 MB |
| append 300 million bytes | 559 to 503 ms | 816 to 289 MB |
| two lists of 30 million that grow in turns | 176 to 116 ms | 1,001 to 462 MB |
| `make([]int, 60000000)`, then 30 million more | 99 to 47 ms | 748 to 234 MB |
| a list of 1 million built 50 times | 126 to 103 ms | 22 to 11 MB |
| a list of 20 million made 10 times | 252 to 245 ms | 258 to 154 MB |
| a map of 5 million ints | 585 to 577 ms | 507 to 303 MB |

**Statement forms.** The checker no longer rewrites `append(xs, v)` into `xs = append(xs, v)`. A bare `append`, `remove` or `push`, and an assignment back to the same variable or field (`xs = append(xs, v)`, `a.b = append(a.b, v)`), become calls of `__put8/__putr/__put1`, `__del8/__delr/__del1` or `__pushs`, which return nothing: no reference is taken and dropped, nothing is stored, and a parameter that is only appended to stays borrowed. Used as a value, `append` still returns the list (`__append8` and the others: the statement form, then one more reference).

**`for` over a list.** The loop reads the length once, before the first iteration, and visits those positions: elements appended by the body are not visited, so appending to the list being walked terminates. Before each iteration the position is compared with that first length and with the current length, so a body that removes elements ends the loop when the list has become shorter than the position reached. Each element is read from the list as it is at that moment.

**Keeping the buffer in a register.** The two extra tests and the load of the address of the elements disappear when nothing the body can reach changes the length or the buffer of the list being walked; the loop is then `load element / body / add / compare with the first length / branch`, one load less per iteration than before this layout. `lower.rs` decides this on the checked tree:

- Only the prelude functions named in `mutator` write the length or the buffer of an existing list.
- `resizers` marks every function that may do so to a list it did not create: it calls a mutator on something other than a local that only ever holds lists made in the same activation (`make`, a literal), or it calls through a function value, or it calls a marked function. `split`, `join` and most functions that build a result are not marked.
- A loop body counts as changing lists when it calls a marked function, calls through a value, or applies a mutator directly, unless the list of that mutator belongs to a local that nothing else can reach (`alone_slots`: the local is only indexed, measured, walked, appended to as a statement, read by a few prelude functions, or used inside a `return`) and is not the local being walked. `for x in xs { append(out, f(x)) }` with a local `out` therefore keeps `xs` in registers.
- A loop over a `str`, over the keys of a map or over a list created in the loop header is always of this kind.

Indexed reads and writes outside a `for` over the list load the address of the elements each time.

## Function values

A function value is a reference to an object whose first word is the address of the code. It is counted like any other reference.

- A named function used as a value, and a function literal that captures nothing, is a static object of one word (`StaticObj::Func`). Its word is filled in by the file writers like the address of a string's bytes (`Output::code_ptrs`), so creating such a value costs one `lea`.
- A function literal that captures values is lifted by the checker into a function of its own, `__lambdaN`, with one more parameter at the end: its environment. The environment is a struct `__envN` with the code address in field 0 and the captured values after it, so the type table frees it like any struct. `EK::Closure` allocates it, stores `FnAddr` and the values, and inside the lifted function a captured name is a field read of the environment.
- A call through a value loads the code address from the object and passes the object as a hidden last argument. A named function ignores that extra argument, so named functions need no wrapper. `__call2` of the prelude does the same.

## Generic instances

The checker compiles generic definitions by copying them. A generic struct or enum used with type arguments becomes a struct or enum named after them, `Pair[int, str]`, which the back end treats like any other. A call of a generic function becomes a call of an instance named after its type arguments, `map[Order, int]`, and the instance's body is checked as an ordinary function with the parameters replaced. The definitions themselves are removed from the program before lowering.

An instance is also specialized on the function arguments that are known where it is called: a named function, a function literal, or a parameter of the calling instance that is itself bound to one. Such an instance is named with them, `map[Order, int](_, __lambda1)`, and a call through that parameter in its body becomes a direct call of the known function (with the environment as the last argument when it has one). The inliner then usually puts the body of the literal into the loop. For `map(big, o => o.price * o.qty)` the loop of the instance is one load of each element, a multiplication and the append.

`sort(xs, before)` is checked as before and compiled as an instance of the prelude's generic merge sort `__msort`, specialized on `before`. `sort_by` merges the keys together with the element words in raw buffers, so its inner loop reads memory in order; `__wide(xs)`, folded to a constant by the lowering, tells a list of bytes from a list of words.

When the function only compares the same fields of its two arguments, as in `(a, b) => a.k < b.k` or with a second key for equal ones, `compiler/check/order.lych` finds the key, and `std/prelude_order.lych` sorts by it: the keys side by side go through the radix sorts of `sort_by`. Reading fields has no effect that anybody could see, so the result is the same; with a nan among the keys, for fewer than 24 elements and on chips (the piles need 16 KB) the function is asked as before.

A list of constants is a static object too (`lower.LS_LIST`, a `[]byte` is a text) where nothing can change it or keep it: indexed, measured, walked by a `for`, or in a local, a parameter or an argument that is used in no other way. `compiler/lower/tables.lych` finds those places before a function is lowered; every other use makes a new list, as the language says. 3 million calls of `contains(WORDS, x)` with a `const` of six texts take 16 ms in place of 82.

The static objects a function mentions are entered in a table. They get a place in the data section only when the emitter meets an instruction that uses them, so literals of functions that were inlined everywhere and dropped cost nothing.

## Passes (`compiler/opt/opt.lych`)

Functions are optimized callees first. Each pass is a function over one `Func`, has unit tests at the end of the file, and can be turned off by name (see Debugging).

1. **Control flow cleanup** (`cleanup`). Jumps to empty blocks are redirected, unreachable blocks are dropped, a block is joined to its only predecessor, and cold blocks move to the end. It runs between the other passes.
2. **Inlining** (`inline`). A call to a small function that is already finished is replaced by a copy of its body: registers are renumbered above the caller's, parameters become copies of the arguments, each return becomes a copy into the call's results and a jump to the code after the call. Size is counted in instructions, where a call counts 5, a release 4 and a trap 3; the limit is 16. `min`, `max`, `abs`, `__is_space`, `__buf` and the fast paths of `append` are below it. For that purpose each `__put` function of the prelude is split in two: the case with room, and a `__grow` function that stays a call. A small function that calls itself (limit 24) receives a copy of its own body at each of those calls, and again at the calls in the copies, up to three deep and up to a size of 180: `fib` becomes 15 copies with 16 calls. Raising the limit of 16 to 24 or 32 was measured on the compiler: no faster, and 4% and 12% larger. Which copy an instruction belongs to is kept above its place (`ir.ir_copy`, `opt.Copies`), for stack traces.
3. **Constant and copy propagation with folding** (`propagate`). A register written exactly once is known everywhere it is read, because lowering never reads a register before the write that defines it. A register written several times is followed only inside one block, until it or its source is written again. Operations on constants are computed with the wrapping behavior of the machine, constants move to the right operand, identities such as `x + 0` and `x * 1` disappear, and a branch on constants becomes a jump. `(x + 1) + 2` becomes `x + 3` when both registers are written once, so that the arguments of an expanded recursion all come from one register. Floats are not folded.
4. **Dead code elimination** (`dce`). Instructions without effects whose result is never read are removed.
5. **Strength reduction** (`strength`). Multiplication by a power of two becomes a shift. Division and remainder by a constant of 2 or more become shifts, or a multiplication by a precomputed reciprocal (`MulH`) with the correction steps from Hacker's Delight, chapter 10. For a value that `ranges` knows never to be below 0 the last of these steps is left out.

    After it `masks` and `fuse` (`compiler/opt/found.lych`) apply three rules that a search found and a solver proved: a shift with a mask that only takes copies of the sign away is a shift without a sign, and a branch on the result of a comparison is one on the comparison. See [research/14-superoptimizer.md](research/14-superoptimizer.md).
6. **Address folding** (`addr`). Additions and scalings that only compute an address move into the memory operand: `t = p + 16 + k * 8; x = load [t]` becomes `x = load [p + k*8 + 16]`.
7. **Reference counts** (`rc`). A retain and a later release of the same register in the same block are both removed when nothing in between can run other code, write memory or release anything: no call, no store, no other release, no copy, fill or system call. Loads, arithmetic, other retains and traps may sit in between. This removes the counting around `a.b.c`, `len(a.b)` and `a.b[i]`. Counts on a register that is known to hold a static object are removed too.
8. **Overflow checks** (`ranges`), right after constant propagation. For each `AddO SubO MulO` it computes the range of both operands where they are read, and turns the instruction into the plain one when the exact result fits in 64 bits. The range of a register comes from all its writes: constants, byte and 4-byte loads, `Len` loads, `&` with a value that is not negative, shifts by constants, `%` and `/` by constants, comparisons, and the arithmetic of operands with known ranges (a checked result cannot leave the 64-bit range, since it would have stopped the program). A register whose only other write is `x = x + c` (checked, `c` constant) keeps the lowest of its other writes as lower bound: a loop counter. The copy `t = x + c; x = t`, as lowering writes it, counts as one. That is what removes the tests for 0 and -1 from `n % d` under `d = 3; while d * d <= n { ...; d += 2 }`: the primes of `docs/bench/parallel.lych` take what they take in Rust with one thread (1,550 ms and 1,557, before 1,684). Then the tests on the way narrow it: walking up the dominator tree from the use, every block entered from a single branch on `x < y`, `x <= c`, `x > y`, `x >= c`, `x == c` or `x < len` unsigned adds that bound, as long as no write of `x` can reach the use from the start of that block without passing it again (a backward search that stops at the block). `i + 1` under `while i < n`, `n - 1` under `if n > 0`, `i * 8` with `i` below a length, `c - 48` of a byte and `seed * 1103515245` with `seed` a remainder by 2^31 all lose their check. A budget on the searches keeps huge functions fast to compile. The same ranges turn `x / 2^k` and `x % 2^k` into one shift and one mask when `x` is never negative, where the general form needs five instructions to round a negative value toward zero. What the ends of the operands say about a result or a test stands in `compiler/opt/limits.lych`; `tools/superopt/claims_tests.lych` proves these functions for all 64-bit values, so a change there has to pass it.
9. **Local rewrites** (`forward`, `fuse`). `t = a + b; x = t` becomes `x = a + b`, which turns `total = total + x` into one instruction on `total`. A comparison whose only use is the branch after it becomes a compare-and-branch.
10. **Values at hand** (`reuse`), before the overflow checks. In a block, and in the blocks only it leads to, a computed or loaded value is taken from the register that has it, and a bounds check that already passed is dropped. What a store may change depends on the kinds of the two (`changes`): writing an element changes no length, no element address, no field and no reference; writing a reference changes only references; writing a plain field changes that field, by its offset, of any struct, and leaves the value stored at hand; writing raw memory may change all. A global that was read stays at hand until it is written or something is released. A call forgets everything, unless the function is known to write no element, field, length or global (`ir.IR_QUIET`): callees are finished first, so `opt.is_quiet` can tell. Over such a call the tests of an index that passed stay, with the length and the element address they are about, and hoisting treats it like a change of a count. So `t += m[xs[i]] + xs[i]` reads the length of `xs` once. The gain is small: 15% in a loop over a grid with a map, nothing in `words`, `pipeline` or the compiler.
11. **Hoisting** (`hoist`), right after `reuse`. Lengths, element addresses and fields leave a loop that changes none of their kind, when every turn reads them before the loop can end elsewhere; multiplications and float operations leave it when their operands come from outside. Checked operations stay, since a loop that makes no turn must not stop the program. A list that the function makes itself (`ir.IR_NEW_LIST`) is none that was there before: a loop that only appends to it keeps the lengths and element addresses of the others.
12. **Bounds checks** (`Ranges::below`, in `ranges`). The check of `xs[i]` goes away when `i` is never negative and `i < len` follows from the tests on the way there, through additions and subtractions that cannot wrap. `tests/tools/fuzz_loops.lych` compares random programs with and without passes 8 and 10 to 14. A register that only shrinks from its other writes is below a length when what they write is, so an index that counts down needs no check, unless the length is read anew on the way. The ends of a binary search and its middle depend on each other: while what is written to one of them is looked at, it counts as below the length itself, since the first value that is not would need another one before it. The same way of proof finds the registers that never are below 0 (`find_never_below`), which turns `(lo + hi) / 2` into one shift.
13. **One look before a loop** (`guards`), after the bounds checks. See [below](#one-look-before-a-loop).
14. **Values chosen without a jump** (`select`), after the local rewrites, which leave one instruction of `n += 1`. `if x < low { low = x }` and an inlined `min(a, b)` become `Min` or `Max`, which is a comparison and a conditional move. `if x > limit { n += 1 }` in a loop becomes `t = x > limit; n = n + t`, with the overflow check it had. An `if` with an `else`, as in a binary search, keeps its jump; gcc and Rust do the same there.

15. **Sums of lists** (`sums`), once every function is finished, on x86-64 only. A loop that is nothing but `t += xs[i]` with a check gets a call to the routine `__sum_run` before it, for 48 numbers or more. See [Ordinary loops](#ordinary-loops).
16. **Vectors** (`vectors`), after it and also on x86-64 only. A loop whose turns do not depend on each other gets a second form before it that takes two or four elements at a time. See [Loops with vectors](#loops-with-vectors).
    Loops over bytes, texts and flags have a pass of their own (`bytes`), which also takes conditions and early ends. See [Loops over bytes](#loops-over-bytes).
17. **Constants at hand** (`floats`), last. Up to six float constants of a loop without calls are put into registers before it. On x86-64, `select` also turns the smaller and the larger of two floats and `abs` into `minsd` and `maxsd`; only comparisons with `<` and `>` allow that, since the instructions return the second operand for a NaN and for two zeros. Ints of more than 32 bits stay in registers as well where the loop leaves some free, on x86-64: loops that look at eight bytes of a text at once have several (22% fewer cycles in `split` of long lines).
18. **Ways past a test** (`thread`), after the first round of copies and folding, on every target. `if is_space(c)`, with `is_space` as `c == ' ' || c == '\t' || ...`, is a chain of blocks after inlining: each puts 0 or 1 in a register and the next one tests it. Where the way into such a test settles it, by a branch on the same value or by a constant just written, the way leads straight to where the test goes, and what is left is one comparison and one branch for each character. `examples/totals.lych` with 60,000 orders takes 5% fewer cycles, and the compiler checks itself with 3% fewer instructions. The start of a loop is left alone, since the passes for loops look for one way in and one way back. `tests/tools/fuzz_conditions.lych` writes programs of such conditions.

19. **Addresses that a loop steps** (`strides`), once every function is finished, not on chips. Where nothing can overflow any more, what is left of `a[i * n + k] * b[k * n + j]` are plain sums of something from outside and something that changes. The first part moves into the address before the loop, and an index that is used for one list only becomes the address itself: `load [b + (kn + j) * 8]; kn += n` turns into `load [s]; s += n * 8`. These sums wrap around as addresses do, so nothing has to be known about the values. A sum with a check is left alone.
20. **Four turns at a time** (`unroll`), after it, not on chips and not in functions of the runtime. A loop of one block with 5 to 8 instructions that counts up by one gets a form before it with its body four times in a row, for as long as four turns are left; the loop as it was does the rest. The copies keep every check and their order. Where the counter is only an index it counts once, and the copies have 8, 16 and 24 in their addresses. On x86-64 an address that steps by a register, as down a column of a matrix, steps once too: the copies add the register once, twice and, from another one, three times. What this saves is the jump back, of which processors take one in a cycle. A loop where each turn waits three cycles or more for the one before (`h = h * 31 + x`, a sum of floats) is left alone, and so is one with a turn of one cycle, since both gain nothing. The checked product of matrices takes 0.30 ns for each step instead of 0.56 (0.42 when it starts in the middle of a line of the cache, see [Ordinary loops](#ordinary-loops)), a count of the blanks in a text 0.29 instead of 0.51, a product of two lists of ints 0.26 instead of 0.34. Bodies of up to 12 instructions were tried, and one of them took a sixth longer. A loop that looks for something, `for i, x in xs { if x == v { return i } }`, has two blocks and gets the same (`searches` in `compiler/opt/search.lych`): four copies of the block with the way out, without the test of the end between them, and a way out of each that sets the counter. Its elements take about half the time, and lists of three about 1 ns more.
21. **A copy of a loop for each state** (`states`), after it. See [below](#a-copy-of-a-loop-for-each-state).
22. **A few turns written out** (`turns`), before the values at hand, not on chips. A loop whose counter starts, steps and ends with constants and that has at most 8 turns becomes its turns, one after the other, when what is left of them is short enough: 280 instructions inside another loop, 48 elsewhere, not counting those that become constants. The counter is a constant in each turn then, so `if dr == 0 && dc == 0 { continue }` is settled and `r + dr` with 0 needs no check. The counter must be set again in every loop around, else only the first round has turns. With it `tables` reads lists of constants that the program only reads, so `for d in [[0, 1], [1, 0], [0, -1], [-1, 0]]` leaves the numbers themselves. `tests/tools/fuzz_turns.lych` writes such loops.

A call of `__trap` never returns, and lowering ends the way through the function there. A way that led back would count as part of a loop, and the loop would read the length of its list again at every turn.

What is not done: no removal of count operations across calls, and no range information across calls (`fib(n - 1) + fib(n - 2)` keeps its check).

### Objects in registers

`objects` (`compiler/opt/objects.lych`), in the rounds before the passes for loops, takes small objects apart that never leave their function: vectors, results of two or three values, optionals and enums that are looked at where they are made. Each field gets a register, the object itself becomes the constant 1 so that comparisons with `none` stay, and nothing is allocated, counted or freed.

- **Groups.** Names that copies connect are one group. It stays in memory when any of its names goes into a call, a list, another object or a return, is a parameter, or is read or written at a place that is not a fixed word among the first 8.
- **One place and one write of each name:** all names share the registers, so a write through one is seen through the others.
- **Several places or writes** (`p = add(p, v)` in a loop, a value from either way of an `if`): each name has registers of its own and a copy copies them. That is only right while no field is written after the block that makes the object, or before a copy of it exists; such groups stay in memory otherwise.
- **Counted fields** (texts, lists): only with one place, one write and no second count. The release of the object becomes one of each counted field.
- **Copies for its sake.** A function of size up to 100 is copied into a loop, and one of up to 24 anywhere, when an object goes away by that: it returns only new ones, or only looks at a parameter, and nothing else keeps that object in memory. A caller grows by at most 300 for this. The limit was 40 before 28 December 2026, and a matrix times a vector, `mat4_point(m, v3(x, y, z))` with 12 checked reads of the list, stayed a call that made two objects: 19 ns natively and 31 as WebAssembly on a Ryzen 5 5600GT, now 1.1 and 0.8. The compiler itself, which has few such loops, is 3 KB longer by it, and builds itself in the same time. Not on ESP32 chips, nor in what a web page loads.

Limits: 400 new registers in a function. The interpreter runs without the pass, so comparing with it finds its mistakes; `tests/tools/fuzz_objects.lych` does so against the pass turned off, WebAssembly and chips. `live_objects()` counts fewer objects than without it.

### The memory of the old object

`p.v = add(p.v, a)` makes an object, stores it in the field and releases the one that was there. `renew` (`compiler/opt/renew.lych`), once every function is finished, writes into the old one instead when nothing else holds it. One comparison of its header with the one that the new object would get says so: the same type and class, a count of one, not static, and in a helper of a `parallel for` one of its own. Otherwise, in a cold block, all is as before. The new values are written after everything that is still read, since that may be the old object: `p.v = V{x: p.v.y, y: p.v.x}`. A check in between that may stop the program comes before the question. Only for structs of up to 5 words without counted fields, made and stored in one block. `LYCHEE_OPT=renew` turns it off.

### One look before a loop

`guards` gives an inner loop that counts up a second copy without the checks that one look before it settles. For `t += a[i * n + k] * b[k * n + j]` with `k` from 0 to `n`:

```
    if 0 < n, (n - 1) + i * n < len(a), (n - 1) * n + j < len(b), and n, i, j, i * n are from 0 to 2^31 - 1
        p = i * n; q = 0
        for k in 0..n { t += a[p + k] * b[q + j]; q += n }         no check but those of t and of the product
    else
        for k in 0..n { t += a[i * n + k] * b[k * n + j] }         the loop as it was written
```

**The same stops.** A check cannot simply move ahead of the loop: the program must stop at the turn where the index leaves the list, after what the turns before did, and with the message of the first check that fails. So nothing moves. The copy runs only when no removed check can fail in any turn, and in every other case the original does, with every check in its place.

**What is looked at.** The loop has one test `k < n` (or `<=`), one place at the end of a turn where `k` grows by a constant or a value from outside, and no call and no raw store. An index must have the form `a * k + b + c`, with `a` and `b` from outside and `c` constant (`Form`). It is smallest at the first `k` and largest at the last, so two comparisons with the length cover all turns. All parts must be from 0 to 2^31 - 1, tested together with one comparison of their bits combined by `or`; then no sum or product overflows, neither in the look nor in the loop, and the checked operations that make the index lose their check too.

**Only checks that every turn makes** are looked at. A check under an `if` stays in the copy, since the condition may be there to protect it, and a look that fails for a program that would not stop costs the whole gain. So the slow path runs only where a program is about to stop, leaves the loop early, or uses numbers above 2^31.

**Less work in the copy.** `g[y - 1]` in a loop over `x` is the same row in every turn when the loop stores no reference (`Sz::Ref`). Its check becomes one of the conditions, and the row, its length and the address of its elements are read once, after that condition. A row whose check stays in the loop is not read before it. `k * n` with `n` from outside becomes a running sum.

**What it costs.** The code of such loops twice, at most 96 instructions each. The look takes as long as two or three turns, so a loop of fewer than 8 constant turns is left alone. Building the compiler takes 1.9% longer; its file has the same size, and `docs/bench/loops.lych` grew from 52,736 to 53,760 bytes. It is off for chips, where memory for code is small and a comparison of 64 bits is long.

### A copy of a loop for each state

Scanners, parsers and tokenizers carry a flag or a small number from turn to turn: inside a word, in quotes, after a backslash, in a comment. Every turn asks for it, although most ways through a turn know what it is at their end. `states` looks for a register that a loop writes constants to (or flips, `quoted = !quoted`) and compares with constants, and follows each way with the value that it carries:

```
    for i in 0..len(s) {                          outside a word            inside a word
        if s[i] == ' ' { inside = false }         blank: next turn          blank: next turn outside
        else if !inside { inside = true; n += 1 } else: n += 1, go inside   else: next turn
    }
```

- **Only what is reached is copied**, block by block: a pair of a block and a value, up to four values. Where the value is not asked for again before it is written, all states share one block. A value that is not known goes on in the loop as it was, which asks.
- **Nothing moves.** A copy has the instructions of the original in their order, less the comparisons that the state settles. So every check stays, with its message and its place.
- **How much code.** The copies add at most 80 instructions to a function, and at most 12 for a loop that also calls something, where a test is a small part of a turn; loops of more than 160 are left alone. On the compiler that is 0.1% more instructions.
- **Late.** A loop with a copy for each state has several ends and sometimes several entries, which no other pass for loops knows, so it runs last. WebAssembly has no loops with two entries: `wasm/cfg` leads those through one block.
- A short block that ends a turn takes the place of a jump to it in such functions (`tails`), so that a turn has one jump that is taken.

Nanoseconds for each byte, before and after, on a busy machine in turns: words of a text 0.64 and 0.36, fields between commas outside of quotes 0.67 and 0.48, texts with escapes 1.19 and 0.50, comments with a number as state 0.92 and 0.54, `while i < len(xs) && !found` 0.44 and 0.22, a loop with a first turn of its own 0.70 and 0.45. A flag that is set to a value nobody knows, as `last = is_space(c)`, stays a value.

`tests/tools/fuzz_states.lych` writes such scanners, and with `--grids` loops with sums as indexes for `strides` and `unroll`.

## Register allocation (`compiler/back/regalloc.lych`)

Liveness is computed per block with bit sets and iterated to a fixed point. Each register then gets its ranges (`back/regalloc_live.lych`): the stretches of code between a write and the reads that need it. It has one home for its whole life, a machine register or an 8-byte stack slot, and two registers may share a home when their ranges do not meet, so one can live in the gaps of another.

Registers are visited in order of their first range (linear scan, after Poletto and Sarkar):

- A value that is live across a call can only use a callee-saved register: `rbx rsi rdi rbp r12 r13 r14 r15`.
- Other values take a caller-saved register first: `rax rcx rdx r8 r9`.
- Instructions with fixed registers work the same way as calls, with a smaller set: a division or `MulH` overwrites `rax` and `rdx`, a shift by a variable overwrites `rcx`, `Copy` and `Fill` use `rdi rsi rcx rax`. A value that is live across such an instruction avoids those registers; the operands and results of the instruction itself may sit in them.
- Hints reduce moves: a value passed as argument `n` prefers the register of argument `n`, a call result prefers `rax`, a returned value prefers `rax`, and the target of a copy prefers the register of its source.
- When no machine register is free, the one whose holders weigh least in all is taken from them, and they go to the stack. The weight of a register is the number of its reads and writes, each multiplied by 8 per level of loop nesting.
- Stack slots are reused once the interval that held them has ended.

`r10` and `r11` are never allocated. The emitter uses them to load spilled operands and large constants.

A `Release` is not a call for the allocator. Its common path is a decrement and a branch that is not taken; see below.

**Float registers.** Results and operands of float operations, and their copies, get a home among xmm2 to xmm15 when they are not live across a call or a system call; xmm0 and xmm1 are scratch registers. Lychee code keeps no xmm register across a call, so there is nothing to save. A release does not count as a call: its slow path runs `__free`, which has no float code and must stay that way. Any instruction may read or write such a value, through a scratch register as for one on the stack, so floats still travel to calls and into objects as bit patterns.

When all of them are taken, the values in one register that weigh least for the length they cover go to the stack, or the new value itself if it weighs less. Without this the constants of a loop filled the registers at its start and everything that it computed went through general registers.

## The emitter (`compiler/x64/x64.lych`)

One emitter serves both systems. Only the file writers and the system layer of the standard library differ.

**Calling convention between Lychee functions.** The first four arguments travel in `rcx`, `rdx`, `r8`, `r9`; further ones are stored by the caller at `[rsp + 8 * n]`. The result returns in `rax` and the error of a fallible function in `rdx`, zero for success. `rbx rsi rdi rbp r12 to r15` are preserved by the callee. `rsp` is a multiple of 16 at every call. There is no frame pointer and `rsp` does not move after the prologue, so the stack is never used for temporaries. A function that only calls Lychee functions with up to four arguments reserves no space for outgoing arguments.

**DLL functions** are called with the Windows x64 convention, which is the same register assignment plus 32 bytes of home space at the bottom of the caller's frame. An `i32` result is sign extended.

**Frame.** Outgoing arguments at the bottom, then the stack slots. The prologue pushes the callee-saved registers the function uses and subtracts the frame size once; a frame of 4096 bytes or more touches every page on the way down, as Windows requires. A function without calls, releases or traps and without spilled values has no frame at all.

**Early return.** When a function starts with a test and one side returns at once, as in the base case of a recursion, the test and that return are emitted ahead of the prologue. That path saves no register and builds no frame. The entry block may compute up to a few values without effects (loads and simple arithmetic), which are placed in registers that hold no parameter.

**Release.** The inline code is `test v, v` / `jz` / `dec dword [v-8]` / `jz stub`. The stub sits at the end of the function: it pushes the caller-saved registers that hold a live value at that point, calls `__free`, pops them and jumps back.

**Traps.** `TrapIf` is a compare and a jump to a stub at the end of the function that loads the message and the place and calls `__trap`. Stubs with the same message and place are shared inside a function; those of several copies of one check call a common piece of code that loads both and jumps to `__trap`, so each copy has a return address of its own. A checked operation is computed with instructions that set the overflow flag (`add`, `sub`, `imul`, never `lea` or `neg`), followed by `jo` to the stub of "integer overflow" and its place; `d = a - d` goes through the scratch register.

**Stack trace table.** While a function is emitted, the emitter records the return address of each call with its `at` (a trap stub's call takes the place of the trap; a release stub's call records the registers it pushed), and the offset after each instruction of the prologue that moves `rsp`. `native.trace_table` (`compiler/native/trace.lych`) writes them all once the code is complete: per function, sorted by address, where its code starts and where its record is. A record has the size of the code, the frame, the name, the prologue and the calls, each as the distance from the one before, in numbers of 7 bits per byte: 3 bytes for most calls. Of a function of the runtime, which no trace shows, only the calls are there that a walk up the stack needs. A copy of another function says its name, the line of the call it replaced and the copy around it, so the trace shows every call as if nothing had been copied. A walk reads a record from its start; what it finds is kept for the next frame at the same place, so four million frames of a recursion take a quarter of a second. The table of a chip has no such list: there a trace leaves copied functions out, to save flash. Copies of runtime functions inside runtime functions are left out. The stubs `__code_start` and `__trace_table` give their addresses. `__trace` in the prelude walks the stack with it: from a return address it finds the function by binary search and the call site, which gives the frame size and the line; the return address of the caller is at `rsp + frame size`. For a fault (a stack overflow) it starts at the faulting instruction and takes the frame size from the prologue entries. Functions that call nothing and have no frame are left out. The table is about 4 KB for a hello world and 10 KB for `examples/site.lych`; running code never reads it.

**Recover points.** `__guard(rec, f, a)` pushes the callee-saved registers and `rec`, stores `rsp` in `rec`, and calls `f(a)`; `__unwind(rec)` restores `rsp` from `rec`, pops the registers and returns 0 from `__guard` with `rec[8] = 1`. `__try` of the prelude wraps them; `http_serve` runs each request through it.

**Memory operands.** A 64-bit load that only the next instruction reads becomes a memory operand of that instruction when it is an add, subtract, multiplication, and, or, xor, a comparison, or + - * / of floats: `cmp rdx, [rbx]`, `add rcx, [rbx+rdx*8+16]`, `subsd xmm3, [rsi]`. So does a float that lives in a stack slot.

**Fixed registers.** Arguments, results, `rep movsb`, `rep stosb` and `syscall` need values in given registers. The emitter performs these as parallel moves and breaks cycles with `xchg`.

**Empty blocks.** A block of copies between registers that got the same home, and a jump, is not emitted: jumps to it go where it leads.

**Jumps.** A function is written once, with four bytes of distance in every jump. Then the jumps whose target lies at most 120 bytes away get the form with one byte (`compiler/x64/shrink.lych`): the code behind them moves up in place, the padding before loops is fitted again, and every offset that was noted moves along. Code only gets shorter that way, so the chosen jumps still reach. Writing the function a second time instead, as it was done before, costs 4% of all instructions of a build.

**Reachability.** After inlining, only functions that are still called, or used as a value, are emitted.

**Entry.** The process entry publishes the type table, keeps the initial `rsp` for the Linux library, aligns the stack and calls `__entry`.

## Globals, threads and machine code stubs

The standard library keeps its state in `global` variables: the heap pointers and free lists of the allocator, the live object count, the output buffer, the packing buffer of thread copies. Every thread has its own copy of all of them, so the allocator and the reference counts never need a lock or an atomic instruction.

**Layout.** The globals form one block of `8 * n` bytes, one word per `global` in declaration order. The block of the main thread is the start of the data section. `spawn` gives each new thread a zeroed block of the same size (`__gsize()`) in shared memory, and the new thread copies the few values it inherits (the type table, the test flag, the terminal flag, the Linux stack pointer of the process, the address of the process block) from its thread record.

**Access.** `LoadG` and `StoreG` reach the running thread's block through the thread's TLS, without a reserved register:

- Linux, for a program without C libraries: the FS base of each thread is its globals block, set with `arch_prctl(ARCH_SET_FS)`. A global is one instruction, `mov reg, fs:[8 * g]`.
- Windows: the `ArbitraryUserPointer` word of the thread environment block, `gs:[0x28]`, holds the block address. A global is two instructions, `mov r11, gs:[0x28]` then `mov reg, [r11 + 8 * g]`. The system loader uses that word while it maps a DLL and restores it afterwards; Lychee code never runs inside the loader.

`__setgb(block)` makes a block the globals of the running thread. The process entry calls it with the data section; `__thread_entry` calls it first thing in each new thread, before any global is read.

**Measured alternatives** (medians of 31 to 41 runs pinned to one performance core, interleaved, against the commit before this work with the same prelude):

| Scheme | numbers | trees | words |
|---|---|---|---|
| Before: globals at fixed addresses (`rip`-relative) | 172 ms | 57 ms | 123 ms |
| r15 reserved for the block, `[r15 + 8 * g]` | +7% | 0 | +5% |
| `gs:[TlsSlots]` through a data word holding the slot offset (3 instructions) | 0 | +4% | 0 |
| `gs:[0x28]` (2 instructions), the scheme kept | 0 | 0 | 0 |

Reserving a register cost one of the eight callee-saved registers: the hot map lookup and the main loop of `words` spilled a value more. The first slowdown measured for it on `numbers`, which reads no global in its loops, turned out to be code placement: inserting the base register changed the size of inlined code, which moved the loops. Functions and loop heads now start on 16-byte boundaries (multi-byte `nop` before a loop head, `int3` between functions); with that the numbers became stable, and `numbers` gained 5 to 8% over the old layout. The short jump decision allows 15 bytes of padding for each aligned label between a jump and its target.

**Machine code stubs.** A few primitives cannot be written in Lychee. They are declared in the prelude or the system layer with a placeholder body, and `stub_code` in `x64.rs` supplies their bytes; such a function is never inlined.

| Stub | Code |
|---|---|
| `__setgb(p)` | Linux: `arch_prctl(ARCH_SET_FS, p)`. Windows: `mov gs:[0x28], rcx` |
| `__gsize()` | size of the globals block |
| `__xchg(p, v)`, `__cas(p, old, new)`, `__xadd(p, v)` | `xchg`, `lock cmpxchg`, `lock xadd` on the word at `p`; return the old value |
| `__clone(flags, stack, tid, entry)` | Linux `clone`; the new thread calls `entry` with the record found on its new stack |
| `__exit_thread(stack, size)` | Linux: `munmap` of the thread's own stack, then `exit`, with no stack access in between |

`__callf(f, a)` is an IR-level intrinsic: a call through a function value whose error register becomes the result, used to run a fallible thread function.

**Threads.** A thread record in shared memory holds the function, the packed argument, the globals block and the inherited values. Windows starts it with `CreateThread` at `__thread_entry`, and `wait` uses `WaitForSingleObject`. Linux maps an 8 MB stack with a guard page and calls `clone` with `CLONE_VM | CLONE_FS | CLONE_FILES | CLONE_SIGHAND | CLONE_THREAD | CLONE_SYSVSEM | CLONE_PARENT_SETTID | CLONE_CHILD_CLEARTID`; the kernel clears the thread id in the record when the thread has ended and wakes the futex `wait` sleeps on. A thread that ends returns all the pages of its heap to the system.

**System threads are used again** (`std/prelude_berths.lych`). When a thread has ended, up to 16 system threads wait half a second for the next `spawn`, which hands its record over instead of asking the system. The heap goes and the block of globals is cleared in between. Both sides look at a word for some microseconds before they sleep, unless there is only one processor. An empty thread, `spawn` and `wait` together, went from 88 to 0.4 microseconds on Windows and from 85 to 1.1 on Linux under WSL; one that fills a list of 1000 numbers from about 117 to 20. This is off where a library of somebody else may keep something for a system thread (calls of DLLs or C libraries), in libraries, and with `profile` and `record`.

**Copies.** `spawn` and `send` pack a value into a byte buffer of the sending thread, guided by a type descriptor and a layout string with the type id of every struct and enum the value can contain (the checker writes the layouts without ids, as `EK::Layouts`, because instances of generic types and the environments of function literals are numbered only after the check; the code generator fills them in, and puts the place of each layout where another one names it, so that nothing is searched for while copying: `compiler/lower/layouts.lych`), then copy it into a message block of shared memory. The receiver builds new objects in its own heap from the message (`__unpack`) and frees the block. Channel cores, messages, thread records and globals blocks come from a small allocator with power-of-two classes under one lock (`__salloc`). A channel value is a counted object of its thread (type id 3, which moved the first struct id to 4) that points at the shared core; the core counts the channel objects of all threads with `lock xadd` and is freed with the last one. Locks and conditions are `SRWLOCK` and `CONDITION_VARIABLE` on Windows and futex words on Linux.

**Parallel loops.** `parallel for` becomes a function of a block of turns and a call of `__par_run` (`compiler/check/parallel.lych` shows the form, `std/prelude_parallel.lych` runs it).

- *No races.* `compiler/check/apart.lych` follows every value of a turn back to where it comes from, through all functions that it calls, and refuses a change of anything that came from outside. `__par_meets` looks at run time for the one thing that types do not show: the list written to is also read under another name. Library functions on raw memory stand in lists (`apart_says.lych`); `apart_facts.lych` works the same facts out of their bodies, and a test compares.
- *No counts.* Counts are not atomic, so a helper must not touch those of the thread that has the loop. `compiler/back/twins.lych` makes a second copy of each function that a helper can reach. Objects made there have bit 31 of their count set, and a retain or release there tests that bit first. Ordinary code is as before.
- *Results.* A helper writes numbers into the list itself. References it packs, claim by claim, and the thread of the loop builds them in its own heap (`std/prelude_handover.lych`); an object that was there before goes over as its address, and is the same object again. What a result replaces is freed after the last helper has left: a cache of the library in a helper may still refer to it, without a count.
- *Blocks* are claimed with `__xadd`. The helpers sleep on a condition of the pool and stay for the next loop. Before a helper leaves a loop it lets go of what the library keeps between calls, because that could hold objects of the other thread. It hashes texts with the secret of that thread, to find keys in its maps. After a runtime error it ends, with its heap.
- `__par_run` returns, or goes on with an error, only when no helper is in the loop.

**Static objects are shared.** String literals and enum variants without payload live in the data section and every thread uses them. Their counts change without atomic instructions and can drift, which is harmless: a static object has no block size, so `__free` never releases it and only starts its count again.

**Division.** A division or remainder by a variable now tests whether both operands fit in 32 bits without sign (`(a | b) >> 32 == 0`) and then uses the 32-bit unsigned divide, as LLVM does on x86-64. On the trial division benchmark this made Lychee as fast as Rust (1.28 s against 1.29 s on one thread, before 2.13 s).

## C libraries on Linux

A program for Linux makes its own threads and has the FS base for its globals. A C library cannot live with that: errno, the locks of `malloc` and all that a library keeps for a thread are found through the FS base, and glibc sets it up for the threads that it knows. So a program that reaches an `extern` function is built another way (`load.CLIB`), and only then: `commands.front` sees that it does, and loads it once more with `std/os_linux_clib.lych` and the few places of `load.target._with_c`. Every other program is the same file as before, byte for byte.

**Globals** are in the block that the loader makes for each thread (`PT_TLS`, the local exec model): `mov reg, fs:[8 * g - size]`, an instruction as long as before. `__setgb` copies a block there. Another register was the other choice: the GS base is free on Linux, but a thread that a library makes inherits its value, and would have written into the globals of the thread that started it. Now such a thread has a block of its own, full of zeros, by which a callback sees that it cannot run there (`__c_here`).

**Threads** come from `pthread_create`, detached, with a stack of 8 MB. The word by which `wait` sees the end of a thread is written by the thread itself, as its last act before it goes back into the C library. The threads of `__os_share` stay raw: they compute, call nothing, and share the block of the thread that waits for them.

**The loader.** A file names its loader (`PT_INTERP`), and glibc and musl have different ones, so that file would run on one of them. This one names none. The kernel starts it like a static program; `__clib_load` maps the first loader that is there, as the kernel would, and changes the list that the kernel left behind the environment: `AT_BASE`, `AT_ENTRY`, and `AT_PHDR` to a copy of the headers with a `PT_INTERP`, which glibc insists on. Then it jumps there, and the loader finds all as it is used to. Starting the loader as a program with this one as its argument is the known way, and was not taken: `/proc/self/exe`, and what `ps` shows, would be the loader.
`libc.so.6`, `libdl.so.2` and `libpthread.so.0` are the libraries that the file names: before 2.34 glibc had `dlopen` and `pthread_create` in the other two, and musl takes all three names for itself. The names of symbols carry no versions, for which glibc takes the oldest. `__libc_start_main` calls the program, since musl runs the constructors of the libraries in there.

**The functions of the program** are not in the tables of the file: `__clib_start` opens the libraries with `dlopen` and asks for each function with `dlsym`, before `main`. So the program says itself what is missing, and `dlsym` gives the newest version of a function.

**Calls** go through a piece of code for each C function (`x64/clib.lych`): Lychee functions keep the registers of the Windows convention, `rsi` and `rdi` among them, and hold floats in whole registers for a call; the piece moves the arguments, sets `al` for functions with `...` and keeps `rsi` and `rdi`. It costs a call and some moves, and nothing else of the compiler has to know a second convention. Windows uses it only for functions with floats. `sysv_way` is the other direction.

**The end** is `exit` of C, for files of C that are not written out and for destructors; after a fault it is the system call.

**Faults.** The handler for `SIGSEGV` is installed as always. For an address outside of the program's code, `__clib_fault` finds the file in `/proc/self/maps` and the call that led there on the stack. A stack that runs full inside a library ends the program, also under `attempt`: the library may hold a lock at that moment, and its frames cannot be left.

**On ARM64** (`arm64/clib.lych`) the globals stay where they are, at the address in `x28`: C keeps that register for its caller. But C may hold something else there when it calls the program or when a fault comes, so the thread-local block has one word with the address, and the ways in, among them the handler for faults, read it. It is 0 on a thread of a library. All else is as above, with the names of the loaders there and pages of the size that the kernel tells.

## Libraries (`build --lib`)

A library is the same code as a program with other ways in (`load.LIB`). `compiler/load/library.lych` lists the public functions of the file and writes a function `__lib_call(k, at)` in Lychee that turns words into values and back. For each export `compiler/x64/lib.lych` writes a piece of code that packs the arguments of C into words on its stack and calls `__lib_enter` (`std/os_lib.lych`); that one finds the state of the thread, runs `__lib_call` under a recover point and puts everything back. A callback comes in by the same way, so it runs on any thread.

**Globals on Windows** are found through `gs:[0x28]` as in a program. The host may be a program in Lychee that uses that word too, so each way in keeps the old value and puts it back, and a call out of the library gives the host its value for as long as it lasts.

**Globals on Linux** are at the GS base. The FS base is the C library's, and the model with fixed places behind it, which programs with C libraries use, needs room that glibc keeps scarce for libraries that come late; the general model costs a call for each access. Nobody uses the GS base in user space on x86-64 Linux, apart from Wine and other libraries of ours, and each way in saves and restores it: with `rdgsbase` and `wrgsbase` where the kernel allows it (5.9, `AT_HWCAP2`), else with `arch_prctl`. That a new thread inherits the value does no harm here, since every way in sets it.

**Globals on ARM64** are behind x28, which a function of C keeps: each way in sets it and puts back what was there.

**State of a thread** is made at its first call and kept under a key (`pthread_key_create`, `FlsAlloc`), whose destructor gives back heap, chunks and children at the end of the thread. `DllMain` does nothing: under the lock of the loader little is allowed. Since destructors point into the library, it cannot be unloaded (`DF_1_NODELETE`, `GetModuleHandleExW` with the flag to pin).

**Faults.** On Windows a vectored handler, on Linux one for `SIGSEGV` and `SIGBUS` with a stack of its own where the thread has none. Both look at the address of the code first: only a fault in the library's own code becomes an error, and only while the thread has the library's globals; all others go to who was there before. A stack that runs full inside a C function is therefore the host's matter. So that it seldom does, the piece of code for a call of C touches the stack some way down first, page after page, so that none that guards its end is passed over (four pages on Linux, one on Windows).

**ARM64** needs no place for the globals: x28 is a register that a function of C keeps, so a way in sets it and puts back what the host had there (`compiler/arm64/lib.lych`). In the handler for faults it still has the value of the place of the fault, which is how the library knows its own threads.

**A fork** of the host leaves the child with one thread. What `pthread_atfork` calls there (`__lib_child`) forgets the pool of `parallel for`, whose helpers are gone, and frees the lock of the process block.

**Lists of numbers** are lent (`__lib_lend`). A list is an object with the address of its elements, so for the time of a call that address is the caller's, and nothing is copied. Three things follow. The library holds a count of its own, so that the object cannot be freed with a foreign buffer. `__grow`, the only place that gives a buffer back while the list lives, asks `__lib_moves` first, which copies the elements to memory of ours; that line is only in libraries (`compiler/load/target.lych`). And `__lib_back` empties the list when the call ends, by an error too: a function literal that kept it finds no elements and not somebody's old memory. Loops over vectors compare addresses before they start, so two arguments may overlap; a `parallel for`, which knows only whether two lists are the same object, runs on one thread in a call with such arguments (`__par_in`). Structs are copied both ways; the texts of a result stand behind the structs in one block, which goes back at once.

**Results** come from `malloc`, or the heap of the process on Windows, not from the heap of the thread: the caller may free them on another thread, or after this one has ended. An error in a callback cannot unwind through the frames of C, so C gets 0, and the error waits for the end of the export.

## Parts of the runtime (`compiler/back/parts.lych`)

Every program starts with the whole runtime in reach: a handler for faults that prints a trace needs texts, texts need the heap, the heap needs locks. What nothing reaches is left out (`back.reached`), so a part goes when the last reference to it goes. There is no option for it: the passes run for every program, and `LYCHEE_OPT=parts` turns them off to compare. `lychee map FILE`, also with `--target wasm`, prints what is left, with its size and the calls that first lead there.

- **Texts at the end** (`back.texts`). When every call that prints is one of a chain of constants after which the program ends, the texts of a chain are joined and written by one call of `__os_say`: the same single write that the buffer would have made at the end, through the same loop for interrupted and partial writes. Nothing but releases may stand between the chain and the end. A program that prints anywhere else keeps the buffer. The bytes are a static of the kind `lower.LS_BYTES`, without the header of an object; for a console of Windows there is the same text in UTF-16.
- **Globals** (`back.globals`). A global that no kept function sets to anything but 0 is read as 0, and one that nobody reads is not written. So `flush` disappears where nothing prints into the buffer, the end of process groups where nothing starts a program, and the way back to a recover point where there is none. A write that only runs when a global is set already does not count (`_sets`): the search begins with none of them set, follows from the entry the code that runs then, and begins again with each global that it finds set, until there is no more. That is how a program without threads loses what `std/db` does for several of them, which stands behind `__threads` (set by `spawn` and in every new thread), and one without parallel requests what stands behind `__fx`.
- **Channels and counts** (`back.unmade`). `__free` lets go of a channel only where something makes one. That is asked of the program before inlining (`cx.live`), because what makes an object is often expanded in place: until 0.37 the pass looked for the call in the finished code, found none, and no channel was ever freed. A pass that takes something out must never conclude that a thing is missing from the absence of a call by name. The count of live objects is kept only where something asks for it.
- **Fields** (`compiler/lower/fields.lych`). A field that no struct literal and no assignment in the functions the program can reach gives another value than `""`, 0, false or none is read as that value. Copying the same field from another object does not count. So a server that never names `Response.file` has no code for sending files, and a query without `join` none for joins. A struct is left alone when the library takes its address with `__addr` (`__id` gives the same number only to tell one object from another, and does not count), when it is cast, given to a function of the system, or the environment of a function literal. The compiler that this builds has to build itself again byte for byte, which is the first test of it; `tests/unset_fields.lych` is the second. `LYCHEE_OPT=fields` leaves the reads in and stops the program when such a field has a value; `tests/tools/unset_fields.py` runs the suites, their single tests and the examples that way.
- **Places of checks.** On Windows and Linux a check passes no text `file:line` to `__trap`, which finds the place in the table for stack traces by the address it was called from (`__trap_place`). All checks of a function with one message share the code that loads it, so one more check costs a call of 5 bytes out of line and 3 or 4 bytes of table.
- **The end** (`back.bp_ends`, `back.bp_entry`). Nothing follows a call that ends the program, and what only the entry calls stands in the entry.
- **The handler for faults** (`back.bp_guard`). It is left out only when nothing in the program can fault. The proof looks at the finished form of every function that the entry can reach, and all of this must hold:
  - only these instructions occur: copies, arithmetic without checks and without division, globals, jumps, returns, calls by name, the address of bytes that only the system reads, and accesses to such bytes at a constant place inside them;
  - no function calls itself, directly or in a circle, and no function is called through a value;
  - the functions of the system it calls are the few of `_faults`, on Linux the calls `write` and `exit_group`; no function of a DLL that the program declares;
  - its frames, counted as if every register needed a place and 256 bytes more for each call, take at most 4096 bytes together.

  Anything else keeps the handler, also what is harmless but not listed: an index, a checked `+`, a division, an object on the heap. A signal SIGSEGV that another program sends then ends such a program as the system does it, without a report. On a chip the same proof leaves out the report of exceptions, and the processor stops if one comes all the same.

Tables follow the functions that read them: the table of types is written when `__free` is there, the one for traces when `__trace` is, and the block of globals is set up when a function uses a global. `tests/tools/small_programs.py` compares programs with and without all this: at the border of the proof, in every way that output can fail, and random ones.

**The files.** Zeros are not in the file: globals are memory behind the data. A program with data that changes (texts as objects) has three segments or sections: code, constants that can only be read (the bytes of texts, lists of numbers, the tables, on Windows also the imports), and data. The data has the headers of the objects, whose counts are written, with the length and the address of what they hold, and lists of texts, whose elements are addresses that the start corrects. Code that needs the elements of a known list asks for them by `lower.LS_ITEMS` and does not take them to stand behind the header. A stray write into a constant, by a DLL or by a fault of the library, is reported as a fault. A program without such data has its constants behind the code, in the part that can be read and run and never written. For Linux that is one segment and the mark that the stack holds no code. For Windows it is one section, `.text`, with the import tables in it, as Microsoft's linker makes with `/MERGE:.rdata=.text`: the system writes the addresses of the imports before the program starts and takes the right to write away again. 512 bytes of headers and one block of 512 are the least that a file with these alignments can have. The manifest, which asks for UTF-8 in the functions that take text, is there when a program calls one. The block of relocations always is: without one Windows would not move the image to a random address.

## The profiler

`lychee profile` (`compiler/commands/profile*.lych`) builds the program with `lower.Cx.lines`: each instruction of the intermediate form then carries the line it was made for (`ir.Inst.at`), inlining keeps the calls around it, and the generator notes at which byte another line starts. The machine code is the same. A pass that makes a new instruction may leave `at` 0; the code then counts for the line before it. A sample is the place in the code and the words of the stack that point into the code; the frames that the compiler still has in memory say which of them are return addresses. On Linux the samples come from `perf_event_open`, else from `std/profile.lych` inside the program, which the loader adds with the modes `PROFILE` and `OBJECTS` only. `tests/tools/profile_check.lych` runs it on programs whose answer is known.

## WebAssembly

Only the compiler in Lychee has this target ([docs/WASM.md](WASM.md) is the user's side). It takes the optimized form and ends the same way as the others, with the bytes of a file:

| File | Contents |
|---|---|
| `compiler/wasm/wasm.lych` | which functions are kept, the type of each register and function, the sections of the module |
| `compiler/wasm/cfg.lych` | jumps to blocks and loops |
| `compiler/wasm/loops.lych` | long loops as functions |
| `compiler/wasm/waits.lych` | functions that may wait save themselves and return to JavaScript |
| `compiler/wasm/func.lych`, `wasm/inst.lych`, `wasm/emit.lych` | the code of one function: its blocks, instructions with effects, values |
| `compiler/wasm/code.lych` | what they share: shapes of functions, encoding of numbers, static data |
| `std/os_wasm.lych`, `std/os_wasm_files.lych`, `std/os_wasm_threads.lych`, `std/os_wasm.js`, `std/os_wasm_threads.js` | the system layer over WASI, and the loader |

**Jumps.** WebAssembly has no jump, only branches out of a `block` or to the start of a `loop`. The method is Ramsey's ("Beyond Relooper", ICFP 2022): walk the dominator tree; a block with one way in stands where the jump to it is, one with several ways in comes after a `block` that the jumps leave, and the target of a backward jump starts a `loop`. It was chosen over the older Relooper because it needs one pass, copies nothing and gives every reducible graph back without a variable that says where to go; Lychee source only makes reducible graphs. A block that leaves a loop is placed after the loop instead of inside, so that loops in a row do not nest. In a graph from elsewhere, each loop with several entries gets one block in front that tests a new register, and only the jumps into that loop go through it.

**Values.** A register is a local, `f64` when it and its copies are used more by float operations (weighted by loop depth), else `i64`. A value read once, later in the same block, is computed where it is read and never gets a local, unless something in between changes what it depends on. Addresses are cut to 32 bits in the memory instruction. A constant offset goes into the instruction only from 0 to 4096, and static data starts at 4096, so that an index below zero that the constant makes up for cannot wrap.

**Calls.** A fallible function returns two results. The type of a call through a value must match exactly, so every function that is used as a value takes only `i64`, takes the function value as a last parameter even if it ignores it, and returns value and error. There are no tail calls: the IR has none, and a trace shows every frame. `__guard` and `__unwind` are `try` and `throw`.

**Checks.** There is no overflow flag. With a constant, or a second operand known not to be negative (`wasm.signs`, from the ranges of `opt/opt.lych`), a sum needs one comparison; else the signs of operands and result are combined. A product is safe when both factors are from 0 to 2^31 - 1, or lies between two constants; else `__wasm_mulo` looks at the high half. The code of each trap stands once at the end of the function and checks branch to it. Division by a constant stays a division, which engines turn into a multiplication themselves.

**Loops of `main`.** V8 replaces the quick code of a function by the optimized one only at the next call, so a program that spends its life in one loop of `main` would stay with the quick code. The outermost loops of functions that run once become functions that return after 1, 2, 4... turns and are called again, and so do loops with a loop inside in other functions, from 8 turns. `LYCHEE_OPT=outline` turns it off; `numbers.lych` then takes 395 ms instead of 271.

**Traces.** A program cannot read its stack. The compiler writes the offset, file and line of every call to the custom section `lychee`, and the loader puts them together with the stack of a JavaScript `Error`. A call inside an inlined copy also names the copy, so the trace shows the calls that inlining took away. This costs nothing while the program runs.

## RISC-V for chips

`--target esp32c3`, also only in the compiler in Lychee; [docs/EMBEDDED.md](EMBEDDED.md) has the user's side, the memory and the reasons. The optimized form has values of 64 bits and the chip registers of 32, so there is one more form between the two:

| File | Contents |
|---|---|
| `compiler/riscv/riscv.lych` | which functions are kept, constants and globals, the image |
| `compiler/riscv/range.lych` | the range of every register, parameter, result and global, through the whole program |
| `compiler/riscv/lir.lych` | the second form: a flat list of RISC-V instructions on values of 32 bits |
| `compiler/riscv/select.lych`, `riscv/arith.lych` | from the first form to the second |
| `compiler/riscv/flow.lych`, `riscv/alloc.lych` | what is needed later, copies and unused instructions, linear scan |
| `compiler/riscv/emit.lych`, `riscv/enc.lych`, `riscv/stubs.lych` | frames, moves around calls, the size of jumps; encoding, 2 bytes where possible; the start, exceptions and short helpers |
| `compiler/riscv/trace.lych`, `riscv/elf.lych` | the table for traces, the ELF file |
| `compiler/chip_sim/riscv_decode.lych`, `chip_sim/riscv.lych` | the simulator, which shares nothing with the encoder |
| `std/os_chip*.lych` | the system layer: serial port and time, heap, traps, division, floats |

**Halves.** Register `v` becomes the values `32 + 2v` and `33 + 2v`. When its range is from 0 to 2^32 - 1 the upper half is `x0`, and when it is from -2^31 to 2^31 - 1 it is the sign of the lower one, made where somebody asks for it. Parameters and results that always fit travel in one register. The ranges must hold whatever the order of the calls, so the analysis starts from no value at all and only grows; a range that keeps growing goes to the next of a few sizes. Functions that are values, or that machine code calls, take any 64-bit numbers.

**Checks.** The carry of a sum is `sltu`. When the sign of the second operand is known, one comparison of the upper halves shows an overflow (what should have grown is smaller); else the three signs do. `add`, `sub` and products of numbers that cannot leave 64 bits have none.

**Counts of references and traps** are calls of three short functions with `jal t0`, so that `ra` stays and a function without other calls needs no frame. The object is in `t6`. After the call for a trap come the number of the message and the place, which the trap reads as data.

**Traces.** Each frame has its size in the table, and the return address at its top; the start of each function makes the frame first of all, so the walk is right at any instruction where a load can fail.

**Finding an error.** `lychee code` prints the second form with the registers. `tests/tools/chip.py FILE` compares a file with native, and the fuzzers with `--against chip` keep the program that differs in `target/`.

## Xtensa for the ESP32-S3

`--target esp32s3` shares everything with RISC-V up to the second form: the ranges, the choice of instructions, the passes on them, the allocator (with other registers, `riscv.Bank`), the table for traces and the system layer. What differs:

| File | Contents |
|---|---|
| `compiler/xtensa/xtensa.lych` | the layout of code and constants, the image for flash or RAM, what the board needs at the start |
| `compiler/xtensa/legal.lych` | rewrites the second form for Xtensa |
| `compiler/xtensa/emit.lych`, `xtensa/enc.lych`, `xtensa/stubs.lych` | frames, moves, jumps; encoding in 3 or 2 bytes; the start, exceptions and short helpers |
| `compiler/xtensa/image.lych` | the file format of the boot code |
| `compiler/chip_sim/xtensa_decode.lych`, `chip_sim/xtensa.lych` | the simulator |
| `std/os_chip_s3.lych` | the serial ports, pins and exceptions; `os_chip_c3.lych` has those of the other chip |

**The second form for Xtensa.** There is no register that is always 0, no comparison that gives 0 or 1, and few instructions take a constant. So a carry becomes a branch over an addition (`riscv.XT_CARRY`), comparisons with one of sixteen constants become branches of their own, masks of low bits become `extui`, a shift by 1 to 3 before a sum becomes `addx`, and shifts of a pair use `src`, which takes 32 bits out of 64.

**Calls** are the plain ones (`call0`) and not the windowed ones, which slide over 64 registers. The windowed kind saves stores in shallow calls, but it needs handlers that spill the window, the walk for a trace has to flush it, and leaving through several calls at once (`__unwind`) has to repair it. The plain kind keeps the walk and the allocator of RISC-V. What it costs shows in few registers: 2 to 7 for arguments and results, 10 and 11 between calls, 12 to 15 across them, 8 and 9 as scratch, and a0 as one more between calls in functions that save it anyway. The windowed kind comes back when the libraries for the radio are to be linked.

**Constants** of more than 12 bits stand in a table before the code, because `l32r` reaches backwards only, 256 KB. All functions share one table until the code is longer than 200 KB, then the next group gets its own.

**Traps** are the instruction `syscall` and the message and place behind it: an exception changes no register, so a function that calls nothing needs no frame for its traps. The exception table wants code at fixed distances from a multiple of 1,024; the layout puts it between two functions where such an address comes along.

## ARM64

`--target linux-arm64`: [docs/ARM64.md](ARM64.md) has the registers, the frames, the system calls and the order of memory. `back/regalloc.lych` takes a description of the processor (`back.Machine`), and `arm64/arm64.lych` fills the same structures as `x64/x64.lych` (`native.Gen`, `native.Asm`), so static data, type table and trace table are the same code.

## Adding a target

What the compiler knows about a system, apart from its code generator, is one entry of `load.of` in [compiler/load/target.lych](../compiler/load/target.lych): its name for `--target`, the files of its system layer, the file that `std/tls` stands for, and what it lacks. A new target supplies:

1. **An entry in `load.of`** and a bit for it in the modes of `load/load.lych` (`load.WASM`).
2. **A system layer** `std/os_<name>.lych`, also in `compiler/load/std_files.lych`, with every `__os_` function that `std/os_linux.lych` defines, with the same signatures. What the system does not have gets a body that does nothing and a line in `lacks`: the functions, what they are for, and the `fix:`. `lower.missing` then reports each place in the user's files from which the library reaches one. Memory starts with `__os_pages`, output with `__os_write`, the end with `__os_exit`; a system without files can begin with these. `__os_reserve` may give 0: then large lists grow by moving, and nobody calls `__os_commit`, `__os_drop` and `__os_huge`. Where it does not, the sizes it gets are multiples of 64 KB, which is right for pages of 4, 16 and 64 KB.
3. **A code generator** from the optimized functions of a `back.Prog` to bytes: `x64.generate` or `arm64.generate` with `back.allocate_for` for a machine with registers, or `wasm.generate`. `compiler/interp/interp.lych` says in the fewest lines what each instruction means. What it needs of the program around them: the type table (`lower.type_table`), the static objects (`native.static_at` has the layout), the globals, `__types` set before `__entry`, and the position of each call for the trace.
4. **The primitives**: `__setgb __gsize __xchg __cas __xadd __pause __guard __unwind __sp __pc __code_start __trace_table __stop_word`, and `__trace` if the stack is not laid out as on x86-64. They can be machine code (`back.is_stub`) or Lychee: a function of the layer with the prefix of the target (`__wasm_NAME`, `__chip_NAME`) takes the place of `__NAME` or `NAME` of the prelude. What the generator calls by itself goes into `tree.lw_roots`, else its body is never read.
5. **Instructions the machine lacks** as functions of the layer (`back.Prog.helpers`), and passes it is better off without (`opt.Opts`).
6. **A file format**, like `native/pe.lych`, `native/elf.lych` and the end of `wasm/wasm.lych`.
7. **A line in `commands.compile`**, and tests: `tests/tools/wasm.py` compares any program with the native one, and the random programs of `fuzz_loops.lych`, `fuzz_floats.lych` and `fuzz_refs.lych` found most of the errors planted in the two generators that exist besides x86-64.

## Debugging

Four commands print the forms of a program, for work on the compiler:

| Command | What it prints |
|---|---|
| `lychee ir file.lych` | the IR of every function after lowering |
| `lychee opt file.lych` | after the passes |
| `lychee homes file.lych` | the same with the home of every register |
| `lychee code file.lych` | the same with the machine code in hexadecimal |

With `--test` after the command it is the program that runs the test blocks. `LYCHEE_EXE=file` makes `run` and `test` write the program to that file instead of running it.

```
$ lychee ir docs/bench/numbers.lych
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

`LYCHEE_OPT` turns passes off. `LYCHEE_OPT=0` turns all of them off, which leaves lowering, allocation and emission. Otherwise it is a list of names separated by commas: `consts`, `copies`, `dce`, `rc`, `inline`, `strength`, `addr`, `peep`, `early`, `ranges`, `reuse`, `guards`, `select`, `thread`, `sums`, `vectors`, `bytes`, `strides`, `unroll`, `turns`, `walks`, `states`, `floats`, `proof`, the comparison of loops that got vectors ([below](#loops-with-vectors)), and `threads`, which makes these comparisons one after the other; `avx` lets vectors use only the instructions that every x86-64 processor has. When a program misbehaves, `LYCHEE_OPT=0` tells whether a pass is involved, and turning them off one at a time finds which.

`LYCHEE_TIME=1` prints the time of each step of a build.

`LYCHEE_OVF=0` builds without overflow checks, to measure what they cost. `LYCHEE_OVF=log` builds a program that prints `overflow at file:line` at each overflow and goes on with the wrapped result: the way the places in the standard library that relied on wrapping were found.

`compiler/opt_tests.lych`, `opt_ranges_tests.lych`, `opt_vec_tests.lych`, `opt_loops_tests.lych` and `ir_tests.lych` test the passes and the allocator: the reciprocal multipliers are compared with real division on several thousand values, and each pass has a small function it must rewrite in a given way.

Memory errors show up as crashes or as a `leaked: N objects` line in `lychee test`. `tests/memory.lych`, `tests/lists.lych` and `tests/functions.lych` check that memory is freed.

## Measurements

One laptop, Windows 11. Run times are the median of 9 to 11 runs of the executable built with `lychee build`, with the process pinned to one performance core, because unpinned runs on this machine move between fast and slow cores and vary by a factor of two. "Before" is the tree-walking generator at the commit before this work.

| Program | Before | IR and allocator, passes off | All passes |
|---|---|---|---|
| `docs/bench/numbers.lych` | 0.279 s | 0.221 s | 0.166 s |
| `docs/bench/trees.lych` | 0.078 s | 0.056 s | 0.055 s |
| `docs/bench/words.lych` | 0.194 s | 0.142 s | 0.123 s |

Taken apart, `fib(38)` alone went from 0.200 s to 0.110 s, and the two list loops of `numbers.lych` from 0.082 s to 0.062 s. The summing loop is four instructions per element and is now limited by reading 800 MB of memory.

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

Most of the gain comes from the allocator and the leaner calling sequence (no frame pointer, no stack traffic for temporaries, release paths out of line). On `numbers.lych` the rest is the one-level expansion of `fib` into itself and the reciprocal multiplication for `% 1000`. The three programs have few field chains, so the removal of count pairs does not show in them.

After lists became objects with a separate address for their elements (medians of 15 pinned runs with `docs/bench/measure.py`, same machine, both compilers measured in the same session):

| Program | One block per list | Stable list object |
|---|---|---|
| `docs/bench/numbers.lych` | 0.166 s | 0.171 s |
| `docs/bench/trees.lych` | 0.059 s | 0.055 s |
| `docs/bench/words.lych` | 0.127 s | 0.124 s |

The summing loop of `numbers.lych` keeps the address of the elements in a register and no longer reads the length on each iteration; its filling loop (`xs[i] = ...` in a range loop) pays one more load per element. `words.lych` allocates one block per string as before, compares map keys through raw addresses, and no longer counts a reference up and down for each `append`.

Executable sizes:

| Program | Before | After |
|---|---|---|
| `examples/hello.lych` | 8,704 bytes | 4,608 bytes |
| `examples/site.lych` | 46,080 bytes | 24,576 bytes |

Compile time, measured inside the compiler with `LYCHEE_TIME=1`, best of 25 runs:

| Program | Checker | Old generator | New back end |
|---|---|---|---|
| `examples/site.lych` | 0.9 ms | 0.3 ms | 2.1 ms |
| `examples/api.lych` | 1.2 ms | 0.5 ms | 3.3 ms |

The back end is about seven times slower than the generator it replaced, and a whole compilation about 2.4 times slower when only the work inside the compiler is counted. Of the 2.1 ms for `site.lych`, lowering takes 0.5 ms, the passes 0.85 ms, allocation 0.25 ms and the two emissions 0.5 ms. Seen from the command line, where starting the process and writing the file cost several milliseconds, `lychee check` plus `lychee build` took the same time before and after within the noise.

**References that need no count.** The compiler written in Lychee is the largest program to count in: 4,475 count-up and 8,443 count-down instructions before, 1,203 and 4,030 after, and 1,155,584 bytes instead of 1,365,504. Without the moves the ups are 1,700, without the borrowed locals 2,066, without the question per block and per call 2,450, so each part does something the others do not.

Time, as the median over 101 pairs of runs of the ratio new / old, in alternating order on a machine busy with other work (with the quartiles, which show the noise):

| Program | New / old | Quartiles |
|---|---|---|
| `docs/bench/objects.lych` (reads lists and trees of objects) | 0.75 | 0.72 to 0.80 |
| `docs/bench/trees.lych` | 0.92 | 0.82 to 1.02 |
| `docs/bench/pipeline.lych` | 0.99 | 0.95 to 1.03 |
| `docs/bench/words.lych` | 1.01 | 0.95 to 1.08 |

`pipeline` has one count left in its loops, the one `filter` needs because the element is then in two lists, and at that point still took 1.3 to 1.4 times as long as Rust. The next section is about the rest.

**Where `pipeline` loses to Rust.** The same Rust program with every struct in an `Rc`, which is what a Lychee struct is, takes 252 ms where plain Rust takes 73 and Lychee took 96. So layout decides, and objects one by one are already cheaper here than there. By stage, in milliseconds (Lychee before, Rust): build 30 and 16, filter 10 and 12, map 6 and 2, sort 25 and 31, best 9 and 1.3. What was tried:

| Change | Effect on `pipeline` |
|---|---|
| Orders of two fields instead of three, which puts them in 32-byte blocks | 10% less time |
| Three lists of ints in place of the objects, the most that storing structs inside lists could give while building | build 22 instead of 30 ms |
| Prefetching the objects ahead of a loop, in a Rust model of `best` | nothing steady; loops over 1,000 elements take 70% longer |
| Header of one word, with `__new32` and `__new48` | 13% less time |

The last one was kept. It needs nothing from the program and helps the others too. New / old time, median of 41 pairs in alternating order (quartiles): `pipeline` 0.87 (0.84 to 0.90), `trees` 0.92 (0.86 to 0.96), `words` 0.91 (0.85 to 0.93), `objects` 0.99 (0.97 to 1.03). Rust now takes 0.88 (0.82 to 0.93) of the time of `pipeline`, before 0.78.

### Where Linux and short texts lost time

Measured on the same desktop, Linux as WSL 2, each process on one core, taking turns with Rust and C. Medians of 9 to 21 runs, in milliseconds; the machine had other work, so compare within a row.

| Program | System | Before | After | Rust | C (gcc) |
|---|---|---|---|---|---|
| `pipeline` | Linux | 131 | 86 | 99 | |
| `pipeline` | Windows | 77 | 76 | 71 | |
| `words` | Linux | 128 (best 89) | 67 (best 51) | 84 (best 77) | 50 (best 42) |
| `words` | Windows | 97 | 57 | 192 | |
| primes, 1 thread | Linux | 1,288 | 1,245 | 1,217 | |
| primes, 12 threads | Linux | 297 | 249 | 234 | |
| primes, 12 threads | Windows | 244 | 235 | 226 | |

**Page faults.** The first use of a page of 4 KB makes the kernel provide it, at about 2 microseconds under WSL. `pipeline` had 35,458 faults and spent 68 of its 131 ms in the kernel, where Rust had 22,653. For 128 MB, touching ordinary pages took 55 to 62 ms, asking for them in advance (`MAP_POPULATE`) 43 to 50, and huge pages of 2 MB 12. So the heap asks for huge pages from 4 MB on: 976 faults, 24 ms in the kernel, and 151 MB of memory at the peak instead of 138. `hello` and `trees` have the same faults and memory as before. On Windows huge pages need a privilege that programs do not have.

**Primes.** The slices, the threads and the channel cost nothing that can be measured: each thread sends one message, and the ratio to Rust with 12 threads was close to that with one. The loop did more work per turn, which shows most when two threads share a core. It jumped over the 64-bit form of the divide, which is now out of line, and tested the divisor for 0 and for -1. `ranges` removes those tests, and any comparison with a constant, when the range of the value settles them: `d` starts at 3 and only grows. What is left is the overflow checks of `d * d` and `d += 2`.

**Short texts.** The parts of `words` on Linux, in milliseconds (before pieces were read through aligned words, which costs 4% on Windows):

| Part | Before | After |
|---|---|---|
| put the line together | 16 | 12 |
| `split`: find the spaces, make the pieces | 8 + 18 | 7 + 12 |
| look the word up | 10 | 7 |
| store the new count | 23 | 5 |
| `upper` | 20 | 11 |

- The last 1 to 7 bytes of a text went one by one in the hash, the comparison, the copy and `upper`. Words of 2 to 7 letters end such a loop at a place the processor cannot guess. They are now one word, read whole and masked (`__tail`, `__tail_up`): a text and its room start and end at a multiple of 8. [PLAYGROUND.md](PLAYGROUND.md#checking-memory) has how the checking mode holds both to what they were asked for.
- `m[k] = (m[k] or 0) + 1` and `m[k] += x` find the key once (`map_update` in `lower.rs`), when `m` and `k` are locals, the value is not counted and the rest is arithmetic, which cannot touch the map.
- Texts of up to 31 bytes are made by `__text`, which knows their block.

**After 0.17** the same program came level with the one of gcc. What was changed, each measured in processor cycles against the library before it:

- **A text is not cleared before it is written** (`__text`): only the word with its end is. In the checking mode a new text holds 0xDD until it is written, so a byte that somebody forgets shows.
- **`"${a} ${b} ${i}"` is one call**, `__cat3` or `__cat7` of the prelude, which gets the texts and the ints as they are (`check.te_concat` in `compiler/check/values.lych`). It adds up the lengths, makes the text once and stores the parts from the last to the first, a short one as the word that ends where the part does. There is no text for each int and none in between. A longer chain goes in steps of seven parts.
- **`xs = filter(xs, f)` keeps the list** (`compiler/check/sift.lych`, `__filter_own` in the prelude) when nothing else holds it, for a local and for a field: the assignment would free it anyway. All answers of `f` are there, as bits, before an element moves, so `f` may read the list or stop halfway. It must change nothing, which is found out as for the turns of a `parallel for`; otherwise, and whenever somebody else holds the list, there is a new one. A tree of 22,000 nodes, filtered at each, took 0.6 of the time. `tests/tools/fuzz_filter.lych` compares the two.
- **`s[a..b] == t` and `contains(xs, s[a..b])` make no text of the slice** (`compiler/check/slices.lych`, `__slice_is` and `__slice_in` in the prelude): after the check of the bounds the bytes are compared where they are. An `assert` keeps the text, since its message shows it, and so does a comparison of two slices, in which `sort` looks for a key.
- **`for k, v in m` goes over the map itself** (`compiler/lower/walk.lych`, `__map_walk` in the prelude) where nothing that the body can reach takes an entry out of a map: new entries come behind those that were there, so the loop holds the map and reads key and value of entry `i`, with the address of the arrays anew in each turn. `v` is the value of now, as `m[k]` would be. When the body may take entries out, or calls a function value, the loop goes over a copy of the keys and searches each value. `LYCHEE_OPT=walks` always does that, and `tests/tools/fuzz_walks.lych` compares the two.
- **`out += x` on a text writes behind it** (`compiler/lower/onto.lych`, `__onto` in the prelude), and `out = out + a + b`, `out = "${out}..."` and `return out + x` for such a local do the same, with all parts in one call. The statement drops the old text, so its reference goes to `__onto`; for a field, an element or a key that of the place goes too. When the count then says that nobody else has the text, the parts go into the room of its block; else it is copied and whoever has the old one keeps it as it was. The room is what the size classes leave behind every text, so a text that grew takes no more memory than one that was made in one go: its block doubles on a computer, grows by a quarter above 1 KB on a chip, and beyond 512 KB it gets pages behind it (half more when it has to move). In `out = show(node, out)` the function would always find a second reference, that of the caller: when it makes the parameter longer, or hands it to a function that does, it takes the reference over (`lower.take`). Not for functions used as values or exported, nor at a call that can fail or that reads the variable twice; those copy once per call. `LYCHEE_OPT=onto` turns it off; `tests/tools/fuzz_longer.lych` compares the two. One text of up to 7 bytes, and `chr(b)`, go in as one word (`__onto1`, `__onto_chr`), which takes 2 to 6 ns. `__onto` asks for stack before it changes anything (`__os_stack`), since a stack that ended in the middle would leave wrong bytes to a program that catches it.
- **A part of a text of up to 7 bytes** is one load, one shift and one store (`__part`), and `split` at one byte finds all the separators of a word at once.
- **Maps.** A place of the table holds the number of the entry in its lower half and the upper half of the hash in its upper half. A key is looked at only when that half agrees, a table grows and closes gaps without the keys, and a key of up to 7 bytes is hashed and compared as one word. Int keys are multiplied by an odd number that differs from run to run, and the highest bits of the product give the place; the number is chosen so that keys that follow each other spread evenly, and a map that finds a key more than 200 places from its own takes another one.
- **Maps with structs as keys.** Any key but an int or a text is taken apart into words, and the map holds the words of all keys one after the other, no objects. `compiler/check/key_types.lych` writes the search anew for each form of a key (`__map_at_ii` for two numbers, `__map_at_is` for a number and a text), so it compares registers. `compiler/check/keyed.lych` runs over the checked program: it hands the fields of `m[Cell{x: a, y: b}]` to the search instead of making the struct, takes a variable apart that is only a key and its fields, and turns `m[k] += v` into one search and a store. The hash multiplies each half of a word by a random number of its own and adds the products; for any two keys that somebody chooses, the chance that the upper halves of the sums agree is 1 in 2^32. A text in a key goes in by its hash as a text, and that promise ends there. What works for all forms is in `std/prelude_keys.lych`; without such a map `__keyed()` is false, and nothing of it is in the program.
- **`__free`** gives a text in a block of 64 bytes back without a further call, and frees the parts of structs by turns of a loop instead of calls inside calls (`__free_parts`): dropping a chain of a million structs ended the program with a stack overflow. Links that are lists still recurse.
- **Blocks and copies of up to 256 bytes** are cleared and copied word by word; starting `rep stosb` or `rep movsb` costs about as much as 30 words. Lists of words that grow are not cleared at all.
- **Sorting texts** (`sort_strs`, and `sort_by` with a key that is a text) goes by words of eight bytes, highest byte first, with the radix sort of ints; only texts with the same word are looked at again, from the next one on.
- **Searching** compares the first and the last byte of what is looked for at eight places at a time, and on x86-64 at sixteen with SSE2 (`__pair_run`), as `upper` and `lower` take sixteen bytes at a time from 32 on (`__case_run`). Both are machine code from `tools/gen_stubs.py`, with a body in Lychee for the other processors and for the checking mode.

**Pieces of texts.** A piece needs an object of its own, for its length and its address, so sharing the bytes of a word would save one load and one store, and the word would keep its whole file in memory. What was done instead:

- `for w in split(s, sep)` and `for l in lines(s)` make no list (`compiler/check/pieces.lych`): each piece is made in its turn and freed after it, so the same warm block serves them all. `len(split(s, sep))` counts, and `split(s, sep)[i]` makes one piece. The words of 400 files took 185 ms with `parallel for` and take 80 (Rust 88): twelve threads that each filled 2.5 MB per file had waited for the memory.
- A text of up to 7 bytes has its bytes in the word for the room, which texts do not use, and takes 32 bytes in place of 64 (`__text7`). 2.4 million words that are kept took 170 MB and take 96.
- `rest = rest[n..]` in a program: the end of a text shares its bytes when it has 256 or more and is at least half of what it keeps alive (`__subtext`). It ends with the zero byte of the other one. The word for the room is below 0 then and has the address of the text that is kept. Taking 900 KB apart line by line took 480 ms and takes 9. In `std/` a slice is always a copy, because a text there may be a buffer that still changes.

### Ordinary loops

`docs/bench/loops.lych` has fourteen loops as people write them, next to the same in C and Rust; `python docs/bench/loops.py` runs them in turns. Nanoseconds per step on Linux, lists of 4,000 numbers that fit in the first cache, one core. "Rust, checked" stops at an overflow as Lychee does (`-C overflow-checks=on`):

| Loop | 0.13 | Now | gcc -O2 | Rust | Rust, checked | What the others do that is not done here |
|---|---|---|---|---|---|---|
| sum of a list, two forms | 0.21 | 0.06 | 0.26 | 0.06 | 0.23 | |
| smallest and largest | 0.64 | 0.13 | 0.45 | 0.29 | 0.29 | |
| count above a limit | 0.43 | 0.05 | 0.46 | 0.23 | 0.50 | |
| sieve | 1.88 | 1.41 | 1.27 | 1.56 | 1.82 | |
| matrix product, `xs[i * n + j]` | 1.03 | 0.30 | 0.35 | 0.54 | 0.90 | no checks of the product and the sum of the numbers themselves, which nothing proves |
| binary search | 36 | 25 | 30 | 25 | 25 | |
| words of a text | 0.61 | 0.02 | 0.34 | 0.44 | 0.53 | |
| sum of a grid, `g[i][j]` | 0.51 | 0.17 | 0.30 | 0.08 | 0.29 | Rust: no call for each row |
| mean of four neighbors in a grid | 2.15 | 0.51 | 0.68 | 1.48 | 1.39 | |
| product of two lists of float | 0.64 | 0.67 | 0.67 | 0.68 | 0.68 | |
| `a[i] = a[i] + b[i]` | 0.61 | 0.38 | 0.41 | 0.28 | 0.58 | no check of the sum |
| running sum into a list | 0.43 | 0.24 | 0.28 | 0.33 | 0.35 | |
| insertion sort | 0.46 | 0.32 | 0.36 | 0.50 | 0.29 | |

Differences below 10% are the place of the code in memory. A loop of 33 to 64 bytes that lies across two lines of the cache took a quarter longer than within one (`words of a text`: 0.85 and 0.67), so such loops are laid into one line (`compiler/x64/shrink.lych`). One of 65 to 192 bytes with no loop inside starts with a line, outside of the runtime, where it would cost every program bytes: the product of matrices, 138 bytes long, took 0.42 or 0.30 ns for each step by where it came to lie. Others start at a multiple of 32 bytes.

**Tried before anything was built.** Without any bounds check, `matmul` takes 0.81 and `blur` 1.71; reading rows once and running sums were worth as much again. Four additions per turn, written by hand, made the sum slower (0.38): each addition waits for the one before, and the checked sum already takes one per cycle.

**`numbers` against C.** It was 129 ms against 81 on Linux: `fib` 88 and 50, filling the list 6 and 15, summing it 35 and 16. gcc turns the 21 instructions of `fib` into 297 by expanding it into itself about ten levels deep; without that it takes 78, and Rust 70. What closed most of the gap, in `fib(42)`, the least of 7 runs in turns, in ms:

| | ms |
|---|---:|
| before | 724 to 813 |
| arguments as `n - 3` instead of `(n - 1) - 2` | 777 |
| homes shared in the gaps: 3 registers to save instead of 4 | 658 |
| copies two deep | 555 |
| three deep | 480 |
| four deep, twice the code | 457 |
| gcc -O2 | 427 |

gcc also adds the results up in one register, which another order of the sums allows it; with a check of each sum the order is part of what the program does. With other options, or with checked additions, gcc notices that `fib` changes nothing and calls it once for the same argument: `fib(42)` then takes 2 ms. That was not built. It is the same trick for programs that ask a function without effects twice for the same thing, but nobody measured one, and the benchmark would no longer measure calls.

**Sums.** A checked sum must stop at the first number where the sum so far overflows. The routine `__sum_run` takes 32 numbers at a time with SSE2: it adds 2^55 to each, collects the bits of the results, and adds them up. If no bit above 2^56 is set, every number lies between -2^55 and 2^55, and with a total between -2^62 and 2^62 before the block no sum on the way can overflow. Otherwise it leaves the block alone and the loop as it was written goes on, with its check for each number, and stops where it always did. So one pass both looks and adds. Nanoseconds for each number and each call: 0.13 instead of 0.23 in lists that fit in the cache, the same up to 47 numbers, 0.3 ns more for a call on a list of 0 or 1. A number above 2^55 anywhere makes the rest of the list as slow as before. Counting, products and the smallest number could go the same way; no program was found that needs it. With AVX2 it takes 64 numbers at a time, and both forms ask for the memory 1,024 bytes further on, since what the processor fetches ahead by itself ends with each page of 4 KB. In a list of 40 MB, twenty times over, that is 22 ms instead of 33 (gcc -O2 37); half of it is the fetching.

**What costs the most now**, counted by instructions in three programs next to C and Rust:

- **`words`: 2,430 instructions for a line, gcc 1,970**, whose program keeps its texts on the stack; the time was within 5% to 15% of it on a busy machine. It was 3,140 before the changes [above](#where-linux-and-short-texts-lost-time). Texts still take a block of 64 bytes each, with 24 of them for length, capacity and address.
- **Five bodies (`floats`): 32 ms, Rust 20.** The instructions are the ones the formulas need. Rust has the bodies side by side in the list and works on two numbers at a time; here each is behind a reference. `sqrtsd` waited for the last value of its target register, which cost 5%.
- **Loops over lists (`loops`):** insertion sort (0.51, gcc 0.38: a loop that counts down keeps its checks).

### Loops with vectors

`compiler/opt/vec.lych` looks at the innermost loops that count one index up by 1 and have no jump inside. Each value of a turn is followed as a formula of the index, and the loop becomes a small program of vector operations (`compiler/ir/vectors.lych`) that `compiler/x64/vec.lych` writes out twice, for AVX2 (four elements) and for SSE2 (two). Before the loop come the questions, asked once: are at least 8 turns left, do the lists that are written overlap the others, which instructions does the processor have. The loop as it was written stays behind the vectors and does the turns that are left, so an error stops at the same turn as before.

**Short loops.** What stands before the vectors is written in the new form of the instructions too. With the old form of a single one after the first register was in use in its full width, the processor took some 60 ns before each loop with two constants or more: a row of 12 elements of the four neighbors took 6.9 ns for each, now 0.9. The smallest, the largest and counts go on by two groups at a time, since each step waits for the one before. All programs of one loop have to stop at the same turn for that, or a count would take some turns twice (`twice` in `ir/vectors.lych`).

**The results are the same bits.** Every element gets the operations of its turn, in their order. So a sum or a product of floats over a list is *not* done with vectors: another order of the additions gives another result. `dot` of `std/linalg` has an order of its own, which its documentation gives.

What becomes vectors: loads and stores of `[]float` and `[]int` at the index plus a constant; `+ - * /` and `sqrt`, `min`, `max`, `abs` of floats; `+`, `-` of ints with their overflow check (a group with an overflow is left to the loop, before anything of it is stored), `& | ^` and shifts; the index itself, also as a float; the smallest, the largest and a count of ints, with AVX2 only; the smallest and largest of floats, where a group whose result is a zero or that has a NaN is left to the loop, which knows which zero came first. What does not: products of ints, conversions of a list's numbers, `if` that stays a jump, steps other than 1, bodies with calls, fields of structs.

Nanoseconds per step on Linux, lists of 4,000 numbers, the least of three rounds on a machine that was busy with other work, so differences below a fifth mean nothing:

| Loop | Before | AVX2 | SSE2 | gcc -O2 | Rust |
|---|---:|---:|---:|---:|---:|
| `y[i] += a * x[i]` | 0.58 | 0.15 | 0.34 | 0.30 | 0.27 |
| three neighbors with weights | 1.28 | 0.20 | 0.55 | 0.86 | 0.46 |
| `sqrt(x * x + y * y)` | 1.95 | 0.49 | 1.04 | 2.09 | 1.06 |
| matrix product by rows | 1.06 | 0.20 | 0.34 | 0.60 | 0.28 |
| count above a limit | 0.55 | 0.05 | 0.55 | 0.50 | 0.32 |
| smallest and largest | 0.58 | 0.13 | 0.56 | 0.60 | 0.48 |
| `a[i] = a[i] + b[i]`, checked | 0.73 | 0.52 | 0.58 | 0.45 | 0.41 |
| product of two lists, added up | 0.67 | the same | the same | 0.71 | 0.70 |

Rust with `-O` uses SSE2 only. The five bodies of `floats` gain nothing: their numbers are fields of structs.

**`fma(a, b, c)`** of `std/math` is a function in Lychee that computes the exact sum with ints. For x86-64, `opt.op_fma` makes one operation (`ir.IB_FMA`) of each call before the other passes run, so a loop with it can be hoisted from and get vectors, where it needs AVX2 with FMA. Outside vectors the instruction stands behind a test of a global, and a stub calls the function where the processor has none. In a list of 4,000 a step takes 0.20 ns in `y[i] = fma(a, x[i], y[i])` and 1.1 in a sum, against 32 and 30 for the function. `a * b + c` never becomes one, since the result is another. `tests/tools/fuzz_fma.py` compares both with each other and with exact fractions.

**`floor`, `ceil` and `round`** are a conversion and a comparison. The comparison is now added instead of jumped over (`opt.steps`): for a million numbers in no order, `floor` went from 6.3 to 1.3 ns and `round` from 7.3 to 2.2, with `int(x)` at 1.0. `roundsd` would need SSE4.1 and a test for it, for the 0.2 ns between `floor` and `int`.

**What the processor has** is read from the word `__cpu_bits` of the main thread, by its place in the image, and not from the globals of the running thread: `std/linalg` starts threads that have none (`__os_share`), and it cannot know which of its loops became vectors.

**Where loops start.** The emitter aligns loops to 32 bytes from the start of the code, but on Linux the code used to start behind the headers, at 8 past a multiple of 32, so no loop was aligned. The same 28 bytes took 0.6 or 1.05 ns for a step, by chance. The code now starts at 256.

`tests/tools/fuzz_vectors.lych` writes random loops, with lists that overlap, numbers near the ends of the range, NaN and both zeros, and compares each with and without the pass, with SSE2 only, in the interpreter and as WebAssembly.

**Other processors.** The program of an `ir.Vec` does not depend on x86. ARM64 needs its own `x64/vec.lych` with two lanes; `FMIN` and `FMAX` must be a comparison and a selection (`fcmgt`, `bsl`), since `fmin` treats NaN and zeros differently. The overflow test is made of `eor` and `and`, which it has.

**Every loop that got vectors is run in the compiler** (`compiler/proof`), for words and for bytes. A small machine runs the loop as written and the new form, from the questions before it to the turns behind it, with the same registers and the same memory, and compares: the way out, the registers that something still reads, every byte of memory, a stop and its place, and that nothing outside of a list was touched. Vectors run with four lanes and with two, or 32 and 16. With a difference the loop stays as written, so a mistake in a pass costs speed and no wrong result. `LYCHEE_OPT=+proof` prints such loops, which are to be reported, and `proof` turns the check off, for tests of the pass alone.

The inputs are made up, but not at random. A register that is written once before the loop gets what that instruction gives, so a length and the address of the elements come from one list, and the tests on the way to the loop must hold. The rest is chosen near the ends of a group, of a byte and of the ints, and near the constants of the loop; what the loop carries from turn to turn also starts at values that the program never has, because the pass may have taken something for granted there. Each input looks at one thing more than at the others: a number of which only the low byte is in a list, lists that are one, a sum that goes over at one element, a counter just below what it is compared with. Many lists have whole groups, since a turn behind the vectors often hides what went wrong in them.

A loop over a block of a fixed size, `0..4096`, is run with a smaller one (`proof/smaller.lych`): in both forms the large numbers that are only compared, added or subtracted become smaller by the same multiple of 64, so the first group, the last one and the turns behind it stay where they are, and only groups in the middle are missing. What the pass did it did with the number as it is. Where a place begins (`512..4096`) counts among these numbers, and one that stays as it is stays below the ends. When the smaller block leaves no turns to the vectors, the check runs with the numbers of the program. `tests/tools/keeps_vectors.py` goes through a grid of starts, ends and bodies and finds loops that would lose their vectors only because no input came to them.

The package has no vectors in its own code, nor has anything that it calls (`back.plain_judge`): the compiler is compiled by itself, and a fault of the vectors must not reach what looks for it. What the check does not see is machine code, since it runs the intermediate form: `tests/tools/vector_pairs.lych` runs every operation over all pairs of bytes and over chosen ints and floats, with AVX2, SSE2 and NEON.

A loop runs on 160 inputs, over words on 110, and some 40 to 600 more: each value from outside is -1, 256 and 257 in turn, lists are long enough for a counter to reach what it is compared with, and what turns carry begins near such a number. One that fewer than 16 different ones of 1,200 bring to its vectors stays as written, mostly a loop of a few turns that never comes there. 

Then come inputs for each way that a condition can go (`proof/cover.lych` counts them, `proof/steer.lych` makes the inputs): random bytes hardly ever hold a `*` with a `/` behind it. The loop as written runs on an input, and in some turns each element that a condition looks at is changed to one with which it and all conditions before it in this turn come out as wanted. That gives lists in which a pattern stands in every turn, in some, or in one alone, mostly where the vectors begin or end; 12 such inputs for each outcome. It is counted which outcomes came in turns that the vectors made. One that never did although it can keeps the loop as written: of 209 loops over bytes in the compiler, the benchmarks and the tests that costs two, `if n == 0 { n = 1 }` in both, whose condition holds in the first turn only, and none over words. With a fault that makes the turn behind the vectors go missing, 2 to 3 of some 165 loops over bytes side by side pass, where all with a `&&` for two neighbors did before.

**What it is known to miss.** Somebody who had no part in it wrote 18 more kinds of loop and planted the same fault: 8 of 68 loops that gave wrong results passed. Most of them were searches that return at the hit, or a `max` under a rare condition: the fault shows there only when one certain turn has the hit and no turn behind it has another. So the check does not take the place of the tests that run the passes without it (`LYCHEE_OPT=proof`): `fuzz_bytes.lych`, `fuzz_loops_free.lych` and `fuzz_seams.lych`.

**It runs beside the passes** (`proof/team.lych`). A comparison needs nothing but the function before and after the pass, so up to four threads make them while the passes go on, and the first thread helps when it is done. At the end it hears which loops were wrong. That is rare, and such a function goes back to what it was and is made again with each comparison at once (`opt.unproven`): the program that comes out is the same, byte for byte, as with `LYCHEE_OPT=threads`. A program without such loops starts no thread. The compiler of the playground has no threads, so `opt` gets the functions that use them as values, from `back` and `arm64`.

The two forms are made ready before the first input (`mc_code`): constants stand in registers behind the others, so an operand is one look into a list. On one thread a loop over words takes about 1.3 ms and one over bytes 1.6, a third less than in 0.35.0; with threads `docs/bench/linalg.lych`, 70 such loops, builds in 0.08 s, where 0.35.0 took 0.2. To change something here and see that it finds what it found: hash every input, the end of both runs and the verdict, before and after, over the suites and with faults planted in the passes.

It is a test and not a proof in the strict sense, and a fault that needs a rare input can pass. How often was measured with faults left in or planted in the passes. With the two faults of the pass over bytes in 0.33.0 (an int taken for a byte, or for a flag), 1,884 programs of `fuzz_loops_free.lych` had 377 wrong results without the check and none with it; earlier runs over other programs let 1 of 200 to 400 through, each time for a reason that is mended now. With 16 other faults, one at a time, the random tests had 253 wrong loops without the check and 2 with it.

### Small vectors

`docs/bench/vectors.lych` of the comparisons repository, with a struct of three floats and functions such as `add` and `dot`; nanoseconds of a step, best of 15, Windows, the machine had other work:

| Program | Before | Objects in registers | And old memory used again | Rust |
|---|---|---|---|---|
| Sphere tracer | 51.6 | 10.7 | 10.7 | 11.4 |
| Springs between 100 balls | 49.0 | 27.8 | 8.1 | 4.2 |
| Five bodies | 54.0 | 54.0 | 54.0 | 28.2 |

The springs still ask three times in a turn whether an old object may be used, and reach each vector through an address, where Rust has it inside the ball. For five bodies Rust knows their number, takes the loops apart and computes two values with one instruction.

### Loops over bytes

**It was wrong in 0.33.0**, off in 0.33.1 and is on again since then: the pass took an int for a byte or a flag, and forgot values that only the turns behind the vectors need. Now one file holds all that it takes for granted, the compiler runs every loop that it took against the loop as written ([above](#loops-with-vectors)), and three random testers of different authors look at the rest. `LYCHEE_OPT=bytes` turns it off, for a program that seems to go wrong. `compiler/opt/bytes.lych` does for `[]byte`, texts and `[]bool` what the pass above does for words, 32 turns at a time with AVX2 and 16 with SSE2. The program first runs with 32 lanes and then once more with 16, so at most 15 turns are left for the loop. Three things are different.

**A turn may have ways.** Each block of the loop has a mask: the lanes that come through it. Where two ways meet, a register has the value of one or the other by such a mask, and a store under a condition writes the old byte back in the other lanes. Up to six comparisons have a place in tables of truth of 64 bits, so that a condition said in two ways is one operation: `c == 32` or not `c == 32` and `c == 9` needs no `and`. `lo <= c && c <= hi` is one subtraction and one comparison.

**A loop may end early.** `break`, `return`, `&&` in the test of a `while` and a check of an index that stops the program all lead out of the loop. A group with a lane that would leave is not begun: the loop as it was written makes those turns, stops at the right one, with the right message. A loop that only looks for something continues at the very turn that was found. An index with a check (`i < len(out)`) is no lane's business: the vectors end before the shortest list does. So nothing is read behind the end of a list, and a loop with an early end becomes vectors only when its addresses come from lists: raw memory of the library may end right behind a zero.

Such loops often end after a few turns: a word, a run of blanks. Then vectors would cost more than the turns. A copy of such a loop makes 16 turns first (`bytes_enter.lych`).

**What the pass takes for granted, and what it owes the loop**, stands in one file, `compiler/opt/bytes_facts.lych`. That a value from outside is a byte, or that a register which goes from turn to turn is a byte or a flag, is a claim: it is noted when something is concluded from it, asked before the vectors, and looked at once more at the end of a turn. What a program owes is every stop, every way out, every store, and every register that a later turn or the code behind the loop reads; that is counted again on the instructions of the loop. 0.33.0 had what the program itself needs and forgot the rest: `last` in `f = c == last; last = c` when nothing in the vectors reads `f`, the stop of `big - int(c)` when only its low byte is stored, `n < 300` for a counter taken for a byte. A loop with anything missing stays as written.

**How the turn before ended.** In `if c == ' ' { inside = false } else if !inside { inside = true; n += 1 }` the flag at the end of a turn is `c != ' '`, whatever it was before; the tables of truth show that. What a turn finds in it is the same operation on the byte one place earlier. A flag that really depends on all turns before, as in quotes, stays a loop with a copy for each state.

What becomes vectors: loads and stores at the index plus a constant or plus something from outside, and at a second index that grows along; `+ - & | ^`, shifts by constants, `min`, `max`, comparisons, conversions with `byte`; sums and counts, `min`, `max`, `|` and `^` over all turns, flags that are set on the way. Values are followed with the range that they can have: a comparison needs all of its 8 bits to be right, a store only the low ones. What does not: products, bytes together with ints or floats in one loop, a list that is filled by `append` or at an index that grows in some turns only, functions of the runtime (names with `__`): their loops see short texts and would be in every program. In `csv.lych` they would give 3% for 4 KB more.

Nanoseconds for each byte on Linux, texts of 4,200 bytes, one processor, on a machine in use (`python docs/bench/loops.py --bytes`):

| Loop | Before | AVX2 | SSE2 | gcc -O2 | gcc -O3, AVX2 |
|---|---:|---:|---:|---:|---:|
| count a byte | 0.32 | 0.01 | 0.03 | 0.43 | 0.17 |
| count blanks, one of four | 0.61 | 0.02 | 0.04 | 0.44 | 0.42 |
| find a byte | 0.44 | 0.02 | 0.03 | 0.22 | 0.22 |
| find a quote, a backslash or a control character | 0.44 | 0.02 | 0.04 | 0.55 | 0.66 |
| the same, 14 bytes away | 0.86 | 0.86 | 0.86 | 0.46 | 0.46 |
| compare two lists | 0.22 | 0.02 | 0.03 | 0.22 | 0.22 |
| sum | 0.22 | 0.01 | 0.02 | 0.23 | 0.17 |
| upper case | 0.64 | 0.02 | 0.03 | 0.46 | 0.02 |
| replace a byte in place | 0.45 | 0.02 | 0.03 | 0.44 | 0.44 |
| copy | 0.22 | 0.01 | 0.02 | 0.22 | 0.01 |
| fill | 0.22 | 0.01 | 0.02 | 0.01 | 0.01 |
| words of a text | 0.36 | 0.02 | 0.05 | 0.40 | 0.35 |
| any flag set | 0.22 | 0.02 | 0.03 | 0.22 | 0.22 |

**Short texts** are what most programs have: names, words, lines, keys. So the first question is only how many turns there are, and with fewer than 16, or 32 for a loop with an early end and 48 for one with a flag, the loop runs just as it was written, with the copies and the registers that it had. Nanoseconds for a call, before and with vectors, the median of nine runs on one core of a Windows machine:

| Turns | 0 | 1 | 4 | 8 | 12 | 16 | 24 | 31 | 32 | 40 | 48 | 64 | 96 | 128 | 256 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| count | 0.5/0.5 | 0.9/0.9 | 1.5/2.0 | 2.8/3.3 | 3.8/4.8 | 5.0/2.2 | 7.8/6.0 | 10.2/8.9 | 10.1/2.9 | 13.0/6.5 | 15.3/4.0 | 21.0/2.9 | 31.4/3.4 | 42.4/3.4 | 91.7/4.4 |
| digits | 0.5/0.5 | 1.1/1.1 | 2.4/2.4 | 4.2/4.2 | 6.0/5.8 | 7.5/2.6 | 11.0/6.2 | 14.2/9.2 | 14.6/2.9 | 18.0/6.5 | 22.1/4.5 | 29.2/3.5 | 43.4/4.2 | 62.5/4.5 | 120.1/6.5 |
| sum | 0.5/0.5 | 0.9/0.9 | 1.6/1.5 | 2.3/2.5 | 3.3/3.3 | 4.2/2.0 | 6.0/4.0 | 8.0/5.2 | 8.2/2.2 | 10.3/4.6 | 11.7/2.7 | 15.2/2.3 | 22.9/2.5 | 33.5/3.4 | 61.1/4.4 |
| find | 0.5/0.5 | 0.9/0.9 | 1.5/1.5 | 2.5/2.5 | 3.3/3.3 | 4.2/4.2 | 5.8/6.2 | 8.0/8.0 | 8.2/5.4 | 10.0/7.3 | 11.7/5.8 | 15.8/5.8 | 22.1/6.8 | 32.4/6.7 | 61.1/8.7 |
| quote | 0.7/0.9 | 0.9/1.1 | 2.2/2.4 | 4.0/4.2 | 5.7/5.8 | 7.3/7.7 | 11.0/11.2 | 13.9/14.2 | 14.6/9.8 | 18.0/13.0 | 21.6/9.4 | 32.7/11.1 | 46.8/11.1 | 61.4/11.2 | 117.9/13.1 |
| same | 0.5/0.6 | 0.9/0.9 | 1.5/1.5 | 2.5/2.3 | 3.3/3.3 | 4.2/4.0 | 5.8/6.2 | 7.7/7.7 | 8.2/5.7 | 10.0/7.7 | 11.7/5.4 | 15.2/5.8 | 22.9/6.8 | 33.5/6.7 | 63.3/8.7 |
| lower | 0.5/0.5 | 0.9/0.9 | 2.3/2.3 | 4.2/4.2 | 6.0/5.8 | 8.6/3.5 | 12.5/6.2 | 15.1/9.2 | 15.5/3.5 | 19.9/5.8 | 25.2/3.6 | 33.2/3.5 | 47.6/3.4 | 69.2/3.4 | 135.4/6.5 |
| copy | 1.3/1.3 | 1.6/1.8 | 2.2/2.4 | 3.1/3.3 | 4.0/4.2 | 5.0/2.6 | 6.5/4.5 | 8.6/5.9 | 8.9/2.5 | 11.1/4.2 | 12.6/3.1 | 16.3/2.9 | 22.9/3.4 | 34.6/3.4 | 63.3/4.4 |
| fill | 0.5/0.5 | 0.6/0.6 | 1.4/1.5 | 2.2/2.3 | 3.3/3.3 | 4.0/1.3 | 5.8/3.2 | 8.0/4.6 | 8.2/1.6 | 10.0/3.5 | 11.7/1.8 | 15.8/1.8 | 22.9/1.7 | 33.5/2.2 | 61.1/4.4 |
| words | 0.5/0.5 | 0.6/0.9 | 1.3/1.6 | 2.8/3.3 | 4.8/5.0 | 6.6/7.0 | 9.5/9.8 | 12.3/13.3 | 12.3/13.3 | 15.7/15.7 | 18.9/13.9 | 23.3/15.2 | 37.4/16.1 | 50.2/16.8 | 104.8/17.5 |
| find-in | 1.1/1.1 | 1.4/1.4 | 2.1/2.1 | 3.1/3.0 | 4.0/4.2 | 5.3/6.4 | 7.5/6.2 | 8.9/6.5 | 9.2/6.3 | 11.1/6.5 | 13.1/6.8 | 20.4/7.0 | 28.1/6.8 | 34.6/7.8 | 63.3/8.7 |
| quote-in | 0.8/0.9 | 1.1/1.1 | 2.2/2.4 | 4.0/4.2 | 5.7/6.3 | 7.5/9.9 | 11.0/9.8 | 13.9/9.9 | 14.2/9.8 | 18.0/10.0 | 21.6/10.3 | 33.2/10.5 | 47.6/11.1 | 61.4/11.2 | 117.9/13.1 |

`find-in` and `quote-in` end after so many turns in a long text. `python docs/bench/short.py` makes the table.

With fewer than 64 turns a loop is at most about 1 ns slower, but for one kind: a search in a long text that ends after 16 to 19 turns, just behind the first ones, takes 1 to 2.6 ns more, and from 24 on it is ahead. On ARM64 (a machine of the CI) that kind takes up to 7.6 ns more at place 16, and counting words up to 3 for 16 to 40 bytes.

`tests/tools/fuzz_bytes.lych` writes random loops and runs them with 0 to 100 turns on lists whose last byte is the last but one of their memory, behind which a read is a fault. Nearly half of its loops are about what a program does not need itself: results that nobody reads, and values of the last turns that only the code behind the loop reads. It counts for every way how many loops the pass took; one way once took none, and nobody saw it. ARM64 has the same programs ([ARM64.md](ARM64.md)).

**WebAssembly** runs the loops as written. Its vectors would pay: a loop that counts a byte takes 0.51 ns for each in node 24 and 0.04 with 16 lanes, written by hand, for 53 bytes more. But an engine without them refuses the whole module, also when no such loop ever runs (`WebAssembly.validate` gives false), and a program cannot ask from inside. So it needs either a second module or a choice of whoever builds, and a loader that says so.

### Structs inside lists: a design that was not built

A `[]Order` could hold the three words of each order side by side instead of the addresses of the objects. This is what it would take, and why it stopped here.

**When no program could tell.** Structs are references: a change through one name shows through every other. Two copies of a struct cannot be told apart when its fields never change, since `==` compares by content and nothing in the language asks whether two values are the same object. So the candidates are structs none of whose fields any assignment in the program writes, which the compiler already knows (`borrow::field_ids`).

**Layout.** The list keeps its three words; an element takes as many words as the struct has fields. Reading `xs[i]` gives an address inside the buffer, borrowed under the rules of `borrow.rs`. A value stored anywhere else (a field, a map, another list, a variable that outlives the borrow) is copied: into a new object, or into the other list.

**Traps.**

- An address inside a buffer has no header. Every place that may count it, free it or read its type id must know statically that it is one. A function that receives an `Order` cannot know whether the caller had an object or an element, so its parameter must be borrowed in all cases, and "store the parameter" must mean "copy it".
- `append` moves the buffer when it grows. A borrowed element then points to freed memory, so the borrow has to end at any `append` a function can reach, not only where an element is dropped. That takes away most of what the borrowed locals gained.
- A field that is a reference has to be counted for each copy. Copying an order with a name costs a count and three words, where sharing costs a count. Only structs of plain fields gain clearly.
- One assignment to a field, anywhere in the program or in a library it imports, changes the layout and the speed of every list of that struct. Nothing in the text shows why.
- Every generic function of the prelude moves elements as single words: `sort`, `sort_by`, `reverse`, `swap`, `remove`, `map`, slices, the copies between threads, `json`, printing and comparing. Each needs a second form, in the prelude and in the compiler.
- Sorting moves whole elements. Lychee sorts the million orders in 25 ms where Rust takes 31, because it moves addresses.
- Memory stops being shared. `filter` copies what it keeps, and a list that holds the same large struct a thousand times stores it a thousand times.

**What it could give.** After the smaller header the stages differ from Rust by about 7 ms in the build, 3 in `map` and 7 in `best`, and Lychee is about 8 ms ahead in `filter` and `sort`, an advantage this layout would give up. That leaves about 8 of 75 ms, for structs of plain fields that never change. Not built.

**Functions that call themselves share one budget.** They are copied into themselves four deep, and their first question is asked before the call, until the budget of the program (`RECURSIVE_ALL`) is spent; the others stay three deep. So a function added to a program can change the speed of another one: measure the whole program.

**Functions that call themselves** now start at a multiple of 32 bytes, as functions with loops do. `fib` has the same machine code at every address, and takes 90 ms from offsets 0 and 32 of a cache line and 96 to 102 from most others, so its time used to depend on the size of the code before it.

## Things to know

- **Static objects and counts.** A literal is not retained when it is bound to a local, but the local releases it when it goes out of scope, as in the old generator. The count of a static object starts at 2^30, so a loop that binds a literal a thousand million times used to bring it to zero and free static memory. `__free` now recognizes a static object by its missing block size and starts its count again.
- **Deep recursion** ends with a stack overflow, reported as `stack overflow in f` with the trace: a vectored exception handler (Windows, with `SetThreadStackGuarantee` keeping 64 KB for it) or a SIGSEGV handler on an alternate stack (Linux) runs `__fault`. After one that was caught, Windows has no guard page on that stack any more: `__os_restack` puts it back 64 KB below the recover point, or closer near the end of the stack, and where not even 8 KB are left the error goes on to the next recover point outside. A thread that `spawn` starts gives the room for the report back at once and keeps 8 KB of stack and a guard page (`__os_slim`): the system makes that room again below the guard page when the stack grows past it. `__try` touches the stack that `__guard` needs before the recover point counts, because an overflow between the two would go back to a place that is not written yet. The executables carry no unwind tables.
- **Evaluation order.** A plain local is read when the instruction that uses it runs, not when the expression mentions it. The only code that can tell the difference is an argument or operand whose `catch` block assigns to a local that an earlier operand of the same expression names.
- **One home per register.** A local that is used in a hot loop and also across a far call gets a callee-saved register for its whole life, or a slot on the stack that every use reads again. `__recase` keeps its result there and loads it back right after storing it. Moving a value between homes would do better.
