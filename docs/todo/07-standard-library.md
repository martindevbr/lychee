# 7. Standard library

What to build next, in which order and why, is in [LIBRARIES.md](../LIBRARIES.md).

## 7.1 Characters beyond ASCII (P3, M)

**In short:** strings are bytes. `upper` and `lower` know Greek, Cyrillic and letters with accents. There is no iteration over characters, no normalization and no sorting by the rules of a language.

## 7.4 Sign-in with a real provider (P2, S)

**In short:** `std/oauth` and passkeys were tested against false providers and the virtual device of a browser only. Missing: a run with Google, GitHub or a company's provider, for which somebody has to have an account and a site, and the conformance suite of the OpenID Foundation.
