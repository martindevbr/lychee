"""Primes below a limit with a sieve: count, sum and the 10,001st prime."""


def primes_below(n):
    composite = bytearray(n)
    primes = []
    for i in range(2, n):
        if composite[i]:
            continue
        primes.append(i)
        for j in range(i * i, n, i):
            composite[j] = 1
    return primes


def test_primes():
    assert primes_below(30) == [2, 3, 5, 7, 11, 13, 17, 19, 23, 29]
    assert primes_below(2) == []
    assert len(primes_below(100)) == 25
    assert sum(primes_below(10)) == 17


if __name__ == "__main__":
    primes = primes_below(2000000)
    print(f"primes below 2000000: {len(primes)}")
    print(f"sum: {sum(primes)}")
    print(f"prime 10001: {primes[10000]}")
