"""The data of the shop and how it is looked up, loaded and saved."""
import json
import os
from dataclasses import asdict, dataclass, field
from enum import Enum


class Failure(Exception):
    """What a command answers when it cannot be done."""


class Money(dict[str, int]):
    """Amounts in cents by currency. Missing currencies are zero."""

    def __missing__(self, key: str) -> int:
        return 0

    def __add__(self, other: "Money") -> "Money":
        return Money({k: self[k] + other[k] for k in {**self, **other}})

    def __neg__(self) -> "Money":
        return Money({k: -v for k, v in self.items()})

    def __sub__(self, other: "Money") -> "Money":
        return self + -other

    def parts(self) -> list[tuple[str, int]]:
        return sorted(((k, v) for k, v in self.items() if v), key=lambda x: (x[0] != "EUR", x[0]))


def total(amounts) -> Money:
    return sum(amounts, Money())


class Tier(str, Enum):
    BASIC = "basic"
    SILVER = "silver"
    GOLD = "gold"


class State(str, Enum):
    BOOKED = "booked"
    OUT = "out"
    RETURNED = "returned"
    CANCELLED = "cancelled"


class Method(str, Enum):
    CASH = "cash"
    CARD = "card"
    TRANSFER = "transfer"


@dataclass
class Item:
    code: str
    name: str
    group: str
    rate: int  # Cents per day and unit.
    deposit: int
    units: int
    currency: str = "EUR"


@dataclass
class Customer:
    id: int
    name: str
    email: str | None
    tier: Tier
    blocked: bool = False


@dataclass
class Line:
    """Some units of an item in a rental, at the rate of the day it was booked."""
    code: str
    units: int
    rate: int
    currency: str = "EUR"


@dataclass
class Rental:
    """Days are numbers, see text.parse_day. Both ends of a rental are rented days."""
    id: int
    customer: int
    start: int
    end: int
    lines: list[Line]
    state: State
    picked: int | None = None
    returned: int | None = None


@dataclass
class Charge:
    text: str
    group: str
    amount: int
    currency: str = "EUR"


@dataclass
class Invoice:
    id: int
    customer: int
    rental: int
    day: int
    charges: list[Charge]


@dataclass
class Payment:
    customer: int
    day: int
    amount: int
    method: Method
    note: str
    currency: str = "EUR"


@dataclass
class Store:
    today: int
    items: list[Item] = field(default_factory=list)
    customers: list[Customer] = field(default_factory=list)
    rentals: list[Rental] = field(default_factory=list)
    invoices: list[Invoice] = field(default_factory=list)
    payments: list[Payment] = field(default_factory=list)


def store_from(data: dict) -> Store:
    return Store(
        today=data["today"],
        items=[Item(**x) for x in data["items"]],
        customers=[Customer(**{**x, "tier": Tier(x["tier"])}) for x in data["customers"]],
        rentals=[
            Rental(**{**x, "lines": [Line(**l) for l in x["lines"]], "state": State(x["state"])})
            for x in data["rentals"]
        ],
        invoices=[
            Invoice(**{**x, "charges": [Charge(**c) for c in x["charges"]]}) for x in data["invoices"]
        ],
        payments=[Payment(**{**x, "method": Method(x["method"])}) for x in data["payments"]],
    )


def load_store(path: str, today: int) -> Store:
    if not os.path.exists(path):
        return Store(today)
    try:
        with open(path, encoding="utf-8") as f:
            return store_from(json.load(f))
    except (ValueError, KeyError, TypeError) as e:
        raise Failure(f"cannot read {path}: {e}") from e


def save_store(s: Store, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(asdict(s), f, ensure_ascii=False)


def find_item(s: Store, code: str) -> Item:
    for it in s.items:
        if it.code == code:
            return it
    raise Failure(f"no item {code}")


def find_customer(s: Store, id: int) -> Customer:
    for c in s.customers:
        if c.id == id:
            return c
    raise Failure(f"no customer {id}")


def find_rental(s: Store, id: int) -> Rental:
    for r in s.rentals:
        if r.id == id:
            return r
    raise Failure(f"no rental {id}")


def find_invoice(s: Store, id: int) -> Invoice:
    for v in s.invoices:
        if v.id == id:
            return v
    raise Failure(f"no invoice {id}")


def tier_named(name: str) -> Tier:
    try:
        return Tier(name)
    except ValueError:
        raise Failure(f"no tier {name}") from None


def state_named(name: str) -> State:
    try:
        return State(name)
    except ValueError:
        raise Failure(f"no state {name}") from None


def method_named(name: str) -> Method:
    try:
        return Method(name)
    except ValueError:
        raise Failure(f"no method {name}") from None
