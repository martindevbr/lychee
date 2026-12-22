# 3. Models writing an unfamiliar language

**Findings**

- In agent sessions the cost is dominated by input tokens, because every tool step sends the whole context again (Bai and others, 34 thousand runs). Cached input is billed at about a tenth of the normal price by the main vendors. So the number of steps matters more than the length of the program or of the specification.
- Runs of the same task vary widely in tokens. A difference of 10% between two single runs says nothing.
- A model's score on a language follows how much of that language it saw in training (MultiPL-T). Staying close to a well-known syntax is the cheapest way to borrow that training.
- Accepting code written in a neighboring language and repairing it automatically took a model from nothing useful to 84.8% parsable programs in one study (SPEAC, NeurIPS 2024).
- Instructions carried in the prompt can cancel the savings of a compact notation (measured for the TOON data format).
- A tool that refuses broken edits improved agent results in SWE-agent (18.0% against 15.0%), and short, bounded tool output did better than long output.
- Evidence that examples beat rules is mixed. Evidence on braces against indentation, or on naming, for model correctness was not found.

**Done in 0.3**

- The compiler accepts the forms models bring from other languages when they have one obvious meaning: `let x = 1`, `fn f(a: int) -> int`, `x.len()`, `xs.push(v)`, `for cond { }`, `[]`, `nil`, `and`/`not`, `x++`, `"n=" + n`, `Shape.Circle(1)`, struct literals with fields left out, and `return f()` for a fallible `f`.
- `append(xs, v)` written alone now changes the list. Before, it compiled and silently lost the result.
- Any two values of the same type compare with `==`, and failed assertions print both values, since the review found that most remaining failures are logic and test-expectation errors.
- The specification went from about 3,100 to about 1,650 tokens.
- `lychee test a.lych b.lych` checks several files in one step.

**Not done yet:** `lychee fix`, which would rewrite accepted foreign forms into the canonical one on disk; a write-time check for agent harnesses; the experimental protocol below.

**Protocol for a sound comparison:** five tasks, four languages (Lychee, Python, Go, Rust), five repetitions, one inexpensive model, then Lychee and Python again with a model from another vendor. Same harness and instructions, hidden tests deciding correctness, cost computed from the four usage fields, results paired by task with a confidence interval, and the threshold for "cheaper" fixed in advance.
