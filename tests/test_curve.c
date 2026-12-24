/* Host test for driver/rsinput-curve.h: cc -Wall -Werror tests/test_curve.c */
#include <stdio.h>
#include <stdlib.h>
#include "../driver/rsinput-curve.h"

static int failures;

#define CHECK(cond, ...) do { \
	if (!(cond)) { failures++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
		printf(__VA_ARGS__); printf("\n"); } } while (0)

static void run(int *x, int *y, int k)
{
	rsinput_curve_apply(x, y, -1100, 1100, -1100, 1100, k);
}

int main(void)
{
	int x, y, k, i, j, prev;

	/* Linear leaves every in-range value alone. */
	for (i = -1100; i <= 1100; i++) {
		x = i; y = -i; run(&x, &y, 0);
		CHECK(x == i && y == -i, "linear %d -> %d,%d", i, x, y);
	}
	for (k = 0; k <= 100; k++) {
		/* The ends stay put: rest is 0, a full push is full output. */
		x = 0; y = 0; run(&x, &y, k);
		CHECK(!x && !y, "rest k=%d", k);
		x = 1100; y = 0; run(&x, &y, k);
		CHECK(x == 1100 && !y, "full right k=%d -> %d", k, x);
		x = -1100; y = 0; run(&x, &y, k);
		CHECK(x == -1100 && !y, "full left k=%d -> %d", k, x);
		/* Diagonal full push (on the circle) also keeps its length. */
		x = 778; y = 778; run(&x, &y, k);
		CHECK(abs(x - 778) <= 1 && x == y, "diagonal k=%d -> %d,%d", k, x, y);
		/* Pushing further never gives less, and both sides match. */
		prev = 0;
		for (i = 0; i <= 1100; i++) {
			x = i; y = 0; run(&x, &y, k);
			CHECK(x >= prev && x <= i, "monotonic k=%d %d -> %d", k, i, x);
			prev = x;
			j = -i; y = 0; run(&j, &y, k);
			CHECK(j == -x, "symmetry k=%d %d: %d vs %d", k, i, x, j);
		}
	}
	/* Precise: half tilt gives 27.5%. */
	x = 550; y = 0; run(&x, &y, 60);
	CHECK(abs(x - 303) <= 1, "precise half -> %d", x);
	/* Direction is kept: 3:4 in, 3:4 out. */
	x = 300; y = 400; run(&x, &y, 60);
	CHECK(abs(4 * x - 3 * y) <= 4, "direction %d,%d", x, y);
	/* Past the calibrated edge clamps. */
	x = 1300; y = -1300; run(&x, &y, 60);
	CHECK(x == 1100 && y == -1100, "clamp %d,%d", x, y);
	/* Uneven ranges use the side being pushed. */
	x = -900; y = 0;
	rsinput_curve_apply(&x, &y, -900, 1200, -1000, 1000, 60);
	CHECK(x == -900, "uneven %d", x);
	/* Broken ranges pass through; extremes do not overflow. */
	x = 5; y = 6; rsinput_curve_apply(&x, &y, 0, 0, 0, 0, 60);
	CHECK(x == 5 && y == 6, "zero range");
	x = 32767; y = -32768;
	rsinput_curve_apply(&x, &y, -32768, 32767, -32768, 32767, 100);
	CHECK(x == 32767 && y == -32768, "extreme %d,%d", x, y);
	/* Out-of-range strengths are clamped. */
	x = 550; y = 0; run(&x, &y, -5);
	CHECK(x == 550, "negative strength");
	x = 550; y = 0; run(&x, &y, 900);
	CHECK(abs(x - 138) <= 1, "huge strength %d", x);

	printf(failures ? "%d curve checks failed\n" : "curve checks passed\n", failures);
	return failures != 0;
}
