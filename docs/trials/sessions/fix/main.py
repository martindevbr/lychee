"""A warehouse: reads commands from standard input and prints an answer for each one."""
import sys
from dataclasses import dataclass, field


class Failure(Exception):
    pass


@dataclass
class Product:
    sku: str
    name: str
    price: int
    stock: int = 0
    reserved: int = 0


@dataclass
class Line:
    sku: str
    qty: int


@dataclass
class Order:
    id: str
    lines: list = field(default_factory=list)
    state: str = "open"


@dataclass
class Move:
    day: int
    sku: str
    qty: int
    why: str


@dataclass
class House:
    products: dict = field(default_factory=dict)
    orders: dict = field(default_factory=dict)
    moves: list = field(default_factory=list)
    day: int = 1


def number(s):
    if not (s.isascii() and s.isdigit()):
        raise Failure(f"bad number {s}")
    return int(s)


def need(words, n):
    if len(words) < n:
        raise Failure("bad command")


def product(h, sku):
    if sku not in h.products:
        raise Failure(f"no product {sku}")
    return h.products[sku]


def order(h, id):
    if id not in h.orders:
        raise Failure(f"no order {id}")
    return h.orders[id]


def note(h, sku, qty, why):
    h.moves.append(Move(h.day, sku, qty, why))


def free(p):
    return p.stock - p.reserved


def money(cents):
    return f"{cents // 100}.{cents % 100}"


def cmd_new(h, w):
    """new SKU PRICE NAME..."""
    need(w, 4)
    if w[1] in h.products:
        raise Failure(f"product {w[1]} exists")
    price = number(w[2])
    h.products[w[1]] = Product(w[1], " ".join(w[3:]), price)
    return "ok"


def cmd_in(h, w):
    """in SKU QTY"""
    need(w, 3)
    p = product(h, w[1])
    qty = number(w[2])
    p.stock += qty
    note(h, p.sku, qty, "in")
    return f"stock {p.stock}"


def cmd_out(h, w):
    """out SKU QTY"""
    need(w, 3)
    p = product(h, w[1])
    qty = number(w[2])
    if qty > p.stock:
        raise Failure(f"only {free(p)} free")
    p.stock -= qty
    note(h, p.sku, -qty, "out")
    return f"stock {p.stock}"


def cmd_reserve(h, w):
    """reserve ORDER SKU QTY"""
    need(w, 4)
    p = product(h, w[2])
    qty = number(w[3])
    if qty > free(p):
        raise Failure(f"only {free(p)} free")
    if w[1] not in h.orders:
        h.orders[w[1]] = Order(w[1])
    o = order(h, w[1])
    if o.state != "open":
        raise Failure(f"order {o.id} is {o.state}")
    p.reserved += qty
    o.lines.append(Line(p.sku, qty))
    return f"reserved {qty}"


def cmd_cancel(h, w):
    """cancel ORDER"""
    need(w, 2)
    o = order(h, w[1])
    if o.state != "open":
        raise Failure(f"order {o.id} is {o.state}")
    for l in o.lines:
        p = product(h, l.sku)
        p.reserved -= l.qty
    o.state = "cancelled"
    return f"cancelled {o.id}"


def cmd_ship(h, w):
    """ship ORDER"""
    need(w, 2)
    o = order(h, w[1])
    if o.state != "open":
        raise Failure(f"order {o.id} is {o.state}")
    total = 0
    for l in o.lines:
        p = product(h, l.sku)
        p.stock -= l.qty
        total += l.qty * p.price
        note(h, p.sku, -l.qty, f"order {o.id}")
    o.state = "shipped"
    return f"shipped {o.id} {money(total)}"


def cmd_day(h, w):
    """day"""
    h.day += 1
    return f"day {h.day}"


def cmd_stock(h, w):
    """stock"""
    out = []
    value = 0
    for p in sorted(h.products.values(), key=lambda p: p.sku):
        out.append(f"{p.sku} {p.stock} {free(p)} {p.name}")
        value += p.stock * p.price
    out.append(f"value {money(value)}")
    return "\n".join(out)


def cmd_history(h, w):
    """history SKU"""
    need(w, 2)
    p = product(h, w[1])
    out = []
    left = 0
    for m in h.moves:
        if m.sku != p.sku:
            continue
        left += m.qty
        out.append(f"{m.day} {m.qty} {left} {m.why}")
    return "\n".join(out) or "nothing"


COMMANDS = {
    "new": cmd_new,
    "in": cmd_in,
    "out": cmd_out,
    "reserve": cmd_reserve,
    "cancel": cmd_cancel,
    "ship": cmd_ship,
    "day": cmd_day,
    "stock": cmd_stock,
    "history": cmd_history,
}


def execute(h, line):
    w = line.split(" ")
    if w[0] not in COMMANDS:
        raise Failure("bad command")
    return COMMANDS[w[0]](h, w)


def main():
    h = House()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            print(execute(h, line))
        except Failure as e:
            print(f"error: {e}")


if __name__ == "__main__":
    main()
