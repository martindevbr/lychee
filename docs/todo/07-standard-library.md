# 7. Standard library

## 7.1 What is still missing (P2, M each)

- **Dates and time zones:** formatting, parsing and zone data. `std/time` is basic.
- **Big math:** `std/math` exists, but there are no arbitrary-precision numbers outside crypto.
- **Unicode:** strings are bytes. There is no character iteration, case folding or normalization beyond ASCII.
- **Logging and command line arguments:** parsing helpers for flags.
- **Email (SMTP), image formats, compression:** wanted by real sites.
- **Templates:** auto-escaping by context (HTML, attributes, URLs, JavaScript).

Each module should be measured in tokens: a short API a model guesses right beats a complete one.

---
