// The loops of loops.lych. gcc -O2 loops.c -o loops
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef long long i64;
#define NI __attribute__((noipa))
NI i64 sum_each(const i64 *xs, i64 n) { i64 t = 0; for (i64 i = 0; i < n; i++) t += xs[i]; return t; }
NI i64 sum_index(const i64 *xs, i64 n) { i64 t = 0; for (i64 i = 0; i < n; i++) t += xs[i]; return t; }
NI i64 spread(const i64 *xs, i64 n) {
    i64 lo = xs[0], hi = xs[0];
    for (i64 i = 0; i < n; i++) { if (xs[i] < lo) lo = xs[i]; if (xs[i] > hi) hi = xs[i]; }
    return hi - lo;
}
NI i64 count_above(const i64 *xs, i64 n, i64 limit) { i64 c = 0; for (i64 i = 0; i < n; i++) if (xs[i] > limit) c++; return c; }
NI i64 sieve(i64 n) {
    char *composite = calloc(n + 1, 1);
    i64 count = 0;
    for (i64 i = 2; i < n + 1; i++)
        if (!composite[i]) { count++; for (i64 j = i * i; j <= n; j += i) composite[j] = 1; }
    free(composite);
    return count;
}
NI i64 matmul(const i64 *a, const i64 *b, i64 *c, i64 n) {
    for (i64 i = 0; i < n; i++)
        for (i64 j = 0; j < n; j++) {
            i64 t = 0;
            for (i64 k = 0; k < n; k++) t += a[i * n + k] * b[k * n + j];
            c[i * n + j] = t;
        }
    return c[n + 1];
}
static i64 search(const i64 *xs, i64 n, i64 v) { i64 lo = 0, hi = n; while (lo < hi) { i64 mid = (lo + hi) / 2; if (xs[mid] < v) lo = mid + 1; else hi = mid; } return lo; }
NI i64 search_all(const i64 *xs, i64 n) { i64 t = 0; for (i64 v = 0; v < n; v++) t += search(xs, n, v * 3); return t; }
NI i64 words_in(const char *s, i64 len) {
    i64 n = 0; int inside = 0;
    for (i64 i = 0; i < len; i++) { if (s[i] == ' ') inside = 0; else if (!inside) { inside = 1; n++; } }
    return n;
}
NI i64 grid_sum(i64 **g, i64 h, i64 w) { i64 t = 0; for (i64 i = 0; i < h; i++) for (i64 j = 0; j < w; j++) t += g[i][j]; return t; }
NI i64 blur(i64 **g, i64 **out, i64 w, i64 h) {
    for (i64 y = 1; y < h - 1; y++) for (i64 x = 1; x < w - 1; x++) out[y][x] = (g[y - 1][x] + g[y + 1][x] + g[y][x - 1] + g[y][x + 1]) / 4;
    return out[1][1];
}
NI double dot(const double *a, const double *b, i64 n) { double t = 0; for (i64 i = 0; i < n; i++) t += a[i] * b[i]; return t; }
NI i64 add_into(i64 *a, const i64 *b, i64 n) { for (i64 i = 0; i < n; i++) a[i] = a[i] + b[i]; return a[1]; }
NI i64 running(const i64 *xs, i64 *out, i64 n) { i64 t = 0; for (i64 i = 0; i < n; i++) { t += xs[i]; out[i] = t; } return t; }
NI i64 insertion(i64 *xs, i64 n) {
    for (i64 i = 1; i < n; i++) { i64 v = xs[i], j = i - 1; while (j >= 0 && xs[j] > v) { xs[j + 1] = xs[j]; j--; } xs[j + 1] = v; }
    return xs[0];
}
NI double axpy(double *y, double a, const double *x, i64 n) { for (i64 i = 0; i < n; i++) y[i] += a * x[i]; return y[7]; }
NI double stencil(const double *u, double *v, double k, i64 n) { for (i64 i = 1; i < n - 1; i++) v[i] = u[i] + k * (u[i - 1] - 2.0 * u[i] + u[i + 1]); return v[7]; }
NI double lengths(const double *x, const double *y, double *out, i64 n) { for (i64 i = 0; i < n; i++) out[i] = sqrt(x[i] * x[i] + y[i] * y[i]); return out[7]; }
NI double matmul_rows(const double *a, const double *b, double *c, i64 n) {
    for (i64 i = 0; i < n * n; i++) c[i] = 0;
    for (i64 i = 0; i < n; i++) for (i64 k = 0; k < n; k++) { double t = a[i * n + k]; for (i64 j = 0; j < n; j++) c[i * n + j] += t * b[k * n + j]; }
    return c[n + 1];
}
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
#define BENCH(name, steps, expr) do { \
    i64 reps = 1; volatile i64 keep = 0; \
    for (;;) { double t = now(); for (i64 r = 0; r < reps; r++) keep ^= (expr); if (now() - t >= 20) break; reps *= 2; } \
    double best = 1e18; \
    for (int round = 0; round < 9; round++) { double t = now(); for (i64 r = 0; r < reps; r++) keep ^= (expr); double d = now() - t; if (d < best) best = d; } \
    printf("%s %.3f %lld\n", name, best * 1e6 / ((double)reps * (steps)), (i64)(expr)); } while (0)
