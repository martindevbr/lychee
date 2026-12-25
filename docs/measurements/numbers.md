# Numbers and algorithms

After 0.11 the numbers and the algorithms of the library were checked against Python and measured. [docs/RESEARCH.md](../research/09-numbers-and-the-algorithms-of-the-library.md) has what was wrong and what was decided; [docs/REFERENCE.md](../REFERENCE.md#numbers) has the rules.

```
python tests/tools/difftest.py               random int and float expressions, small programs, text of numbers
python tests/tools/diff_core.py              sorting, maps, text search
python tests/tools/math_accuracy.py          std/math against mpmath (pip install mpmath)
python docs/problems/run.py                  ten problems in Lychee and Python: output, tokens, time
```

- **Correctness.** `difftest.py` ran 400,000 cases over several seeds and `diff_core.py` 310,000 with no difference left. The first runs found the items now listed in the research notes: float text of six decimals, `parse_float` that added digits one by one, `round` and `fmt` rounding twice, the smallest int divided by -1, a biased `random`.
- **Accuracy of std/math**, largest error in units of the last place over 50,000 random inputs per function: 0.5 for `sqrt`, 0.55 to 0.87 for `exp expm1 ln log2 log10 pow sin cos tan asin acos atan cbrt`, 0.96 for `hypot`, 1.28 for `atan2`, 1.22 to 1.95 for `cosh sinh tanh`. Before, `exp` reached 3.9, `ln` 2.6, `atan` 4.0, `pow` over 1,000 on large results, and `sin`, `cos` and `tan` gave `nan` above about 1e19. Time per call, before and after: `exp` 155 to 54 ns, `ln` 105 to 45, `pow` 215 to 140, `sin` 96 to 37, `atan` 88 to 42.
- **Library speed**, `docs/bench/micro.lych` built with the compiler of 0.11 and with this one, median of three runs, pinned to one performance core (`docs/bench/pin.py`):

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

`find rare` looks 40 times for a 23-byte pattern that is not in 7 MB of text, `find near miss` is a pattern whose first 15 bytes match everywhere, `map delete` removes every second key of 20,000, `str(float)` prints floats of 16 and 17 digits (which the old code cut to six decimals). `parse_float` is slower than before on such text because it now rounds correctly; on short numbers it is the same.

- **Standard modules.** Seven more scripts (`tests/tools/diff_time.py` and the others of that name) compare std/time, std/encoding, std/hash, std/crypto, std/csv, std/url, std/template and std/regex with Python on a million cases in all. They found six bugs, listed in the changelog. `tests/tools/regex_linear.py` times one search on patterns that defeat backtracking engines: `(a*)*b`, `(a|aa)+$`, `(a+)+$` and `(.*)*x` take 3 to 4 ms on 100,000 bytes and ten times less on 10,000. The regex engine is about 3 times faster than in 0.11, `hex_encode` and `base64_encode` 5 to 9 times, RSA-2048 verification 3 times (27 to 9 ms for 50).
- **Ten problems** (primes, gcd and fractions, Fibonacci with big values, matrices, binary search, sorting with ties, n-queens, knapsack, Dijkstra, modular arithmetic), each solved in both languages with the same output: 5,139 tokens in Lychee against 4,719 in Python and 4,952 in Python with types (counted on 25 December 2026), and 0.22 s against 2.7 s for all ten. Lychee is shorter or equal on two of the ten. The rest of the difference is named in [docs/problems/README.md](../problems/README.md).
