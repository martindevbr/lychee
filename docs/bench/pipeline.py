# The same work as pipeline.lych, in the usual Python style.
from dataclasses import dataclass
from functools import reduce


@dataclass
class Order:
    id: int
    price: int
    qty: int


def best(xs, better):
    b = xs[0]
    for x in xs:
        if better(x, b):
            b = x
    return b


def main():
    n = 2_000_000
    orders = []
    seed = 7
    for i in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        orders.append(Order(i, seed % 1000, seed // 1000 % 10))
    limit = 500
    big = [o for o in orders if o.price > limit]
    totals = [o.price * o.qty for o in big]
    total = reduce(lambda acc, t: acc + t, totals, 0)
    big.sort(key=lambda o: o.price)
    top = best(big, lambda x, y: x.qty * x.price > y.qty * y.price)
    print(len(big), total, big[0].price, big[-1].price, top.id)


main()
