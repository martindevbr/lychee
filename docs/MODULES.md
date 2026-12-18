# Standard library modules

Modules beyond the core. Each is written in Paxel, has no `extern` declarations and works on any operating system. Import one with `import "std/name"`. `paxel summary std/name` prints its signatures. Names starting with `__` inside a module are internal.

## std/math

Float functions. Angles are in radians. Absolute error is below 1e-12 on ordinary inputs. Overflow gives `inf` and a domain error gives `nan`. `sqrt`, `floor`, `ceil`, `round`, `min`, `max` and `abs` are in the core.

```
PI                                  3.141592653589793 (constant)
E                                   2.718281828459045 (constant)
pow(x float, y float) float         x to the power y; a negative x needs a whole y, else nan
exp(x float) float                  e to the power x
ln(x float) float                   natural logarithm; 0 gives -inf, negative gives nan
log10(x float) float                base 10 logarithm; exact for powers of ten
sin(x float) float                  cos(x float) float      tan(x float) float
atan(x float) float                 in (-pi/2, pi/2)
atan2(y float, x float) float       angle of the point (x, y), in (-pi, pi]; y comes first
gcd(a int, b int) int               greatest common divisor, never negative; gcd(0, 0) is 0
clamp(x int, lo int, hi int) int    x limited to lo..hi
clamp_float(x float, lo float, hi float) float
```

The constants are functions because the compiler accepts only int, text and bool in `const`. `sin`, `cos` and `tan` lose accuracy beyond about a million radians.

## std/time

```
struct Date { year int, month int, day int, hour int, minute int, second int, weekday int }
```

`weekday` is 0 for Sunday up to 6 for Saturday. All times are UTC in the proleptic Gregorian calendar.

```
date_from_unix(t int) Date              seconds since 1970-01-01; negative values work
date_to_unix(d Date) int                ignores weekday; fields out of range carry over
date_iso(d Date) str                    2026-12-18T20:43:56Z
date_parse_iso(s str) !Date             2026-12-18, 2026-12-18T20:43:56 or with a final Z; a space may replace T; fields are checked
weekday_name(weekday int) str           "Sunday" to "Saturday", "" when out of range
month_name(month int) str               "January" to "December", "" when out of range
days_in_month(year int, month int) int  0 when month is not 1..12
is_leap_year(year int) bool
```

## std/encoding

```
hex_encode(data []byte) str             lower-case, two characters per byte
hex_decode(s str) ![]byte               accepts either case; odd length or other characters fail
base64_encode(data []byte) str          standard alphabet with = padding
base64_decode(s str) ![]byte            fails on bad length, bad characters, misplaced padding or non-zero trailing bits
base64url_encode(data []byte) str       alphabet with - and _, no padding
base64url_decode(s str) ![]byte         fails on =, the standard + and / characters, bad length or non-zero trailing bits
```

## std/hash

```
sha256(data []byte) []byte              the 32-byte digest
sha256_hex(s str) str                   digest of the text as 64 hex characters
fnv1a(s str) int                        32-bit FNV-1a of the text bytes, from 0 to 4294967295
```

## std/csv

```
csv_parse(text str) ![][]str            RFC 4180 rows of fields
csv_text(rows [][]str) str              one row per line, LF line ends, quotes only where needed
```

`csv_parse` accepts LF or CRLF, quoted fields with `""` for a quote, and commas and line breaks inside quotes. A final line break adds no row. An empty line is a row holding one empty field. It fails on an unterminated quote, text after a closing quote, and a quote inside an unquoted field. The error names the line.
