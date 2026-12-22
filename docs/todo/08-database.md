# 8. Database

## 8.1 Queries with joins, or a small SQL (P2, L)

**In short:** `std/db` finds rows by one field. It cannot combine tables.

**Underneath:** a plain SQL interface measured 14% more tokens than the function API, and its errors only show when the program runs. A join could be added to the function API: a `Query` that names a second table and the fields to match. It would be executed as an index nested-loop join.

## 8.2 Several programs and compaction (P2, M)

**In short:**
- only one program can open a database at a time;
- the file never gets smaller;
- a large transaction keeps all its pages in memory.

**Underneath:**
- A shared lock protocol, or a small server mode, for several programs.
- Vacuum: copy the live pages to a new file.
- Merging of half-empty pages.
- Spill of large transactions to the log before commit.

## 8.3 Faster indexed inserts (P3, S)

**In short:** inserting rows with indexes is 1.2 times slower than SQLite.

**Underneath:** batch the index updates in a transaction and sort them, so pages are touched once.

---
