"""The life of a rental: quote, book, pick up, extend, return, cancel."""
from dataclasses import dataclass, field

from billing import deposit_of, invoice_text, make_invoice
from catalog import customer_arg
from model import Customer, Failure, Line, Method, Payment, Rental, State, Store, Tier, find_customer, find_item, find_rental, state_named
from pricing import discount, discount_percent, line_price, rent_price
from stock import free_units, units_in
from text import Args, check_args, day_text, money, parse_day, parse_money, parse_number, table


@dataclass
class Wish:
    """What a customer asks for: FROM TO CODE[:UNITS]..."""
    start: int
    end: int
    lines: list[Line] = field(default_factory=list)


def parse_wish(s: Store, words: list[str]) -> Wish:
    start = parse_day(words[0])
    end = parse_day(words[1])
    if end < start:
        raise Failure("the end is before the start")
    w = Wish(start, end)
    for word in words[2:]:
        p = word.split(":")
        it = find_item(s, p[0])
        units = parse_number(p[1], "number") if len(p) > 1 else 1
        if units < 1 or len(p) > 2:
            raise Failure(f"bad number in {word}")
        if any(l.code == it.code for l in w.lines):
            raise Failure(f"{it.code} is there twice")
        w.lines.append(Line(it.code, units, it.rate))
    return w


def price_text(c: Customer, w: Wish) -> str:
    price = rent_price(w.lines, w.start, w.end)
    off = discount(c.tier, price)
    out = [f"{l.code} x{l.units} {money(line_price(l, w.start, w.end))}" for l in w.lines]
    if off > 0:
        out.append(f"discount {discount_percent(c.tier, price)}% {money(-off)}")
    out.append(f"total {money(price - off)}")
    return "\n".join(out)


def quote_command(s: Store, a: Args) -> str:
    check_args(a, 5, 99, [], "quote CUSTOMER FROM TO CODE[:UNITS]...")
    c = customer_arg(s, a.words[1])
    return price_text(c, parse_wish(s, a.words[2:]))


def check_free(s: Store, lines: list[Line], start: int, end: int, but: int) -> None:
    for l in lines:
        free = free_units(s, find_item(s, l.code), start, end, but)
        if l.units > free:
            raise Failure(f"only {max(free, 0)} of {l.code} free")


def rent_command(s: Store, a: Args) -> str:
    check_args(a, 5, 99, [], "rent CUSTOMER FROM TO CODE[:UNITS]...")
    c = customer_arg(s, a.words[1])
    if c.blocked:
        raise Failure(f"{c.name} is blocked")
    if c.tier != Tier.GOLD and sum(r.damage > 0 for r in s.rentals if r.customer == c.id) >= 3:
        raise Failure(f"{c.name} had too much damage")
    w = parse_wish(s, a.words[2:])
    if w.start < s.today:
        raise Failure("the start is in the past")
    check_free(s, w.lines, w.start, w.end, 0)
    r = Rental(len(s.rentals) + 1, c.id, w.start, w.end, w.lines, State.BOOKED)
    s.rentals.append(r)
    return f"rental {r.id}\n{price_text(c, w)}"


def rental_arg(s: Store, text: str) -> Rental:
    return find_rental(s, parse_number(text, "rental"))


def need_state(r: Rental, state: State) -> None:
    if r.state != state:
        raise Failure(f"rental {r.id} is {r.state.value}")


def pickup_command(s: Store, a: Args) -> str:
    check_args(a, 2, 2, [], "pickup RENTAL")
    r = rental_arg(s, a.words[1])
    need_state(r, State.BOOKED)
    if s.today < r.start:
        raise Failure(f"rental {r.id} starts on {day_text(r.start)}")
    if s.today > r.end:
        raise Failure(f"rental {r.id} ended on {day_text(r.end)}")
    r.state = State.OUT
    r.picked = s.today
    return f"out, deposit {money(deposit_of(s, r))}"


def cancel_command(s: Store, a: Args) -> str:
    check_args(a, 2, 2, [], "cancel RENTAL")
    r = rental_arg(s, a.words[1])
    need_state(r, State.BOOKED)
    r.state = State.CANCELLED
    return f"cancelled {r.id}"


def extend_command(s: Store, a: Args) -> str:
    check_args(a, 3, 3, [], "extend RENTAL TO")
    r = rental_arg(s, a.words[1])
    if r.state != State.OUT:
        need_state(r, State.BOOKED)
    end = parse_day(a.words[2])
    if end <= r.end:
        raise Failure(f"rental {r.id} ends on {day_text(r.end)}")
    check_free(s, r.lines, r.end + 1, end, r.id)
    c = find_customer(s, r.customer)
    before = rent_price(r.lines, r.start, r.end)
    after = rent_price(r.lines, r.start, end)
    more = after - discount(c.tier, after) - (before - discount(c.tier, before))
    r.end = end
    return f"until {day_text(end)}, {money(more)} more"


def return_command(s: Store, a: Args) -> str:
    """A rental that comes back early still costs what was booked."""
    usage = "return RENTAL [damage=AMOUNT reason=TEXT]"
    check_args(a, 2, 2, ["damage", "reason"], usage)
    if "reason" in a.options and "damage" not in a.options:
        raise Failure(f"usage: {usage}")
    r = rental_arg(s, a.words[1])
    need_state(r, State.OUT)
    damage = parse_money(a.options.get("damage", "0"))
    r.state = State.RETURNED
    r.returned = s.today
    r.damage = damage
    r.reason = a.options.get("reason", "") if damage else ""
    v = make_invoice(s, r)
    kept = min(damage, deposit_of(s, r))
    if kept:
        s.payments.append(Payment(r.customer, s.today, kept, Method.DEPOSIT, "damage"))
    return f"returned, deposit {money(deposit_of(s, r) - kept)} back\n{invoice_text(s, v)}"


def rental_command(s: Store, a: Args) -> str:
    verbs = {"show": show_rental, "list": list_rentals}
    if a.words[1] not in verbs:
        raise Failure(f"unknown command rental {a.words[1]}")
    return verbs[a.words[1]](s, a)


def show_rental(s: Store, a: Args) -> str:
    check_args(a, 3, 3, [], "rental show ID")
    r = rental_arg(s, a.words[2])
    c = find_customer(s, r.customer)
    out = [f"rental {r.id}, {r.state.value}", f"customer {c.name}", f"from {day_text(r.start)} to {day_text(r.end)}"]
    if r.picked is not None:
        out.append(f"picked up {day_text(r.picked)}")
    if r.returned is not None:
        out.append(f"returned {day_text(r.returned)}")
    if r.damage:
        out.append(f"damage {money(r.damage)}" + (f", {r.reason}" if r.reason else ""))
    out.append(price_text(c, Wish(r.start, r.end, r.lines)))
    return "\n".join(out)


def list_rentals(s: Store, a: Args) -> str:
    check_args(a, 2, 2, ["state", "customer", "item"], "rental list [state= customer= item=]")
    found = s.rentals
    if "state" in a.options:
        state = state_named(a.options["state"])
        found = [r for r in found if r.state == state]
    if "customer" in a.options:
        id = customer_arg(s, a.options["customer"]).id
        found = [r for r in found if r.customer == id]
    if "item" in a.options:
        found = [r for r in found if units_in(r, a.options["item"]) > 0]
    return table([
        [f"#{r.id}", find_customer(s, r.customer).name, day_text(r.start), day_text(r.end), r.state.value, lines_text(r.lines)]
        for r in found
    ])


def lines_text(lines: list[Line]) -> str:
    return " ".join(f"{l.code}:{l.units}" for l in lines)
