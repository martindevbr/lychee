# Only Lychee: the other languages in this repository

The tools, tests and scripts here were written in Python, with some shell, JavaScript and C. They are
being ported to Lychee, one at a time and without losing a check. This page has the state of each file,
the rules of a port, and what in Lychee made a port longer than the original.

Not on this page: comparisons with other languages, which live in the repository lychee-comparisons;
workflows of GitHub, HTML and CSS, which stay.

## When a port takes the place of the original

- Both give the same verdict on the tree as it is, over the same number of cases or more.
- Both find the same planted mistakes, at least three for each tool, planted in a copy.
- The original goes in the same commit, and `check.json`, the workflows and the pages follow.

A test that compares the library with a program written by others keeps that: the inputs and the answers
of the other program are recorded once as data. New random cases then need the other program, outside of
this repository. Partners that have to be alive, such as OpenSSL or PostgreSQL, are started as installed.

Scripts run from the root of the repository, with the released compiler (`tools/seed.json`):
`lychee run tools/build.lych`. What they share is in `tools/kit.lych` (files, programs),
`tests/tools/checks.lych` (counting what held), `gen.lych` (random programs) and `ways.lych` (one
program natively, in the interpreter, as WebAssembly, on a chip and on ARM64).

The files marked port or recorded stay in Python until somebody has to change them: then the port comes first.
Begun ones are on the branch `tools/only-lychee-next`. For the comparisons with Python there is a frame:
one tool, `recorded.lych`, a program and a packed file of questions and answers for each part of the library.

Every program that a tool starts gets `LYCHEE_HOST=127.0.0.1` from the kit, so that no firewall asks, and a
tool that listens itself refuses to go on without it. `kit_check.lych` holds both.

Every program that a tool starts has a time limit (`run_within` in `tools/kit.lych`). One that does not
end is a failure like any other, told with its command and, where programs are random, with the seed.

## What was longer or harder than in Python

| What | What the ports do now |
|---|---|
| No expression that chooses between two values | `either(yes, a, b)`, which computes both, or a variable and an `if` |
| No optional parameters | the default is written at every call |
| No ranges as lists, no `enumerate` or two sources in `map` | `upto(n)` and `span(a, b)` in `gen.lych` |
| A function gives one value: no tuples | a struct, or a list when the types agree |
| `test` cannot be the name of a function or parameter | another name; the message says that a keyword was found, not that it is one |
| A regular expression has no lookaround, and a replacement cannot be computed | `replace_each` in `kit.lych`; for lookaround a loop by hand |
| Files below a directory, by their ending | `files_below` in `kit.lych` |
| Whether bytes are UTF-8, and reading them with a sign for each wrong one | `readable` in `kit.lych` |
| `RunOptions.env` can set a variable for a child, not take one away | set to the empty text, which our programs read as absent |
| Finding a program in `PATH` | started once with `--version` |
| Where the script is, and another directory for the whole program | scripts run from the root |
| `full_path` fails for a file that does not exist yet | the path of its directory, and the name |
| Archives of `tar` | the `tar` of the system, which Windows, Linux and macOS have |
| The client of `std/http` follows every redirect and keeps no cookies | `raw_http.lych` |
| A free port for a server | the program under test takes port 0 or a chosen number |
| SHA-1, words of a command line, `\u{...}` in a text | written out by hand where needed |
| `run` without a time limit waits for ever, and `timed_out` is easy to forget | `run_within`, which makes it an error |
| No way to join two programs by a pipe | `sh -c` in the one tool that needs it |
| `sort` wants a comparison, `split` takes no limit, a struct cannot be copied whole | written out |
| Constants hold no structs or maps | lists of texts, or a file of JSON |
| Shifts and sums stop at 64 bits: no way to wrap | bytes and `mem_get64` of std/host, or a mask before the shift |
| Whole numbers as hexadecimal text, and back | a loop, and `hex_decode` |
| No insertion in the middle of a list, no list of the values of a map | another list, a loop |
| `&` and `<<` bind tighter than `+` and `-`, unlike in Python | parentheses |
| `contains(response, "x")` with a struct says "unknown function 'contains'" | the message is wrong: the type does not fit |
| The number of processors | 4 threads |

