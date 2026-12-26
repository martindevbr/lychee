# How models read and write code, and what that decided in Lychee

This study was done before and during the construction of Lychee 0.1. Its question: if the author of a program is a language model, what should the language look like so that the program costs fewer tokens and works more often on the first build?

Some answers below were measured and some are reasoning. Each section says which.

## 1. What a model sees

A model does not see characters or lines. It sees tokens, pieces of text produced by a fixed tokenizer, and it pays for each one. Common words and common symbols are a single token. Rare combinations are split into several.

Measured with the open `o200k_base` tokenizer (other tokenizers differ in detail and agree in the pattern):

| Text | Tokens | Text | Tokens |
|---|---|---|---|
| `return` | 1 | `ret` | 1 |
| `function` | 1 | `fn` | 1 |
| `int` | 1 | `i64` | 2 |
| `byte` | 1 | `u8` | 2 |
| `[]int` | 2 | `Vec<i64>` | 4 |
| `?User` | 2 | `Option<User>` | 3 |
| `snake_case_name` | 3 | `camelCaseName` | 3 |
| `x := 1` | 4 | `let mut x = 1;` | 7 |
| `fn add(a int, b int) int {` | 10 | `fn add(a: i64, b: i64) -> i64 {` | 16 |
| `println("n=${n}")` | 6 | `println!("n={}", n);` | 7 |
| `parse(s)?` | 3 | Go's `if err != nil { return 0, err }` block | 14 |

Three conclusions:

1. **Abbreviating keywords saves nothing.** `return` and `ret` cost the same. Cryptic short names would make the language harder to predict and buy no tokens. Lychee uses full, common English words.
2. **The cost hides in punctuation and annotations.** Colons, arrows, semicolons, `mut`, angle brackets and explicit types are where the Rust signature spends its six extra tokens. Lychee drops the separators that carry no information and infers the types of locals.
3. **Type names matter.** A sized name such as `i64` costs double the plain word `int`. Lychee's types are `int`, `byte`, `bool` and `str`.

One measured saving was rejected. A positional struct literal, `User("a", 3)`, costs 7 tokens against 11 for `User{name: "a", age: 3}`. Named fields stayed, because swapping two fields of the same type is a silent bug that no compiler catches, and avoiding a wrong program is worth more than four tokens.

## 2. Where the tokens of a session go

Reasoning, with rough proportions from experience with coding agents:

```
total = specification + context read + code written + retries x (error text + corrected code)
```

Output tokens are typically priced several times higher than input tokens, and repeated input can be cached. So the order of importance is:

1. **Retries.** One failed build costs the error text plus a rewrite. Two or three rounds exceed the cost of the program.
2. **Context.** Reading three files to change one function costs more than writing the change.
3. **Code length.** Real, but the smallest of the three.

This ordering is why Lychee spends more design effort on diagnostics and on local reasoning than on terseness.

## 3. A model writes a new language by analogy

A language with no public code has no place in a model's training. The model writes it by leaning on the nearest languages it knows and applying the differences it was told about. Consequences for the design:

- **Stay inside a familiar family.** Lychee looks like Go and Rust: braces, `fn`, `struct`, `:=`, `for x in`. Nothing in it needs a new mental model.
- **Keep the differences few and make each one a compile error.** A difference the compiler cannot detect becomes a silent bug. A difference it detects becomes a one-round fix.
- **Expect habits.** Since version 0.3 most of the constructs below are simply accepted as their Lychee form. The table shows how the first versions answered them, which is still what happens for the ones without a single obvious meaning:

| Habit | Reply |
|---|---|
| `let x = 5` | variables are declared with `:=`, write `name := value` |
| `fn f(a: int) -> int` | write `fn f(a int) int` (no ':' and no '->') |
| `i64`, `string`, `u8` | use `int`, `str`, `byte` |
| `nil`, `null`, `None` | the empty optional is `none` |
| `xs.push(v)`, `s.len()` | no methods: call a plain function |
| `length(x)`, `printf(...)`, `atoi(s)` | use `len(x)`, `println(...)`, `parse_int(s)?` |
| `"a" + 1` | interpolate: `"${a}${b}"` |
| `for (i = 0; ...)` | write `for i in 0..n { }` |
| a misspelled name | did you mean `count`? |

- **The specification must fit in the prompt.** [SPEC.md](../SPEC.md) is about 2,700 tokens and opens with one complete program. The long form with every detail is [REFERENCE.md](REFERENCE.md).

## 4. Local reasoning

