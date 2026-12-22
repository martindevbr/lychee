# 9. Numbers and the algorithms of the library

**Question.** Are the numbers right, on every path, and are the algorithms under `find`, `split`, maps, sorting and float text the ones a fast language would use? Version 0.11 had never been checked against another implementation.

**Method.** Python is the oracle. Four scripts under `tests/tools` generate inputs, run them through Lychee in batches and compare every result:

- `difftest.py`: random int and float expressions, each compiled twice (with literals, so the compiler folds them, and with values read at run time), random small programs with loops, conditions and list indexes, and text of numbers. The Python side models 64-bit ints that stop on overflow, including which error stops a case; a case that must stop runs under the same recover point that `http_serve` uses, so one process carries hundreds of them.
- `diff_core.py`: sorting, maps and text search against `sorted`, `dict` and `str`.
- `math_accuracy.py`: std/math against mpmath, in units of the last place.
- `diff_time.py`, `diff_encoding.py` and the others of that family: one per module.

**What was wrong.**

| Found | Was | Now |
|---|---|---|
| `(-9223372036854775807 - 1) / -1` | the same number again, silently | stops with `integer overflow`, like `-x` |
| `int(-9223372036854775808.0)` | stopped, although the value fits | the smallest int |
| `round(0.49999999999999994)`, `round(4503599627370497.0)` | 1 and 4503599627370498 (`floor(x + 0.5)` rounds twice) | 0 and 4503599627370497 |
| `round(-2.5)` | -2, while `fmt(-2.5, 0)` gave `-3` | -3: a half goes away from zero in both |
| `str(0.1 + 0.2)`, `str(1.0 / 3.0)` | `0.3`, `0.333333`: six decimals, not the value | `0.30000000000000004`, `0.3333333333333333` |
| `str(-0.0)` | `0.0` | `-0.0` |
| `parse_float("0.3")` | 0.30000000000000004 (digits added one by one) | 0.3 |
| `parse_float("1e+5")`, `"inf"`, `"nan"` | errors | 100000.0, inf, nan |
| `fmt(1.115, 2)` | `1.12` (the float is below 1.115) | `1.11` |
| `fmt(0.0 / 0.0, 2)`, `fmt(x, 19)` | stopped with `integer overflow` | `nan`, the digits |
| `xs[f(a)] = xs[g(b)] + 1` | rejected as a compound assignment with a call | accepted |
| `m[parse_int(k) or 0]` | syntax error | accepted |
| `9_223_372_036_854_775_807` | "does not fit in 64 bits" | accepted |
| `random(n)` for a large n | results below 2^64 mod n came up more often (3 in 8 instead of 1 in 3 for the first third of 3 * 2^61) | each result as likely |
| std/math | up to 4 ulp on `exp`, `ln`, `atan`; `pow` wrong in the last digits for large results; `sin(1e22)` nan; signs of zero and `atan2` of infinities wrong | within 1 ulp (2 for `sinh`, `tanh`), edges as in C |

Nothing was found in the optimizer: 110,000 random programs and 100,000 random expressions, half of them with every value constant, gave the same results and the same stops as the model, and so did the same runs with `LYCHEE_OPT=0`. The range pass was also read line by line: every range it derives is either exact or the full range.

**Decisions.**