What was shorter or better: `run` with a time limit and one text for both outputs, channels for work in
parallel, `args_as` in place of a page of `argparse`, JSON into structs, `lychee profile` for the slow
line, and text with `${ }` and braces, which generators of programs are made of: no brace is doubled.

## Times

Seconds on the same computer, with other work on it. The first number includes compiling the tool.

| Tool | Python | Lychee |
|---|---|---|
| build, Windows | 27 | 5 |
| repo_map | 0.5 | 0.6 |
| compare_cli | 55 to 97 | 55 to 68 |
| compare_lsp | 112 | 32 |
| profile_check | 55 | 13 |
| check_docs | 33 | 40 |
| check_skill | 118 | 96 |
| check_tutorial | 61 | 34 |
| memory_check | 5 | 4 |
| random_start, Linux | 5 | 5 to 6 |
| test_dies, Windows | 2 | 2 |
| fuzz_parsers, 40 cases each | 12 | 11 |
| check_cases --record | 10 | 17 |
| fuzz_loops, Linux | 8 | 15 |
| fuzz_conditions | 10 | 5 |
| fuzz_check, 300 programs | 11 | 4 |
| fuzz_states | 121 | 111 |
| fuzz_waits | 20 | 17 |
| fuzz_loops_free | 18 | 16 |
| fuzz_floats, refs, ends, seams, bytes, vectors, match; vector_pairs | 2 to 14 | the same, 1 less or more |
| constant_time | 33 | 30 |
| callback_registers | 6 | 6 |
| callbacks, check_aslr, try_projects | 1, 1, 3 | 2, 2, 4 |

## Planted mistakes that both versions found

| Tool | Mistakes |
|---|---|
| build | a seed that does not exist; a type error in the compiler; a compiler that never writes the same file twice; a download with another SHA-256 |
| repo_map | another first line of a module; a changed item of docs/todo; a file of 667 lines; a module missing in FILES.md |
| compare_cli | two messages of the checker, a message of `test` and a line of a template changed: the same list of commands differs |
| compare_lsp | a kind of completion and a word on hover changed: 2228 of 2456 answers stay the same in both |
| profile_check | times counted wrong, and two exit codes |
| check_docs | a program that does not compile, a claim that is gone, a wrong size, a function not named, two broken links |
| check_skill | an unknown command, an unknown function, a broken section, a program that does not compile, a colon in the description, a wrong output |
| check_tutorial | a message for an empty item, a number of tests, a message at the login |
| memory_check | a block freed twice, a freed block that can be read, a byte too many, another word in the report |
| random_start | one seed for all, a bit that is never set, `random_seed` that does nothing |
| test_dies | exit code 0 that passes, the name of the test missing in the report of `test`, and in that of the program |
| fuzz_parsers | two bounds in std/json, one in std/url, a carriage return without quotes in std/csv |
| fuzz_loops | `select` turned around, the bound of loops with `<=`, a stride taken twice |
| fuzz_floats | NaN that does not differ from anything, and two more in comparisons and rounding |
| fuzz_refs | written locals, elements that stay, an old value not released, a copy not counted |
| fuzz_conditions | a known condition used where it does not hold, zero taken for true, copies on the way |
| fuzz_states | two tables of the pass, zero taken for true, a state looked at the other way |
| fuzz_match | `and`, `not`, the last value of an arm lost |
| fuzz_bytes | small groups, lanes, the far end of a list |
| fuzz_seams | lanes, sums, the lanes of a scalar |
| fuzz_vectors | the largest float, NaN; the port also finds adding turned to taking away and two more |
| fuzz_ends | the original found none of the mistakes planted, the port five |
| fuzz_waits | a register in seven forgotten, function values taken as never waiting, the number of the next call |
| fuzz_loops_free, vector_pairs | adding turned to taking away, for ints and floats, the smallest and the largest byte |
| fuzz_check | a word, a mistake unseen, no place, a compiler that never ends |
| fmt_check | a comment changed; a number changed was found by the port, the original ran out of time |
| callbacks | no word on a strange thread, a recover point kept, writing called reading |
| callback_registers | xmm15 not saved, arguments one place off, one register for another |
| check_aslr | two bits of the header, a word not corrected: the three look alike from outside |
| constant_time | a comparison that ends early, a branch in X25519, divisions not looked at |
| try_projects | a template with a wrong test, one that does not check, answers of the server cut in half |
| check_cases | (it writes data) `--record`, new cases and `--std` write the same bytes |

