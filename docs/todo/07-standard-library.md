# 7. Standard library

What to build next, in which order and why, is in [LIBRARIES.md](../LIBRARIES.md).

## 7.1 Characters beyond ASCII (P3, M)

**In short:** strings are bytes. `upper` and `lower` know Greek, Cyrillic and letters with accents. There is no iteration over characters, no normalization and no sorting by the rules of a language.

## 7.4 Sign-in with a real provider (P2, S)

**In short:** `std/oauth` and passkeys were tested against false providers and the virtual device of a browser only. Missing: a run with Google, GitHub or a company's provider, for which somebody has to have an account and a site, and the conformance suite of the OpenID Foundation.

## 7.5 Reading JSON by key (P2, S)

**In short:** `j.text_at("name")`, `number_at`, `flag_at` and `list_at` in `std/json`, with "", 0, false and [] when it is missing or something else. One program of 355,000 tokens reads so at 298 places and would lose about 950 tokens. In `std/`, `examples/`, `templates/`, two frameworks and the comparisons, 30 functions written by hand do the same with 1,443 tokens, of which about 900 would go; the four programs for the order task that read JSON by key each wrote their own.
