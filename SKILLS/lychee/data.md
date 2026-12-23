# Data: JSON, tables, money, dates, databases

| Need | Use |
|---|---|
| The state of a small tool | one struct in a JSON file: the pattern in [SKILL.md](SKILL.md) |
| Many rows, or a crash must lose nothing, one program | std/db, below |
| Several programs or machines share the data | std/postgres, below |
| CSV, spreadsheets, sums of money | std/csv, std/xlsx, std/decimal, below |

## JSON

Decode into structs: `json_decode[[]Order](text)?` checks every type and names the wrong field. A field that may be missing or null is `?T`; keys without a field are skipped. `json_encode(v)` takes any value; an object of mixed values is a struct, not a map. Only when the shape is unknown, walk it:

```lychee
import "std/json"

fn name_of(text str) !str {
	user := json_get(json_parse(text)?, "user") or JNull
	match (json_get(user, "name") or JNull) {         // JBool JNum(float) JList([]Json) JObj(map[str]Json)
		JStr(s) { return s }
		else { fail "no name" }
	}
}

test "name" { assert name_of("{\"user\": {\"name\": \"Ann\"}}")? == "Ann" }
```

## From CSV to a spreadsheet, with exact money

```lychee
import "std/csv"
import "std/decimal"
import "std/xlsx"

fn report(text str) ![]Sheet {
	sums := make(map[str]Decimal)
	for row in csv_parse(text)?[1..] {                // [][]str; row 0 is the header
		if len(row) != 2 { fail "bad row ${row}" }
		sums[row[0]] = dec_add(sums[row[0]] or dec(0), dec_parse(row[1])?)
	}
	regions := keys(sums)
	sort(regions, (a, b) => dec_cmp(sums[a], sums[b]) > 0)
	rows := [["Region", "Sum"]]
	for r in regions { append(rows, [r, dec_fmt(sums[r], 2)]) }
	return [Sheet{name: "Sums", rows: rows, widths: [20], formats: ["", "#,##0.00"]}]
}

test "report" {
	sheets := report("region,amount\nNorth,0.10\n\"South, East\",5\nNorth,0.20\n")?
	assert sheets[0].rows[2] == ["North", "0.30"]
	data := xlsx_text(sheets)?                        // write_file(path, data)?
	assert xlsx_parse(data)?[0].name == "Sums"        // xlsx_rows[Sale](sheet)? gives structs by the header
}
```

A CSV file too large for memory: `c := csv_open(path)?`, `while row := csv_row(c)? { }`.

## Dates

A moment is an int, seconds since 1970; a `Date` is what a calendar shows.

```lychee
import "std/time"

test "dates" {
	d := date_parse("18/12/2026", "%d/%m/%Y")?
	assert date_format(date_add_days(d, 14), "%Y-%m-%d") == "2027-01-01"
	assert days_between(d, date_new(2026, 12, 25)) == 7
	z := zone_load("America/Sao_Paulo")?              // zone_fixed(0) is UTC, zone_local()? of this machine
	t := iso_to_unix("2026-12-18T17:43:56-03:00")?
	assert date_format(zone_date(z, t), "%Y-%m-%d %H:%M") == "2026-12-18 17:43"
}
```

## std/db

A database in one file, without SQL. A row is a struct with an `id int` and fields of int, float, bool, str and optionals of them, or a `map[str]str`.

```lychee
import "std/db"
import "std/fs"

struct Account { id int  owner str  cents int }

fn move(db Db, from int, to int, cents int) ! {
	db_transaction(db, () => {                        // all or nothing
		a := db_row_as[Account](db, "accounts", from)? or fail "no account ${from}"
		b := db_row_as[Account](db, "accounts", to)? or fail "no account ${to}"
		if a.cents < cents { fail "not enough" }
		db_update(db, "accounts", from, {"cents": str(a.cents - cents)})?    // these fields only
		db_update(db, "accounts", to, {"cents": str(b.cents + cents)})?
		return true                                   // it has to return something
	})?
}

test "move" {
	db := db_open("skill-bank.db")?
	db_index(db, "accounts", "owner")?                // for each field that queries test
	a := db_insert(db, "accounts", Account{owner: "ann", cents: 500})?
	b := db_insert(db, "accounts", Account{owner: "bob"})?
	move(db, a, b, 200)?
	assert error_of(move(db, a, b, 9999)) == "not enough"
	rich := db_select_as[Account](db, Query{table: "accounts", where: "cents", min: "250", order: "cents", desc: true, limit: 20})?
	assert map(rich, x => x.owner) == ["ann"]
	assert db_select(db, Query{table: "accounts", sum: "cents"})[0]["sum"] == "500"
	db_close(db)
	delete_file("skill-bank.db")?
}
```

- `db_update` with a struct writes every field, the empty ones too: pass a map to change some.
- Values in a `Query` are text: `eq: str(id)`. More conditions: `also: Query{where: "done", eq: "false"}`. For an OR, two queries.
- Each write outside a transaction waits for the disk: put many into one `db_transaction`. "Read, decide, write" belongs into one too.
- One program at a time opens the file; its threads share the `Db`. Also `db_remove(db, table, id)?` and `db_count(db, q)`.

PostgreSQL: `pg_query_as[Note](db, "select id, text from notes where owner = $1", [owner])?`. Values go in as `$1` only, never into the text. The rest: `lychee spec postgres`.
