// The same work as words.lych: 300,000 lines formatted, split, counted in a map, upper-cased.
// C has no map in its standard library, so this file carries a small open-addressing table.
// gcc -O2 words.c -o words
#include <ctype.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    char *key;
    long long value;
} Slot;

typedef struct {
    Slot *slots;
    size_t cap, len;
} Map;

static uint64_t hash(const char *s, size_t n) {
    uint64_t h = 1469598103934665603ull; // FNV-1a
    for (size_t i = 0; i < n; i++) h = (h ^ (unsigned char)s[i]) * 1099511628211ull;
    return h;
}

static void map_grow(Map *m);

static long long *map_entry(Map *m, const char *s, size_t n) {
    if ((m->len + 1) * 2 > m->cap) map_grow(m);
    size_t i = hash(s, n) & (m->cap - 1);
    while (m->slots[i].key) {
        if (strlen(m->slots[i].key) == n && memcmp(m->slots[i].key, s, n) == 0) return &m->slots[i].value;
        i = (i + 1) & (m->cap - 1);
    }
    m->slots[i].key = malloc(n + 1);
    memcpy(m->slots[i].key, s, n);
    m->slots[i].key[n] = 0;
    m->slots[i].value = 0;
    m->len++;
    return &m->slots[i].value;
}

static void map_grow(Map *m) {
    Map bigger = {calloc(m->cap ? m->cap * 2 : 16, sizeof(Slot)), m->cap ? m->cap * 2 : 16, 0};
    for (size_t i = 0; i < m->cap; i++)
        if (m->slots[i].key) {
            *map_entry(&bigger, m->slots[i].key, strlen(m->slots[i].key)) = m->slots[i].value;
            free(m->slots[i].key);
        }
    free(m->slots);
    *m = bigger;
}

int main(void) {
    const char *words[] = {"alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"};
    Map counts = {0};
    size_t total = 0;
    char line[128], up[128];
    for (long i = 0; i < 300000; i++) {
        snprintf(line, sizeof line, "%s %s %ld %s", words[i % 8], words[(i * 7) % 8], i % 100, words[(i / 3) % 8]);
        char *start = line;
        for (;;) {
            char *end = strchr(start, ' ');
            size_t n = end ? (size_t)(end - start) : strlen(start);
            *map_entry(&counts, start, n) += 1;
            for (size_t k = 0; k < n; k++) up[k] = (char)toupper((unsigned char)start[k]);
            up[n] = 0;
            total += strlen(up);
            if (!end) break;
            start = end + 1;
        }
    }
    printf("%zu %zu %lld\n", total, counts.len, *map_entry(&counts, "alpha", 5));
    return 0;
}
