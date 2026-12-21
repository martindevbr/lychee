#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LIMIT 3
#define MAX_ITEMS 100

typedef struct {
    char name[64];
    int qty;
} Item;

static int total(const Item *items, int n) {
    int sum = 0;
    for (int i = 0; i < n; i++) sum += items[i].qty;
    return sum;
}

static const Item *find_item(const Item *items, int n, const char *name) {
    for (int i = 0; i < n; i++)
        if (strcmp(items[i].name, name) == 0) return &items[i];
    return NULL;
}

static char *trim(char *s) {
    while (isspace((unsigned char)*s)) s++;
    char *end = s + strlen(s);
    while (end > s && isspace((unsigned char)end[-1])) *--end = 0;
    return s;
}

// Returns 0 and fills *out, or -1 with a message in err.
static int parse_item(const char *line, Item *out, char *err, size_t errlen) {
    char buf[256];
    snprintf(buf, sizeof buf, "%s", line);
    char *eq = strchr(buf, '=');
    if (!eq || strchr(eq + 1, '=')) {
        snprintf(err, errlen, "bad line: %s", line);
        return -1;
    }
    *eq = 0;
    char *num = trim(eq + 1), *end;
    errno = 0;
    long qty = strtol(num, &end, 10);
    if (errno || end == num || *end) {
        snprintf(err, errlen, "not a number: %s", num);
        return -1;
    }
    snprintf(out->name, sizeof out->name, "%s", trim(buf));
    out->qty = (int)qty;
    return 0;
}

int main(void) {
    char data[4096] = "nuts=4\nbolts=9";
    FILE *f = fopen("stock.txt", "r");
    if (f) {
        size_t n = fread(data, 1, sizeof data - 1, f);
        data[n] = 0;
        fclose(f);
    }
    Item items[MAX_ITEMS];
    int n = 0;
    char err[300];
    for (char *line = strtok(data, "\n"); line && n < MAX_ITEMS; line = strtok(NULL, "\n")) {
        if (parse_item(line, &items[n], err, sizeof err) != 0) {
            printf("skipped: %s\n", err);
            continue;
        }
        n++;
    }
    const Item *b = find_item(items, n, "bolts");
    if (b) printf("bolts: %d\n", b->qty);
    printf("total=%d over_limit=%s\n", total(items, n), total(items, n) > LIMIT ? "true" : "false");
    return 0;
}

void test_total(void) {
    Item items[] = {{"a", 2}, {"b", 3}};
    assert(total(items, 2) == 5);
    Item it;
    char err[300];
    assert(parse_item("x = 7", &it, err, sizeof err) == 0 && it.qty == 7);
}
