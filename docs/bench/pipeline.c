// The same work as pipeline.lych: 2 million orders filtered, mapped, folded, sorted by price
// and searched with a comparison passed as a function pointer. C has no closures or generics,
// so filter, map and fold are loops. qsort is not stable: comparing the id after the price gives
// the order a stable sort would, since the ids rise. gcc -O2 pipeline.c -o pipeline
#include <stdio.h>
#include <stdlib.h>

typedef struct {
    long long id, price, qty;
} Order;

static int by_price(const void *a, const void *b) {
    const Order *x = a, *y = b;
    if (x->price != y->price) return x->price < y->price ? -1 : 1;
    return x->id < y->id ? -1 : x->id > y->id;
}

static int richer(const Order *x, const Order *y) { return x->qty * x->price > y->qty * y->price; }

static Order best(const Order *xs, size_t n, int (*better)(const Order *, const Order *)) {
    const Order *b = &xs[0];
    for (size_t i = 0; i < n; i++)
        if (better(&xs[i], b)) b = &xs[i];
    return *b;
}

int main(void) {
    size_t n = 2000000;
    Order *orders = malloc(n * sizeof *orders);
    long long seed = 7;
    for (size_t i = 0; i < n; i++) {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        orders[i] = (Order){(long long)i, seed % 1000, seed / 1000 % 10};
    }
    long long limit = 500;
    Order *big = malloc(n * sizeof *big);
    size_t nbig = 0;
    for (size_t i = 0; i < n; i++)
        if (orders[i].price > limit) big[nbig++] = orders[i];
    long long *totals = malloc(nbig * sizeof *totals);
    for (size_t i = 0; i < nbig; i++) totals[i] = big[i].price * big[i].qty;
    long long total = 0;
    for (size_t i = 0; i < nbig; i++) total += totals[i];
    qsort(big, nbig, sizeof *big, by_price);
    Order top = best(big, nbig, richer);
    printf("%zu %lld %lld %lld %lld\n", nbig, total, big[0].price, big[nbig - 1].price, top.id);
    free(totals);
    free(big);
    free(orders);
    return 0;
}
