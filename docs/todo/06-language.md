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

**No end of types:** generic functions that each call the next one with two new types (`g1` calls `g2(P[T, int]{...})` and `g2(P[T, str]{...})`, and so on 24 times) make 2^24 functions. `lychee check` ends with `out of memory` after some seconds, in 0.52.1 as today, and so does `lychee add` of a package with them. An error that names the function after some 100,000 would be better.

## 6.8 Text or, if it is empty, another (P3, S): not built

**In short:** `or` takes the place of what is missing, and an empty text is not missing. BlueScreen writes the other thing 107 times: 80 calls of its own `either(a, b)`, 23 `if a == "" { a = b }`, 4 in other forms; the examples and comparisons never. In all 1,479 tokens an `either` of the library would save 73, an operator 149, and a line of the manual costs 18 to 22 in every session. A function also works out its second value each time, which the `if` does not. The message for `a or b` between texts says what to write.

## 6.9 A field of `Dyn` where a text is expected (P3, S)

**In short:** it needs `str(...)`: 23 times in the 545 lines of the trial of BlueScreen's plugin store in `std/ui`, 6 in the tests, never in the examples, the comparisons and the rest of BlueScreen, which read JSON into structs. The conversion is on purpose (a number would become a text without a word), and a struct for the shape avoids it: nothing to build until more programs show it.
