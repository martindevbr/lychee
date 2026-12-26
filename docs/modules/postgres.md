# std/postgres

A client for PostgreSQL, written in Lychee on std/net: no libpq. Windows and Linux; tested with version 17, and it speaks the protocol that servers have had since 7.4. A web service on it is [examples/orders.lych](../../examples/orders.lych). For a database inside the program there is [std/db](db.md).

```
import "std/postgres"

struct Note { id int  title str  note ?str }

fn main() ! {
	db := pg_open("postgres://app:secret@localhost/shop")?
	id := pg_insert(db, "notes", {"title": "Buy milk"})?
	for n in pg_query_as[Note](db, "select id, title, note from notes where owner = $1", ["ann"])? {
		println(n.id, n.title, n.note or "")
	}
	pg_close(db)
}
```

```
pg_open(url str) !Pg                                     makes a first connection, to see that it works
pg_close(db Pg)                                          for all threads
pg_query(db Pg, sql str, args []str) ![]map[str]str      the rows
pg_query_as[T](db Pg, sql str, args []str) ![]T          the rows as structs
pg_one(db Pg, sql str, args []str) !?map[str]str         the only row, or none; two are an error
pg_one_as[T](db Pg, sql str, args []str) !?T
pg_exec(db Pg, sql str, args []str) !int                 how many rows changed
pg_exec_many(db Pg, sql str, rows [][]str) !int          once for each list of values, all or none
pg_insert[T](db Pg, table str, row T) !int               a struct or a map; the "id" it got
pg_script(db Pg, sql str) !                              several statements without values
pg_transaction[T](db Pg, f fn() !T) !T                   all statements of f, or none
pg_timeout(db Pg, ms int)                                for each statement; 30000 at first, 0 is none

PG_NULL   pg_bytes(data str) str   pg_array[T](xs []T) str     values that text alone cannot say
pg_raw(sql str) str                                      SQL that the program has put together
pg_code(error str) str                                   "23505"; PG_UNIQUE PG_FOREIGN_KEY PG_NOT_NULL PG_CHECK
                                                         PG_SERIALIZATION PG_DEADLOCK PG_CANCELED
```

## Values

**Values stand in the SQL as `$1`, `$2` and go in the list, always as text:** `[name, str(id), "2026-01-05"]`. The server reads each as the type that its place needs, so a number is no trouble. They travel beside the SQL and are never part of it.

SQL with a value pasted into it (`"... where name = '${name}'"`) does not run: the program stops with a message, at the first try. Only text that stands in the program as it is counts as SQL: a literal, a `const`, `embed("schema.sql")`. Where the text itself must change, for a column to sort by, `pg_raw` lets it through; choose such a name from a list, and never take it from outside.

| Column | Value |
|---|---|
| numbers, `numeric`, `text`, `uuid`, `date`, `interval`, `json`, enums and all others | as PostgreSQL writes it. a `Decimal` field of std/decimal, or `dec(r["price"])`, takes a `numeric` exactly |
| `bool` | `true` or `false` |
| `bytea` | the bytes. To send: `pg_bytes(data)` |
| `timestamptz`, `timestamp` | ISO 8601, `2026-01-05T10:00:00.5+00:00`, always in UTC, and without an offset for `timestamp`: `iso_to_unix(r["at"])?`. To send: the same, for instance `iso_text(t, zone)`. `infinity` and years outside of 1 to 9999 stay as they are |
| arrays | a JSON list: `json_decode[[]str](r["tags"])?`. To send: `pg_array(xs)`, also for `where id = any($1)`. Arrays of enums and of types of your own stay as `{a,b}`: add `::text[]` |
| `NULL` | no entry: `r["note"] or ""`. To send: `PG_NULL`, or `note or PG_NULL` for an optional |

In a struct the fields have the names of the columns. Numbers and bools are read from the text; a `numeric` goes into a `str` without loss or a `float`; an array or a json column may be a list or a struct. A column that is missing is an error, and so is NULL in a field that is not optional. Two columns of one name (`select * from a join b`) are an error: rename one with `as`.

`pg_insert` writes the fields of a struct or a map; `none` is left out, so the column gets its default, and so is an `id` of 0. Lists and structs are written as JSON, which suits `jsonb` columns. The table needs an `id` that is a whole number; for others use `pg_query` with `returning`.

## Errors

The message ends with the code of PostgreSQL, and `pg_code` reads it:

```
id := pg_insert(db, "users", user) catch e {
	if pg_code(e) == PG_UNIQUE { return taken() }
	fail e
}
```

