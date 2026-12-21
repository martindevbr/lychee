"""The same orders as json_typed.lych, decoded with json.loads into dataclasses and encoded with
json.dumps. Run: python docs/bench/json_typed.py"""
import dataclasses
import json
import time
from dataclasses import dataclass
from typing import Optional


@dataclass
class Customer:
    name: str
    email: str


@dataclass
class Line:
    sku: str
    qty: int
    price: float


@dataclass
class Order:
    id: int
    customer: Customer
    lines: list
    status: str
    note: Optional[str]
    tags: list


def orders(n):
    out = []
    for i in range(n):
        lines = [Line(f"SKU-{i % 97}-{k}", 1 + (i + k) % 5, ((i * 37 + k * 11) % 10000) / 100.0) for k in range(3)]
        note = "leave at the door, ring twice" if i % 3 == 0 else None
        out.append(Order(i, Customer(f"Customer {i}", f"c{i}@example.com"), lines, "shipped", note, ["web", "promo"]))
    return out


def decode(text):
    out = []
    for j in json.loads(text):
        c = j["customer"]
        out.append(Order(j["id"], Customer(c["name"], c["email"]), [Line(l["sku"], l["qty"], l["price"]) for l in j["lines"]], j["status"], j.get("note"), list(j["tags"])))
    return out


def main():
    data = orders(20000)
    text = json.dumps([dataclasses.asdict(o) for o in data], separators=(",", ":"))
    rounds = 5
    t0 = time.perf_counter()
    for _ in range(rounds):
        decode(text)
    t1 = time.perf_counter()
    for _ in range(rounds):
        json.loads(text)
    t2 = time.perf_counter()
    for _ in range(rounds):
        json.dumps([dataclasses.asdict(o) for o in data], separators=(",", ":"))
    t3 = time.perf_counter()
    assert decode(text) == data
    print(f"{len(text) // 1024} KB, {len(data)} orders, ms per round:")
    print(f"  json.loads + dataclasses    {(t1 - t0) / rounds * 1000:.0f}")
    print(f"  json.loads alone            {(t2 - t1) / rounds * 1000:.0f}")
    print(f"  asdict + json.dumps         {(t3 - t2) / rounds * 1000:.0f}")


main()
