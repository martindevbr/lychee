# 6. Language

## 6.1 Interfaces (P3, M)

**In short:** there is no way to say "any type that can do X". Generic code is checked again for each type it is used with. Constraints such as `T: Show` would give errors at the definition. They were left out on purpose until model trials show they are needed.

## 6.2 Remaining type gaps (P3, S)

**In short:** `for j in 0..n step 2`, `~x` and `a, b = b, a + b` each get a message with the way to write it. The pair is the first thing a model writes; two-value returns would also let `heap_pop` give the key. Measure in tokens before adding any.

## 6.3 Integer types of exact width (P2, M)

**In short:** the only integer types are `int` (64-bit, signed) and `byte`. Binary formats, network protocols, hashes and registers of chips need `u32` or `i16`, today emulated with masks. In doubt whether types are the answer: functions that read and write numbers of 2, 4 and 8 bytes in a `[]byte`, in both orders, may be enough and cost no words of the language. The protocols of wave 1 and 2 of [the plan](PLAN.md) will show it.

## 6.4 Compile-time evaluation and fixed-size arrays (P3, M)

**In short:** tables computed once (CRC tables, lookup tables) are built at run time, and there are no fixed-size arrays such as `[16]byte`. Useful above all on chips, where a table in flash costs no RAM.

## 6.5 Typed data: nested forms and rows (P3, S)

**In short:** `json_decode[T]`, `form_decode[T]` and rows of `std/db` as structs are written by the compiler. Not covered: nested database rows (stored as JSON text by hand), and in forms `a[b]=1` and repeated keys as a list (`a=1&a=2` fails).

## 6.6 Interfaces that stay the same between versions of a library (P3, M)

**In short:** nothing warns when a new version of a package removes or changes a public function. Compare the summaries of the two versions when `lychee add` changes one.

## 6.7 Better error recovery in the compiler (P3, M)

**In short:** the compiler reports one syntax error per function. The language server already recovers better; using that in normal compiles would save a model round trips.
