"""Tasks that change the depot program. The same words for both languages.

`BUGS` is what is wrong in the program that the task `bugs` starts from: (file, right, wrong)."""

TASKS = {
    "damage": """Add damage to the program. An item may come back damaged:
- `return RENTAL [damage=AMOUNT reason=TEXT]`. The invoice gets one more line at its end, `damage: TEXT AMOUNT`, or `damage AMOUNT` without a reason. An amount of 0 or none means no damage. `reason` without `damage` is a usage error; a bad amount changes nothing.
- The deposit of the rental pays for the damage as far as it goes. The answer to `return` then says what is left of the deposit (`returned, deposit 30.00 back`), and what was kept is booked as a payment of the customer on that day with the new method `deposit` and the note `damage`. `pay ... method=deposit` stays an error like that of any unknown method.
- `rental show` of such a rental has a line `damage AMOUNT` or `damage AMOUNT, TEXT` after the line `returned ...`.
- `report revenue` has a line `damage` after `late fees` when there is any, included in the total and in no group.
- `customer show` ends with a line `damage N times, TOTAL` when there was any.
- `export damages` gives the columns rental,customer,day,amount,reason, one row for each damaged rental, in order of rental.
- A customer with three damaged rentals or more cannot rent: `error: NAME had too much damage`. Gold customers can. The check comes right after the one for blocked customers.""",
    "bugs": """Users of the program complain:
- "Two customers were promised the same tent for the same day."
- "A customer who was late with a kayak wanted to keep it some days more. The program said that there was none free, but nobody else had booked one."
- "When we extend a rental, the amount that the program asks for more is sometimes not the difference to what the invoice says in the end."
Find the causes and fix them. Add a test for each. Do not change anything else in what the program does.""",
    "currency": """Amounts get a currency, so that the shop can rent out things that are priced in other currencies.
- An item has a currency for its rate and deposit: `item add` and `item set` take `currency=USD`, three capital letters (else `error: bad currency usd`). Without it a new item is in EUR. A rental keeps the currency of the day it was booked, as it keeps the rate.
- Amounts in EUR print as before, `12.05`; others with their currency, `12.05 USD`. Amounts of different currencies are never added up. Where a sum has several, print them all, EUR first and then by the letters of the currency, joined by ` + `, as in `12.05 + 3.00 GBP + 7.10 USD`, leaving out those that are zero; print `0.00` when nothing is left. This holds everywhere: prices, deposits, invoices, reports, statements.
- A discount is worked out for each currency on its own, also the 5 percent for large rentals, which counts from 1000.00 in that currency. There is one line for each: `discount 10% -4.00` and `discount 15% -170.00 USD`, in the order of currencies above, and in the same way one line for the late fee of each currency in an invoice.
- `pay CUSTOMER AMOUNT` takes `currency=USD`, EUR without it. A payment covers only what is owed in its currency. An invoice is paid when nothing is open in any currency.
- `balance` says `Ann owes 12.00 + 3.00 USD`; when some currencies are owed and others are to spare, `Ann owes 12.00 and has 3.00 USD to spare`.
- Lists that are sorted by an amount (`report revenue`, `report customers`) sort by the amount in EUR, then by name. A customer with anything billed in any currency is in `report customers`.
- `export items` gets a last column `currency`, and its rate and deposit stay plain numbers, so that `import` can read it; `import` takes files with or without that column. The other exports keep their columns, with amounts printed as above.
Whoever uses only EUR must see no difference, apart from the new column in `export items`.""",
    "seasons": """Prices will depend on the days of the rental.
- `season add NAME FROM TO PERCENT` makes the days from FROM to TO dearer or cheaper; PERCENT is a whole number from -90 to 500, such as `20` or `-15` (else `error: bad percent x`). It answers `season NAME`. A name that exists gives `error: season NAME exists`, days that another season has `error: NAME overlaps OTHER` (the first one in order of time), and an end before the start the same error as elsewhere.
- `season list` prints a table of name, first day, last day and percent (`20%`, `-15%`) in order of time. `season drop NAME` answers `dropped NAME`, or `error: no season NAME`.
- What a line of a rental costs on a day is units * rate, changed by the percentage of the season of that day and rounded half up to the cent.
- As before, a full week counted from the start of the rental costs five days, and what remains after the full weeks costs five days at most. The days that cost nothing are the cheapest ones of that week, or of what remains. Each line of a rental is priced on its own.
- A late day costs one and a half times the price of that day, seasons included. The late fee is summed over all lines and days and then rounded half up to the cent.
- Prices always follow the seasons there are now: in `quote`, `rent`, `rental show`, `extend`, the late fees in `report overdue`, and the invoice at the return. An invoice does not change afterwards.
Without seasons every price stays what it is today.""",
}

COMMON = " README.md describes the program. Data files written by the program as it is now must still load. Change README.md where it is about what you changed, and keep the tests of the project passing; add tests for what is new."

# (Lychee file, right, wrong), (Python file, right, wrong)
BUGS = {
    "lychee": [
        ("stock.lych", "Booked { return day >= r.start && day <= r.end }", "Booked { return day >= r.start && day < r.end }"),
        ("rentals.lych", "check_free(s, r.lines, r.end + 1, end, r.id)?", "check_free(s, r.lines, r.end + 1, end, 0)?"),
        ("rentals.lych", """	before := rent_price(r.lines, r.start, r.end)
	after := rent_price(r.lines, r.start, end)
	more := after - discount(c.tier, after) - (before - discount(c.tier, before))
""", """	price := rent_price(r.lines, r.end + 1, end)
	more := price - discount(c.tier, price)
"""),
    ],
    "python": [
        ("stock.py", "        return r.start <= day <= r.end\n", "        return r.start <= day < r.end\n"),
        ("rentals.py", "check_free(s, r.lines, r.end + 1, end, r.id)", "check_free(s, r.lines, r.end + 1, end, 0)"),
        ("rentals.py", """    before = rent_price(r.lines, r.start, r.end)
    after = rent_price(r.lines, r.start, end)
    more = after - discount(c.tier, after) - (before - discount(c.tier, before))
""", """    price = rent_price(r.lines, r.end + 1, end)
    more = price - discount(c.tier, price)
"""),
    ],
}
