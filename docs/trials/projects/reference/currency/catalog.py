"""Items and customers."""
from model import Customer, Failure, Item, Money, State, Store, find_customer, find_item, tier_named
from text import Args, cents_text, check_args, money, parse_currency, parse_money, parse_number, table


def item_command(s: Store, a: Args) -> str:
    verbs = {"add": add_item, "set": set_item, "show": show_item, "list": list_items, "drop": drop_item}
    if a.words[1] not in verbs:
        raise Failure(f"unknown command item {a.words[1]}")
    return verbs[a.words[1]](s, a)


def add_item(s: Store, a: Args) -> str:
    check_args(a, 4, 4, ["group", "rate", "deposit", "units", "currency"], "item add CODE NAME rate=AMOUNT [group= deposit= units= currency=]")
    code = a.words[2]
    if any(it.code == code for it in s.items):
        raise Failure(f"item {code} exists")
    if "rate" not in a.options:
        raise Failure("an item needs a rate")
    if ":" in code or not code:
        raise Failure(f"bad code {code}")
    it = Item(code, a.words[3], "other", rate=0, deposit=0, units=1)
    apply_options(it, a)
    s.items.append(it)
    return f"item {code}"


def set_item(s: Store, a: Args) -> str:
    check_args(a, 3, 3, ["name", "group", "rate", "deposit", "units", "currency"], "item set CODE [name= group= rate= deposit= units= currency=]")
    it = find_item(s, a.words[2])
    apply_options(it, a)
    return f"item {it.code}"


def apply_options(it: Item, a: Args) -> None:
    """Nothing changes when one of the values is bad."""
    rate = parse_money(a.options.get("rate", cents_text(it.rate)))
    deposit = parse_money(a.options.get("deposit", cents_text(it.deposit)))
    units = parse_number(a.options.get("units", str(it.units)), "number")
    currency = parse_currency(a.options.get("currency", it.currency))
    it.currency = currency
    it.rate = rate
    it.deposit = deposit
    it.units = units
    it.name = a.options.get("name", it.name)
    it.group = a.options.get("group", it.group)


def show_item(s: Store, a: Args) -> str:
    check_args(a, 3, 3, [], "item show CODE")
    it = find_item(s, a.words[2])
    return f"{it.code}: {it.name}\ngroup {it.group}\nrate {money(Money({it.currency: it.rate}))} a day\ndeposit {money(Money({it.currency: it.deposit}))}\nunits {it.units}"


def list_items(s: Store, a: Args) -> str:
    check_args(a, 2, 2, ["group"], "item list [group=]")
    return table([
        [it.code, it.name, it.group, money(Money({it.currency: it.rate})), str(it.units)]
        for it in sorted_items(s)
        if it.group == a.options.get("group", it.group)
    ])


def sorted_items(s: Store) -> list[Item]:
    return sorted(s.items, key=lambda it: it.code)


def drop_item(s: Store, a: Args) -> str:
    check_args(a, 3, 3, [], "item drop CODE")
    it = find_item(s, a.words[2])
    for r in s.rentals:
        if r.state in (State.BOOKED, State.OUT) and any(l.code == it.code for l in r.lines):
            raise Failure(f"item {it.code} is in rental {r.id}")
    s.items.remove(it)
    return f"dropped {it.code}"


def customer_command(s: Store, a: Args) -> str:
    verbs = {
        "add": add_customer,
        "set": set_customer,
        "show": show_customer,
        "list": list_customers,
        "block": block_customer,
        "unblock": block_customer,
    }
    if a.words[1] not in verbs:
        raise Failure(f"unknown command customer {a.words[1]}")
    return verbs[a.words[1]](s, a)


def add_customer(s: Store, a: Args) -> str:
    check_args(a, 3, 3, ["email", "tier"], "customer add NAME [email= tier=]")
    if not a.words[2]:
        raise Failure("a customer needs a name")
    tier = tier_named(a.options.get("tier", "basic"))
    c = Customer(len(s.customers) + 1, a.words[2], a.options.get("email"), tier)
    s.customers.append(c)
    return f"customer {c.id}"


def customer_arg(s: Store, text: str) -> Customer:
    return find_customer(s, parse_number(text, "customer"))


def set_customer(s: Store, a: Args) -> str:
    check_args(a, 3, 3, ["name", "email", "tier"], "customer set ID [name= email= tier=]")
    c = customer_arg(s, a.words[2])
    if "tier" in a.options:
        c.tier = tier_named(a.options["tier"])
    if "name" in a.options:
        c.name = a.options["name"]
    if "email" in a.options:
        c.email = a.options["email"] or None
    return f"customer {c.id}"


def show_customer(s: Store, a: Args) -> str:
    check_args(a, 3, 3, [], "customer show ID")
    c = customer_arg(s, a.words[2])
    blocked = " (blocked)" if c.blocked else ""
    rentals = [r for r in s.rentals if r.customer == c.id]
    email = "-" if c.email is None else c.email
    return f"{c.id}: {c.name}{blocked}\nemail {email}\ntier {c.tier.value}\nrentals {len(rentals)}"


def list_customers(s: Store, a: Args) -> str:
    check_args(a, 2, 2, ["tier"], "customer list [tier=]")
    return table([
        [str(c.id), c.name, c.tier.value, "-" if c.email is None else c.email]
        for c in s.customers
        if c.tier.value == a.options.get("tier", c.tier.value)
    ])


def block_customer(s: Store, a: Args) -> str:
    verb = a.words[1]
    check_args(a, 3, 3, [], f"customer {verb} ID")
    c = customer_arg(s, a.words[2])
    c.blocked = verb == "block"
    return f"{verb}ed {c.name}"
