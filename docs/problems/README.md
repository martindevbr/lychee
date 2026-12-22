# Ten math and logic problems, in Lychee and in Python

Each problem has a `.lych` and a `.py` file that print the same text. The inputs are made inside the programs by a fixed formula, so there are no input files. Each side is written the way that language is normally written: the Python files use `heapq`, `bisect`, `fractions`, `pow(a, b, m)` and its unlimited ints, and the Lychee files use `std/math`, `std/heap` and the core functions.

| Problem | Lychee tokens | Python tokens | Lychee ms | Python ms |
|---|---:|---:|---:|---:|
| 01_primes | 253 | 236 | 28 | 189 |
| 02_gcd_lcm | 325 | 284 | 9 | 47 |
| 03_fibonacci | 381 | 337 | 6 | 26 |
| 04_matrix | 644 | 481 | 18 | 332 |
| 05_binary_search | 609 | 565 | 53 | 1008 |
| 06_sorting | 736 | 679 | 24 | 146 |
| 07_nqueens | 243 | 243 | 14 | 244 |
| 08_knapsack | 517 | 471 | 18 | 151 |
| 09_dijkstra | 694 | 568 | 21 | 151 |
| 10_modular | 841 | 855 | 32 | 430 |
| total | 5243 | 4719 | 223 | 2724 |

To run it, build the compiler with `python tools/build.py`, install the tokenizer with `pip install tiktoken`, and run `python docs/problems/run.py`. The script stops at the first problem whose two programs print different text or whose tests fail, and prints the table above when all ten pass. A single problem can be tried by hand with `lychee run docs/problems/07_nqueens.lych` and `lychee test docs/problems/07_nqueens.lych`.

Tokens are counted over the whole source file, comments and tests included, with the o200k_base tokenizer, the same one `docs/tokens/count.py` uses. Other models split text differently, so the counts are good for comparing the two columns and not as exact costs. Times are the median of 5 runs of the whole process, start to exit, pinned to one core at high priority as `docs/bench/measure.py` does, with the two languages taking turns. The Lychee program is compiled once with `lychee build` and only the executable is timed. Python is CPython 3.13 and its time includes starting the interpreter. The numbers are from one Windows 11 notebook and will differ on another machine.

The times of problems 2 and 3 are those of their first form, which had its own big numbers and fractions; with std/big they take as long, 8 ms each.

Lychee takes 11% more tokens over the ten and runs 12 times faster. Before std/big existed it was 17%: problem 3 took 589 tokens and problem 2 took 428. The extra tokens are in three places: numbers of any size and fractions are functions here (`big_add(a, b)`, `big_text(x)`) and operators in Python, which costs 11 to 19 tokens in each of the two problems; functions that return two values, which become a struct or a list; and loops that step by more than one or count down, which are `while` loops. Writing these solutions led to `make([]T, n, value)`, `join` and `sum` over any numbers, `inv_mod`, `%=` and clearer messages for `a, b = b, a`, `(int, int)` and `~x`; the table is from after those changes (5,697 tokens before them).
