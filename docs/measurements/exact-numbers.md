# Big integers, fractions, decimals and time zones

Part of [the measurements](../MEASUREMENTS.md). std/big, std/decimal and std/time against Python, December 2026.

## Correct results

Random cases and edges, with the same answer asked of Python. Zero differences in the last run of each, on Windows and on Linux:

| Script | Against | Cases in one run |
|---|---|---:|
| `tests/tools/diff_big.py` | `int`, `math`, `fractions.Fraction`, float conversion | 85,000 |
| `tests/tools/diff_decimal.py` | `decimal`, ties in seven kinds of rounding | 115,000 |
| `tests/tools/diff_zone.py` | `zoneinfo` over 597 zones at their changes and up to the year 9999, `datetime`, `email.utils` | 140,000 |
| `tests/tools/diff_time.py` | `datetime`, the calendar alone | 302,000 |

On Linux the data of the system gives the same as Python for every zone. On Windows it is older than tzdata 2026e: on an updated Windows 11 of December 2026, sampled every five days, 8 of 597 names differ in 2025 and 21 in 2026. Four of them are unknown there and `zone_load` fails (America/Coyhaique, Antarctica/Vostok, Asia/Kashgar, Asia/Urumqi). The others give a wrong hour in part of the year: in 2026 the zones of western and central Canada (Vancouver, Edmonton, Winnipeg and their aliases), America/Havana, America/Scoresbysund, Africa/Casablanca, Africa/El_Aaiun, Asia/Almaty, Asia/Qostanay and Antarctica/Casey. The ICU library alone would also be wrong for Africa/Cairo, America/Asuncion and America/Nuuk; the registry corrects those.

## Speed of std/big

Microseconds, the lowest of three runs in turns with CPython 3.13, on a Windows 11 desktop (Ryzen 5 5600GT) that other work kept busy, so differences below 20% say nothing. A limb is 30 bits, 9 digits, in both.

| Limbs | Digits | product, Lychee | Python | division | Python | text | Python | reading | Python |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 9 | 0.04 | 0.07 | 0.11 | 0.11 | 0.09 | 0.11 | 0.08 | 0.11 |
| 4 | 36 | 0.10 | 0.12 | 0.37 | 0.19 | 0.32 | 0.15 | 0.21 | 0.16 |
| 16 | 144 | 0.28 | 0.38 | 1.0 | 0.57 | 0.98 | 0.53 | 0.69 | 0.45 |
| 64 | 578 | 2.7 | 5.1 | 6.6 | 5.1 | 9.1 | 5.2 | 3.4 | 2.6 |
| 256 | 2,300 | 25 | 48 | 65 | 70 | 77 | 73 | 46 | 27 |
| 1,024 | 9,200 | 237 | 415 | 512 | 816 | 646 | 623 | 356 | 357 |
| 4,096 | 37,000 | 1,290 | 4,100 | 4,230 | 7,260 | 5,530 | 6,330 | 3,330 | 3,270 |
| 20,000 | 181,000 | 12,700 | 40,600 | 49,000 | 88,900 | 65,000 | 63,300 | 25,900 | 40,200 |
| 100,000 | 903,000 | 54,000 | 585,000 | 335,000 | 1,180,000 | 512,000 | 371,000 | 170,000 | 528,000 |

- Products are 1.2 to 1.9 times as fast as in Python up to 2,000 limbs, and from there the transforms pull away: 11 times at 100,000 limbs and about 40 times at a million (0.53 s against 22 to 25 s).
- After 0.44 (25 December 2026, numbers of 1, 4, 16 and 64 limbs divided into twice as many bits): division 0.05, 0.10, 0.36 and 3.0 us against 0.06, 0.13, 0.44 and 4.3 in Python; text 0.05, 0.11, 0.44 and 4.5 against 0.08, 0.12, 0.41 and 4.3. Before: 0.06, 0.20, 0.56, 3.7 and 0.05, 0.13, 0.50, 5.0.
- Before that, division, text and gcd of short numbers take 1.1 to 2 times as long as in Python: each step makes new lists, where Python has one block for a number. Long text is slower than in Python, which uses the transforms of its decimal module for it.
- `big_pow_mod` with 2,048-bit numbers takes as long as Python's `pow`, 14 against 17 ms.

## Tokens

o200k_base, whole files. The operators of the third column do not exist: it is what the same program would take if structs had them.

| Program | Lychee | Python | with operators and `${x}` |
|---|---:|---:|---:|
| [F(1000) and more](../problems/03_fibonacci.lych) | 381 | 337 | 370 |
| [sums of fractions](../problems/02_gcd_lcm.lych) | 319 | 284 | 300 |
| an invoice from JSON with discount, tax and three parts | 250 | 205 | 221 |

A single formula shows the difference more: `(a * a + b * b) / (c - big(1))` is 16 tokens, and `big_div(big_add(big_mul(a, a), big_mul(b, b)), big_sub(c, big(1)))` is 24.