static i64 *copy(const i64 *x, i64 n) { i64 *r = malloc(n * 8); memcpy(r, x, n * 8); return r; }
static i64 add_copy(const i64 *a, const i64 *b, i64 n) { i64 *c = copy(a, n); i64 r = add_into(c, b, n); free(c); return r; }
static i64 insert_copy(const i64 *a, i64 n) { i64 *c = copy(a, n); i64 r = insertion(c, n); free(c); return r; }
int main(void) {
    i64 n = 4000, m = 100;
    i64 *xs = malloc(n * 8), *ys = malloc(n * 8), *up = malloc(n * 8), *a = malloc(m * m * 8), *b = malloc(m * m * 8), *c = malloc(m * m * 8);
    double *fs = malloc(n * 8);
    for (i64 i = 0; i < n; i++) { xs[i] = i * 7919 % 1000; ys[i] = i % 3; up[i] = i * 3; fs[i] = xs[i]; }
    i64 **g = malloc(m * 8), **out = malloc(m * 8);
    for (i64 i = 0; i < m; i++) {
        g[i] = malloc(m * 8); out[i] = calloc(m, 8);
        for (i64 j = 0; j < m; j++) { g[i][j] = i; a[i * m + j] = i + j; b[i * m + j] = i - j; }
    }
    char *text = calloc(200 * 21 + 1, 1);
    for (int i = 0; i < 200; i++) strcat(text, "some words of a text ");
    i64 len = strlen(text);
    BENCH("sum_each", n, sum_each(xs, n));
    BENCH("sum_index", n, sum_index(xs, n));
    BENCH("spread", n, spread(xs, n));
    BENCH("count_above", n, count_above(xs, n, 500));
    BENCH("sieve", 100000, sieve(100000));
    BENCH("matmul", m * m * m, matmul(a, b, c, m));
    BENCH("search", n, search_all(up, n));
    BENCH("words_in", len, words_in(text, len));
    BENCH("grid_sum", m * m, grid_sum(g, m, m));
    BENCH("blur", m * m, blur(g, out, m, m));
    BENCH("dot", n, (i64)dot(fs, fs, n));
    BENCH("add_into", n, add_copy(up, ys, n));
    BENCH("running", n, running(xs, ys, n));
    double *gs = malloc(n * 8), *hs = calloc(n, 8), *fa = malloc(m * m * 8), *fb = malloc(m * m * 8), *fc = malloc(m * m * 8);
    for (i64 i = 0; i < n; i++) gs[i] = ys[i];
    for (i64 i = 0; i < m * m; i++) { fa[i] = a[i]; fb[i] = b[i]; }
    volatile double zero = 0, k = 0.25;
    BENCH("axpy", n, (i64)axpy(gs, zero, fs, n));
    BENCH("stencil", n, (i64)stencil(fs, hs, k, n));
    BENCH("lengths", n, (i64)lengths(fs, gs, hs, n));
    BENCH("matmul_rows", m * m * m, (i64)matmul_rows(fa, fb, fc, m));
    BENCH("insertion", 400 * 100, insert_copy(xs, 400));
}
