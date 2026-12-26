# std/regex

Regular expressions. The pattern is compiled to a small program and run one path at a time as long as that takes few steps, and otherwise with a simulation that advances all candidate paths together, one letter at a time. The time is at most a multiple of the text length times the program size, also for all matches of a text, so patterns such as `(a*)*b` or `(a|aa)+$` cannot blow up. The result is the one a backtracking engine gives: the leftmost match, greedy and lazy quantifiers respected, and for alternation the first branch that leads to a match.

```
struct Regex { ... }                    a compiled pattern
struct Match { start int, end int, text str, groups []str }
regex_compile(pattern str) !Regex       errors name the position in the pattern; cheap to call again:
                                        each thread keeps its last patterns, up to 64
regex_match(re Regex, text str) bool    true when the pattern matches anywhere in the text
regex_find(re Regex, text str) ?Match   the leftmost match, or none
regex_find_all(re Regex, text str) []Match
regex_replace(re Regex, text str, replacement str) str
regex_split(re Regex, text str) []str
regex_escape(text str) str              a pattern that matches exactly this text, which has to be valid UTF-8
```

`start` and `end` are byte offsets, `text` is `text[start..end]`. `groups[0]` is group 1, and a group that did not take part in the match is "". Groups are numbered by their opening parenthesis.

Syntax:

```
abc é .                letters; . is any letter except a newline
[a-zà-ÿ_]  [^abc]      classes and negated classes; ranges, and \d \w \s \D \W \S inside
\d \w \s \D \W \S      digits, [A-Za-z0-9_], space \t \n \r \f \v; the capital letters are the opposites
\b  \B                 the edge of a word; anywhere else
\n \t \r \f \v \xHH    control characters, and an ASCII character by its number: \x41 for A
\u{e9}                a letter by its number, 1 to 6 hex digits
\. \\ \( \[ \$ ...     a backslash before any other punctuation gives that character
^  $                   start and end of the whole text, with (?m) of each line
(...)  (?:...)         group with capture, group without capture
a|b                    alternation
(?i) (?m) (?s)         at the start of the pattern: any case; ^ and $ for each line; . takes newlines too. (?im) for several
(?i:...)               the same for a part of the pattern
* + ?  {n}  {n,}  {n,m}   repeat; add ? after any of them to make it lazy: *? +? ?? {n,m}?
```

In a class a leading `]` and a leading or trailing `-` are literal, and so is a `-` after `\d`, `\w` or `\s` (`[\d-a]`). A `{` that does not start a valid `{n}`, `{n,}` or `{n,m}` is a literal `{`, which includes `{,3}`. A valid one with nothing before it (`{2}`, `a|{2}`) or right after another quantifier (`a{2}{3}`, `a*{2}`) is the error `nothing to repeat`, as `*` there is. A group holding only an anchor can be repeated (`(?:^)*`), a bare anchor cannot. Not here, and an error: back references, lookahead, names for groups, `\p{L}`; [std/regex_full](regex_full.md) has them.

**Letters beyond ASCII.** Pattern and text are UTF-8, and a match never begins or ends inside a letter: `[é]` matches é and nothing else, `é+` repeats the letter, `^.{3}$` is a text of three letters. The numbers `start` and `end` stay bytes, as everywhere.

- `\w`, `\d` and `\s` know ASCII only, as in Go and JavaScript, so that `^\w+$` lets nothing unexpected through. With the letters of Western Europe: `[\wÀ-ÖØ-öø-ÿ]`.
- `\b` takes every letter beyond ASCII for part of a word, so `\bcaf\b` does not find the start of café, and `\bágua\b` finds água.
- `(?i)` knows the cases that `lower` and `upper` know: Latin with its accents, Greek, Cyrillic and Armenian. ß stays ß.
- A byte that is no part of UTF-8 counts as a letter of its own: `.`, `\W`, `\D`, `\S` and negated classes match it, and `[^\x00-\x7f]` finds everything beyond ASCII, such bytes among it.
- `\x80` to `\xff` are an error, alone, in a class and as the end of a range: they would be bytes, and a pattern has letters. Write the letter itself, `\u{e9}`, or for everything beyond ASCII `[^\x00-\x7f]`. The same holds with one backslash, `"[\x80-\xff]"`, where the pattern gets the bytes themselves; bytes that make a whole letter, as `"\xc3\xa9"`, are that letter. Bytes that are no part of UTF-8 are found by `[^\x00-\u{10ffff}]`.

