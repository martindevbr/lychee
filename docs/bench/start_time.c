// Time to start on Linux: from before the start of a process to after its end, in turns, on one core.
//   gcc -O2 docs/bench/start_time.c -o start_time && ./start_time 3000 - PROGRAM...
// "fork" starts by fork and exec, "vfork" without copying the page tables of the starter; "-"
// stands for a child that ends without exec. The least program to compare with is
//   void _start(void) { __asm__ volatile("syscall" : : "a"(231), "D"(0)); __builtin_unreachable(); }
// built with gcc -Os -s -nostdlib -static.
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e6 + t.tv_nsec / 1e3; }
static int cmp(const void *a, const void *b) { double x = *(double *)a, y = *(double *)b; return (x > y) - (x < y); }
int main(int argc, char **argv) {
    int n = atoi(argv[1]), k = argc - 2, null = open("/dev/null", O_WRONLY);
    cpu_set_t set; CPU_ZERO(&set); CPU_SET(2, &set); sched_setaffinity(0, sizeof set, &set);
    for (int v = 0; v < 2; v++) {
        double *t = malloc(sizeof(double) * n * k);
        for (int i = 0; i < n; i++) for (int j = 0; j < k; j++) {
            char *p = argv[2 + j], *a[] = {p, 0}, *e[] = {0};
            double s = now();
            pid_t c = v ? vfork() : fork();
            if (c == 0) { if (*p == '-') _exit(0); dup2(null, 1); execve(p, a, e); _exit(127); }
            int st; waitpid(c, &st, 0);
            t[j * n + i] = now() - s;
            if (st) { fprintf(stderr, "%s failed %x\n", p, st); return 1; }
        }
        for (int j = 0; j < k; j++) { qsort(t + j * n, n, sizeof(double), cmp); printf("%-5s %-28s least %6.0f  median %6.0f  p90 %6.0f us\n", v ? "vfork" : "fork", argv[2 + j], t[j * n], t[j * n + n / 2], t[j * n + n * 9 / 10]); }
    }
}
