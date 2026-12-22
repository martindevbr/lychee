# 8. Database

## 8.2 Several programs on one database (P3, M)

**In short:** only one program can open a database at a time. Until then a program that shares its data serves it with `http_serve`, or uses a PostgreSQL server (item 14.1).

## 8.3 What is still slow or missing (P3, S)

- `db_delete` in a transaction past the limit reads a page for each key: 47 to 59 s for 3.6 million random keys, against 12 to 17 s under the limit.
- A million random keys in one transaction look 5 to 20% slower than in 0.15.0; the reason is not known. The comparison with SQLite is part of item 2.7.
- Outer joins, more than one join in a query, indexes over several fields.