## Files

84 port, 27 recorded, 36 done, 12 stay, 3 merge, 2 moves. **Bold** is what does not come with Python. "dead" means that nothing runs it and nothing names it.

| File | Lines | Run by | Needs from Python | Decision | Note |
|---|---|---|---|---|---|
| assets/render.py | 65 | documents | **PIL** | port | drives a browser for pictures; PIL only joins them |
| editors/vscode/extension.js | 295 | documents |  | stay | VS Code runs JavaScript |
| editors/vscode/test/client_test.js | 274 | check.json |  | stay | VS Code runs JavaScript |
| editors/vscode/test/test_grammar.py | 471 | documents |  | port | needs regular expressions with lookaround, which std/regex leaves out on purpose |
| editors/vscode/test/tokenize.js | 65 | documents |  | stay | runs the TextMate library of VS Code |
| examples/board/public/board.js | 24 | other tools |  | stay | an example of a page that needs a script of its own |
| install.ps1 | 70 | check.json, CI |  | stay | run before there is a Lychee |
| install.sh | 62 | check.json, CI |  | stay | run before there is a Lychee |
| site/static/copy.js | 24 | documents |  | port | small scripts of pages; first see what a page of WebAssembly costs to load |
| site/static/docs.js | 43 | other tools |  | port | small scripts of pages; first see what a page of WebAssembly costs to load |
| site/static/files.js | 213 | documents |  | port | the playground; what touches the page can use the browser module, the loader stays |
| site/static/home.js | 197 | other tools |  | port | small scripts of pages; first see what a page of WebAssembly costs to load |
| site/static/lychee.js | 510 | documents |  | port | small scripts of pages; first see what a page of WebAssembly costs to load |
| site/static/output.js | 130 | documents |  | port | the playground; what touches the page can use the browser module, the loader stays |
| site/static/play.js | 78 | documents |  | port | the playground; what touches the page can use the browser module, the loader stays |
| site/static/search.js | 47 | other tools |  | port | small scripts of pages; first see what a page of WebAssembly costs to load |
| site/static/worker.js | 97 | documents |  | port | the playground; what touches the page can use the browser module, the loader stays |
| std/os_wasm.js | 439 | documents |  | stay | the loader of WebAssembly programs |
| std/os_wasm_threads.js | 381 | documents |  | stay | the loader of WebAssembly programs |
| std/ui.js | 205 |  |  | stay | the part of std/ui that touches the page; to be seen with the loader of WebAssembly |
| tests/apps/calc_model.py | 350 | other tools | decimal, math | recorded | a second implementation of the program: its answers are kept for the seeds that run |
| tests/apps/check_apps.py | 90 | check.json |  | port | runs the programs against the recorded answers |
| tests/apps/script_model.py | 229 | other tools | decimal | recorded | a second implementation of the program: its answers are kept for the seeds that run |
| tests/apps/search_model.py | 101 | other tools | math | recorded | a second implementation of the program: its answers are kept for the seeds that run |
| tests/install/test_install.ps1 | 129 | check.json, CI |  | port | tests of the two; std/web can be the false server |
| tests/install/test_install.sh | 113 | check.json, CI |  | port | tests of the two; std/web can be the false server |
| tests/lsp/test_lsp.py | 484 | check.json | queue, threading, urllib | port | lsp_client.lych is there |
| tests/mcp/test_mcp.py | 131 | check.json |  | port | as compare_lsp.lych does |
| tests/tools/add_check_case.py | 74 | documents |  | done | one program: check_cases.lych |
| tests/tools/ai_check.py | 347 | check.json | http, threading | port | false servers |
| tests/tools/arm.py | 598 | CI | platform | port | begun: arm.lych, arm_llvm.lych on branch tools/only-lychee-next |
| tests/tools/bench_compare.py | 57 | nobody | ctypes, statistics | done | deleted: nothing ran or named it since the day it was written; it measured and checked nothing |
| tests/tools/board.py | 167 | documents |  | port | the serial port is opened with extern functions; can be tried only with the board |
| tests/tools/board/bench.c | 100 | documents |  | moves | a comparison with C: belongs with the other languages |
| tests/tools/board/bench_c.py | 71 | documents | struct | moves | a comparison with C: belongs with the other languages |
| tests/tools/bootstrap.py | 222 | check.json | ctypes, hashlib, statistics | port | begun: bootstrap.lych on branch tools/only-lychee-next |
| tests/tools/callback_registers.py | 130 | check.json |  | done | callback_registers.lych; the machine code is heads/callback_registers.txt |
| tests/tools/callbacks.py | 159 | check.json |  | done | callbacks.lych; its program is heads/callbacks.lych |
| tests/tools/channels_poison.py | 121 | documents |  | port |  |
| tests/tools/check_aslr.py | 76 | check.json | ctypes | done | check_aslr.lych |
| tests/tools/check_docs.py | 358 | check.json | **tiktoken** | done | check_docs.lych; the claims are tests/recorded/claims.json |
| tests/tools/check_skill.py | 178 | check.json | **tiktoken** | done | check_skill.lych; tokens are counted by a rule (tokens.lych) in place of tiktoken |
| tests/tools/check_tutorial.py | 323 | check.json | http, shlex, signal, socket, threading, urllib | done | check_tutorial.lych, tutorial_visit.lych, raw_http.lych |
| tests/tools/children.py | 34 | other tools | ctypes, signal | merge | kit.lych |
| tests/tools/chip.py | 268 | check.json | resource | port | begun: chip.lych on branch tools/only-lychee-next |
| tests/tools/compare_cli.py | 417 | check.json | functools, hashlib, http, threading | done | compare_cli.lych, cli_packages.lych; the cases are tests/recorded/cli_cases.json |
| tests/tools/compare_ir.py | 301 | documents | concurrent | port |  |
| tests/tools/compare_lsp.py | 351 | check.json | queue, threading | done | compare_lsp.lych, lsp_client.lych, lsp_session.lych; the documents are tests/recorded/lsp_documents.json |
| tests/tools/compilers.py | 131 | other tools | functools | merge | compilers.lych; goes with compare_ir.py and fuzz_check.py |
| tests/tools/constant_time.py | 181 | check.json |  | done | constant_time.lych; the cases are heads/constant_time.txt |
| tests/tools/ct_trace.py | 230 | CI | array, ctypes, signal, **capstone** | port | ptrace and capstone: `gdb` or valgrind as installed is the candidate |
| tests/tools/cycles_memory.py | 279 | documents | ctypes, threading | port | ctypes calls become extern functions of the program |
| tests/tools/db_model.py | 284 | check.json |  | port |  |
| tests/tools/db_power.py | 489 | check.json | struct | port |  |
| tests/tools/db_storm.py | 310 | check.json |  | port |  |
| tests/tools/db_threads.py | 1468 | check.json, CI | concurrent, ctypes, threading | port |  |
| tests/tools/db_twice.py | 410 | check.json | concurrent, http, threading | port |  |
| tests/tools/diff_big.py | 258 | documents | fractions, math | recorded | begun: answers of Python in tests/recorded/python on branch tools/only-lychee-next |
| tests/tools/diff_compress.py | 241 | check.json | gzip, zlib | recorded | Python's own module answers once; the inputs and answers become data |
| tests/tools/diff_core.py | 325 | documents |  | port | the expected values are computed by a model; Python integers without a limit become std/big |
| tests/tools/diff_crypto.py | 779 | CI | hashlib, hmac, math, struct, **cryptography** | recorded | answers of Python and of the cryptography package |
| tests/tools/diff_csv.py | 265 | documents | csv, io | recorded | begun: answers of Python in tests/recorded/python on branch tools/only-lychee-next |
| tests/tools/diff_decimal.py | 182 | documents | decimal | recorded | begun: answers of Python in tests/recorded/python on branch tools/only-lychee-next |
| tests/tools/diff_encoding.py | 206 | documents | base64, binascii | recorded | begun: answers of Python in tests/recorded/python on branch tools/only-lychee-next |
| tests/tools/diff_fourier.py | 164 | documents | math, struct, **numpy, scipy** | recorded | answers of NumPy and SciPy with the bound for each |
| tests/tools/diff_linalg.py | 490 | documents | fractions, math, **numpy, scipy** | recorded | answers of NumPy and SciPy with the bound for each |
| tests/tools/diff_regex.py | 535 | documents | multiprocessing, sre_parse, warnings | recorded | begun: answers of Python in tests/recorded/python on branch tools/only-lychee-next |
| tests/tools/diff_rsa.py | 230 | check.json | ctypes, signal, **capstone** | port | calls machine code at its bytes with ctypes; in Lychee the routines are called as such, and registers and guard pages need a small routine |
| tests/tools/diff_rsa_checks.py | 383 | check.json | hashlib, **cryptography** | recorded | answers of Python and of the cryptography package |
| tests/tools/diff_rsa_edges.py | 250 | check.json | ctypes | port | calls machine code at its bytes with ctypes; in Lychee the routines are called as such, and registers and guard pages need a small routine |
| tests/tools/diff_rsa_forged.py | 236 | check.json | datetime, hashlib, **cryptography** | recorded | answers of Python and of the cryptography package |
| tests/tools/diff_solve.py | 222 | documents | math, warnings, **numpy, scipy** | recorded | answers of NumPy and SciPy with the bound for each |
| tests/tools/diff_sparse.py | 148 | documents | **numpy, scipy** | recorded | answers of NumPy and SciPy with the bound for each |
| tests/tools/diff_stats.py | 267 | documents | fractions, math, statistics, **numpy, scipy** | recorded | answers of NumPy and SciPy with the bound for each |
| tests/tools/diff_stubs.py | 326 | documents | ctypes, hashlib | port | calls machine code at its bytes with ctypes; in Lychee the routines are called as such, and registers and guard pages need a small routine |
| tests/tools/diff_template.py | 345 | documents | html, urllib | recorded | begun: answers of Python in tests/recorded/python on branch tools/only-lychee-next |
| tests/tools/diff_text.py | 96 | nobody |  | recorded | begun: answers of Python in tests/recorded/python on branch tools/only-lychee-next |
| tests/tools/diff_time.py | 254 | documents | datetime | recorded | begun: answers of Python in tests/recorded/python on branch tools/only-lychee-next |
| tests/tools/diff_url.py | 236 | documents | urllib | recorded | begun: answers of Python in tests/recorded/python on branch tools/only-lychee-next |
| tests/tools/diff_xlsx.py | 370 | check.json | datetime, **openpyxl, xlsxwriter** | recorded | files written by openpyxl and xlsxwriter; reading ours with them stays outside the repository |
| tests/tools/diff_zip.py | 206 | check.json | io, struct, zipfile | recorded | Python's own module answers once; the inputs and answers become data |
| tests/tools/diff_zone.py | 276 | documents | calendar, datetime, email, zoneinfo, **tzdata** | recorded | begun: answers of Python in tests/recorded/python on branch tools/only-lychee-next |
| tests/tools/difftest.py | 915 | documents | concurrent, decimal, math, struct | port | the expected values are computed by a model; Python integers without a limit become std/big |
| tests/tools/flash_run.py | 43 | other tools |  | port | the serial port is opened with extern functions; can be tried only with the board |
| tests/tools/fmt_check.py | 274 | check.json | collections, concurrent, hashlib | done | fmt_check.lych, spoil.lych, fmt_bytes.lych |
| tests/tools/fuzz_bytes.py | 454 | check.json, CI |  | done | fuzz_bytes.lych |
| tests/tools/fuzz_check.py | 252 | check.json | concurrent | done | fuzz_check.lych |
| tests/tools/fuzz_conditions.py | 123 | check.json |  | done | fuzz_conditions.lych |
| tests/tools/fuzz_cycle_errors.py | 200 | check.json | concurrent | port |  |
| tests/tools/fuzz_cycle_graphs.py | 510 | check.json | concurrent | port |  |
| tests/tools/fuzz_cycle_types.py | 324 | documents |  | port |  |
| tests/tools/fuzz_cycles.py | 355 | documents |  | port |  |
| tests/tools/fuzz_ends.py | 175 | check.json |  | done | fuzz_ends.lych |
| tests/tools/fuzz_floats.py | 162 | check.json, CI |  | done | fuzz_floats.lych |
| tests/tools/fuzz_fma.py | 214 | CI | fractions, struct | port | begun: fuzz_fma.lych on branch tools/only-lychee-next |
| tests/tools/fuzz_loops.py | 395 | check.json, CI |  | done | fuzz_loops.lych |
| tests/tools/fuzz_loops_free.py | 1013 | check.json, CI | concurrent | done | fuzz_loops_free.lych, free_*.lych |
| tests/tools/fuzz_match.py | 75 | nobody |  | done | fuzz_match.lych |
| tests/tools/fuzz_parsers.py | 76 | check.json | concurrent | done | fuzz_parsers.lych |
| tests/tools/fuzz_programs.py | 386 | check.json, CI | hashlib | port |  |
| tests/tools/fuzz_refs.py | 529 | check.json, CI |  | done | fuzz_refs.lych |
| tests/tools/fuzz_seams.py | 130 | check.json, CI |  | done | fuzz_seams.lych |
| tests/tools/fuzz_states.py | 333 | check.json |  | done | fuzz_states.lych |
| tests/tools/fuzz_tls.py | 121 | check.json |  | port | a TLS of our own that breaks the rules, over std/crypto |
| tests/tools/fuzz_vectors.py | 399 | check.json, CI |  | done | fuzz_vectors.lych |
| tests/tools/fuzz_waits.py | 297 | check.json |  | done | fuzz_waits.lych |
| tests/tools/http_limits.py | 684 | check.json | ctypes, signal, socket, threading | port | raw sockets; TLS peers through the openssl program |
| tests/tools/http_slow.py | 299 | check.json | base64, hashlib, signal, socket, ssl, threading | port | raw sockets; TLS peers through the openssl program |
| tests/tools/interpreter.sh | 74 | check.json |  | port | suites under the interpreter; a loop over files |
| tests/tools/jobs_kill.py | 155 | check.json | collections | port |  |
| tests/tools/json_python.py | 161 | check.json | collections, concurrent, math | recorded | answers of Python's json |
| tests/tools/keeps_vectors.py | 146 | check.json | concurrent | port | begun: keeps_vectors.lych on branch tools/only-lychee-next |
| tests/tools/log_check.py | 149 | check.json |  | port |  |
| tests/tools/lychdiff.py | 147 | other tools |  | merge | the frame of the diff tools; checks.lych and ways.lych |
| tests/tools/mail_check.py | 481 | check.json | base64, email, hashlib, threading | port | false servers |
| tests/tools/mail_false.py | 311 | other tools | base64, email, socket, threading | port | false servers |
| tests/tools/math_accuracy.py | 330 | documents | math, struct, **mpmath** | recorded | exact values of mpmath, as bits |
| tests/tools/memory_check.py | 326 | check.json |  | done | memory_check.lych; its programs are memory_cases.txt |
| tests/tools/minitls.py | 577 | other tools | base64, calendar, hashlib, hmac, socket, struct | port | a TLS of our own that breaks the rules, over std/crypto |
| tests/tools/net_check.py | 687 | check.json | base64, hashlib, socket, ssl, struct, threading | port | raw sockets; TLS peers through the openssl program |
| tests/tools/oauth_check.py | 792 | check.json | base64, hashlib, http, socket, struct, threading, urllib, **jwt** | port | false servers |
| tests/tools/open_types_pairs.py | 115 | check.json | collections, concurrent, hashlib, itertools | port |  |
| tests/tools/passkey_browser.py | 163 | check.json | base64, ctypes, signal, socket, struct, urllib | port | drives an installed Chrome through its debugging port |
| tests/tools/pg_check.py | 266 | check.json | threading | port | drives the installed PostgreSQL |
| tests/tools/pg_false.py | 418 | other tools | base64, hashlib, hmac, socket, struct, threading | port | false servers |
| tests/tools/pg_server.py | 160 | other tools | base64, signal, socket, threading | port | drives the installed PostgreSQL |
| tests/tools/play.mjs | 297 | CI |  | stay | tests the website in a browser through its own scripts |
| tests/tools/profile_check.py | 208 | check.json |  | done | profile_check.lych; its programs are in tests/tools/profiled/ |
| tests/tools/programs_gen.py | 656 | documents |  | port |  |
| tests/tools/programs_more.py | 225 | documents |  | port |  |
| tests/tools/programs_values.py | 579 | documents |  | port |  |
| tests/tools/random_start.py | 71 | check.json |  | done | random_start.lych, random_numbers.lych |
| tests/tools/record_std_checks.py | 45 | documents |  | done | one program: check_cases.lych |
| tests/tools/regex_letters.py | 236 | check.json |  | port | the first compares with Python: its answers are recorded |
| tests/tools/regex_linear.py | 132 | documents |  | port | the first compares with Python: its answers are recorded |
| tests/tools/rom_serial.py | 179 | documents | struct, **serial** | port | the serial port is opened with extern functions; can be tried only with the board |
| tests/tools/small_programs.py | 437 | check.json | ctypes, pty, struct | port | needs a terminal of its own (pty): `script` of Linux, or std/term |
| tests/tools/special_accuracy.py | 243 | documents | math, struct, **mpmath** | recorded | exact values of mpmath, as bits |
| tests/tools/stub_bounds.py | 208 | check.json | ctypes, struct | port | calls machine code at its bytes with ctypes; in Lychee the routines are called as such, and registers and guard pages need a small routine |
| tests/tools/test_dies.py | 73 | check.json |  | done | test_dies.lych |
| tests/tools/tls_check.py | 788 | check.json | base64, hashlib, signal, socket, ssl, struct, threading | port | drives OpenSSL (openssl s_server and s_client) and SChannel, as installed |
| tests/tools/tls_rules.py | 472 | check.json | struct, threading | port | a TLS of our own that breaks the rules, over std/crypto |
| tests/tools/tls_schannel.py | 95 | other tools | ctypes, socket, struct | port | drives OpenSSL (openssl s_server and s_client) and SChannel, as installed |
| tests/tools/tls_wrap.py | 36 | other tools | ssl | port | drives OpenSSL (openssl s_server and s_client) and SChannel, as installed |
| tests/tools/try_projects.py | 70 | check.json | socket, urllib | done | try_projects.lych |
| tests/tools/ui_browser.py | 46 | check.json | functools, html, http, queue, threading | port | together with wasm_browser.py |
| tests/tools/unset_fields.py | 183 | check.json | concurrent, ctypes, resource | port | ctypes calls become extern functions of the program |
| tests/tools/upload_load.py | 198 | nobody | collections, ctypes, hashlib, multiprocessing, socket, threading | port | nothing runs it, but it holds a check; gets a step |
| tests/tools/vector_pairs.py | 251 | check.json, CI | platform | done | vector_pairs.lych, pairs_program.lych |
| tests/tools/wasm.py | 364 | check.json |  | port | begun: wasm.lych on branch tools/only-lychee-next |
| tests/tools/wasm_browser.py | 175 | check.json | ctypes, functools, html, http, queue, signal, threading | port | drives an installed Chrome through its debugging port |
| tests/tools/web_beside.py | 169 | check.json | http, threading | port |  |
| tests/tools/web_left_over.py | 106 | check.json | http, threading | port |  |
| tests/tools/web_threads.py | 1471 | check.json | http, socket, threading, urllib | port |  |
| tests/tools/web_twice.py | 649 | other tools | concurrent, http, threading | port |  |
| tests/tools/ws_frames.py | 505 | check.json | base64, hashlib, signal, socket, struct, threading | port | raw sockets; TLS peers through the openssl program |
| tests/ui/before.js | 9 | check.json |  | port | runs with ui_browser.py |
| tests/ui/drive.js | 60 | check.json |  | port | runs with ui_browser.py |
| tools/build.py | 208 | CI | hashlib, io, tarfile, urllib, zipfile | done | tools/build.lych; the seed compiler runs it |
| tools/check/install.sh | 44 | check.json, CI |  | stay | start the test tool before there is one; to be merged with .github/actions/seed |
| tools/check/run.sh | 26 | CI |  | stay | start the test tool before there is one; to be merged with .github/actions/seed |
| tools/gen_stubs.py | 3009 | documents | struct | port | 2,900 lines are assembly with small macros: the same text has to come out, so equality can be shown byte by byte |
| tools/repackage.py | 461 | nobody | collections | done | deleted with its table: made for one move on 22 December |
| tools/repo_map.py | 112 | check.json |  | done | tools/repo_map.lych |

