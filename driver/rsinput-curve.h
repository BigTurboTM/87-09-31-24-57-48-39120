/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Radial response curve for the rsinput sticks.
 *
 * The controller chip doesn't send how far a stick is tilted. AYN's firmware
 * bends it first, in three straight pieces: slow, then more than twice as fast,
 * then faster still. This takes that out again, and then shapes the real tilt.
 *
 * Kept free of kernel-only helpers so tests/test_curve.c can compile the very
 * code that runs on the device.
 */
#ifndef RSINPUT_CURVE_H
#define RSINPUT_CURVE_H

#define RSINPUT_CURVE_ONE	(1 << 16)

/*
 * Percent. Makes up for the full output being reached a little before the
 * stick's edge, so that half the tilt is half the output.
 */
#define RSINPUT_CURVE_DEFAULT	10

/* In the counts that the chip sends. */
struct rsinput_axis {
	int min, max;
	int deadzone, antideadzone;
};

static inline long long rsinput_curve_clamp(long long v, long long lo, long long hi)
{
	return v < lo ? lo : v > hi ? hi : v;
}

static inline long long rsinput_curve_sqrt(long long v)
{
	long long root = 0, bit = 1LL << 62;

	while (bit > v)
		bit >>= 2;
	for (; bit; bit >>= 2) {
		if (v >= root + bit) {
			v -= root + bit;
			root = (root >> 1) + bit;
		} else {
			root >>= 1;
		}
	}
	return root;
}

/*
 * How far the stick is tilted, for a distance from the centre in 1/256 counts.
 *
 * The firmware (09.001.01) takes the ratio of the magnetic field across the
 * sensor to the field through it, which grows evenly with the tilt, and sends
 *
 *   t = ratio / sqrt(1 + ratio^2)
 *   2400 * (0.3 t             below t = 0.3,
 *           0.7 t - 0.12      below t = 0.8,
 *           t - 0.36          above)
 *
 * This is the ratio again, as 16.16. The stick's edge is near 1100 counts. The
 * ratio has no end near 1536 counts, so it stops growing at 1400.
 */
static inline long long rsinput_curve_tilt(long long counts)
{
	const long long unit = 2400 * 256;
	long long t;

	if (counts > 1400 * 256)
		counts = 1400 * 256;
	if (counts < 216 * 256)
		t = counts * 10 / 3;
	else if (counts < 1056 * 256)
		t = (counts - 216 * 256) * 10 / 7 + 720 * 256;
	else
		t = counts + 864 * 256;
	return t * RSINPUT_CURVE_ONE / rsinput_curve_sqrt(unit * unit - t * t);
}

static inline int rsinput_curve_valid(const struct rsinput_axis *axis)
{
	/* The range has to fit in what an input device can announce. */
	return axis->min < 0 && axis->min >= -RSINPUT_CURVE_ONE &&
	       axis->max > 0 && axis->max <= RSINPUT_CURVE_ONE &&
	       axis->deadzone >= 0 && axis->antideadzone >= 0 &&
	       axis->deadzone < -axis->min && axis->deadzone < axis->max &&
	       axis->antideadzone < -axis->min && axis->antideadzone < axis->max;
}

static inline long long rsinput_curve_limit(int v, const struct rsinput_axis *axis)
{
	return v < 0 ? -(long long)axis->min : axis->max;
}

/* The dead zone as a 16.16 fraction of the tilt, by the shorter side. */
static inline long long rsinput_curve_dead(const struct rsinput_axis *axis)
{
	int side = -axis->min < axis->max ? -axis->min : axis->max;

	return rsinput_curve_tilt(axis->deadzone * 256LL) * RSINPUT_CURVE_ONE /
	       rsinput_curve_tilt(side * 256LL);
}

/*
 * x and y are what the chip sent, with the centre corrected. They become what
 * the driver reports, up to the calibrated range less the antideadzone.
 *
 * Both axes are scaled by the same gain, so the direction never bends:
 *
 *   gain = (1 - k) + k * min(r^2, 1)
 *
 * r is the tilt, from 0 at the edge of the dead zone to 1 at a full push, and k
 * the strength (0-100 percent). k = 0 follows the tilt. Full deflection always
 * gives full output.
 *
 * Returns 0 and changes nothing if the calibration is half-written or
 * nonsensical.
 */
static inline int rsinput_curve_apply(int *x, int *y, const struct rsinput_axis *ax,
				      const struct rsinput_axis *ay, int strength)
{
	long long lx, ly, distance, tilt, tx, ty, r, dead, dead_y, bent;

	if (!rsinput_curve_valid(ax) || !rsinput_curve_valid(ay))
		return 0;

	*x = rsinput_curve_clamp(*x, -RSINPUT_CURVE_ONE, RSINPUT_CURVE_ONE);
	*y = rsinput_curve_clamp(*y, -RSINPUT_CURVE_ONE, RSINPUT_CURVE_ONE);
	distance = rsinput_curve_sqrt(((long long)*x * *x + (long long)*y * *y) << 16);
	if (!distance)
		return 1;
	lx = rsinput_curve_limit(*x, ax);
	ly = rsinput_curve_limit(*y, ay);

	/* Each axis as a 16.16 fraction of its full tilt. */
	tilt = rsinput_curve_tilt(distance);
	tx = *x * tilt * 256 / distance * RSINPUT_CURVE_ONE / rsinput_curve_tilt(lx * 256);
	ty = *y * tilt * 256 / distance * RSINPUT_CURVE_ONE / rsinput_curve_tilt(ly * 256);
	r = rsinput_curve_sqrt(tx * tx + ty * ty);

	dead = rsinput_curve_dead(ax);
	dead_y = rsinput_curve_dead(ay);
	if (dead_y > dead)
		dead = dead_y;
	if (r <= dead || dead >= RSINPUT_CURVE_ONE) {
		*x = 0;
		*y = 0;
		return 1;
	}

	strength = rsinput_curve_clamp(strength, 0, 100);
	bent = rsinput_curve_clamp((r - dead) * RSINPUT_CURVE_ONE / (RSINPUT_CURVE_ONE - dead),
				   0, RSINPUT_CURVE_ONE);
	bent = bent * ((100 - strength) * (long long)RSINPUT_CURVE_ONE +
		       strength * (bent * bent / RSINPUT_CURVE_ONE)) / 100 / RSINPUT_CURVE_ONE;

	/* Past the full push only the direction counts. */
	tx = tx * bent / r * (lx - ax->antideadzone);
	ty = ty * bent / r * (ly - ay->antideadzone);
	*x = (tx + (tx < 0 ? -RSINPUT_CURVE_ONE : RSINPUT_CURVE_ONE) / 2) / RSINPUT_CURVE_ONE;
	*y = (ty + (ty < 0 ? -RSINPUT_CURVE_ONE : RSINPUT_CURVE_ONE) / 2) / RSINPUT_CURVE_ONE;
	return 1;
}

#endif
