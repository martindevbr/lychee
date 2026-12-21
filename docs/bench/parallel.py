# The same as parallel.lych: primes below 10 million by trial division. CPython threads share
# one interpreter lock, so the work is split over processes (multiprocessing), the usual way
# to use several cores from Python. python parallel.py [processes]
import multiprocessing
import os
import sys

LIMIT = 10000000
SLICES = 64


def is_prime(n):
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    d = 3
    while d * d <= n:
        if n % d == 0:
            return False
        d += 2
    return True


def work(job):
    first, step = job
    count = 0
    for s in range(first, SLICES, step):
        for n in range(s * LIMIT // SLICES, (s + 1) * LIMIT // SLICES):
            if is_prime(n):
                count += 1
    return count


if __name__ == "__main__":
    threads = int(sys.argv[1]) if len(sys.argv) > 1 else os.cpu_count()
    with multiprocessing.Pool(threads) as pool:
        print(sum(pool.map(work, [(t, threads) for t in range(threads)])))
