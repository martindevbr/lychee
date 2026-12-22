"""CSV in and out, and search."""
import csv
import io

from billing import billed, paid
from catalog import sorted_items
from model import Failure, Item, Store
from text import Args, check_args, day_text, money, parse_money, parse_number, table

ITEM_COLUMNS = ["code", "name", "group", "rate", "deposit", "units"]


def export_command(s: Store, a: Args) -> str:
    check_args(a, 2, 2, [], "export items|customers|rentals|invoices|payments|damages")
    what = a.words[1]
    rows: list[list]
    if what == "items":
        rows = [ITEM_COLUMNS]
        rows += [[it.code, it.name, it.group, money(it.rate), money(it.deposit), it.units] for it in sorted_items(s)]
    elif what == "customers":
        rows = [["id", "name", "email", "tier", "blocked", "owes"]]
        for c in s.customers:
            rows.append([c.id, c.name, c.email or "", c.tier.value, "yes" if c.blocked else "no", money(billed(s, c.id) - paid(s, c.id))])
    elif what == "rentals":
        rows = [["id", "customer", "from", "to", "state", "code", "units", "rate"]]
        for r in s.rentals:
            for l in r.lines:
                rows.append([r.id, r.customer, day_text(r.start), day_text(r.end), r.state.value, l.code, l.units, money(l.rate)])
    elif what == "invoices":
        rows = [["id", "customer", "rental", "day", "text", "amount"]]
        for v in s.invoices:
            for x in v.charges:
                rows.append([v.id, v.customer, v.rental, day_text(v.day), x.text, money(x.amount)])
    elif what == "payments":
        rows = [["customer", "day", "amount", "method", "note"]]
        rows += [[p.customer, day_text(p.day), money(p.amount), p.method.value, p.note] for p in s.payments]
    elif what == "damages":
        rows = [["rental", "customer", "day", "amount", "reason"]]
        rows += [[r.id, r.customer, day_text(r.returned), money(r.damage), r.reason] for r in s.rentals if r.damage]
    else:
        raise Failure(f"unknown command export {what}")
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue().strip()


def import_command(s: Store, a: Args) -> str:
    """Adds items from a CSV file, or changes those that exist. Nothing changes when a line is bad."""
    check_args(a, 2, 2, [], "import FILE")
    path = a.words[1]
    try:
        with open(path, encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f, strict=True))
    except OSError:
        raise Failure(f"cannot read {path}") from None
    except csv.Error:
        raise Failure(f"{path} is not CSV") from None
    if not rows or rows[0] != ITEM_COLUMNS:
        raise Failure(f"{path} needs the columns of export items")
    read = []
    for i, row in enumerate(rows[1:], 1):
        try:
            read.append(item_of(row))
        except Failure as e:
            raise Failure(f"row {i}: {e}") from None
    added = 0
    for it in read:
        codes = [x.code for x in s.items]
        if it.code in codes:
            s.items[codes.index(it.code)] = it
        else:
            s.items.append(it)
            added += 1
    return f"{added} added, {len(read) - added} changed"


def item_of(row: list[str]) -> Item:
    if len(row) != 6:
        raise Failure("6 fields are needed")
    code, name, group, rate, deposit, units = row
    if not code or ":" in code:
        raise Failure(f"bad code {code}")
    return Item(code, name, group, parse_money(rate), parse_money(deposit), parse_number(units, "number"))


def find_command(s: Store, a: Args) -> str:
    """Items and customers whose texts contain all the words, in upper or lower case."""
    check_args(a, 2, 99, [], "find WORD...")
    wanted = [w.lower() for w in a.words[1:]]
    rows = []
    for it in sorted_items(s):
        text = f"{it.code} {it.name} {it.group}".lower()
        if all(w in text for w in wanted):
            rows.append(["item", it.code, it.name])
    for c in s.customers:
        text = f"{c.name} {c.email or ''}".lower()
        if all(w in text for w in wanted):
            rows.append(["customer", str(c.id), c.name])
    return table(rows)
