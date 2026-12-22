# Typed JSON

`json_decode[T]` and `json_encode` work on any type: the compiler writes an encoder and a decoder for each struct and enum, and decoding reads the text once, straight into the structs. On 20,000 orders of an API response (5.3 MB of nested objects and lists, [docs/bench/json_typed.lych](../bench/json_typed.lych) and [json_typed.py](../bench/json_typed.py)), one laptop, one session:

| | Lychee | Python 3.13 |
|---|---|---|
| Into structs | 40 ms (`json_decode`) | 833 ms (`json.loads` and dataclasses) |
| Through a tree, then copied by hand | 250 ms (`json_parse`) | |
| Tree only | 220 ms | 363 ms (`json.loads`, C code) |
| Encode | 32 ms | 556 ms (`asdict` and `json.dumps`) |

Floats are read with correct rounding and written with the fewest digits that read back exactly; on 20,000 random doubles over the whole range the output matched Python's `repr`. Rust's serde could not be measured, since the compiler has no crates.

In tokens, an API client that fetches issues with nested users, labels and an optional milestone ([api.lych](../tokens/api.lych)) is 338 tokens against 422 with the `Json` tree ([api-0.10.lych](../tokens/api-0.10.lych)), but Python with plain dicts ([api.py](../tokens/api.py)) is 227: Python declares no types and checks nothing, while the Lychee program fails with `field "user.login": missing` when the API does not match. The blog backend with forms and rows as structs is 643 tokens against 621 with maps. The choices behind the API are in [docs/RESEARCH.md](../RESEARCH.md).
