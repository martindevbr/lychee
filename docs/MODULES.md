# Standard library modules

Modules beyond the core. Each is written in Lychee, has no `extern` declarations and works on any operating system. Import one with `import "std/name"`. `lychee summary std/name` prints its signatures. Names starting with `__` inside a module are internal.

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

## std/regex

Regular expressions. The pattern is compiled to a small program and run with a simulation that advances all candidate paths together, one byte at a time. The time is at most the text length times the program size, so patterns such as `(a*)*b` or `(a|aa)+$` cannot blow up. The result is the one a backtracking engine gives: the leftmost match, greedy and lazy quantifiers respected, and for alternation the first branch that leads to a match.

```
struct Regex { ... }                    a compiled pattern; reuse it
struct Match { start int, end int, text str, groups []str }
regex_compile(pattern str) !Regex       errors name the position in the pattern
regex_match(re Regex, text str) bool    true when the pattern matches anywhere in the text
regex_find(re Regex, text str) ?Match   the leftmost match, or none
regex_find_all(re Regex, text str) []Match
regex_replace(re Regex, text str, replacement str) str
regex_split(re Regex, text str) []str
```

`start` and `end` are byte offsets, `text` is `text[start..end]`. `groups[0]` is group 1, and a group that did not take part in the match is "". Groups are numbered by their opening parenthesis.

Syntax:

```
abc  .                 literal bytes; . is any byte except newline
[a-z0-9_]  [^abc]      classes and negated classes; ranges, and \d \w \s \D \W \S inside
\d \w \s \D \W \S      digits, [A-Za-z0-9_], space \t \n \r \f \v; the capital letters are the opposites
\n \t \r \f \v \xHH    control characters and a byte in hex
\. \\ \( \[ \$ ...     a backslash before any other punctuation gives that character
^  $                   start and end of the whole text (not of lines)
(...)  (?:...)         group with capture, group without capture
a|b                    alternation
* + ?  {n}  {n,}  {n,m}   repeat; add ? after any of them to make it lazy: *? +? ?? {n,m}?
```

In a class a leading `]` and a leading or trailing `-` are literal. A `{` that does not start a valid `{n}`, `{n,}` or `{n,m}` is a literal `{`. Not supported: back references, lookahead, flags and word boundaries. Matching is by bytes, so a quantifier after a multi-byte character applies to its last byte only; wrap the character in a group to repeat it.

In `regex_replace`, `$0` is the whole match, `$1` to `$9` are groups (nothing when the group does not exist or did not take part) and `$$` is a dollar sign. Every match is replaced, empty ones included: `a*` on `baac` with `-` gives `-b--c-`. `regex_find_all` moves on by one byte after an empty match. `regex_split` returns the text between matches and ignores empty matches.

Compile errors: `regex: missing ) for the group opened at position 3`, `unmatched )`, `nothing to repeat` (a quantifier with nothing before it, after another quantifier, or after `^` or `$`), `missing ]`, `range out of order`, `bad range`, `unknown escape \q`, `trailing backslash`, `\x needs two hex digits`, `unsupported group syntax`, `repeat range out of order`, `repeat count too large (limit 1000)`, `groups nested too deeply` (limit 200) and `pattern too large` (limit 100000 instructions, for patterns like `((a{1000}){1000})`). Each ends with `at position N`, counted in bytes from 0.

An empty iteration of a loop is cut off, so `(a*)*` on `b` leaves group 1 unset instead of empty.

## std/template

A small text template engine, meant for HTML.

```
template_render(source str, values map[str]str) !str
template_render_list(source str, values map[str]str, lists map[str][]map[str]str) !str
```

```
{{name}}                 the value, with & < > " and ' escaped
{{{name}}}               the value as it is
{{#items}}...{{/items}}  the body once for each element of the list `items`
{{^items}}...{{/items}}  the body when the list is empty or not in `lists`
```

Spaces inside the braces are ignored: `{{ name }}`. Inside a section the element's values are searched first, then those of the enclosing sections, then `values`. Sections can be nested and the same list can be used at several levels. A section whose list is missing renders nothing. Inserted values are never searched for tags. There is no way to write a literal `{{`.

The whole template is checked before anything is rendered. Errors give the byte position of the tag: `template: unknown name 'x' at position 12`, `unclosed tag`, `empty name`, `section {{/b}} closes {{#a}} opened at position 0`, `section {{/a}} was never opened` and `section {{#a}} is never closed`. `template_render` is `template_render_list` with no lists.

## std/url

```
struct Url { scheme str, host str, port int, path str, query str, fragment str }
url_parse(s str) !Url
url_text(u Url) str
url_encode(s str) str                   percent-encodes everything except A-Z a-z 0-9 - _ . ~
query_parse(query str) map[str]str      decoded keys and values
query_text(values map[str]str) str      encoded, in the map's order
```

`url_parse` reads `scheme:[//host[:port]]path[?query][#fragment]`. The scheme is made lower case. The other parts are kept as written and not decoded; `query` and `fragment` do not include the `?` and `#`. `port` is 0 when absent. An IPv6 host keeps its brackets. A URL with no `//` after the scheme, such as `mailto:ann@example.com`, has an empty host and the rest in `path`. A relative URL, user information (`name:password@`), spaces and control characters are errors. A host is required except for `file:`. Errors name the position: `url: invalid port at position 9`.

`url_text` writes `//` when there is a host or a port, or the scheme is `file`, and leaves out an empty query or fragment. For a parsed URL it returns the same text, except for the lower-case scheme and the empty parts it drops.

`url_encode` writes `%XX` with capital hex digits and works byte by byte, so non-ASCII text becomes its UTF-8 bytes. A space is `%20`.

`query_parse` ignores one leading `?` and empty pieces, turns `+` and `%XX` into the bytes they stand for (a `%` not followed by two hex digits stays), gives a key without `=` the value "", and keeps the first value of a repeated key, as `query_get` in std/http does. `url_decode` and `query_get` are in std/http.
