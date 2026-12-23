# 6. Language

## 6.1 Interfaces (P3, M)

**In short:** there is no way to say "any type that can do X". Generic code is checked again for each type it is used with. Constraints such as `T: Show` would give errors at the definition. They were left out on purpose until model trials show they are needed.

## 6.2 Remaining type gaps (P3, S)

**In short:** `for j in 0..n step 2`, `~x` and `a, b = b, a + b` each get a message with the way to write it. The pair is the first thing a model writes; two-value returns would also let `heap_pop` give the key. Measure in tokens before adding any.

**Also:** `{"a": [true]}` is refused for a parameter of type `map[str][]?bool`, and so is `[1, 2] == xs` with a list of optionals on the right.

## 6.3 Integer types of exact width (P3, M)

**In short:** the only integer types are `int` (64-bit, signed) and `byte`. Binary formats and protocols read and write numbers of 2, 4 and 8 bytes with functions of `std/net` (`get_u32`, `put_u16_le`, `sign_extend`), and that was enough for PostgreSQL, TLS and the devices so far. In doubt whether types are worth their words.

## 6.4 Compile-time evaluation and fixed-size arrays (P3, M)

**In short:** a constant can be a list of plain values (0.28), but not the result of a function: tables such as that of CRC are built at run time. There are no fixed-size arrays such as `[16]byte`. Useful above all on chips, where a table in flash costs no RAM.

## 6.5 Typed data: nested forms and rows (P3, S)

**In short:** `json_decode[T]`, `form_decode[T]` and rows of `std/db` as structs are written by the compiler. Not covered: nested database rows (stored as JSON text by hand), and in forms `a[b]=1` and repeated keys as a list (`a=1&a=2` fails).

## 6.6 Interfaces that stay the same between versions of a library (P3, M)

**In short:** nothing warns when a new version of a package removes or changes a public function. Compare the summaries of the two versions when `lychee add` changes one.

## 6.7 Better error recovery in the compiler (P3, M)

**In short:** the compiler reports one syntax error per function. The language server already recovers better; using that in normal compiles would save a model round trips.
