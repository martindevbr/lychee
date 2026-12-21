# The same work as numbers.lych. python numbers_bench.py (named so that it does not hide the
# standard module `numbers` from the other scripts in this folder)
def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)


def main():
    print(fib(38))
    xs = [i * 7 % 1000 for i in range(5000000)]
    total = 0
    for _ in range(20):
        for x in xs:
            total += x
    print(total)


main()
