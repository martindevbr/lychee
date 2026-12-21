// The same as parallel.lych: primes below 10 million by trial division, split over threads.
// POSIX threads, so Linux only here. gcc -O2 -pthread parallel.c -o parallel; parallel [threads]
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

#define LIMIT 10000000LL
#define SLICES 64LL

typedef struct {
    long long first, step, count;
} Job;

static int is_prime(long long n) {
    if (n < 2) return 0;
    if (n % 2 == 0) return n == 2;
    for (long long d = 3; d * d <= n; d += 2)
        if (n % d == 0) return 0;
    return 1;
}

static void *work(void *arg) {
    Job *j = arg;
    long long count = 0;
    for (long long s = j->first; s < SLICES; s += j->step)
        for (long long n = s * LIMIT / SLICES; n < (s + 1) * LIMIT / SLICES; n++)
            if (is_prime(n)) count++;
    j->count = count;
    return NULL;
}

int main(int argc, char **argv) {
    long long threads = argc > 1 ? atoll(argv[1]) : sysconf(_SC_NPROCESSORS_ONLN);
    pthread_t *ids = malloc(threads * sizeof *ids);
    Job *jobs = malloc(threads * sizeof *jobs);
    for (long long t = 0; t < threads; t++) {
        jobs[t] = (Job){t, threads, 0};
        pthread_create(&ids[t], NULL, work, &jobs[t]);
    }
    long long total = 0;
    for (long long t = 0; t < threads; t++) {
        pthread_join(ids[t], NULL);
        total += jobs[t].count;
    }
    printf("%lld\n", total);
    return 0;
}