## How often each gap was met

Counted in the Python originals (`ast`, by commit cbf4fc84), so the numbers say how often a writer of such
programs reaches for the thing, whatever the port did then. *Ported* are 14 files of the first group
(2,820 lines) and 15 of the second (4,862 lines); *to come* are the 107 other files (36,299 lines).

| Gap | Ported, first | Ported, second | To come | For 1,000 lines |
|---|---|---|---|---|
| `a if c else b` | 73 | 175 | 1,036 | 29 |
| Calls that leave an optional parameter out | 47 | 64 | 1,176 | 29 |
| Parameters with a default | 11 | 19 | 438 | 11 |
| `return a, b` | 17 | 39 | 275 | 8 |
| Programs started without a time limit, of all started with `subprocess.run` | 8 of 19 | 16 of 32 | 114 of 158 | 3 |
| Regular expressions that look around | 4 | 6 | 16 | 0.6 |
| Programs whose output goes to another program, or is read late | 0 | 1 | 2 | 0.1 |

**Optional parameters.** The ports write the default at every call, or have a struct of options.
- `tests/tools/fuzz_ends.lych`: `start(ready(Native("0"), path, dir + "/e", false)?, [], 60)`. `false`
  and `[]` say "as usual"; ten calls like it stand in eight tools.
