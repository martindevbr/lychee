# std/db

An embedded database: one file, crash safe, with keys and values at the bottom and tables of rows with indexes on top. It is written in Lychee like the rest of the library; there is no SQLite or other outside code.

```
db := db_open("app.db")?
db_put(db, "greeting", "hello")?
println(db_get(db, "greeting") or "none")

id := db_insert(db, "notes", db_fields(["title", "Buy milk", "user", "ann"]))?
db_index(db, "notes", "user")?
for n in db_select(db, Query{table: "notes", where: "user", eq: "ann", desc: true, limit: 20}) {
	println(n["id"] or "", n["title"] or "")
}
db_close(db)
```

## Opening and closing

```
db_open(path str) !Db        opens the file, creating it when missing; replays the log after a crash
db_close(db Db)              writes everything to the main file, removes the log, closes
db_compact(db Db) !          makes the file as small as its content allows
db_check(db Db) []str        reads the whole file and says what is wrong in it, [] when it is sound
```

The database is the file at `path` and its log `path-wal`, created next to it. Only one program at a time can have a database open: a second `db_open` of the same file, from any program, fails until the first one closes it. Using a `Db` after `db_close` stops the program. Without `db_close` nothing committed is lost: the next `db_open` replays the log. A file that is not a database makes `db_open` fail with `db: app.db is not a database or its first page is damaged`.

Pages that deletions leave less than a third full join a neighbour, and pages that become free are used by later writes. The file gets smaller by itself when more than half of its pages are free and at most 16 MB are in use, at a `db_close` or when the log starts over. `db_compact` does it at any time while the program runs, for a file of any size: the last pages move into the free places, in one transaction, and the end of the file is cut off. It takes time in line with the size of the file.

Files of older versions open as they are. A file that this version wrote opens in older versions too once it was closed with `db_close`; before that its log may hold a large transaction, which only this version reads.

`db_check` is for a database that has been through something: a disk that failed, a copy made while a program was writing, or version 0.26.0 (see below). It takes about as long as reading the whole file, and other threads wait with their writes meanwhile.

```
db := db_open("app.db")?
for line in db_check(db) { println(line) }      // page 47 is used twice, the second time by the list of free pages
```

**Version 0.26.0** could damage a database when several threads shared it, one of them wrote inside `db_snapshot` after another had written, and the program went on after the runtime error that this gives, as a server does. `db_check` finds pages that are lost, used twice or wrongly free, and rows that an index lacks. It cannot find a commit that was lost with a whole and sound older state in its place. A damaged file is repaired by copying: read what can be read, with `db_scan` and `db_select`, into a new database.

For a test, `db := db_for_test()?` opens a new, empty database in a directory of its own. `lychee test` closes and deletes it when all tests have run, whether they passed or failed. It stays, in the directory of the system for temporary files, when the program ends before that, with a runtime error or `exit`, and in a program that is no test.

## Keys and values

```
db_put(db Db, key str, value str) !
db_get(db Db, key str) ?str
db_delete(db Db, key str) !bool                     false when the key was not there
db_scan(db Db, from str, to str, limit int) []DbItem    from <= key < to; to "" means no end
db_prefix(db Db, prefix str, limit int) []DbItem       keys that start with prefix
struct DbItem { key str, value str }
```

Keys and values are any bytes. Keys are ordered by their bytes, as `<` orders strings, and scans return them in that order. `limit` 0 means no limit. A key is at most 999 bytes; a longer one makes `db_put` fail. A value can be as long as memory allows; values longer than about 1 KB are stored in pages of their own.

## Transactions

```
db_begin(db Db)              starts a transaction
db_commit(db Db) !           writes every change since db_begin, all of them or none
db_rollback(db Db)           drops every change since the outermost db_begin
db_transaction(db, f) !T     runs f, a fn() !T: commits when it returns, rolls back when it fails
db_snapshot(db, f) !T        runs f, a fn() !T, whose reads all see one state; for several threads
db_done(db)                  in a handler of web_serve: done with writing, so others may; for slow work after it
```

`db_transaction` is the one to use when a step in between can fail. After `db_begin`, a `?` that leaves the function skips `db_commit`, and everything written from then on waits for a commit that never comes and is lost when the program ends.

```
id := db_transaction(db, () => {
	id := db_insert(db, "boards", board)?
	db_insert(db, "members", Member{board: id, user: owner})?
	return id
})?
```

