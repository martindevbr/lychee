"""Lower bound queries on a sorted list, and a search on the answer:
the smallest ship capacity that carries all packages, in order, within a number of days."""
from bisect import bisect_left


def next_seed(s):
    return (s * 1103515245 + 12345) % 2147483648


def days_needed(weights, capacity):
    days, load = 1, 0
    for w in weights:
        if load + w > capacity:
            days += 1
            load = 0
        load += w
    return days


def min_capacity(weights, days):
    lo, hi = max(weights), sum(weights)
    while lo < hi:
        mid = (lo + hi) // 2
        if days_needed(weights, mid) <= days:
            hi = mid
        else:
            lo = mid + 1
    return lo


def test_lower_bound():
    xs = [1, 3, 3, 3, 8]
    assert [bisect_left(xs, v) for v in (0, 1, 2, 3, 4, 8, 9)] == [0, 0, 1, 1, 4, 4, 5]


def test_capacity():
    w = list(range(1, 11))
    assert days_needed(w, 15) == 5
    assert min_capacity(w, 5) == 15
    assert min_capacity(w, 1) == 55
    assert min_capacity(w, 10) == 10


if __name__ == "__main__":
    s = 42
    xs = []
    x = 0
    for _ in range(1000000):
        s = next_seed(s)
        x += (s >> 16) % 16
        xs.append(x)
    positions = hits = 0
    for _ in range(200000):
        s = next_seed(s)
        v = s % (x + 100)
        i = bisect_left(xs, v)
        positions += i
        hits += i < len(xs) and xs[i] == v
    print(f"largest: {x}")
    print(f"sum of positions: {positions}")
    print(f"exact hits: {hits}")

    weights = []
    for _ in range(100000):
        s = next_seed(s)
        weights.append((s >> 16) % 500 + 1)
    for days in (1, 7, 50, 1000, 100000):
        print(f"capacity for {days} days: {min_capacity(weights, days)}")
