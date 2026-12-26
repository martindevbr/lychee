// For convention.lych, as .github/workflows/macos.yml makes it:
// clang -dynamiclib -O1 -o /tmp/libconvention.dylib tests/macos/convention.c
#include <stdbool.h>
#include <pthread.h>
double mix(float a, float b, float c, float d, float e, float f, float g, float h, float i, float j, double k, float l) {
    return a + b * b + i * i + j * j + k + l * l;
}
double both(long a, double x, long b, long c, long d, long e, long f, long g, long h, long i, float y, int j) {
    long all = a;
    long rest[] = {b, c, d, e, f, g, h, i};
    for (int n = 0; n < 8; n++) all = all * 10 + rest[n];
    return (double)(all * 100 + j) + x + y;
}
long small(int a, int b, int c, int d, int e, int f, int g, int h, int i, int j, long k, int l, long m) {
    return a + b + c + d + e + f + g + h + i * 10L + j * 100L + k * 1000 + l * 10000L + m * 100000;
}
float half(float x) { return x / 2; }
/* The bits above the first byte say nothing. */
bool odd(long x) { return x & 1; }
double write_at(double *p, double x) { *p = x; return x; }
typedef float many(long, double, float, long, long, long, long, long, long, long, double, double, double, double, double, double, float, float, long);
float calls(many *f) { return f(-1, 0.5, 1.5f, 2, 3, 4, 5, 6, 7, 8, 3, 4, 5, 6, 7, 8, 9.25f, 10.75f, 9); }
long truth(bool (*f)(long), long x) { return f(x) ? 1 : 0; }
static void *run_it(void *f) { ((long (*)(long))f)(7); return 0; }
void elsewhere(long (*f)(long)) {
    pthread_t t;
    pthread_create(&t, 0, run_it, (void *)f);
    pthread_join(t, 0);
}
long bytes(long a, long b, long c, long d, long e, long f, long g, long h, bool i, bool j, unsigned char k, int l, bool m, void *n) {
    return a + b + c + d + e + f + g + h + i * 10 + j * 100 + k * 1000L + l * 1000000L + m * 100000000L + (long)n * 1000000000L;
}