`f` has to return a value, `true` when there is nothing to tell. A `db_transaction` inside another is part of it.

See [Several threads](#several-threads) for transactions of threads beside each other.

Outside a transaction each change is committed on its own, which means a wait for the disk. Put many changes between `db_begin` and `db_commit` to write them in one go: that is hundreds of times faster. Transactions nest: an inner `db_commit` does nothing, the outer one writes. `db_close` drops a transaction that was never committed. When the log cannot be written, for instance because the disk is full, `db_commit` fails, the transaction is rolled back and the database keeps its state before `db_begin`: it may be tried again. When the disk refuses that too, the error says that the database is closed. Then the change may have been saved or not, as after a runtime error in `db_commit`: look after the next `db_open`, before writing it again. Reads inside a transaction see its own changes.

## Several threads

Open the database once and give the `Db` to the threads, as an argument of `spawn`, over a channel or in the state of `http_serve`: each works with a copy that has a cache of its own (up to 4 MB, 16 MB in the thread that opened it) over the same file.

```
db := db_open("app.db")?
t := spawn(import_orders, db)                // fn import_orders(db Db) !
n := db_count(db, Query{table: "orders"})    // waits for nobody
```

- Reads never wait for writers, nor writers for reads. Each read (`db_get`, `db_select`, ...) sees the state after some commit, whole. To see one state in several reads, put them into `db_snapshot`, or into `db_transaction` when a write depends on them.
- One transaction at a time: `db_begin`, `db_transaction` and each write outside of them wait for the transaction of another thread, in the order in which they came. So keep slow work out of a transaction. After 10 s of waiting a line goes to stderr.
- "Read, decide, write" belongs into one `db_transaction`. A write inside `db_snapshot` stops with an error when another thread has written since its start, because it could rest on old data.
- A thread that ends inside a transaction, or a request that a runtime error ends, drops it. A `?` between `db_begin` and `db_commit` leaves it open: the others wait until this thread commits or rolls back. `db_transaction` has no such gap. In a function that answers a request the compiler refuses such a `?`, and a server ends a transaction that a handler leaves open: the request gets 500 and a line on stderr names it.
- `db_close` closes the database for all threads, once those that read have ended. After 10 seconds it returns, and the last reader closes the files. An error of the disk closes it for all in the same way: `db_open` then opens it again, and replays the log; a site of `web_serve` does that by itself ([Errors](web.md#requests-beside-each-other)).

While threads read, a commit keeps the pages that it changes in memory as they were, until nobody needs them. That is a sixteenth of the memory of the machine at most (or 64 MB, where that is more). A thread that holds one state while more than that changes gets a runtime error at its next read. A commit that changes more than 64 MB of existing pages waits for the threads that read, 10 s at most, and threads that begin to read wait for it.

## Tables

A row is a `map[str]str` from field names to values, the same type `std/template` takes. Every row has an `"id"` field, a whole number given by `db_insert`.

```
db_fields(pairs []str) map[str]str                  db_fields(["title", t, "done", "0"]) builds a row
db_insert(db Db, table str, row map[str]str) !int   the new id: 1, 2, 3... per table; also sets row["id"]
db_row(db Db, table str, id int) ?map[str]str       the row with its "id", or none
db_update(db Db, table str, id int, changes map[str]str) !bool   sets the given fields, keeps the others
db_remove(db Db, table str, id int) !bool           false when there was no such row
db_index(db Db, table str, field str) !             keeps an index on a field; builds it from the rows there
db_select(db Db, q Query) []map[str]str             the rows that pass a query
db_count(db Db, q Query) int                        how many rows db_select would return, without decoding them
db_remove_rows(db Db, q Query) !int                 removes the rows of a query, returns how many
db_json(rows []map[str]str) str                     a JSON array of objects; every value is a JSON string
db_select_as[T](db Db, q Query) ![]T                the rows of a query as structs
db_row_as[T](db Db, table str, id int) !?T          one row as a struct, or none
```

`db_insert` and `db_update` also take a struct whose fields are int, float, bool, byte, str or an enum without values, or optionals of these (`?int`): each field becomes a row field, numbers and bools as their text, an enum as the name of its variant (`where: "status", eq: "${Asked}"`), and a `none` field is left out. With a struct, `db_update` writes every field that is not `none`, zero values and empty texts included: to change only some fields, pass a map of them, or read the row with `db_row_as` first. `db_select_as` and `db_row_as` read rows back by field name, numbers and bools from their text; a field the row lacks is zero, or `none` for an optional, and text that is not a number, or not a variant, fails with the field's name. An enum has no zero: the row must have it, or the field is optional. In a program with std/decimal a `Decimal` can be a field too, and is kept exactly. Other field types are a compile error; store a list as `json_encode(list)` in a str field.

Tables need no declaration: a table exists once a row is inserted, and a query on a table without rows returns an empty list. Rows of one table may have different fields, and a missing field reads as `""`. Ids are never given twice in a table, even after a removal. An `"id"` in the row given to `db_insert` or in the changes of `db_update` is ignored. Table and field names must be non-empty, at most 200 bytes and free of zero bytes. Call `db_index` at start-up for the fields that queries test; it does nothing when the index exists.

```
struct Query {
	table str
	where str        the field to test; "" means every row
	eq ?str          where equals eq
	min ?str         where >= min
	max ?str         where <= max
	prefix ?str      where starts with prefix
	order str        the field to sort by; "" means the id
	desc bool        largest first
	limit int        at most this many rows; 0 means all
	offset int       skip this many rows first
	also ?Query      one more condition
	join str         a second table
	on str           the field of table that matches; "" means the id
	to str           the field of join that matches; "" means the id
	group str        one row for each value of this field
	sum str          the field to add up
}
```

`also` adds a condition, which may have another in turn, and a row has to pass them all:

```
Query{table: "cards", where: "board", eq: id, also: Query{where: "column", eq: "todo"}}
```

An `also` uses only `where`, `eq`, `min`, `max`, `prefix` and its own `also`. The order in which the conditions are written does not matter: the query reads the rows of an `id` or of an indexed field with `eq` when there is one, and tests the others on them.

**Two tables.** `join` names a second table, and `on` the field of the first that holds its id. Each row of the result has the fields of both, those of the second as `TABLE_FIELD`:

```
// The newest 20 posts, each with "users_name" and the other fields of its author.
db_select(db, Query{table: "posts", join: "users", on: "user", desc: true, limit: 20})
// The other way: the users of a city, once for each of their posts.
db_select(db, Query{table: "users", where: "city", eq: "Porto", join: "posts", to: "user"})
```

With both `on` and `to`, neither is the id. Rows without a match are left out. `where`, `order`, `group`, `sum` and the conditions of `also` take fields of either table, those of the second by the same long name (`where: "users_city"`). The first table is read through the index of its condition, and then the second by id or by the index on `to`; without that index it is read once as a whole. So give as `table` the one whose condition leaves the fewest rows. One `join` per query.

**Counts and sums.** With `group` the result has one row for each value of that field, with the value, `"count"` and, when `sum` names a field, `"sum"`. `order` can be `"count"` or `"sum"`; without it the rows come in the order of the values. `sum` alone gives one row for everything.

```
// The ten customers who paid the most.
db_select(db, Query{table: "orders", where: "paid", eq: "1", join: "customers", on: "customer", group: "customers_name", sum: "total", order: "sum", desc: true, limit: 10})
// How much there is in all.
db_select(db, Query{table: "orders", sum: "total"})[0]["sum"]
```

Text that is not a number counts as zero. Whole numbers add up exactly; with fractions the sum is a float, but in a program with std/decimal it is exact: keep money in a `Decimal` field. `db_count` gives the number of joined rows or of groups, `db_select_as` reads them into structs with these field names, and `db_remove_rows` refuses such queries. Without a join nothing but the groups is kept in memory; the rows of a join are, except with a `limit` in the order of the first table.

Fields left out of a `Query` literal are empty, zero or `none`, so a query names only what it needs: `Query{table: "posts", desc: true, limit: 20}` is the 20 newest posts. The tests on `where` that are given must all pass. Rows come sorted by `order`, and rows with equal values in id order (reversed with `desc`).

**Order of values.** A value written the way `str(n)` writes a whole number (`"42"`, `"-7"`, not `"007"` or `"4.5"`) compares as that number, and before any other text. Other text compares by its bytes. This order is used by `min`, `max` and `order`. Store numbers as `str(n)` and they sort as numbers.

In a program with [std/decimal](decimal.md) numbers with a point, as `str` writes a `Decimal` (`"4.5"`, `"-0.25"`), compare as numbers too, among the whole ones. The file is the same, and an index made before still serves: a range over such a field reads the numbers with a point in it and compares them. `eq` with a `Decimal`, `eq: price` or `eq: dec(100)`, finds the number however it is written, `100`, `100.0` and `100.00`. `eq` with a `str` compares texts, always, in every field: `eq: "100"` finds only `100`. (A number with an exponent is a text too.) `group` and `join` compare texts as well, except in `db_select_as[T]` when `T` has the field as a `Decimal`: then rows with the same number are one group. There `eq` with a `str` for such a field is an error of the compiler.

**Speed.** A query whose `where` is `"id"` or a field with `db_index` reads only the matching rows; other queries read the whole table. A query in id order with a `limit` stops at the limit, so `Query{table: "posts", desc: true, limit: 20}` reads 20 rows whatever the size of the table. A `prefix` made of digits and `-` cannot use an index (numbers are not stored as text there) and reads the whole table.

## How it works

The file is a B+tree of 4096-byte pages. A commit first appends the images of the changed pages to the log, as one record with a checksum, and waits until the log is on the disk (`FlushFileBuffers` on Windows, `fdatasync` on Linux, as SQLite does: the data and the length of the file, not its times). Then it writes the pages into the main file. When the log passes 4 MB the main file is synced and the log starts over. `db_open` replays every complete record of the log, so after a crash, at any moment, each transaction is either fully there or not at all; a record cut short or damaged is ignored with every record after it. A page image of the main file that a crash left half written is replaced by the log. The log and the main file carry the same number, a random one for each database that goes up each time the log starts over, so a log that a deleted or replaced file left behind is dropped and never mixed into another database. A file that is no database is refused and left as it is, with its log. `tests/tools/db_power.py` checks this by losing, at hundreds of moments of a run, any part of what was not synced yet. Up to 4095 page images (16 MB) are cached in memory and searched in place; the pages a transaction changes stay in memory until it commits, or until they take a quarter of the memory of the machine (or of its container; at least 32,768 pages): then they go to the log, where they count for nothing until the commit adds the head of the record. From then on the changes of the transaction wait in memory, where reads see them, and go into the tree in the order of their keys, many at a time, so that keys in random order do not write the same pages again and again. The entries of indexes wait in memory and are written in order, 20,000 at a time, before anything reads them and at the commit, so that rows in any order change each page of an index only once or twice. `tests/tools/db_model.py` compares random work with a map, on a copy of the library with limits a thousand times smaller, and checks that each page of the file is used exactly once.

With several threads the file is written in the same way. Before a commit writes its pages it copies what they held into shared memory, with the number of the commit. A reader notes the number of the last commit in a slot, reads a page from the file and then looks whether a commit after its own state had put that page aside; if so it takes that copy. Each commit adds the numbers of its pages to a ring, from which every thread learns what to drop from its cache. `tests/tools/db_threads.py` runs random schedules with limits a thousand times smaller and compares every state that a reader sees with a model; `db_power.py --threads 4` and `docs/bench/db_crash.sh` with threads do the same for power failures and killed programs.

Keys of the tables live in the same tree as the keys of `db_put`, under a different first byte, so they never collide. A row is one entry; an index is one entry per row, its key built from the value and the id.

## Limits

- One program at a time: there is no sharing between processes. The threads of a program share a database, one transaction after the other.
- A transaction of any size works. It may take a quarter of the memory of the machine, or some 700 MB where that is more. Past that it goes on with less: inserting four million random keys took 18 to 25 s with the limit forced down to 32,768 pages, and 11 to 14 s all in memory; deleting nine tenths of them, 47 to 59 s against 12 to 17 s, because each `db_delete` reads a page to say whether the key was there.
- A program that shares its data with others has to serve it, with `http_serve` for instance.
- An index keeps the first 400 bytes of a text value. Queries still compare whole values, but rows whose indexed values share their first 400 bytes come out of an index in id order.
- A page that cannot be read or does not make sense is a runtime error naming the file (`trap: db: damaged page 12 in app.db`): it stops the program, or ends one request of `http_serve`, and closes the database. Writes report their errors through `!`.
- No SQL, one join per query and no outer join, one field per index, and conditions that all have to hold (`also`), not one or the other. For an OR, join two queries in code.
