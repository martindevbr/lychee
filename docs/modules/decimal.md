# std/decimal

Exact decimal numbers, for money: `0.1 + 0.2` is `0.3`. Sums and products never round, whatever their length; a division says how many places it keeps and how it rounds.

```
dec(x) Decimal                          from text, an int or a float: dec("19.90"), dec(3), dec(0.1); anything else stops the program
dec_parse(s str) !Decimal               for text from outside: "-12.50", "12", "1.5e3"
dec_typed(s str) !Decimal               what a person types: "12,50", "1.234,56"
dec_text(x) str                         the same as str(x): the shortest text, without exponent: "12.5"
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
	price := dec(19.90)
	total := price * 3
	tax := dec_round(total * 0.175, 2, HalfUp)
	println(dec_fmt(total + tax, 2))        // 70.15
}
```

- **Operators:** `+`, `-`, `*`, `+=` and the comparisons work on two Decimals, and on one and an int. `sum`, `min`, `max`, `abs` and `sort_by(xs, x => x.price)` take them too. `/` is an error, since nobody says how many places to keep: `dec_div(a, b, 2, HalfUp)`, or `dec_split` to share an amount.
- **A literal is a Decimal where one is expected**, digit by digit as it is written, never by way of a float: `Item{price: 19.90}`, `price > 0.5`, `[]Decimal{1, 2.5}`, `return 0`. A float variable is not: `dec(f)` takes the digits that it prints. `x Decimal = 0.1 + 0.2` is a sum of floats and an error; write `dec(0.1) + 0.2`.
- **A Decimal is a number, not a text**: `dec("1.50") == 1.5`. `str(x)`, `"${x}"` and `println` give `1.5`, also inside a struct or a list; the places to show are given to `dec_fmt`.
- **It can be a field** wherever a struct goes in or out, and nothing is rounded on the way:

| | |
|---|---|
| JSON | written as text, `"12.5"`, since JavaScript and most others read a JSON number as a float; read from a text or a number, digit by digit. A program that insists on a number gets a `float` field with `dec_float(x)` |
| rows of [std/db](db.md) | kept as `12.5`. `min`, `max` and `order` compare it as a number, below zero and with fractions too, also through an index, and `sum` adds exactly. `eq: price` finds 100 for `100.00` too, also through an index, while `eq` with a `str` compares texts; `group` and `join` go by the number in `db_select_as[T]` when `T` has the field as a `Decimal` |
| rows of [std/postgres](postgres.md) | a `numeric` column |
| [std/wire](wire.md), std/app | its text; one that is no number is refused |
| forms, [CSV](csv.md), `bind` of [std/ui](ui.md) | what a person types, as `dec_typed` reads it |
| [xlsx](xlsx.md) | a number up to 15 digits, text above, for a spreadsheet keeps no more |

- **`dec_typed`** takes a point or a comma: `12,50`, `12.50`, `1.234,56`, `1,234.56`, `1 234,5`, with marks and spaces only before each three digits. A single point is a decimal point in a form or a CSV file, so `1.234` is 1.234 there; `1,234` is refused, because it may be a thousand or one, until the program says which sign stands before the decimals: `form_decode_with[Item](text, ",")`, `csv_row_with[Item](c, ",")`. `dec_typed` itself refuses both. In a page with `bind` the language of the page decides.
- **Older databases** that keep cents in an `int` field go on as they are: `dec_of_units(row.cents, 2)`. A field that already has amounts as text can become a `Decimal` field without a change of the rows.
- An exponent beyond 10,000 in a text is refused, so that a short text cannot ask for a huge number.
- Up to 18 digits a Decimal is two ints. Longer ones are exact too, only slower.

`tests/tools/diff_decimal.py` compares it with Python's `decimal`, with ties in every kind of rounding.
