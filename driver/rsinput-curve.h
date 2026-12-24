/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Radial response curve for the rsinput sticks.
 *
 * Kept free of kernel-only helpers so tests/test_curve.c can compile the very
 * code that runs on the device.
 */
#ifndef RSINPUT_CURVE_H
#define RSINPUT_CURVE_H

#define RSINPUT_CURVE_ONE	(1 << 16)

static inline int rsinput_curve_clamp(int v, int lo, int hi)
{
	return v < lo ? lo : v > hi ? hi : v;
}

/* Squared deflection of one axis as a 16.16 fraction of its full travel. */
static inline long long rsinput_curve_sq(int v, int min, int max)
{
	long long span = v < 0 ? -(long long)min : max;

	return ((long long)v * v * RSINPUT_CURVE_ONE) / (span * span);
}

static inline int rsinput_curve_scale(int v, long long gain)
{
	long long mag = v < 0 ? -(long long)v : v;

	mag = (mag * gain + RSINPUT_CURVE_ONE / 2) / RSINPUT_CURVE_ONE;
	return v < 0 ? -(int)mag : (int)mag;
}

/*
 * Both axes are scaled by the same gain, so the direction never bends:
 *
 *   gain = (1 - k) + k * min(r^2, 1)
 *
 * r is the distance from the centre and k the strength (0-100 percent).
 * k = 0 is linear. Full deflection always gives full output.
 */
static inline void rsinput_curve_apply(int *x, int *y, int min_x, int max_x,
				       int min_y, int max_y, int strength)
{
	long long r2, gain;

	/* A half-written or nonsensical calibration must not divide by zero. */
	if (min_x >= 0 || max_x <= 0 || min_y >= 0 || max_y <= 0)
		return;

	*x = rsinput_curve_clamp(*x, min_x, max_x);
	*y = rsinput_curve_clamp(*y, min_y, max_y);

	strength = rsinput_curve_clamp(strength, 0, 100);
	if (!strength)
		return;

	r2 = rsinput_curve_sq(*x, min_x, max_x) +
	     rsinput_curve_sq(*y, min_y, max_y);
	if (r2 > RSINPUT_CURVE_ONE)
		r2 = RSINPUT_CURVE_ONE;

	gain = ((100 - strength) * (long long)RSINPUT_CURVE_ONE +
		strength * r2) / 100;
	*x = rsinput_curve_scale(*x, gain);
	*y = rsinput_curve_scale(*y, gain);
}

#endif
