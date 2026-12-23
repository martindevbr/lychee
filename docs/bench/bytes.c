// The loops of bytes.lych. gcc -O2 bytes.c -o bytes
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef long long i64;
typedef unsigned char u8;
#define NI __attribute__((noipa))
NI i64 count_byte(const u8 *s, i64 n, u8 c) { i64 k = 0; for (i64 i = 0; i < n; i++) if (s[i] == c) k++; return k; }
NI i64 count_blank(const u8 *s, i64 n) { i64 k = 0; for (i64 i = 0; i < n; i++) { u8 c = s[i]; if (c == ' ' || c == '\t' || c == '\n' || c == '\r') k++; } return k; }
NI i64 count_digits(const u8 *s, i64 n) { i64 k = 0; for (i64 i = 0; i < n; i++) if (s[i] >= '0' && s[i] <= '9') k++; return k; }
NI i64 find_byte(const u8 *s, i64 n, u8 c) { for (i64 i = 0; i < n; i++) if (s[i] == c) return i; return -1; }
NI i64 find_quote(const u8 *s, i64 n) { i64 i = 0; while (i < n && s[i] != '"' && s[i] != '\\' && s[i] >= 32) i++; return i; }
NI i64 is_ascii(const u8 *s, i64 n) { for (i64 i = 0; i < n; i++) if (s[i] >= 128) return 0; return 1; }
NI i64 same(const u8 *a, const u8 *b, i64 n) { for (i64 i = 0; i < n; i++) if (a[i] != b[i]) return 0; return 1; }
NI i64 sum_bytes(const u8 *s, i64 n) { i64 t = 0; for (i64 i = 0; i < n; i++) t += s[i]; return t; }
NI i64 upper_into(const u8 *s, u8 *out, i64 n) { for (i64 i = 0; i < n; i++) { u8 c = s[i]; if (c >= 'a' && c <= 'z') out[i] = c - 32; else out[i] = c; } return out[3]; }
NI i64 xor_into(u8 *s, i64 n, i64 key) { for (i64 i = 0; i < n; i++) s[i] ^= key; return s[3]; }
NI i64 xor_both(const u8 *a, const u8 *b, u8 *out, i64 n) { for (i64 i = 0; i < n; i++) out[i] = a[i] ^ b[i]; return out[3]; }
NI i64 fill_with(u8 *s, i64 n, u8 v) { for (i64 i = 0; i < n; i++) s[i] = v; return s[3]; }
NI i64 copy_all(const u8 *s, u8 *out, i64 n) { for (i64 i = 0; i < n; i++) out[i] = s[i]; return out[3]; }
NI i64 replace_byte(u8 *s, i64 n, u8 from, u8 to) { for (i64 i = 0; i < n; i++) if (s[i] == from) s[i] = to; return s[3]; }
NI i64 largest(const u8 *s, i64 n) { i64 m = 0; for (i64 i = 0; i < n; i++) if (s[i] > m) m = s[i]; return m; }
NI i64 count_true(const bool *f, i64 n) { i64 k = 0; for (i64 i = 0; i < n; i++) if (f[i]) k++; return k; }
NI i64 any_true(const bool *f, i64 n) { for (i64 i = 0; i < n; i++) if (f[i]) return 1; return 0; }
NI i64 all_true(const bool *f, i64 n) { for (i64 i = 0; i < n; i++) if (!f[i]) return 0; return 1; }
NI i64 words_in(const u8 *s, i64 n) { i64 k = 0; bool in = false; for (i64 i = 0; i < n; i++) { if (s[i] == ' ') in = false; else if (!in) { in = true; k++; } } return k; }
NI i64 runs_in(const u8 *s, i64 n) { i64 k = 0; u8 last = 0; for (i64 i = 0; i < n; i++) { if (s[i] != last) k++; last = s[i]; } return k; }
NI i64 mark(const u8 *s, bool *f, i64 n) { for (i64 i = 0; i < n; i++) f[i] = s[i] == ' '; return f[4]; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
#define BENCH(name, steps, expr) do { \
    i64 reps = 1; volatile i64 keep = 0; \
    for (;;) { double t = now(); for (i64 r = 0; r < reps; r++) keep ^= (expr); if (now() - t >= 20) break; reps *= 2; } \
    double best = 1e18; \
    for (int round = 0; round < 9; round++) { double t = now(); for (i64 r = 0; r < reps; r++) keep ^= (expr); double d = now() - t; if (d < best) best = d; } \
    printf("%s %.3f %lld\n", name, best * 1e6 / ((double)reps * (steps)), (i64)(expr)); } while (0)
int main(void) {
    i64 n = 4200;
    u8 *text = calloc(n + 1, 1);
    for (int i = 0; i < 200; i++) strcat((char *)text, "some words of a text ");
    u8 *ys = malloc(n), *out = calloc(n, 1);
    memcpy(ys, text, n);
    bool *no = calloc(n, 1), *yes = malloc(n), *some = malloc(n);
    for (i64 i = 0; i < n; i++) { yes[i] = true; some[i] = i % 3 == 0; }
    BENCH("count_byte", n, count_byte(text, n, 'o'));
    BENCH("count_blank", n, count_blank(text, n));
    BENCH("count_digits", n, count_digits(text, n));
    BENCH("find_byte", n, find_byte(text, n, '#'));
    BENCH("find_quote", n, find_quote(text, n));
    BENCH("find_near", 10, find_byte(text, n, 'a'));
    BENCH("is_ascii", n, is_ascii(text, n));
    BENCH("same", n, same(text, ys, n));
    BENCH("sum_bytes", n, sum_bytes(text, n));
    BENCH("upper_into", n, upper_into(text, out, n));
    volatile i64 zero = 0;
    BENCH("xor_into", n, xor_into(out, n, zero));
    BENCH("xor_both", n, xor_both(text, ys, out, n));
    BENCH("fill_with", n, fill_with(out, n, 7));
    BENCH("copy_all", n, copy_all(text, out, n));
    BENCH("replace_byte", n, replace_byte(out, n, '#', '+'));
    BENCH("largest", n, largest(text, n));
    BENCH("count_true", n, count_true(some, n));
    BENCH("any_true", n, any_true(no, n));
    BENCH("all_true", n, all_true(yes, n));
    BENCH("words_in", n, words_in(text, n));
    BENCH("runs_in", n, runs_in(text, n));
    BENCH("mark", n, mark(text, no, n));
}
