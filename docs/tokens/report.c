#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX 100

typedef struct {
    char name[32];
    char city[32];
    int amount;
} Order;

typedef struct {
    char city[32];
    int total;
} CityTotal;

static int parse(const char *line, Order *out) {
    char buf[128];
    snprintf(buf, sizeof buf, "%s", line);
    char *name = strtok(buf, ","), *city = strtok(NULL, ","), *amount = strtok(NULL, ",");
    if (!name || !city || !amount || strtok(NULL, ",")) return -1;
    char *end;
    errno = 0;
    long n = strtol(amount, &end, 10);
    if (errno || *end) return -1;
    snprintf(out->name, sizeof out->name, "%s", name);
    snprintf(out->city, sizeof out->city, "%s", city);
    out->amount = (int)n;
    return 0;
}

static int by_total_desc(const void *a, const void *b) {
    return ((const CityTotal *)b)->total - ((const CityTotal *)a)->total;
}

static int by_amount_desc(const void *a, const void *b) {
    return ((const Order *)b)->amount - ((const Order *)a)->amount;
}

int main(void) {
    char text[] = "ann,paris,120\nbob,rome,80\ncid,paris,30\ndan,oslo,200\nbad line";
    Order orders[MAX];
    int n = 0;
    char *save;
    for (char *line = strtok_r(text, "\n", &save); line; line = strtok_r(NULL, "\n", &save))
        if (n < MAX && parse(line, &orders[n]) == 0) n++;
    CityTotal cities[MAX];
    int nc = 0;
    for (int i = 0; i < n; i++) {
        int j = 0;
        while (j < nc && strcmp(cities[j].city, orders[i].city) != 0) j++;
        if (j == nc) {
            snprintf(cities[nc].city, sizeof cities[nc].city, "%s", orders[i].city);
            cities[nc++].total = 0;
        }
        cities[j].total += orders[i].amount;
    }
    qsort(cities, nc, sizeof *cities, by_total_desc);
    qsort(orders, n, sizeof *orders, by_amount_desc);
    int big = 0, sum = 0;
    for (int i = 0; i < n; i++) {
        if (orders[i].amount > 100) big++;
        sum += orders[i].amount;
    }
    for (int i = 0; i < nc; i++) printf("%s ", cities[i].city);
    for (int i = 0; i < 3 && i < n; i++) printf("%s ", orders[i].name);
    printf("%d %d\n", big, sum / n);
    return 0;
}
