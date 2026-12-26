# std/regex_full

Regular expressions with everything that editors and scripting languages know, and with a limit. For patterns that people write; for your own, std/regex is faster and cannot fail while it searches.

**Two things differ from std/regex.** `\w`, `\b` and `\s` take the letters and spaces of all languages, so `\w+` finds `ação`. And every search can fail: such a pattern can need a time that grows without end, and running into the limit is an error, never "no match".

```
regex_full(pattern str) !FullRegex                  errors name the position in the pattern
full_find(re FullRegex, text str) !?Match           the leftmost match, or none
full_find_from(re, text, at int) !?Match            the first that starts at the byte `at` or behind it
full_find_all(re, text) ![]Match
full_replace(re, text, replacement str) !str        $0, $1 to $9, ${12}, ${name}, and $$ for a dollar sign
re.names["year"]                                    the number of the group with this name
re.steps = 100000000                                the limit, 2000000 at first
```

`Match` is the struct of std/regex: `start` and `end` are bytes, also where the pattern counts letters, `groups[0]` is group 1, and a group that did not take part is "".

```lychee
import "std/regex_full"

fn main() ! {
	re := regex_full("(?<=R\\$ )(?<value>\\d+)")?
	if m := full_find(re, "total: R$ 42")? { println(m.text) }     // 42
	println(full_replace(re, "R$ 5", "<${"$"}{value}>")?)            // R$ <5>
}
```

It reads what [std/regex](regex.md) reads, and:

```
(?=...) (?!...)        what follows, or must not follow; it is not part of the match
(?<=...) (?<!...)      what stands before, of any length
\1 to \9               the text of a group again; no match while the group has none
(?<name>...)           a group with a name, also (?P<name>...)
(?i) (?m) (?s)         also in the middle of a pattern: from there to the end of the group
\p{L}  \P{L}           a letter of any language; anything else
\A  \z                 the start and the end of the text, also under (?m)
\xe9 \u00e9 \x{1f600}  a letter by its number; \0; [\b] is the backspace
{n,m}                  up to 9999
```

In a loop whose body can match nothing, as in `(a|\b)*`, a turn that used no text is refused, as in JavaScript; Python keeps it, which can give other groups.

**The limit.** A call takes at most `re.steps` steps, up to 20 ns each, and 100 more for each byte of the text, so a simple pattern gets through a large text. The results count too: one step for each byte of the matches and groups, eight for each group; in `full_replace` also what each match puts in. What a search remembers is limited to 32 MB. Beyond either: `regex: more than 2003000 steps for a text of 30 bytes: the pattern has too many ways to match, or its groups hold too much`, or `regex: too much to remember ...`. Handle it like any error, and tell the reader that the pattern was too heavy: "nothing found" would be wrong.
