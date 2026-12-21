// The same work as numbers.lych: recursive fib(38), then 100 million additions over a list.
// gcc -O2 numbers.c -o numbers
#include <stdio.h>
#include <stdlib.h>

static long long fib(long long n) {
    if (n < 2) return n;
    return fib(n - 1) + fib(n - 2);
}

int main(void) {
    volatile long long arg = 38; // keeps the compiler from computing fib(38) at build time
    printf("%lld\n", fib(arg));
    long long n = 5000000;
    long long *xs = malloc(n * sizeof *xs);
    for (long long i = 0; i < n; i++) xs[i] = i * 7 % 1000;
    long long total = 0;
    for (int r = 0; r < 20; r++)
        for (long long i = 0; i < n; i++) total += xs[i];
    printf("%lld\n", total);
    free(xs);
    return 0;
}
