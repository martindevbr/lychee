# Typed JSON

`json_decode[T]` and `json_encode` work on any type: the compiler writes an encoder and a decoder for each struct and enum, and decoding reads the text once, straight into the structs. On 20,000 orders of an API response (5.3 MB of nested objects and lists, [docs/bench/json_typed.lych](../bench/json_typed.lych) and [json_typed.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/json_typed.py)), one laptop, one session:

With 0.20 on a desktop with a Ryzen 5 5600GT and nothing else running, medians of eleven runs; Windows and Linux are the same:

| | Lychee 0.20 | Python 3.13, Linux |
|---|---|---|
| Into structs | 10 ms (`json_decode`) | 134 ms (`json.loads` and dataclasses) |
| Through a tree, then copied by hand | 78 ms (`json_parse`) | |
| Tree only | 45 ms | 67 ms (`json.loads`, C code) |
| Encode | 6 ms | 162 ms (`asdict` and `json.dumps`) |

With an early version on a laptop, so not to be compared with the table above:

| | Lychee | Python 3.13 |
|---|---|---|
| Into structs | 40 ms (`json_decode`) | 833 ms (`json.loads` and dataclasses) |
| Through a tree, then copied by hand | 250 ms (`json_parse`) | |
| Tree only | 220 ms | 363 ms (`json.loads`, C code) |
| Encode | 32 ms | 556 ms (`asdict` and `json.dumps`) |

Floats are read with correct rounding and written with the fewest digits that read back exactly; on 20,000 random doubles over the whole range the output matched Python's `repr`.

After 0.18, beside Go 1.27 `encoding/json` and Rust's serde_json 1.0.154, one core of a desktop in use by others, Linux. Million cycles for 20 rounds, medians of five runs in turns, with serde_json; the last column is the best time of Go for one round:

| | Lychee read, write | serde_json read, write | Go read, write |
|---|---|---|---|
| 20,000 orders, 5.3 MB | 2,303, 906 | 2,571, 808 | 94 ms, 37 ms |
| 50,000 short texts with escapes | 1,093, 502 | 630, 246 | 25 ms, 7 ms |
| 3,000 texts of 1,800 letters | 269, 239 | 145, 280 | 8 ms, 8 ms |
| 200,000 whole numbers and 200,000 floats | 1,792, 1,941 | 1,310, 677 | 46 ms, 24 ms |
| a tree of 131,071 nested structs | 1,883, 438 | 1,427, 467 | 53 ms, 24 ms |

On 25 December 2026, after 0.44, on Windows, one core, best of nine rounds, in milliseconds, with serde_json 1:

| | 0.44 read, write | now read, write | serde_json read, write |
|---|---|---|---|
| 50,000 short texts with three escapes each | 4.4 to 4.8, 2.8 to 3.0 | the same, 1.0 | 4.4, 1.4 |
| 50,000 short texts without | 0.8, 0.8 | the same, 0.6 | 3.0, 1.0 |
| 200,000 whole numbers | 2.0, 1.6 | the same | 2.7, 1.6 |
| 200,000 floats | 3.0, 4.6 | the same | 3.1, 4.4 |
| 3,000 texts of 1,800 letters | 1.2, 1.4 | the same | 2.5, 3.0 |
| a tree of 131,071 nested structs | 19 to 36, 2.2 | 11 to 14, 2.0 | 14 to 17, 5.7 |

The tree was a matter of memory and not of JSON: what was freed through many small lists came back in a mixed order, and each new object was a miss of the cache.

Of the older table: in time, the best of the same runs, Lychee reads all of these faster than Go (orders 22 ms) and writes the orders, the long texts and the tree faster, but the short texts (9 ms) and the numbers (39 ms before floats were written in one piece, a third less work since) more slowly.

In tokens, an API client that fetches issues with nested users, labels and an optional milestone ([api.lych](../tokens/api.lych)) is 338 tokens against 422 with the `Json` tree ([api-0.10.lych](../tokens/api-0.10.lych)), but Python with plain dicts ([api.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/tokens/api.py)) is 227: Python declares no types and checks nothing, while the Lychee program fails with `field "user.login": missing, expected str` when the API does not match. The blog backend with forms and rows as structs is 643 tokens against 621 with maps. The choices behind the API are in [docs/RESEARCH.md](../RESEARCH.md).
