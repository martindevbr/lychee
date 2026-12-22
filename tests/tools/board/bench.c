/* The pieces of tests/tools/chip_bench.lych in C, to compare times on the same ESP32-S3.
   NUM is the type of a number: long long, as in Lychee, or int, as one would write it for a chip.
   tests/tools/board/bench_c.py builds and runs it with the xtensa gcc, when there is one. */
#include <stdint.h>
typedef NUM num;
int ets_printf(const char *, ...);
#define REG(a) (*(volatile uint32_t *)(a))

static unsigned us(void) {
	REG(0x60023004) = 1u << 30;
	while (!(REG(0x60023004) & (1u << 29))) { }
	return REG(0x60023044) / 16;
}

static uint64_t heap[16384];
static uint32_t used;
static void *take(uint32_t n) { void *p = (char *)heap + used; used += (n + 7) & ~7u; return p; }

__attribute__((noinline)) static num fib(num n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }

/* A byte for each flag, where Lychee takes 8. */
__attribute__((noinline)) static num sieve(num n) {
	static uint8_t composite[20000];
	num count = 0;
	for (num i = 2; i < n; i++) {
		if (composite[i]) continue;
		count++;
		for (num j = i * i; j < n; j += i) composite[j] = 1;
	}
	return count;
}

__attribute__((noinline)) static num crc(const uint8_t *data, num n) {
	unsigned long long c = 0xFFFFFFFF;
	if (sizeof(num) == 4) {
		uint32_t d = 0xFFFFFFFF;
		for (num i = 0; i < n; i++) {
			d ^= data[i];
			for (int k = 0; k < 8; k++) d = d & 1 ? (d >> 1) ^ 0xEDB88320 : d >> 1;
		}
		return d ^ 0xFFFFFFFF;
	}
	for (num i = 0; i < n; i++) {
		c ^= data[i];
		for (int k = 0; k < 8; k++) c = c & 1 ? (c >> 1) ^ 0xEDB88320 : c >> 1;
	}
	return c ^ 0xFFFFFFFF;
}

__attribute__((noinline)) static num sorted(num n) {
	static num xs[400];
	unsigned long long x = 1;
	for (num i = 0; i < n; i++) { x = (x * 1103515245 + 12345) % 2147483648u; xs[i] = x; }
	for (num i = 1; i < n; i++) {
		num v = xs[i], j = i;
		while (j > 0 && xs[j - 1] > v) { xs[j] = xs[j - 1]; j--; }
		xs[j] = v;
	}
	return xs[n / 2];
}

struct tree { struct tree *left, *right; };
__attribute__((noinline)) static struct tree *grow(num depth) {
	struct tree *t = take(sizeof *t);
	t->left = t->right = 0;
	if (depth) { t->left = grow(depth - 1); t->right = grow(depth - 1); }
	return t;
}
__attribute__((noinline)) static num nodes(struct tree *t) {
	return 1 + (t->left ? nodes(t->left) : 0) + (t->right ? nodes(t->right) : 0);
}

__attribute__((noinline)) static double floats(num n) {
	double x = 0.5, s = 0;
	for (num i = 0; i < n; i++) { x = 3.7 * x * (1.0 - x); s += x / (1.0 + (double)i); }
	return s;
}

static uint8_t sevens[4000];
extern uint32_t _bss_start, _bss_end;
#define RUN(name, work) { unsigned t = us(); long long r = (long long)(work); t = us() - t; ets_printf("%s %u %u\n", name, t, (unsigned)r); }

void start(void) {
	for (uint32_t *p = &_bss_start; p < &_bss_end; p++) *p = 0;
	REG(0x600080B0) = 0x50D83AA1; REG(0x60008098) = 0;
	REG(0x600080B8) = 0x8F1D312A; REG(0x600080B4) |= 1u << 31;
	REG(0x6001F064) = 0x50D83AA1; REG(0x6001F048) = 0;
	REG(0x60020064) = 0x50D83AA1; REG(0x60020048) = 0;
	REG(0x600C0010) = (REG(0x600C0010) & ~3u) | 1;
	REG(0x600C0060) = (REG(0x600C0060) & ~0xFFFu) | 1 << 10;
	for (int i = 0; i < 4000; i++) sevens[i] = 7;
	RUN("fib", fib(18));
	RUN("sieve", sieve(20000));
	RUN("crc", crc(sevens, 4000));
	RUN("sort", sorted(400));
	RUN("trees", nodes(grow(11)));
	RUN("floats", floats(2000) * 1000000);
	ets_printf("\x04\x01");
	for (;;) { }
}
