/* Host test for driver/rsinput-curve.h: cc -Wall -Werror tests/test_curve.c -lm */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "../driver/rsinput-curve.h"

#define REACH 1100

static int failures;

#define CHECK(cond, ...) do { \
	if (!(cond)) { failures++; printf("FAIL %s:%d ", __FILE__, __LINE__); \
		printf(__VA_ARGS__); printf("\n"); } } while (0)

/* What the Thor's controller chip sends, in counts, for a field ratio of a. */
static double chip(double a)
{
	double t = a / sqrt(1 + a * a);

	return 2400 * (t < 0.3 ? t * 0.3 : t < 0.8 ? (t - 0.3) * 0.7 + 0.09 : t - 0.8 + 0.44);
}

/* The field ratio at which the chip sends this many counts. */
static double tilt_at(double counts)
{
	double low = 0, high = 100;

	for (int i = 0; i < 60; i++) {
		double middle = (low + high) / 2;

		if (chip(middle) < counts)
			low = middle;
		else
			high = middle;
	}
	return low;
}

static int run(int *x, int *y, int k)
{
	const struct rsinput_axis axis = { -REACH, REACH, 0, 0 };

	return rsinput_curve_apply(x, y, &axis, &axis, k);
}

int main(void)
{
	const struct rsinput_axis plain = { -REACH, REACH, 0, 0 };
	const double full = tilt_at(REACH);
	int x, y, k, i, prev;

	/* Without a curve of our own, the output follows the tilt in every direction. */
	for (i = 0; i <= 100; i++) {
		for (int degrees = 0; degrees < 360; degrees += 15) {
			double counts = chip(full * i / 100), angle = degrees * M_PI / 180;

			x = (int)(counts * cos(angle));
			y = (int)(counts * sin(angle));
			CHECK(run(&x, &y, 0), "refused");
			CHECK(fabs(x - REACH * i / 100.0 * cos(angle)) <= 5 &&
			      fabs(y - REACH * i / 100.0 * sin(angle)) <= 5,
			      "tilt %d%% at %d degrees -> %d,%d", i, degrees, x, y);
		}
	}
	for (k = 0; k <= 100; k++) {
		/* The ends stay put: rest is 0, a full push is full output. */
		x = 0; y = 0; run(&x, &y, k);
		CHECK(!x && !y, "rest k=%d", k);
		x = REACH; y = 0; run(&x, &y, k);
		CHECK(x == REACH && !y, "full right k=%d -> %d", k, x);
		x = -REACH; y = 0; run(&x, &y, k);
		CHECK(x == -REACH && !y, "full left k=%d -> %d", k, x);
		/* Diagonal full push (on the circle) also keeps its length. */
		x = 778; y = 778; run(&x, &y, k);
		CHECK(abs(x - 778) <= 2 && x == y, "diagonal k=%d -> %d,%d", k, x, y);
		/* Pushing further never gives less, never jumps, and both sides match. */
		prev = 0;
		for (i = 0; i <= 1600; i++) {
			int j = -i, jy = 0;

			x = i; y = 0; run(&x, &y, k);
			CHECK(x >= prev && x - prev <= 6 && x <= REACH, "k=%d %d -> %d after %d", k, i, x, prev);
			prev = x;
			run(&j, &jy, k);
			CHECK(j == -x, "symmetry k=%d %d: %d vs %d", k, i, x, j);
		}
	}

	/*
	 * The shipped settings (thor-sticks): full output a little before the edge, and
	 * the default strength. A game's usual dead zone (24%) ends at a quarter of the
	 * tilt, and half the tilt is half the output.
	 */
	{
		const struct rsinput_axis shipped = { -1045, 1045, 0, 0 };
		const int tilt[] = { 10, 25, 50, 75, 95 }, want[] = { 9, 24, 50, 79, 100 };

		for (i = 0; i < 5; i++) {
			x = (int)chip(full * tilt[i] / 100); y = 0;
			rsinput_curve_apply(&x, &y, &shipped, &shipped, RSINPUT_CURVE_DEFAULT);
			CHECK(abs(x * 100 / 1045 - want[i]) <= 2, "shipped %d%% -> %d%%", tilt[i], x * 100 / 1045);
		}
	}

	/* A calibrated dead zone is round, and the output starts at 0 where it ends. */
	{
		const struct rsinput_axis calibrated = { -1000, 1000, 50, 50 };

		x = 49; y = 0; CHECK(rsinput_curve_apply(&x, &y, &calibrated, &calibrated, 0), "refused");
		CHECK(!x && !y, "inside the dead zone %d,%d", x, y);
		x = 56; y = 0; rsinput_curve_apply(&x, &y, &calibrated, &calibrated, 0);
		CHECK(x > 0 && x <= 10, "just outside %d", x);
		x = 700; y = 40; rsinput_curve_apply(&x, &y, &calibrated, &calibrated, 0);
		CHECK(y > 0, "no snapping to straight lines %d,%d", x, y);
		x = 1000; y = 0; rsinput_curve_apply(&x, &y, &calibrated, &calibrated, 0);
		CHECK(x == 950, "full push fills the range the driver announces: %d", x);
	}
	/* Uneven ranges use the side being pushed. */
	{
		const struct rsinput_axis uneven = { -900, 1200, 0, 0 };

		x = -900; y = 0; rsinput_curve_apply(&x, &y, &uneven, &plain, 60);
		CHECK(x == -900, "uneven %d", x);
	}
	/* Broken calibrations are refused and change nothing; extremes do not overflow. */
	{
		const struct rsinput_axis zero = { 0, 0, 0, 0 }, dead = { -100, 100, 100, 100 };
		const struct rsinput_axis huge = { -65536, 65536, 0, 0 };

		x = 5; y = 6;
		CHECK(!rsinput_curve_apply(&x, &y, &zero, &plain, 60) && x == 5 && y == 6, "zero range");
		CHECK(!rsinput_curve_apply(&x, &y, &dead, &plain, 60) && x == 5 && y == 6, "all dead");
		x = 32767; y = -65536; rsinput_curve_apply(&x, &y, &huge, &huge, 100);
		CHECK(x >= 0 && x <= 65536 && y <= 0 && y >= -65536, "extreme %d,%d", x, y);
	}
	/* Out-of-range strengths are clamped. */
	x = prev = 550; y = 0; run(&x, &y, -5); run(&prev, &y, 0);
	CHECK(x == prev, "negative strength");
	x = prev = 550; y = 0; run(&x, &y, 900); run(&prev, &y, 100);
	CHECK(x == prev, "huge strength");

	if (failures)
		printf("%d curve checks failed\n", failures);
	else
		printf("curve checks passed\n");
	return failures != 0;
}