- **`/` rounds toward zero and `%` follows the left side**, as in C, Go, Rust and Java, and as the machine instruction does. Python's floor division would cost a correction after every division; `mod(a, m)` covers the case where the sign matters.
- **The smallest int divided by -1 stops the program.** The alternative, wrapping, was the one place where an int operation silently gave a wrong number.
- **Shifts do not check for lost bits.** `1 << 63` is the smallest int. A shift is how code builds masks and hashes; only the count is checked.
- **`str(float)` is the shortest text that reads back.** Six decimals were pleasant in examples and wrong everywhere else: a float written to a file, a database row or a form came back as another number. `fmt(x, d)` is the way to ask for decimals.
- **Ties in `round` and `fmt` go away from zero.** That is what C, Go and Rust do for `round`, and what people expect from prices. `fmt` works from the exact binary value, so `fmt(1.005, 2)` is `1.00`: the tie rule only decides values such as 0.125 and 2.5, which a float holds exactly.
- **Float text without big numbers in the common case.** Digits for floats from 1/64 to 2^53 come from 64-bit fixed point (the Steele and White method with the fraction in one word). Text of up to 18 digits with a power of ten up to 22 is read in double-length float arithmetic (Dekker), and the result is accepted unless it lies within 10^-12 of half a unit from a rounding boundary. Everything else goes through the exact big-number path that JSON already had. Tables of powers (Ryu, Eisel-Lemire) would be faster still, at about 10 KB of constants in every program that prints a float.
- **std/math follows fdlibm.** Its methods are public, proven and small. The reduction of large arguments for `sin`, `cos` and `tan` is not fdlibm's: it multiplies the 53 bits of x by 240 bits of 2/pi chosen by the exponent, in whole numbers, which takes forty lines and reaches the same accuracy.
- **Search.** One byte: eight bytes per step with the zero-byte test on a word. Two or three bytes: that scan for the first byte, then the rest. Longer: Horspool's skip table, and when the comparisons wasted exceed twice the text passed, Knuth-Morris-Pratt for the rest, so the worst case is linear. Two-Way would need no table and no fallback, at twice the code.
- **Maps keep insertion order and now delete in constant time.** `delete` used to close the gap in the entry arrays and rebuild the whole table, 46 microseconds for a map of 20,000. It now leaves a hole, takes the entry out of the table by moving back the entries that follow it in the same run, and squeezes the holes out when they are half of the arrays or when something walks the entries.
- **Hashes are seeded.** Each run mixes a different number into every hash (the clock, the address of the heap and of the stack). Text is hashed eight bytes at a time with a multiplication and a fold per word. This is not SipHash: it stops keys prepared in advance, not an attacker who can measure timings for long. SipHash-1-3 would cost about 3 times as much on short keys.
- **Sorting.** `sort_ints` and `sort_by` with int keys use a radix sort by bytes, which skips a byte that is the same in every key; `sort_strs` and `sort` use the merge sort, which now copies two runs that are already in order instead of merging them. Shell sort is gone.
- **A heap keyed by a value, not by a function.** `heap_push(h, key, item)` needs no struct and no comparison function for the usual cases (Dijkstra, the k smallest, events by time), which is where the tokens go.

**Measured**, pinned to one performance core, `docs/bench/micro.lych` before and after:

| Operation | Before | After |
|---|---|---|
| find rare | 580 ms | 84 ms |
| find byte | 333 ms | 18 ms |
| find near miss | 63 ms | 9 ms |
| split lines | 59 ms | 19 ms |
| split words | 40 ms | 28 ms |
| replace | 96 ms | 75 ms |
| contains short | 6 ms | 5 ms |
| upper lower | 138 ms | 26 ms |
| str equal | 184 ms | 55 ms |
| map int insert | 50 ms | 49 ms |
| map int lookup | 51 ms | 57 ms |
| map seq keys | 77 ms | 77 ms |
| map str | 54 ms | 44 ms |
| map delete 10k of 20k | 944 ms | 0 ms |
| map churn 30k | 16 ms | 1 ms |
| sort ints random 1M | 163 ms | 19 ms |
| sort ints sorted 1M | 15 ms | 1 ms |
| sort ints few keys 1M | 30 ms | 14 ms |
| sort strs | 205 ms | 68 ms |
| sort_by int key 1M | 95 ms | 40 ms |
| sort cmp 1M | 21 ms | 21 ms |
| str(int) 3M | 168 ms | 83 ms |
| parse_int 3M | 52 ms | 56 ms |
| str(float) 200k | 39 ms | 39 ms |
| parse_float 200k | 16 ms | 31 ms |
| fmt(x, 2) 200k | 20 ms | 14 ms |
| str(short float) 200k | 28 ms | 10 ms |
| push 2M | 13 ms | 16 ms |
| join 1M | 12 ms | 14 ms |
| s = s + x 20k | 39 ms | 38 ms |
| interpolate 1M | 167 ms | 103 ms |

**The standard modules** went through the same treatment, one script each. std/time, std/encoding, std/csv, std/url and the digests agreed with Python except for six bugs (two in dates at the ends of the int range, two in the regex parser, two in URLs). std/regex is a Pike machine, so one search is linear in the text; it was measured on 24 patterns built to defeat backtracking, and made about 3 times faster by giving a search one working memory and by skipping to the bytes a match can start with. Where a loop's body can match nothing, as in `(a*)*`, it gives a correct leftmost match that is not always the one Python or JavaScript pick (229 of 131,392 pairs); following either exactly would mean splitting states, and the difference is documented instead.

**Not done.** Substrings that share the text they come from: `split` still allocates each piece ([BACKEND.md](../BACKEND.md#where-linux-and-short-texts-lost-time) has what that costs now, and why sharing would not pay). Removal of bounds checks. One lookup instead of two for `m[k] = (m[k] or 0) + 1`. Float arithmetic in SSE registers, which is what std/math now waits for.
