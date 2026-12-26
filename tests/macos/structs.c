#include <stdint.h>

struct small { int32_t x; uint8_t y; };

// Structs, out parameters and ints of C beyond the eighth argument, where each lies as wide as it is.
int64_t many(int64_t a, int64_t b, int64_t c, int64_t d, int64_t e, int64_t f, int64_t g, int64_t h,
             int32_t i, struct small *s, int32_t *k, int8_t j, double *z, struct small *t, int32_t n) {
	k[0] = i + j;
	*z = a + h + 0.5;
	t->x = s->x * 2 + n;
	t->y = s->y + 1;
	s->x = -1;
	return a + b + c + d + e + f + g + h;
}
