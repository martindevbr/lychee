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

## 6.5 Typed JSON and data mapping (P1, M)

**In short:** turning JSON into a struct, and a struct into JSON, is written by hand field by field. Every web API needs this, and it is where a model spends many tokens.

**Underneath:** let the compiler generate the conversion for any struct: `json_decode[User](../../text)` and `json_encode(user)`, with field names taken from the struct and optional fields mapped to `?T`. This is code generation from type information that the checker already has. The same idea serves database rows (`std/db`) and form data.

**Progress:** done for JSON, forms and flat database rows. `json_decode[T]`, `json_encode`, `form_decode[T]`, `web_form[T]` in std/web, `db_insert` and `db_update` with a struct, `db_select_as[T]` and `db_row_as[T]`; calls may give type arguments explicitly; the conversions are written by the checker per type and mirrored in `compiler/check.lych`. Decisions and measurements in [docs/RESEARCH.md](../RESEARCH.md) section 6. Still open:
- Optional numbers and bools (`?int`, `?float`, `?byte`, `?bool`) exist since 0.13, also in JSON, where `null` or a missing key gives `none`. Database rows and forms take them too.
- No way to rename a field; keys that are Lychee keywords need a `Json` field. Measured not to be worth a tag for now.
- Database rows are flat; nested values have to be stored as JSON text by hand. Nested forms (`a[b]=1`, repeated keys as lists) are not read.

## 6.6 Modules fit for libraries: private names and namespaces (P1, M)

**In short:** today `import "file.lych"` pastes all of a file's names into one shared namespace. Two libraries that both define `parse` cannot be used together (error E015), a library cannot hide its helper functions, and only the standard library may use the reserved `__` prefix for private names.

**Underneath:**
- **Private by default or by marker.** Names starting with `_` stay inside their file, so a library can change its internals without breaking users. The checker already knows each function's file, so this is a lookup rule plus a diagnostic.
- **Namespaces with no extra tokens in the common case.** Keep plain names when they are unique, and resolve clashes with a prefix: `import "github.com/a/csv" as csv`, then `csv.parse(...)`. The compiler can suggest the prefix in the `fix:` of E015.
- **A library manifest** (`lychee.mod`: name, version, minimum compiler version), read by the package manager (item 4.6).
- **Documentation and tests travel with the library:** `lychee summary` and `lychee doc` (item 9.3) work on any library, so a model learns a library from its summary instead of reading its source. That is the cheapest way in tokens.
- **Stable interfaces between versions:** a check that warns when a new version of a library removes or changes a public function.

**Progress:** private names (`_name`, seen only in their file, E052), `import "x" as a` with `a.name`, `a.Type`, `a.Type{...}`, `a.Variant` and `a.Variant(x)` arms, clashes reported where the name is used with a fix that suggests `as` (E015), a file's own names winning over imported ones, `x.f()` finding `f` in the file of x's type, `lychee.mod` and `lychee summary` of any file or package (public names only). The language server and the self-hosted checker follow the same rules. **Still open:** `lychee doc` and the interface check between versions.

## 6.7 Better error recovery in the compiler (P3, M)

**In short:** the compiler stops after one syntax error per function. The language server already recovers better.

**Underneath:** reuse the language server's recovery in normal compiles, so one run reports more errors. This also means fewer model round trips.

---
