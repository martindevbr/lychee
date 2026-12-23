# 8. Database

## 8.2 Several programs on one database (P3, M)

**In short:** only one program can open a database at a time. Until then a program that shares its data serves it with `http_serve`, or uses a PostgreSQL server (item 14.1).

## 8.3 What is still slow or missing (P3, S)

- Single commits take 1,249 ms for 1,000, SQLite 500 to 700, on a busy machine.
- `db_delete` in a transaction past the limit reads a page for each key: 47 to 59 s for 3.6 million random keys, against 12 to 17 s under the limit.
- Outer joins, more than one join in a query, indexes over several fields.
- Beside the database: floats with an exponent are read in 2 microseconds each, writing floats takes 2.7 times the work of serde_json; `std/csv` could read into structs as `std/db` does.
