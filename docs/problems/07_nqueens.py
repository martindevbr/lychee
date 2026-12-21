"""Number of ways to place n queens on an n x n board with none attacking another."""


def place(full, cols, left, right):
    """cols, left and right are the squares of this row attacked from the rows above."""
    if cols == full:
        return 1
    count = 0
    free = full & ~(cols | left | right)
    while free:
        bit = free & -free
        free -= bit
        count += place(full, cols | bit, (left | bit) << 1, (right | bit) >> 1)
    return count


def queens(n):
    return place((1 << n) - 1, 0, 0, 0)


def test_known_counts():
    assert [queens(n) for n in (1, 2, 3, 4, 5, 6, 8)] == [1, 0, 0, 2, 10, 4, 92]


if __name__ == "__main__":
    for n in range(4, 13):
        print(f"{n} queens: {queens(n)}")
