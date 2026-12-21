"""0/1 knapsack: the most valuable set of items that fits, and which items they are."""


def next_seed(s):
    return (s * 1103515245 + 12345) % 2147483648


def knapsack(weights, values, capacity):
    """The indexes of the chosen items, in order."""
    # rows[i][c] is the best value using the first i items within capacity c.
    rows = [[0] * (capacity + 1)]
    for w, v in zip(weights, values):
        prev = rows[-1]
        rows.append(prev[:w] + [max(prev[c], prev[c - w] + v) for c in range(w, capacity + 1)])
    chosen = []
    c = capacity
    for i in reversed(range(len(weights))):
        if rows[i + 1][c] != rows[i][c]:
            chosen.append(i)
            c -= weights[i]
    return chosen[::-1]


def test_small_cases():
    assert knapsack([1, 3, 4, 5], [1, 4, 5, 7], 7) == [1, 2]
    assert knapsack([5, 4, 6, 3], [10, 40, 30, 50], 10) == [1, 3]
    assert knapsack([5], [10], 4) == []
    assert knapsack([2, 2], [3, 3], 4) == [0, 1]


if __name__ == "__main__":
    s = 2024
    weights, values = [], []
    for _ in range(200):
        s = next_seed(s)
        weights.append((s >> 16) % 150 + 20)
        s = next_seed(s)
        values.append((s >> 16) % 900 + 100)
    chosen = knapsack(weights, values, 10000)
    print(f"best value: {sum(values[i] for i in chosen)}")
    print(f"weight used: {sum(weights[i] for i in chosen)}")
    print(f"items chosen: {len(chosen)}")
    print(chosen)
