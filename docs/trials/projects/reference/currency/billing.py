"""Invoices, payments, deposits and what customers owe."""
from catalog import customer_arg
from model import Charge, Customer, Failure, Invoice, Money, Payment, Rental, Store, find_customer, find_invoice, find_item, method_named, total
from pricing import discount, late_fee, line_price, rent_price
from text import Args, check_args, day_text, money, parse_currency, parse_money, parse_number, table

DUE = 14  # Invoices are due after this many days.


def deposit_of(s: Store, r: Rental) -> Money:
    items = [(l.units, find_item(s, l.code)) for l in r.lines]
    return total(Money({it.currency: n * it.deposit}) for n, it in items)


def make_invoice(s: Store, r: Rental) -> Invoice:
    c = find_customer(s, r.customer)
    v = Invoice(len(s.invoices) + 1, c.id, r.id, s.today, [])
    for l in r.lines:
        it = find_item(s, l.code)
        v.charges.append(Charge(f"{it.name} x{l.units}", it.group, line_price(l, r.start, r.end)[l.currency], l.currency))
    price = rent_price(r.lines, r.start, r.end)
    for k, n in discount(c.tier, price).parts():
        v.charges.append(Charge("discount", "", -n, k))
    for k, n in late_fee(r.lines, r.end, r.end if r.returned is None else r.returned).parts():
        v.charges.append(Charge("late fee", "", n, k))
    s.invoices.append(v)
    return v


def amount_of(x: Charge | Payment) -> Money:
    return Money({x.currency: x.amount})


def invoice_total(v: Invoice) -> Money:
    return total(amount_of(x) for x in v.charges)


def billed(s: Store, customer: int) -> Money:
    return total(invoice_total(v) for v in s.invoices if v.customer == customer)


def paid(s: Store, customer: int) -> Money:
    return total(amount_of(p) for p in s.payments if p.customer == customer)


def open_amount(s: Store, v: Invoice) -> Money:
    left = paid(s, v.customer)
    for x in s.invoices:
        if x.customer != v.customer:
            continue
        t = invoice_total(x)
        if x.id == v.id:
            return Money({k: max(n - max(left[k], 0), 0) for k, n in t.items()})
        left = left - t
    return Money()


def is_overdue(s: Store, v: Invoice) -> bool:
    return s.today > v.day + DUE and bool(open_amount(s, v).parts())


def status_text(s: Store, v: Invoice) -> str:
    left = open_amount(s, v)
    if not left.parts():
        return "paid"
    if is_overdue(s, v):
        return f"overdue {money(left)}"
    return f"open {money(left)}"


def invoice_text(s: Store, v: Invoice) -> str:
    out = [f"invoice {v.id}, {day_text(v.day)}, {find_customer(s, v.customer).name}"]
    out += [f"{x.text} {money(amount_of(x))}" for x in v.charges]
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
    check_args(a, 3, 3, ["method", "note", "currency"], "pay CUSTOMER AMOUNT [method=cash|card|transfer note= currency=]")
    c = customer_arg(s, a.words[1])
    amount = parse_money(a.words[2])
    if amount == 0:
        raise Failure(f"bad amount {a.words[2]}")
    method = method_named(a.options.get("method", "cash"))
    s.payments.append(Payment(c.id, s.today, amount, method, a.options.get("note", ""), parse_currency(a.options.get("currency", "EUR"))))
    return balance_text(s, c)


def balance_text(s: Store, c: Customer) -> str:
    owes = billed(s, c.id) - paid(s, c.id)
    more = Money({k: v for k, v in owes.items() if v > 0})
    spare = Money({k: -v for k, v in owes.items() if v < 0})
    parts = []
    if more:
        parts.append(f"owes {money(more)}")
    if spare:
        parts.append(f"has {money(spare)} to spare")
    return f"{c.name} " + (" and ".join(parts) or "owes nothing")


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
            entries.append((p.day, p.method.value + note, -amount_of(p)))
    entries.sort(key=lambda e: e[0])
    rows = []
    owes = Money()
    for day, text, amount in entries:
        owes = owes + amount
        rows.append([day_text(day), text, money(amount), money(owes)])
    return f"{table(rows)}\n{balance_text(s, c)}"
