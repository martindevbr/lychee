# 8. Database

Joins, counts and sums by group, files that shrink and transactions larger than memory are done ([std/db](../modules/db.md)).

## 8.2 Several programs on one database (P3, M)

**In short:** only one program can open a database at a time.

**Underneath:** a shared lock protocol, or a small server mode. Until then a program that shares its data serves it, with `http_serve` for instance.

## 8.3 What is still slow or missing (P3, S)

- Indexed inserts write their index entries in the order of the keys now; the comparison with SQLite has to be measured again on a quiet machine.
- `db_delete` in a transaction past the limit reads a page for each key: 47 to 59 s for 3.6 million random keys, against 12 to 17 s under the limit.
- A million random keys in one transaction look 5 to 20% slower than in 0.15.0; the reason is not known.
- Outer joins, more than one join in a query, indexes over several fields.
