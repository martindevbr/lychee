from collections import defaultdict
from dataclasses import dataclass


@dataclass
class Order:
    name: str
    city: str
    amount: int


def parse(line: str) -> Order:
    p = line.split(",")
    if len(p) != 3:
        raise ValueError(f"bad line: {line}")
    return Order(p[0], p[1], int(p[2]))


def main() -> None:
    text = "ann,paris,120\nbob,rome,80\ncid,paris,30\ndan,oslo,200\nbad line"
    orders: list[Order] = []
    for line in text.split("\n"):
        try:
            orders.append(parse(line))
        except ValueError:
            continue
    by_city: dict[str, int] = defaultdict(int)
    for o in orders:
        by_city[o.city] += o.amount
    cities = sorted(by_city, key=lambda c: -by_city[c])
    orders.sort(key=lambda o: -o.amount)
    top = [o.name for o in orders[:3]]
    big = len([o for o in orders if o.amount > 100])
    avg = sum(o.amount for o in orders) // len(orders)
    print(cities, top, big, avg)


if __name__ == "__main__":
    main()
