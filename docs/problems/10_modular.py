"""Modular arithmetic: powers, inverses, and n choose k modulo a prime."""
import math

P = 1_000_000_007
BIG = 2**61 - 1


def next_seed(s):
    return (s * 1103515245 + 12345) % 2147483648


def inverse(a, m):
    """The x with a * x = 1 modulo m, for a and m without a common divisor."""
    return pow(a, -1, m)


def factorials(n):
    fact = [1] * (n + 1)
    for i in range(1, n + 1):
        fact[i] = fact[i - 1] * i % P
    return fact


def inverse_factorials(fact):
    n = len(fact) - 1
    inv = [0] * (n + 1)
    inv[n] = pow(fact[n], P - 2, P)
    for i in range(n, 0, -1):
        inv[i - 1] = inv[i] * i % P
    return inv


def ncr(fact, inv, n, k):
    if k < 0 or k > n:
        return 0
    return fact[n] * inv[k] % P * inv[n - k] % P


def test_inverse():
    assert inverse(3, 7) == 5
    assert inverse(17, 3120) == 2753
    assert inverse(-1, 10) == 9
    assert all(a * inverse(a, P) % P == 1 for a in range(1, 50))


def test_choose():
    fact = factorials(60)
    inv = inverse_factorials(fact)
    assert fact[:6] == [1, 1, 2, 6, 24, 120]
    assert ncr(fact, inv, 5, 2) == 10
    assert ncr(fact, inv, 5, 6) == 0
    assert ncr(fact, inv, 60, 30) == math.comb(60, 30) % P


if __name__ == "__main__":
    print(f"3^200 mod {P} = {pow(3, 200, P)}")
    print(f"2^(10^18) mod {P} = {pow(2, 10**18, P)}")
    a = 123456789012345678
    b = 987654321098765432
    print(f"{a}^{b} mod {BIG} = {pow(a, b, BIG)}")
    print(f"inverse of 17 mod 3120 = {inverse(17, 3120)}")
    print(f"inverse of 123456789 mod {P} = {inverse(123456789, P)}, by power {pow(123456789, P - 2, P)}")
    x = inverse(a, BIG)
    print(f"inverse of {a} mod {BIG} = {x}, check {a * x % BIG}")

    fact = factorials(1000000)
    inv = inverse_factorials(fact)
    print(f"C(10, 3) = {ncr(fact, inv, 10, 3)}")
    print(f"C(1000000, 500000) mod {P} = {ncr(fact, inv, 1000000, 500000)}")
    s = 5
    total = 0
    for _ in range(200000):
        s = next_seed(s)
        n = (s >> 8) % 1000001
        s = next_seed(s)
        total = (total + ncr(fact, inv, n, (s >> 8) % (n + 1))) % P
    print(f"sum of 200000 random C(n, k) mod {P} = {total}")
