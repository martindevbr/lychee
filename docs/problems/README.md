# Ten math and logic problems, in Lychee and in Python

Each problem has a `.lych` and a `.py` file that print the same text. The inputs are made inside the programs by a fixed formula, so there are no input files. Each side is written the way that language is normally written: the Python files use `heapq`, `bisect`, `fractions`, `pow(a, b, m)` and its unlimited ints, and the Lychee files use `std/math`, `std/heap` and the core functions.

| Problem | Lychee tokens | Python tokens | Lychee ms | Python ms |
|---|---:|---:|---:|---:|
| 01_primes | 253 | 236 | 29 | 188 |
| 02_gcd_lcm | 428 | 304 | 7 | 47 |
| 03_fibonacci | 595 | 337 | 9 | 29 |
| 04_matrix | 650 | 481 | 19 | 328 |
| 05_binary_search | 609 | 565 | 58 | 1047 |
| 06_sorting | 736 | 679 | 34 | 162 |
| 07_nqueens | 243 | 243 | 12 | 252 |
| 08_knapsack | 517 | 471 | 21 | 159 |
| 09_dijkstra | 698 | 568 | 24 | 169 |
| 10_modular | 968 | 855 | 29 | 445 |
| total | 5697 | 4739 | 242 | 2826 |

To run it, build the compiler with `cargo build --release`, install the tokenizer with `pip install tiktoken`, and run `python docs/problems/run.py`. The script stops at the first problem whose two programs print different text or whose tests fail, and prints the table above when all ten pass. A single problem can be tried by hand with `lychee run docs/problems/07_nqueens.lych` and `lychee test docs/problems/07_nqueens.lych`.

Tokens are counted over the whole source file, comments and tests included, with the o200k_base tokenizer, the same one `docs/tokens/count.py` uses. Other models split text differently, so the counts are good for comparing the two columns and not as exact costs. Times are the median of 5 runs of the whole process, start to exit, pinned to one core at high priority as `docs/bench/measure.py` does, with the two languages taking turns. The Lychee program is compiled once with `lychee build` and only the executable is timed. Python is CPython 3.13 and its time includes starting the interpreter. The numbers are from one Windows 11 notebook and will differ on another machine.
