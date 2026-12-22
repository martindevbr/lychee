"""Invoices, payments, deposits and what customers owe."""
from catalog import customer_arg
from model import Charge, Customer, Failure, Invoice, Payment, Rental, Store, find_customer, find_invoice, find_item, method_named
from pricing import discount, late_fee, line_price, rent_price
from text import Args, check_args, day_text, money, parse_money, parse_number, table

DUE = 14  # Invoices are due after this many days.


def deposit_of(s: Store, r: Rental) -> int:
    return sum(l.units * find_item(s, l.code).deposit for l in r.lines)


def make_invoice(s: Store, r: Rental) -> Invoice:
    """The invoice of a rental that came back."""
    c = find_customer(s, r.customer)
    v = Invoice(len(s.invoices) + 1, c.id, r.id, s.today, [])
    for l in r.lines:
        it = find_item(s, l.code)
        v.charges.append(Charge(f"{it.name} x{l.units}", it.group, line_price(l, r.start, r.end)))
    price = rent_price(r.lines, r.start, r.end)
    off = discount(c.tier, price)
    if off > 0:
        v.charges.append(Charge("discount", "", -off))
    late = late_fee(r.lines, r.end, r.end if r.returned is None else r.returned)
    if late > 0:
        v.charges.append(Charge("late fee", "", late))
    if r.damage:
        v.charges.append(Charge(f"damage: {r.reason}" if r.reason else "damage", "damage", r.damage))
    s.invoices.append(v)
    return v


def invoice_total(v: Invoice) -> int:
    return sum(x.amount for x in v.charges)


def billed(s: Store, customer: int) -> int:
    return sum(invoice_total(v) for v in s.invoices if v.customer == customer)


def paid(s: Store, customer: int) -> int:
    return sum(p.amount for p in s.payments if p.customer == customer)


def open_amount(s: Store, v: Invoice) -> int:
    """What is left to pay of an invoice. Payments cover the oldest invoices first."""
    left = paid(s, v.customer)
    for x in s.invoices:
        if x.customer != v.customer:
            continue
        total = invoice_total(x)
        if x.id == v.id:
            return max(total - max(left, 0), 0)
        left -= total
    return 0


def is_overdue(s: Store, v: Invoice) -> bool:
    return s.today > v.day + DUE and open_amount(s, v) > 0


def status_text(s: Store, v: Invoice) -> str:
    left = open_amount(s, v)
    if left == 0:
        return "paid"
    if is_overdue(s, v):
        return f"overdue {money(left)}"
    return f"open {money(left)}"


def invoice_text(s: Store, v: Invoice) -> str:
    out = [f"invoice {v.id}, {day_text(v.day)}, {find_customer(s, v.customer).name}"]
    out += [f"{x.text} {money(x.amount)}" for x in v.charges]
    out.append(f"total {money(invoice_total(v))}")
    return "\n".join(out)


def invoice_command(s: Store, a: Args) -> str:
    check_args(a, 2, 2, [], "invoice ID")
    v = find_invoice(s, parse_number(a.words[1], "invoice"))
    return f"{invoice_text(s, v)}\n{status_text(s, v)}"


def invoices_command(s: Store, a: Args) -> str:
    check_args(a, 1, 1, ["customer", "status"], "invoices [customer= status=paid|open|overdue]")
    found = s.invoices
    if "customer" in a.options:
        id = customer_arg(s, a.options["customer"]).id
        found = [v for v in found if v.customer == id]
    rows = []
    for v in found:
        status = status_text(s, v)
        if status.startswith(a.options.get("status", "")):
            rows.append([str(v.id), day_text(v.day), find_customer(s, v.customer).name, money(invoice_total(v)), status])
    return table(rows)


def pay_command(s: Store, a: Args) -> str:
    check_args(a, 3, 3, ["method", "note"], "pay CUSTOMER AMOUNT [method=cash|card|transfer note=]")
    c = customer_arg(s, a.words[1])
    amount = parse_money(a.words[2])
    if amount == 0:
        raise Failure(f"bad amount {a.words[2]}")
    method = method_named(a.options.get("method", "cash"))
    s.payments.append(Payment(c.id, s.today, amount, method, a.options.get("note", "")))
    return balance_text(s, c)


def balance_text(s: Store, c: Customer) -> str:
    owes = billed(s, c.id) - paid(s, c.id)
    if owes > 0:
        return f"{c.name} owes {money(owes)}"
    if owes < 0:
        return f"{c.name} has {money(-owes)} to spare"
    return f"{c.name} owes nothing"


def balance_command(s: Store, a: Args) -> str:
    check_args(a, 2, 2, [], "balance CUSTOMER")
    return balance_text(s, customer_arg(s, a.words[1]))


def statement_command(s: Store, a: Args) -> str:
    """Invoices and payments of a customer by day, with what is owed after each."""
    check_args(a, 2, 2, [], "statement CUSTOMER")
    c = customer_arg(s, a.words[1])
    entries = [(v.day, f"invoice {v.id}", invoice_total(v)) for v in s.invoices if v.customer == c.id]
    for p in s.payments:
        if p.customer == c.id:
            note = f" ({p.note})" if p.note else ""
            entries.append((p.day, p.method.value + note, -p.amount))
    entries.sort(key=lambda e: e[0])
    rows = []
    owes = 0
    for day, text, amount in entries:
        owes += amount
        rows.append([day_text(day), text, money(amount), money(owes)])
    return f"{table(rows)}\n{balance_text(s, c)}"