**Patterns written for 0.36 and before**, which compared bytes, may find something else in a text with letters beyond ASCII:

| Pattern | Text | up to 0.36 | now |
|---|---|---|---|
| `[é]` | `è` | matched: they share a byte | no match |
| `caf.` | `café` | `caf` and half of é | `café` |
| `^.{4}$` | `café` | no match, 5 bytes | matches, 4 letters |
| `[^a]` | `é` | half of é | `é` |
| `\W` | `é` | half of é | `é` |
| `x*` replaced by `-` | `é` | `-` between the two bytes too | `-é-` |
| `é+` | `éé` | `é` | `éé` |
| `[\x80-\xff]`, with one backslash or two in the source | any | every such byte | an error that says what to write |

Patterns and texts of ASCII give what they gave, and `start` and `end` are bytes as before.

In `regex_replace`, `$0` is the whole match, `$1` to `$9` are groups (nothing when the group does not exist or did not take part) and `$$` is a dollar sign. Every match is replaced, empty ones included: `a*` on `baac` with `-` gives `-b--c-`. `regex_find_all` moves on by one letter after an empty match; it keeps the texts of all groups of all matches, so a large text with many groups needs much memory. `regex_split` returns the text between matches and ignores empty matches.

Compile errors: `regex: missing ) for the group opened at position 3`, `unmatched )`, `nothing to repeat` (a quantifier with nothing before it, after another quantifier, or after `^` or `$`), `missing ]`, `range out of order`, `bad range`, `unknown escape \q`, `trailing backslash`, `\x needs two hex digits`, `\xe9 is a byte, and patterns work on letters: ...`, `\u needs a number in braces, as \u{e9}`, `\u{110000} is no letter`, `unsupported group syntax`, `lookahead is only in std/regex_full`, `flags belong at the start of the pattern, or in a group as (?i:...)`, `repeat range out of order`, `repeat count too large (limit 1000)`, `groups nested too deeply` (limit 200), `pattern too long` (limit 65536 bytes), `more than 100 groups` and `pattern too large` (limit 100000 instructions, for patterns like `((a{1000}){1000})`, and 5000000 parts of the pattern, counted as often as `{n}` repeats them). Each ends with `at position N`, counted in bytes from 0.

**Loops that can match nothing.** When the body of a loop can match the empty text, as in `(a*)*`, `(a|)+` or `(?:a??|b)+`, engines disagree on which of the possible matches to take: Python and Perl leave the loop after an iteration that used no text, JavaScript refuses such an iteration. std/regex cuts the empty iteration off, which gives a match that starts at the leftmost place and is one of the ways the pattern can match there, but its end and its groups can be those of either family or of neither: `(?:[a-c]??)+[^a]` on `acb` gives `acb` as JavaScript does where Python gives `ac`, and `(a*)*` on `b` leaves group 1 without text. Whether there is a match and where it starts are the same everywhere. Write the loop so that its body always uses text when the exact end matters.

**Time.** Every function reads the text once, however many matches there are, and takes at most the text length times the program size. When a match is found while a better one is still possible (`a*b|a` on a text of only `a`), the search for the next match goes on beside it, in the same pass; what it finds is dropped if the better one comes. The groups are found afterwards, over the matched bytes alone, so that many groups do not multiply the time either. A search also jumps over the bytes no match can start with, and stops at once when the pattern can only match at the start of the text. `tests/tools/regex_linear.py` times all of this on growing texts and fails when the time grows faster than the text. The cost of one letter is the size of the program, up to the limit of 100000 instructions: `{1000}` counts as a thousand copies, and `(?:a?){1000}x` takes seconds for a megabyte. These functions cannot give up, so a pattern that a stranger may write belongs into [std/regex_full](regex_full.md), which has a limit of steps.

`tests/tools/diff_regex.py` compares the five functions with Python's `re` on random patterns and texts, with letters beyond ASCII and flags in half of them.
