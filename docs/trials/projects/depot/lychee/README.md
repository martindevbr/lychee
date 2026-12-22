# Depot

The back office of a shop that rents things out. It reads one command per line from standard input, prints an answer for each, and keeps its data in a JSON file: `lychee run main.lych [FILE]`, by default `depot.json`. Errors are answers that start with `error:`; the program goes on. `lychee test main.lych` runs the tests.

| Command | What it does |
|---|---|
| `today [DATE]` | shows or moves forward the current day |
| `item add CODE NAME rate=12.50 [group= deposit= units=]`, `item set`, `show`, `list [group=]`, `drop` | the things for rent |
| `customer add NAME [email= tier=basic\|silver\|gold]`, `set`, `show`, `list [tier=]`, `block`, `unblock` | the customers |
| `free CODE FROM TO`, `calendar CODE FROM DAYS` | what is free |
| `quote CUSTOMER FROM TO CODE[:UNITS]...`, `rent ...` | the price of a rental; books it |
| `pickup ID`, `extend ID TO`, `return ID`, `cancel ID` | the life of a rental; the return writes the invoice |
| `rental show ID`, `rental list [state= customer= item=]` | rentals |
| `invoice ID`, `invoices [customer= status=]`, `pay CUSTOMER AMOUNT [method= note=]`, `balance CUSTOMER`, `statement CUSTOMER` | money |
| `report revenue\|use FROM TO`, `report customers [COUNT]`, `report overdue\|deposits`, `report month YYYY-MM` | reports |
| `export items\|customers\|rentals\|invoices\|payments`, `import FILE` | CSV |
| `find WORD...` | items and customers |

Files: `model` data and lookups, `text` command lines, money, days and tables, `pricing`, `catalog` items and customers, `stock` what is free, `rentals`, `billing`, `reports`, `exchange` CSV and search, `main` the commands.
