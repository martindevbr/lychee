# 6. Language

## 6.1 Interfaces (P3, M)

**In short:** there is no way to say "any type that can do X". Today generic code is checked again for each type it is used with.

**Underneath:** structural constraints such as `T: Show` (a type qualifies by having the functions) give errors at the definition instead of at each use. They were left out on purpose until model trials show they are needed. See `docs/RESEARCH.md`.

## 6.2 Remaining type gaps (P2, S)

**In short:** small things that surprise a model.
- `send(c, Nothing)` with a generic enum cannot infer the type yet.
- `f(x)(y)` and `fs[0](../../x)` work since 0.13. A function in a field of something that is not a plain variable needs parentheses, `(t.ops[i].run)(a, b)`; without them the message speaks of a function named `run`.
- `b := [1, 2.5]` is an error, and its hint suggests `int(x)`; `max(1, x)` with a float `x` is rejected; `[[], [1.0]]` fails even where the type is known.
- `f() or g() or 4`, with fallible `f` and `g`, is an error because `or` groups to the left, and its message does not suggest `f() or (g() or 4)`.
- A captured variable cannot be reassigned.
- Floats lack formatting options beyond `fmt(x, decimals)`.
- Found while writing ten math problems in Lychee and Python ([docs/problems](../problems)), in the order of the tokens they cost:
  - A function returns one value and an assignment sets one variable. `a, b = b, a + b` and `fn f() (int, int)` are the first thing a model writes; today each gets a message that says what to write instead. Two-value returns would also let `heap_pop` give the key with the item.
  - No big integers and no fractions (item 18.5): F(1000) and exact sums of fractions are written by hand, 250 tokens more than Python on one problem.
  - No stepped or descending range: `for j in i * i..n step i` is a `while` loop of four lines.
  - No unary `~` (the message says `x ^ -1`), no `**`, and `str` is not a function value (`map(xs, str)`).
- Found by the trials of 0.12 and while writing the playground examples:
  - Reading standard input to the end takes four lines: `read_line() or break` is a syntax error (`expected an expression, found keyword 'break'`), and `catch` does not apply to an optional. Allowing `break`, `continue` and `return` after `or`, or `for line in stdin_lines()`, would make it one.
  - `println(sort_ints(xs))` says `cannot convert nothing to str`; the message could say that `sort_ints` sorts in place and returns nothing.

**How:** fix each one, or give it a precise `fix:` hint, guided by trial logs.

## 6.3 Integer types and overflow (P2, M)

**In short:** the only integer types are `int` (64-bit, signed) and `byte`. There is no `u32`, `i16` or `u64`, and overflow wraps silently.

**Underneath:**
- Binary formats, network protocols, hashes and firmware registers all need exact widths and unsigned arithmetic. Today these are emulated with masks, which costs tokens and speed.
- Silent wrapping hides bugs. Options: trap on overflow in tests and debug builds, or always, as Swift does. Add explicit `wrapping_add` style functions for code that wants wrapping. **Done** (after 0.10): always, see item 19.1.

## 6.4 Compile-time evaluation and fixed-size arrays (P3, M)

**In short:** tables computed once (CRC tables, lookup tables) are built at run time today, and there are no fixed-size arrays such as `[16]byte`.

**Underneath:** evaluate `const` expressions and pure functions in the compiler and place the result in the data section. Fixed-size arrays can live inline in structs and on the stack, with no allocation and no length field.

## 6.5 Typed JSON: what the conversions do not do (P3, S)

**In short:** `json_decode[T]`, `json_encode`, `form_decode[T]` and rows of `std/db` as structs are written by the compiler for each type. A few cases are left to the program.

**What is missing:**
- renaming a field: a key that is a keyword of Lychee needs a `Json` field. Measured not to be worth a tag for now ([research notes](../research/06-typed-json-and-data-mapping.md));
- nested database rows, which have to be stored as JSON text by hand;
- nested forms: `a[b]=1`, and repeated keys as lists.

## 6.6 Interfaces that stay the same between versions of a library (P3, M)

**In short:** private names, `import "x" as a` and `lychee summary` make files fit to be libraries. Nothing warns when a new version of one removes or changes a public function.

**Underneath:** compare the summaries of the two versions when `lychee add` changes one. The documentation of a library is item 9.3.

## 6.7 Better error recovery in the compiler (P3, M)

**In short:** the compiler stops after one syntax error per function. The language server already recovers better.

**Underneath:** reuse the language server's recovery in normal compiles, so one run reports more errors. This also means fewer model round trips.
