# std/decimal

Exact decimal numbers, for money: `0.1 + 0.2` is `0.3`. Sums and products never round, whatever their length; a division says how many places it keeps and how it rounds.

```
dec(x) Decimal                          from text, an int or a float: dec("19.90"), dec(3), dec(0.1); anything else stops the program
dec_parse(s str) !Decimal               for text from outside: "-12.50", "12", "1.5e3"
dec_text(x) str                         the shortest text, without exponent: "12.5"
dec_fmt(x, places) str                  exactly that many places: "12.50"; rounds with HalfEven
dec_group(x, places, thousands, point)  dec_group(x, 2, ".", ",") is "1.234.567,50"

dec_add(a, b)  dec_sub(a, b)  dec_mul(a, b)  dec_neg(x)  dec_abs(x)  dec_pow(x, n int)  dec_sum(xs []Decimal)
dec_round(x, places, how Rounding)      places below 0 round tens, hundreds and so on
dec_div(a, b, places, how Rounding)     rounded once, from the exact quotient
dec_split(x, n, places) []Decimal       n parts that add up to x: 100 in 3 is 33.34 33.33 33.33
dec_cmp(a, b) int  dec_less(a, b) bool  dec_sign(x) int

dec_of_units(1250, 2)  dec_units(x, 2)? 12.5 from an amount in cents, and back; fails when x has more places
dec_float(x) float                      the nearest float
```

| Rounding | 2.5 | -2.5 | 2.51 | |
|---|---:|---:|---:|---|
| `HalfUp` | 3 | -3 | 3 | the nearest; 5 away from zero |
| `HalfEven` | 2 | -2 | 3 | the nearest; 5 to the even digit |
| `HalfDown` | 2 | -2 | 3 | the nearest; 5 toward zero |
| `RoundUp` | 3 | -3 | 3 | away from zero |
| `RoundDown` | 2 | -2 | 2 | toward zero |
| `RoundCeil` | 3 | -2 | 3 | to the larger number |
| `RoundFloor` | 2 | -3 | 2 | to the smaller number |

```
import "std/decimal"

fn main() {
	price := dec("19.90")
	total := dec_mul(price, dec(3))
	tax := dec_round(dec_mul(total, dec("0.175")), 2, HalfUp)
	println(dec_fmt(dec_add(total, tax), 2))        // 70.15
}
```

- **A Decimal is a number, not a text**: `dec("1.50") == dec("1.5")`. The places to show are given to `dec_fmt`.
- **JSON and database rows**: declare the field as `str`, write `dec_text(x)` and read `dec(item.price)`, or `dec_parse(item.price)?` when the text comes from outside. A Decimal itself is a struct, and a row refuses it. A service that sends the price as a JSON number is read into a `float` field: `dec(x)` takes the digits that the float prints as, which are those of the text up to 15 digits. `dec_float(x)` in a `float` field writes a number in the same way. Longer JSON numbers must come as text.
- **To sort or filter rows by an amount, store whole units in an `int` field**: `dec_units(x, 2)?` cents, read with `dec_of_units(row.cents, 2)`. std/db compares whole numbers as numbers, and other text such as `"9.50"` byte by byte ([order of values](db.md)).
- An exponent beyond 10,000 in a text is refused, so that a short text cannot ask for a huge number.
- std/big comes with it: `x.units` is a Big, and the number is `x.units / 10^x.places`.

`tests/tools/diff_decimal.py` compares it with Python's `decimal`, with ties in every kind of rounding.