Codes that begin with `08` mean that the connection failed; then nobody knows whether a statement that changes something was done, and it is not tried again by itself. `08007` is that case for the commit of a transaction. The detail that PostgreSQL adds to some errors is left out, since it repeats values of rows. The password is in no message, and a `Pg` that is printed does not show it.

## Transactions

`pg_transaction(db, f)` works like `db_transaction`: `f` uses the same `db`, returns a value (`true` when there is nothing to tell), and everything is undone when it fails, or stops with a runtime error in a handler of `http_serve`. One inside another keeps or loses its own part. When `f` hides the error of a statement and returns, the transaction fails all the same (`25P02`), since PostgreSQL has undone it. `PG_SERIALIZATION` and `PG_DEADLOCK` mean: run it again. `begin` by hand is refused.

## The pool

A `Pg` is a pool that every thread may use at the same time; `http_serve(8080, handle, db)` gives each worker a copy of the same one. Connections are opened when they are needed, 10 at most or `pool=N` in the URL, and a statement waits for one as long as `pg_timeout` says. One that the server has closed is noticed before it is used and replaced. After a timeout, a broken answer or a transaction that was left open, a connection is closed and not used again. What a statement sets for its session (`set role`, temporary tables) stays on one connection and is seen by whoever gets it next: do such things in one transaction with `set local`.

The time limit is kept by the server (`statement_timeout`, error `57014`), and half a second later by the program, should the server be silent. An answer is at most 1 GB, and it is in memory as a whole: read a large table in parts, `where id > $1 order by id limit 1000`.

## The URL

`postgres://user:password@host:port/database?setting=value`, with special characters of the password written as `%XX`. The names of the settings are those of libpq; other ones are refused.

| Setting | Here | libpq |
|---|---|---|
| none about TLS | TLS with the certificate checked; for this machine (`localhost`, `127.*`, `[::1]`) none | `prefer`: TLS if the server likes, and nothing is checked |
| `sslmode=require`, `verify-ca`, `verify-full` | the same: the authority, the dates and the host name are checked | only `verify-full` checks all, `require` nothing |
| `sslmode=disable` | no TLS | the same |
| `sslmode=prefer`, `allow` | refused: anybody on the way can turn TLS off | |
| `sslrootcert=ca.pem` | the authority of this server; without it those of the system | |
| ways to prove who we are | SCRAM-SHA-256; MD5 and clear passwords only with `require_auth=md5` or `password` | whatever the server asks |
| `channel_binding=require` | the password must be tied to the certificate of the server; without it that is done when the server can | the same |
| `application_name`, `connect_timeout` (seconds) | as there | |
| `pool` | most connections, 10 | |

A server that lets us in without a question is accepted unless `require_auth` leaves out `none`. SCRAM with fewer than 4096 rounds or more than 2,000,000 is refused. Letters outside of ASCII in a password are used as they are (no SASLprep).

## Limits

No `COPY` to or from the program, no `LISTEN`, no cursors, no prepared statements that stay, no Unix sockets, Kerberos or client certificates, no list of several hosts. Statements are parsed by the server each time, as with `PQexecParams`.

## Speed

Beside libpq from C, on Linux, both with a server on the same machine; median of 7 runs of [postgres.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/postgres.py), 22 December 2026, on a machine in use by others. The rows as structs were measured again after they stopped going through JSON, in turns with libpq: 117 ms against 116, and 102 ms as maps. The program itself takes 139 million cycles for them, 765 million before.

| | std/postgres | libpq |
|---|---|---|
| one row by its key, 5,000 times | 893 ms | 992 ms |
| the same over TLS | 951 ms | 949 ms |
| 200,000 rows as maps | 105 ms | 138 ms |
| 200,000 rows as structs | 117 ms | 116 ms |
| 10,000 inserts in a transaction | 1,430 ms | 1,676 ms |
| 10,000 inserts with `pg_exec_many` | 40 ms | |

Nearly all of the time for single statements is the server's, so the differences there mean little.

## Tests

[tests/postgres.lych](../../tests/postgres.lych) has a small server of its own, and with `LYCHEE_PG=postgres://...` uses a real one. [tests/tools/pg_check.py](../../tests/tools/pg_check.py) starts PostgreSQL in a folder of its own: 23 ways of signing in, right and wrong, with and without TLS; 30 types with their extremes against `psql`; 24 threads on a pool of 8 while the server is stopped, killed and throws connections out, after which no answer went to the wrong question and no transaction was half done; and a false server that is cut after every byte, damaged 600 times, and lies in SCRAM.