- `tools/build.lych`: `run_within(60, [path, "version"], RunOptions{})`, where `RunOptions{}` says nothing.

**An expression that chooses.** `either(yes, a, b)` stands 71 times in the ports, `if_windows` 6 times; other
places became a variable and an `if`. `either` computes both values, so it cannot guard one of them.
- `tests/tools/bytes_program.lych`: `"${either(g.far, "m + i", "i")} ${pick(...)}"`, a part of a text.
- `tests/tools/memory_check.lych`: `good` is made as a variable first and changed in an `if` below it. In the
  generators there is one trap more: both sides of `either(chance(0.6), pick(xs), pick(ys))` draw a random
  number, so the numbers that follow are others than with a choice of one side.

**A program that waits for ever.** `run` has a limit only when it is asked for, and then `timed_out` has to
be looked at. The Python originals forgot the limit in half of the places, and the ports copied that.
- `tests/tools/ways.lych`: the build of a random program. A compiler in an endless loop held a run for 49
  minutes, until somebody stopped it by hand.
- `tests/tools/checks.lych`: the limit was there, but nobody read `timed_out`: a program that hung looked
  like one that ended with a strange code. Both are `run_within` now, or say it.

**Lookaround.** Rare, and each time it was the edge of a word or of a definition.
- `tests/tools/free_source.lych`, `_names`: `(?<!\w)(?<!(?<!\.)\.)x(?!\w)`, "x as a word, and not a field",
  became 10 lines. `\b` was not enough because of the dot.
- `tests/tools/broken_programs.lych`: `\n(?=(?:fn|struct|enum|test|const) )`, "split before each definition",
  became a replacement that puts a mark there, and a split at the mark.

**Pipes between programs.** The rarest. `proc_open` covers talking with one program.
- `tests/tools/fuzz_waits.lych`: `sh -c "(node long.js; echo $? > code) | (sleep 1; wc -c)"`, for a reader
  that comes late and finds a full pipe.
- `tests/tools/small_programs.py`, to come: `"$0" </dev/null | head -c 3`, for a reader that leaves early.
