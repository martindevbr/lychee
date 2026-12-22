# Team board

A board of cards for a team, to see what a larger Lychee program looks like: accounts, boards with members, cards with a person, a day, comments and files, a history, search, CSV, and pages that change by themselves when somebody else changes something.

```
cd examples/board
lychee run main.lych        then open http://localhost:8080
lychee test main.lych
```

| File | What it has |
|---|---|
| `store.lych` | the data and the only code that touches the database |
| `pages.lych` | the HTML templates and the functions that fill them in |
| `live.lych` | the WebSockets, and the thread that knows who is looking |
| `main.lych` | the routes, and tests that play several browsers |
| `public/` | the style sheet and the script of the pages |

The database belongs to the one thread of `web_serve`. A page that is open has a thread of its own for its WebSocket, which never touches the data: it says "changed", and the page asks for the columns again.

For a smaller program explained line by line, see the [tutorial](../../docs/TUTORIAL.md).

## What got in the way

Everything that cost time while writing this, with the smallest example of each.

### Repaired since

**A failure between `db_begin` and `db_commit` left the transaction open.** Every write after it waited for a commit that never came, and was lost when the program ended. `db_transaction` now does both ends.

```
db_begin(db)
id := db_insert(db, "boards", board)?     // db_commit is skipped when this or the next line fails
db_insert(db, "members", member)?
db_commit(db)?
```

**A `Db` could be used in another thread.** It was copied without a word, and the two copies overwrote each other's pages. Now it stops the program with a message.

```
http_serve(8080, handle, App{db: db})?    // a copy for each worker
```

**No conditions in templates.** Showing an error only when there is one needed a list with one element. A section can now have the name of a value.

```
{{#error}}<p>{{error}}</p>{{/error}}
```

**No clock for stored times below a second.** `time_ms()` counts from the start of the system, which a name like that does not say. `unix_ms()` is in `std/time` now.

**The compiler did not say which import was missing.** `unknown function 'delete_file'` said "import the module that has it"; now it says `import "std/fs"`.

**A failed `assert contains(page, "Dig")` said `-1 >= 0`.** Now it shows the two texts.

**A list inside a list did not fit into a template.** An element was a `map[str]str`, so each column was rendered alone and the pieces put together. A template takes a struct now, and its fields may be lists of structs that have lists.

```
template_render(COLUMNS, Columns{columns: [Column{name: "todo", cards: cards}]})
```

**A handler could not fail.** Every database call in it needed a `catch`. It may now: an error that leaves it answers 500 and is printed on the server.

```
fn handle(req Request, app App) !Response { ... }
```

**`http_serve` with a state did not take a function literal.**

```
http_serve(port, (req, n) => Response{status: 200, body: "${n}"}, 5)?
```

**A query tested one field.** The cards of one column were the cards of the board, filtered by hand.

```
Query{table: "cards", where: "board", eq: id, also: Query{where: "column", eq: "todo"}}
```

**A deleted database came back.** The log of a program that was killed was replayed into the new file. The log now belongs to one database and is dropped beside another.

### Still there

**A failed `assert a && b` does not say which half failed.** One `assert` per condition does.

**Texts that differ only in what cannot be seen look the same in a failed assert.** `"a\r\n" == "a\n"` prints two equal lines.

**A room knows how many are in it, not who.** Showing the names took a thread, a channel and an enum: `presence` in `live.lych`, 35 lines.

**A test cannot ask a server when it is ready or let it choose a port.** The tests take a random port and try until it answers. The port has to be below 32768: from there on Linux uses ports for outgoing connections, and one that was just used cannot be opened for a while.

```
port := 20000 + random(12000)
spawn(serve, port)
ws := first_connection("ws://127.0.0.1:${port}/")?
```

**A variable that a function literal uses cannot be assigned after it**, not even when the literal is done.

```
db_transaction(db, () => {
	db_put(db, "a", "1")?
	return true
})?
db = db_open(path)?                       // E019
```
