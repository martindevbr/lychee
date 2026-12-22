# 11. Self-hosting

The compiler is written in Lychee, and the release before it builds it ([SELFHOST.md](../SELFHOST.md)).

## 11.3 The compiler in packages (P2, M)

**In short:** all files of `compiler/` share one set of names, so every name carries a prefix (`ck_error`) and every file lists the files it uses. Packages exist since 0.15 and `tools/repackage.py` makes the move; the plan, tried on a copy, is in [PACKAGES.md](../PACKAGES.md#the-compilers-own-files).

**When:** after all other branches that touch `compiler/` are merged, with nobody else working there. The programs it writes have to be the same bytes before and after.
