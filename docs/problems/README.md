# Ten math and logic problems, in Lychee and in Python

Each problem has a `.lych` and a `.py` file that print the same text, and in `typed/` the Python program with types. The inputs are made inside the programs by a fixed formula, so there are no input files. The Python files and `run.py` are in [lychee-comparisons](https://github.com/martindevbr/lychee-comparisons/tree/main/docs/problems). Each side is written the way that language is normally written: the Python files use `heapq`, `bisect`, `fractions`, `pow(a, b, m)` and its unlimited ints, and the Lychee files use `std/math`, `std/heap` and the core functions.

| Problem | Lychee tokens | Python tokens | Python with types | Lychee ms | Python ms |
|---|---:|---:|---:|---:|---:|
| 01_primes | 247 | 236 | 242 | 28 | 189 |
| 02_gcd_lcm | 319 | 284 | 289 | 9 | 47 |
| 03_fibonacci | 381 | 337 | 350 | 6 | 26 |
| 04_matrix | 614 | 481 | 521 | 18 | 332 |
| 05_binary_search | 597 | 565 | 586 | 53 | 1008 |
| 06_sorting | 728 | 679 | 722 | 24 | 146 |
| 07_nqueens | 240 | 243 | 259 | 14 | 244 |
| 08_knapsack | 497 | 471 | 488 | 18 | 151 |
| 09_dijkstra | 678 | 568 | 602 | 21 | 151 |
| 10_modular | 838 | 855 | 893 | 32 | 430 |
| total | 5139 | 4719 | 4952 | 223 | 2724 |

The tokens were counted on 25 December 2026. The times are older: they were taken with the first form of these programs. Written in the forms of today (`xs := []`, `a, b int`, a struct on one line) the ten compile to the same machine code as before, only the line numbers in two of them differ, so the times stand until they are taken again on a quiet machine.

To run it, install Lychee (or build it with `lychee run tools/build.lych` in its repository), install the tokenizer with `pip install tiktoken`, and run `python docs/problems/run.py`. The script stops at the first problem whose two programs print different text or whose tests fail, and prints the table above when all ten pass; `--tokens` leaves the times out. A single problem can be tried by hand with `lychee run docs/problems/07_nqueens.lych` and `lychee test docs/problems/07_nqueens.lych`.

Tokens are counted over the whole source file, comments and tests included, with the o200k_base tokenizer, the same one `docs/tokens/count.py` uses. Other models split text differently, so the counts are good for comparing the two columns and not as exact costs. Times are the median of 5 runs of the whole process, start to exit, pinned to one core at high priority as `docs/bench/measure.py` does, with the two languages taking turns. The Lychee program is compiled once with `lychee build` and only the executable is timed. Python is CPython 3.13 and its time includes starting the interpreter. The numbers are from one Windows 11 notebook and will differ on another machine.

The times of problems 2 and 3 are those of their first form, which had its own big numbers and fractions; with std/big they take as long, 8 ms each.

Lychee takes 9% more tokens than Python over the ten, 4% more than Python with types, and runs 12 times faster.

**Python with types** ([typed](https://github.com/martindevbr/lychee-comparisons/tree/main/docs/problems/typed)) is the same program with the types that Lychee asks for: of parameters, results and fields. The `test_*` functions have none, as the test blocks of Lychee have none. No type checker has gone over these files: they run, print the same and pass their tests.

**Where the difference comes from.** Take away from the ten Lychee programs what Python does not write, one after the other: the types of parameters (46 tokens), those of results (33), `fn main` with its indentation (143), the braces (168) and what is left of typed empty lists (6). 4,743 tokens remain, against 4,719. So fewer tokens than untyped Python on such small programs cannot be reached without giving up types or braces, and Lychee keeps both: the types find mistakes before the program runs.

Before std/big existed the difference was 17%: problem 3 took 589 tokens and problem 2 took 428. Writing these solutions led to `make([]T, n, value)`, `join` and `sum` over any numbers, `inv_mod`, `%=` and clearer messages for `a, b = b, a`, `(int, int)` and `~x`. The totals were 5,697 tokens before those changes, 5,243 after them, and 5,139 in the forms of today.