Reasoning. Every feature that lets code act at a distance forces the model to read more before it can change anything safely. Lychee removes them:

| Removed | What the model no longer has to check |
|---|---|
| Global variables | whether some other function changes this state |
| Methods and inheritance | which implementation a call reaches |
| Exceptions | which calls can leave the function early; `!` in the signature says it |
| Null | whether a value can be absent; only `?T` can |
| Implicit conversions, overloading, macros | what an expression really expands to |
| Multiple ways to write the same thing | which style this file uses |

The command `lychee summary file.lych` prints the signatures of a file without bodies. Since a signature states the inputs, the result and whether the function can fail, that is often all the context a model needs about a file it is not editing.

## 5. Diagnostics as an interface

Measured. The same error in three shapes:

| Shape | Tokens |
|---|---|
| Lychee line: `file:line:col CODE message \| fix: ...` | 31 |
| The same content as a JSON object | 48 |
| A multi-line diagnostic in the style of rustc, with source excerpt and notes | about 125 |

The one-line shape is the default. JSON is available with `--json` for tools. A passing test run prints a single line of 9 tokens, and a failing one prints only the failures.

The `fix:` part matters more than the format. It is written as an instruction that can be applied without interpretation.

## 6. Experiments

### 6.1 Token count of equivalent programs

Two programs were written in each language, in the usual style of that language, using only its standard library. Sources and script: [tokens/](tokens/).

| Program | Lychee | Python | TypeScript | Go | Rust |
|---|---|---|---|---|---|
| Inventory: structs, parsing, errors, optionals, one test | 304 | 344 | 411 | 444 | 441 |
| HTTP server with three routes | 162 | 252 | not written | 206 | 491 |
| Report: group, sort by key, top 3, filter, average (added with function literals) | 272 (387 without them) | 286 | not written | not written | 388 |

Lychee is 12% to 32% shorter than the others on the first program. On the second the range is wider and partly reflects libraries: Go has a full HTTP server in its standard library and Rust has none.

Validation of the comparison programs: the Lychee, Python and Rust versions were compiled or run. The Go and TypeScript versions were written carefully and not compiled, because those toolchains were not installed on the machine used.

### 6.2 Models writing Lychee from the specification alone

Two fresh agent sessions received only the output of `lychee spec` and the compiler. They were forbidden to read the repository. Each wrote three programs in one go and logged every error.

| Model | Programs | Lines | Builds that failed because of the language |
|---|---|---|---|
| Claude Haiku | word counter with tests, bank ledger with fallible operations and 7 tests, HTTP todo server | 271 | 1 |
| Claude Sonnet | JSON parser and serializer with 6 tests, task scheduler with topological sort and 7 tests, HTTP notes server with file persistence | 628 | 2 |

All six programs ended up correct, including the two servers, which were exercised with real requests. The smaller model built its bank ledger and its server correctly on the first attempt. No compiler bug was found.

The three language-related failures, and what was done about each:

| What the model wrote | Cause | Change made afterwards |
|---|---|---|
| `find(...)?` on a function returning an optional | habit from Rust, where `?` serves both | the error now says the value is an optional and shows `or` and `if v :=` |
| `a.name < b.name` | ordering on strings did not exist, and the hint wrongly suggested `parse_int` | `<`, `<=`, `>`, `>=` now work on strings |
| `x := f() catch e { e }` | the catch block could not produce a value | a catch block may now end with a value of the call's type |

The sessions also reported gaps, which were filled the same day: no way to remove a list item (`remove` added), no sort (`sort_ints`, `sort_strs` added), no redirect (`http_redirect` added), an assert that did not show the compared values (it now prints them), and several points the specification left unsaid.

Other failed builds in the second session came from the shell that the agent used to write files, which altered backslashes. They are not counted against the language, but they are a reminder that escape-heavy syntax is fragile in agent tooling.

### 6.3 The same tasks in Lychee and in Python

After version 0.2 added enums, maps and floats, three tasks (a log analyzer, an expression evaluator and an HTTP key-value store) were given to fresh sessions of the same model, Claude Haiku: one writing Lychee from the specification alone, one writing Python. Details and all programs are in [trials/](trials/).

| | Lychee, first run | Lychee, second run | Python |
|---|---|---|---|
| Tokens spent by the whole session | 77,352 | 82,989 | 75,095 |
| Tool calls | 13 | 11 | 9 |
| Runs that reported an error or a failing test | 2 | 2 | 2 |
| Tokens of the three finished programs | 3,544 | 3,619 | 4,194 |
| Lines of the three finished programs | 393 | 481 | 514 |
| All three programs working | yes | yes | yes |

