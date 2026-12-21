"""Fibonacci three ways: exact, modulo a prime by fast doubling, and with a thousand steps."""

M = 1_000_000_007


def fib(n):
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def fib_pair(n):
    """F(n) and F(n + 1) modulo M."""
    if n == 0:
        return 0, 1
    a, b = fib_pair(n // 2)
    c = a * (2 * b - a) % M
    d = (a * a + b * b) % M
    return (c, d) if n % 2 == 0 else (d, (c + d) % M)


def test_small_values():
    assert [fib(n) for n in (0, 1, 2, 3, 10, 20)] == [0, 1, 1, 2, 55, 6765]
    assert len(str(fib(1000))) == 209


def test_fast_doubling_agrees():
    assert all(fib_pair(n)[0] == fib(n) % M for n in range(80))


if __name__ == "__main__":
    print(f"F(90) = {fib(90)}")
    print(f"F(10^18) mod {M} = {fib_pair(10**18)[0]}")
    print(f"F(1000) = {fib(1000)}")
