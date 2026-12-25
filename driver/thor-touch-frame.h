/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Reads what the touch panel sees, with as few reads as possible: each byte
 * takes about half a millisecond. Shared with tests/test_touch.c.
 *
 * Register 2 holds the number of fingers. A list of up to five entries of six
 * bytes starts at register 3: event and x, x, finger and y, y, and two that
 * aren't needed. An entry that isn't used names a finger that can't be.
 */
#ifndef THOR_TOUCH_FRAME_H
#define THOR_TOUCH_FRAME_H

#define THOR_TOUCH_FINGERS	5
#define THOR_TOUCH_COUNT	0x02
#define THOR_TOUCH_ENTRY(i)	(0x03 + 6 * (i))
#define THOR_TOUCH_UP		1
#define THOR_TOUCH_RESERVED	3
#define THOR_TOUCH_TRIES	3

struct thor_touch_finger {
	int id, x, y;
};

/* Returns a register's value, or a negative error. */
typedef int (*thor_touch_read_t)(void *context, int reg);

static inline int thor_touch_scan(thor_touch_read_t read, void *context,
				  struct thor_touch_finger *fingers, int *count)
{
	int found = 0, i, j;

	*count = read(context, THOR_TOUCH_COUNT);
	if (*count < 0)
		return *count;
	*count &= 0x0f;
	if (*count > THOR_TOUCH_FINGERS)
		*count = THOR_TOUCH_FINGERS;

	for (i = 0; i < THOR_TOUCH_FINGERS; i++) {
		int reg = THOR_TOUCH_ENTRY(i), event, bytes[4];

		bytes[2] = read(context, reg + 2);
		if (bytes[2] < 0)
			return bytes[2];
		if (bytes[2] >> 4 >= THOR_TOUCH_FINGERS) {
			/* The rest is empty too, unless there should be more. */
			if (found >= *count)
				break;
			continue;
		}
		bytes[0] = read(context, reg);
		if (bytes[0] < 0)
			return bytes[0];
		event = bytes[0] >> 6;
		if (event == THOR_TOUCH_UP || event == THOR_TOUCH_RESERVED)
			continue;
		for (j = 1; j < 4; j += 2) {
			bytes[j] = read(context, reg + j);
			if (bytes[j] < 0)
				return bytes[j];
		}
		fingers[found].id = bytes[2] >> 4;
		fingers[found].x = (bytes[0] & 0x0f) << 8 | bytes[1];
		fingers[found].y = (bytes[2] & 0x0f) << 8 | bytes[3];
		found++;
	}
	return found;
}

/*
 * Returns how many fingers are down, or a negative error. If the list doesn't
 * match the number of fingers, the panel was probably just changing it.
 */
static inline int thor_touch_read_frame(thor_touch_read_t read, void *context,
					struct thor_touch_finger *fingers)
{
	int found = 0, count, tries;

	for (tries = 0; tries < THOR_TOUCH_TRIES; tries++) {
		found = thor_touch_scan(read, context, fingers, &count);
		if (found < 0 || found == count)
			break;
	}
	return found;
}

#endif