Lychee did not come out cheaper in total. The sessions are within about 10% of each other, which is inside the variation between runs. The finished Lychee programs are 14% to 16% shorter, and the specification plus one or two extra steps consume that saving.

Two readings of this result are both true. A language the model had never seen matched, in cost and correctness, the language it knows best. And the goal of being clearly cheaper than existing languages is not reached.

The runs also showed where the remaining cost is. Each failed run came from a habit the language rejected: `for cond { }`, `[]` without a type, `return f()` for a fallible `f`. Each was removed afterwards, by accepting the form or by naming the fix. Since the session cost is dominated by steps, not by characters, removing one failed run saves more than any syntax shortening measured in section 1.

### 6.4 Version 0.3: accepting habits and halving the specification

Two literature reviews and the runs above pointed the same way: the cost of an agent session is driven by steps, and each failed run is a step. Version 0.3 therefore stopped rejecting forms that have one obvious meaning (`let`, `->`, method call syntax, `for cond`, `[]`, `x++`, `nil`, struct literals with fields left out, and more), made `append` written alone change the list, added equality by content, and cut the specification from about 3,100 to about 1,650 tokens. Three more sessions per side were run with the same tasks. Averages:

| | Lychee 0.3 | Python |
|---|---|---|
| Tokens of the finished programs | 3,249 | 4,358 |
| Failed runs per session | 0.7 | 1.7 |
| Session tokens reported by the harness | 80,230 | 74,356 |

What was learned:

- **Failed runs went down as intended.** Two of three Lychee sessions had none. The one language-related failure (a struct literal with fields left out) was removed afterwards by giving fields zero or empty defaults.
- **The session total did not move**, although the specification lost 1,450 tokens and the failed runs mostly disappeared. The total reported by the harness is dominated by its own fixed instructions, so it cannot resolve changes of this size, and the split into cached input, fresh input and output was not available. The claim "cheaper than Python" is therefore neither shown nor refuted by this number.
- **Most Python failures were wrong expectations in the model's own tests**, the same class the literature reports as dominant. Printing both sides of a failed assertion and comparing any values with `==` are aimed at that class.

The reviews and the decisions that followed are in [RESEARCH.md](RESEARCH.md).

### 6.5 What these experiments do not show

- The sample is small: two sessions, six programs, under a thousand lines.
- Both models are from the same family. Other vendors' models were not tried.
- The comparison with Python has three sessions per side with one model, graded by the model's own tests. Rust and Go were not included, and the cost in money was not measurable.
- The changes made after the trials were verified with tests, not with a new round of trials.
- Token counts use one tokenizer as a reference.

## 7. What the study decided

| Decision | Reason | Kind of evidence |
|---|---|---|
| Common full words as keywords and type names | abbreviations do not save tokens | measured |
| No semicolons, no `:` or `->` in signatures, inferred locals | punctuation and annotations are the real cost | measured |
| Named struct fields | correctness over four tokens | reasoning |
| `?`, `or`, `catch` for errors, declared with `!` | three tokens instead of a block, and visible in the signature | measured and reasoning |
| One-line diagnostics with a fix | cheapest shape; removes a round of interpretation | measured |
| Foreign-habit detection | a new language is written by analogy | observed in the trials |
| No globals, methods, exceptions, null | local reasoning shrinks the context needed | reasoning |
| Specification of about 3,000 tokens, starting with an example | it is paid on every session | measured |
| Accept a foreign habit when it has one obvious meaning (`[]`, `return f()`) | each rejected habit costs a full step | observed in the comparison |
| Every value prints itself | no formatting code to write while debugging | reasoning |
| `lychee summary` | signatures are enough context for untouched files | reasoning |

## 8. Open questions

- Would models write correct Lychee as reliably with a 500-token specification and rely on the compiler for the rest?
- Is silently accepting foreign spellings (for example `->`) cheaper overall than rejecting them with a fix, at the price of dialects?
- The Python comparison should be repeated many times, with several models and with Rust and Go, to turn one observation into a measurement.
- The specification is re-read on every step of a session. Would a 1,000-token core plus `lychee summary` on demand lower the total?
- Enums with data came up as the largest missing feature in the JSON task and were added in 0.2. Generic functions were the next request of that kind; they were added with function literals after 0.9 (see section 4 of [RESEARCH.md](RESEARCH.md)). Whether models write the arrow form and the generic helpers correctly from the specification alone has not been tried in a session yet.
