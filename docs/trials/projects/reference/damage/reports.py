"""What the owner asks for."""
from collections import defaultdict

from billing import DUE, billed, deposit_of, invoice_total, is_overdue, open_amount, paid
from catalog import sorted_items
from model import Failure, Rental, State, Store, find_customer
from pricing import late_fee
from stock import units_in
from text import Args, check_args, day_text, money, parse_day, parse_number, table


def report_command(s: Store, a: Args) -> str:
    reports = {
        "revenue": revenue,
        "use": use_of_items,
        "customers": best_customers,
        "overdue": overdue,
        "deposits": deposits,
        "month": month,
    }
    if a.words[1] not in reports:
        raise Failure(f"unknown command report {a.words[1]}")
    return reports[a.words[1]](s, a)


def period_arg(a: Args, usage: str) -> tuple[int, int]:
    check_args(a, 4, 4, [], usage)
    start = parse_day(a.words[2])
    end = parse_day(a.words[3])
    if end < start:
        raise Failure("the end is before the start")
    return start, end


def revenue(s: Store, a: Args) -> str:
    """Invoiced amounts by group of items. Discounts and late fees have lines of their own."""
    start, end = period_arg(a, "report revenue FROM TO")
    groups: dict[str, int] = defaultdict(int)
    discounts = 0
    late = 0
    damage = 0
    for v in s.invoices:
        if not start <= v.day <= end:
            continue
        for x in v.charges:
            if x.text == "discount":
                discounts += x.amount
            elif x.text == "late fee":
                late += x.amount
            elif x.text == "damage" or x.text.startswith("damage: "):
                damage += x.amount
            else:
                groups[x.group] += x.amount
    rows = [[name, money(n)] for name, n in sorted(groups.items(), key=lambda g: (-g[1], g[0]))]
    if discounts:
        rows.append(["discounts", money(discounts)])
    if late:
        rows.append(["late fees", money(late)])
    if damage:
        rows.append(["damage", money(damage)])
    rows.append(["total", money(sum(groups.values()) + discounts + late + damage)])
    return table(rows)


def last_day(s: Store, r: Rental) -> int:
    """The last day on which a rental has its units."""
    if r.state == State.OUT:
        return max(r.end, s.today)
    return r.end if r.returned is None else r.returned


def use_of_items(s: Store, a: Args) -> str:
    """Days on which units of each item were rented, against the days they could have been."""
    start, end = period_arg(a, "report use FROM TO")
    rows = []
    for it in sorted_items(s):
        used = 0
        for r in s.rentals:
            days = min(last_day(s, r), end) - max(r.start, start) + 1
            if r.state != State.CANCELLED and days > 0:
                used += days * units_in(r, it.code)
        could = it.units * (end - start + 1)
        share = f"{(used * 100 + could // 2) // could}%" if could else "-"
        rows.append([it.code, f"{used} of {could}", share])
    return table(rows)


def best_customers(s: Store, a: Args) -> str:
    check_args(a, 2, 3, [], "report customers [COUNT]")
    count = parse_number(a.words[2], "number") if len(a.words) > 2 else 5
    found = [c for c in s.customers if billed(s, c.id) > 0]
    found.sort(key=lambda c: (-billed(s, c.id), c.name))
    return table([[c.name, money(billed(s, c.id)), money(billed(s, c.id) - paid(s, c.id))] for c in found[:count]])


def overdue(s: Store, a: Args) -> str:
    """Invoices that are not paid in time, and rentals that did not come back, with the fee so far."""
    check_args(a, 2, 2, [], "report overdue")
    rows = []
    for v in s.invoices:
        if is_overdue(s, v):
            rows.append([f"invoice {v.id}", find_customer(s, v.customer).name, money(open_amount(s, v)), f"{s.today - v.day - DUE} days"])
    for r in s.rentals:
        if r.state == State.OUT and s.today > r.end:
            rows.append([f"rental {r.id}", find_customer(s, r.customer).name, money(late_fee(r.lines, r.end, s.today)), f"{s.today - r.end} days"])
    return table(rows)


def deposits(s: Store, a: Args) -> str:
    """Deposits of the rentals that are out."""
    check_args(a, 2, 2, [], "report deposits")
    rows = []
    total = 0
    for r in s.rentals:
        if r.state == State.OUT:
            amount = deposit_of(s, r)
            total += amount
            rows.append([f"#{r.id}", find_customer(s, r.customer).name, money(amount)])
    rows.append(["total", "", money(total)])
    return table(rows)


def month(s: Store, a: Args) -> str:
    """One month in numbers."""
    check_args(a, 3, 3, [], "report month YYYY-MM")
    name = a.words[2]
    try:
        parse_day(f"{name}-01")
    except Failure:
        raise Failure(f"bad month {name}") from None

    def inside(day: int) -> bool:
        return day_text(day)[:7] == name

    rented = [r for r in s.rentals if inside(r.start) and r.state != State.CANCELLED]
    units = sum(l.units for r in rented for l in r.lines)
    invoiced = sum(invoice_total(v) for v in s.invoices if inside(v.day))
    received = sum(p.amount for p in s.payments if inside(p.day))
    return table([["rentals", str(len(rented))], ["units", str(units)], ["invoiced", money(invoiced)], ["received", money(received)]])
