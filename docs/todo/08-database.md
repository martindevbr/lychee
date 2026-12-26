# 8. Database

## 8.2 Several programs on one database (P3, M)

**In short:** only one program can open a database at a time; its threads share it since 0.26. Until then a program that shares its data serves it with `http_serve`, or uses a PostgreSQL server ([std/postgres](../modules/postgres.md)).

## 8.3 What is still slow or missing (P3, S)

- `db_delete` in a transaction past the limit reads a page for each key: 47 to 59 s for 3.6 million random keys, against 12 to 17 s under the limit.
- On Linux `db_close` deletes the empty log by its path: when somebody has put a link in the place of an open test database, it follows that link.
- Outer joins, more than one join in a query, indexes over several fields.
- Beside the database: writing a list of 400,000 numbers, half of them floats, took 2.9 times the cycles of serde_json after 0.18; writing floats takes a third less work since.
