# 6. Typed JSON and data mapping

Before this, a program that read JSON walked a `Json` tree with `match` and wrote the copy into its structs by hand. The [API client sample](../tokens/api-0.10.lych) spends four helper functions and a nested `field(field(it, "user"), "login")` on it, and a missing or mistyped field silently becomes `""` or `0`.

**Call form.** Measured with `o200k_base`:

| Form | Tokens |
|---|---|
| `u := json_decode[User](../text)?` | 9 |
| `var u User = json_decode(text)?` | 8 |
| `u := User.from_json(text)?` | 7 |
| `u = User(**json.loads(text))` (Python) | 8 |
| `let u: User = serde_json::from_str(&text)?;` (Rust) | 14 |
| `var u User` + `json.Unmarshal([]byte(text), &u)` (Go) | 15 |

`User.from_json` is the shortest, but it is a method on a type, which Lychee has nowhere else, and a model would then expect `User.to_json`, `User.parse` and so on. A generic function with its type in brackets reuses what the language already has (`fn first[T]`, `Pair[int, str]`) and is what Go 1.18 and TypeScript programmers write. So calls may now give type arguments explicitly, `name[A, B](../args)`, for every generic function, and the type can also come from where the value goes: `var u User = json_decode(text)?`, `return json_decode(text)` in a function that returns `!User`, `append(users, json_decode(t)?)` and an argument of a known type. A call written `u := json_decode(text)?` gets E018 with both forms in its fix. `json_encode(v)` takes the type from its argument.

**Decisions.**

- *Field names are the keys, 1:1.* Lychee accepts any identifier as a field name, so a camelCase API is decoded with `avatarUrl str` (4 tokens). A rename tag such as Go's `` `json:"avatarUrl"` `` costs 10 tokens per field, Rust's `#[serde(rename = ...)]` 15, and both are one more thing to get right. `type`, the most common key that is a keyword elsewhere, is a valid field name. Keys that are Lychee keywords (`fn`, `in`, `for`, `match`, `if`, `else`, `struct`...) cannot be fields; none appeared in the APIs looked at (GitHub, Stripe, OpenAI responses), so no tag was added. Decode into a `Json` field when a key cannot be a name.
- *A missing field is an error, unless its type is optional.* Zero values would hide a misspelled field name, which is the mistake a model is most likely to make with an API it has not seen; the error `field "user.login": missing` names it on the first run. Unknown keys are skipped, so a struct lists only what the program uses.
- *Optionals.* `none` is written as `null`; reading accepts `null` or a missing key. Optionals of int, float and bool do not exist in Lychee, so a number that may be absent needs a `Json` field or a sentinel. This is the main gap left.
- *Enums* follow serde's default form: `"Empty"`, `{"Circle": 1.5}`, `{"Rect": [2, 3]}`. It is the most common tagged form in existing JSON and reads back without ambiguity.
- *Floats* are read with correct rounding and written with the fewest digits that read back to the same value, as JavaScript does, using big integers where 64 bits are not enough. Cross-checked against Python's `repr` on 20,000 random doubles over the whole range: no difference. `json_text` uses the same writer, so `Json` numbers no longer lose digits. Integers are read exactly up to the 64-bit limits; a larger one is an error, not a rounded value.
- *Errors* are `!` failures with a path: `field "items[2].price": expected float, found string`; syntax errors give the byte position. Nesting deeper than 500 levels fails instead of overflowing the stack.

**Implementation.** The checker writes an encoder and a decoder for each struct and enum it meets, as Lychee source, and checks them like instances of generic functions; lists, maps and optionals use generic functions of std/json, and numbers, text and bools are plain functions there. Nothing is looked up at run time. Decoding reads the text once, straight into locals and then the struct: keys are compared in place without allocating, strings without escapes are one copy, unknown values are skipped without building anything. On 20,000 orders (5.3 MB, nested objects and lists, [docs/bench/json_typed.lych](../bench/json_typed.lych)), on the same laptop in one session:

| | ms |
|---|---|
| `json_decode[[]Order]` | 40 |
| `json_parse` and a copy by hand | 250 |
| `json_parse` alone | 220 |
| `json_encode` | 32 |
| Python 3.13 `json.loads` and dataclasses | 833 |
| Python `json.loads` alone (C code) | 363 |
| Python `asdict` and `json.dumps` | 556 |

Serde was not measured: Lychee has no access to crates.

**Tokens.** The API client ([api.lych](../tokens/api.lych)) went from 422 tokens to 338 (20% fewer) and has no helper functions left; Python with plain dicts ([api.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/tokens/api.py)) is 227, a third shorter again, because it declares no types and checks nothing. The blog backend with rows and forms as structs ([blog.lych](../tokens/blog.lych)) is 643 tokens against 621 before ([blog-0.10.lych](../tokens/blog-0.10.lych)): the struct declarations cost more than `db_json` and `query_get` saved, in exchange for numbers that are JSON numbers and form fields that are checked.

**Forms and database rows.** Both are text, so the same conversion runs in a loose mode: strings are read as numbers and bools, and missing fields are zero (an unchecked checkbox is false, a field added to a struct later is empty in old rows). `form_decode[T](../body)` is in std/json so that a web module can call it. `db_insert` and `db_update` take a struct as well as a `map[str]str`, and `db_select_as[T]` and `db_row_as[T]` read rows as structs. Rows stay flat: the checker accepts only structs of int, float, bool, byte, str and ?str fields there, and says so at compile time.
