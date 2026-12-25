# Research notes behind the roadmap

Three literature reviews were done in December 2026 to decide the next steps of Lychee: one on fast code generation in small compilers, one on memory management without a tracing collector, and one on what is known about models writing code in unfamiliar languages. This file records what was found, what was decided, and what is still unverified. The notes describe the compiler of their day; what exists now is in [STATUS.md](STATUS.md) and [LIMITS.md](LIMITS.md). Numbers are quoted from the sources named; estimates are marked as such.

## Parts

Each part is a file of `docs/research/`; open only the one you need.

| Section | |
|---|---|
| [1. Speed of the generated code](research/01-speed-of-the-generated-code.md) | **State before:** a tree-walking generator, every value through `rax`, temporaries on the machine stack, all locals in memory. |
| [2. Memory management](research/02-memory-management.md) | **State then:** memory was allocated and never freed. |
| [3. Models writing an unfamiliar language](research/03-models-writing-an-unfamiliar-language.md) | **Findings** |
| [4. Function literals and generics](research/04-function-literals-and-generics.md) | Section 8 of AI-STUDY.md named generic functions as the next request after enums. |
| [5. Concurrency](research/05-concurrency.md) | **Question.** How to let one program use every processor, and serve many connections at once, without data races, without slowing down single-threaded code, and in a form a model gets right the first time. |
| [6. Typed JSON and data mapping](research/06-typed-json-and-data-mapping.md) | Before this, a program that read JSON walked a `Json` tree with `match` and wrote the copy into its structs by hand. |
| [7. Modules and packages](research/07-modules-and-packages.md) | **The problem.** Until 0.10 an import pasted every name of a file into one namespace. |
| [8. A runtime error inside a server](research/08-a-runtime-error-inside-a-server.md) | **Question.** A request handler that reads past the end of a list, divides by zero, overflows or recurses without end used to stop the whole process, and every other user of the site lost their connection. |
| [9. Numbers and the algorithms of the library](research/09-numbers-and-the-algorithms-of-the-library.md) | **Question.** Are the numbers right, on every path, and are the algorithms under `find`, `split`, maps, sorting and float text the ones a fast language would use? Version 0.11 had never been checked against another implementation. |
| [10. WebSockets](research/10-websockets.md) | Three shapes were weighed for std/ws |
| [11. Matrices and equation solvers](research/11-matrices-and-equation-solvers.md) | **Names.** A model that writes Lychee has read far more NumPy and SciPy than any other code of this kind. |
| [13. Functions between programs](research/13-functions-between-programs.md) | **Built:** std/wire; 70% fewer tokens than JSON over HTTP on both sides, small calls as fast as before, large ones 2 to 10 times faster. |
| [12. Values that refer to each other](research/12-cycles.md) | **State then:** cycles were never freed. |
| [14. Inputs that break a function](research/14-inputs-that-break-a-function.md) | `lychee probe`, and what it finds of 40 planted mistakes. |
| [13. Context by budget and edits by name](research/13-context-and-edits-by-name.md) | An agent that changes a program reads whole files, quotes old text and spends a round trip on each edit. |
| [13. A failing run that can be repeated](research/13-replay.md) | **Built:** `--record` and `lychee replay`; five planted bugs took 68% of the tokens of `println`, where half was the aim. |

## Sources

- QBE: https://c9x.me/compile
- Poletto and Sarkar, Linear Scan Register Allocation: https://www.cse.iitm.ac.in/~krishna/cs3300/linearscan.pdf
- Wimmer and Franz, Linear Scan Register Allocation on SSA Form: https://bernsteinbear.com/assets/img/wimmer-linear-scan-ssa.pdf
- zeux, On Proebsting's Law: https://zeux.io/2022/01/08/on-proebstings-law/
- Lobster memory management: https://aardappel.github.io/lobster/memory_management.html
- Perceus, garbage free reference counting with reuse: https://www.microsoft.com/en-us/research/publication/perceus-garbage-free-reference-counting-with-reuse/
- Tofte and others, a retrospective on region-based memory management: https://elsman.com/mlkit/pdf/retro.pdf
- Go memory regions discussion: https://github.com/golang/go/discussions/70257
- Bai and others, How Do AI Agents Spend Your Money: https://arxiv.org/abs/2604.22750
- SWE-agent: https://arxiv.org/abs/2405.15793
- SPEAC, Synthetic Programming Elicitation: https://arxiv.org/abs/2406.03636
- MultiPL-T: https://arxiv.org/abs/2308.09895
- FreeBSD msun (fdlibm), the methods of std/math: https://github.com/freebsd/freebsd-src/tree/main/lib/msun/src
- Steele and White, How to Print Floating-Point Numbers Accurately: https://dl.acm.org/doi/10.1145/93542.93559
- Dekker, A Floating-Point Technique for Extending the Available Precision: https://doi.org/10.1007/BF01397083
- Goto and van de Geijn, Anatomy of High-Performance Matrix Multiplication: https://doi.org/10.1145/1356052.1356053
- Higham, Accuracy and Stability of Numerical Algorithms (condition estimation, refinement): https://doi.org/10.1137/1.9780898718027
- Toledo, Locality of Reference in LU Decomposition with Partial Pivoting: https://doi.org/10.1137/S0895479896297744
- Bini, Numerical Computation of Polynomial Zeros by Means of Aberth's Method: https://doi.org/10.1007/BF02207694
- Hairer, Norsett and Wanner, Solving Ordinary Differential Equations I: https://doi.org/10.1007/978-3-540-78862-1
- RFC 6455, The WebSocket Protocol: https://www.rfc-editor.org/rfc/rfc6455
- RFC 9110, HTTP Semantics (section 14, Range Requests): https://www.rfc-editor.org/rfc/rfc9110
- Horspool, Practical Fast Searching in Strings: https://doi.org/10.1002/spe.4380100608

These reviews were not independently re-checked line by line. Figures attributed to a source should be confirmed there before being repeated.
