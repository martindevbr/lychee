"""Matrix product of two 200x200 float matrices, and an exact int matrix power."""


def mat_mul(a, b):
    cols = list(zip(*b))
    return [[sum(x * y for x, y in zip(row, col)) for col in cols] for row in a]


def mat_pow(m, e):
    r = [[int(i == j) for j in range(len(m))] for i in range(len(m))]
    while e > 0:
        if e & 1:
            r = mat_mul(r, m)
        m = mat_mul(m, m)
        e >>= 1
    return r


def test_product():
    assert mat_mul([[1, 2], [3, 4]], [[5, 6], [7, 8]]) == [[19, 22], [43, 50]]
    assert mat_mul([[0.5, 0.0]], [[2.0], [9.0]]) == [[1.0]]


def test_power():
    assert mat_pow([[1, 1], [1, 0]], 10) == [[89, 55], [55, 34]]
    assert mat_pow([[2, 3], [4, 5]], 0) == [[1, 0], [0, 1]]


if __name__ == "__main__":
    n = 200
    a = [[(i * 31 + j * 17) % 101 / 100 for j in range(n)] for i in range(n)]
    b = [[(i * 13 + j * 7) % 97 / 50 - 1 for j in range(n)] for i in range(n)]
    c = mat_mul(a, b)
    print(f"trace: {sum(c[i][i] for i in range(n)):.6f}")
    print(f"sum: {sum(map(sum, c)):.6f}")
    print(f"c[17][133]: {c[17][133]:.6f}")
    print("power 20:")
    for row in mat_pow([[1, 2, 0], [0, 1, 3], [4, 0, 1]], 20):
        print(*row)
