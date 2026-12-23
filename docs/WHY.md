# Why another language

Languages were designed for people typing at a keyboard. When the author is a model, the costs are different:

- **Every token is paid for**, both the ones the model reads and the ones it writes.
- **A failed build costs more than verbose syntax.** One round of "compile, read the error, try again" usually spends more tokens than the program itself.
- **Context is the scarce resource.** To change one function safely, the model has to read whatever that function might affect.
- **A new language has no training data.** It only works if it resembles what models already know and if its full description fits in the prompt.

Lychee makes one decision for each of these:

| Cost | Decision |
|---|---|
| Tokens written | No semicolons, no parentheses around conditions, type inference for locals, string interpolation, three short forms of error handling, list and map literals, no imports for the core library |
| Failed builds | One canonical way to write each thing, while the forms that models bring from Go, Rust, Python and JavaScript are accepted when they have a single obvious meaning. Every remaining error carries a `fix:` line |
| Context | No global variables, no methods, no hidden control flow. A signature shows what a function takes, what it returns and whether it can fail. `lychee summary` prints the signatures of a file without the bodies |
| No training data | Familiar syntax built from common words. The whole language is described in [SPEC.md](../SPEC.md), about 2,500 tokens for the language and the core library, which the compiler prints with `lychee spec` |

Whether this pays is measured, and so far the answer is no: with a small model a whole session still costs 1.5 to 2 times one in Python, because the model thinks longer about a language it was not trained on ([measurements](measurements/models.md#whole-sessions-of-a-model)).

The reasoning and the experiments behind these decisions are in [AI-STUDY.md](AI-STUDY.md).

Readability for humans was not a design goal, although the result reads much like Go without the ceremony.
