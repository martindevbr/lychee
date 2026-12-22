# 7. Standard library

What to build next, in which order and why, is in [LIBRARIES.md](../LIBRARIES.md).

## 7.1 Characters beyond ASCII (P3, M)

**In short:** strings are bytes. `upper` and `lower` know Greek, Cyrillic and letters with accents. There is no iteration over characters, no normalization and no sorting by the rules of a language.

## 7.2 Logs and metrics (P2, S)

**In short:** `std/log`, number 5 of the list. A server today has only `eprintln`.

## 7.3 Work for later: a queue and a clock (P2, S)

**In short:** `std/jobs`, number 8 of the list.

## 7.4 Sign in with others, and passkeys (P2, M)

**In short:** `std/oauth`, number 7 of the list.
