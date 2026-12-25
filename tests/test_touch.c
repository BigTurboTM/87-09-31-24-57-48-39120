/* Host test for driver/thor-touch-frame.h: cc -Wall -Werror tests/test_touch.c */
#include <stdio.h>
#include <string.h>
#include "../driver/thor-touch-frame.h"

static int failures;

#define CHECK(cond) do { \
	if (!(cond)) { failures++; printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #cond); } } while (0)

struct panel {
	unsigned char registers[33];
	/* What it changes to after some reads. */
	const struct panel *next;
	int change_after, reads, broken;
};

static int read_panel(void *context, int reg)
{
	struct panel *panel = context;

	CHECK(reg >= 0 && reg < 33);
	if (panel->broken)
		return -5;
	if (panel->next && panel->reads == panel->change_after)
		memcpy(panel->registers, panel->next->registers, 33);
	panel->reads++;
	return panel->registers[reg];
}

static struct panel empty(void)
{
	struct panel panel;

	memset(&panel, 0, sizeof(panel));
	memset(panel.registers + 3, 0xff, 30);
	return panel;
}

static void entry(struct panel *panel, int i, int event, int id, int x, int y)
{
	unsigned char *bytes = panel->registers + 3 + 6 * i;

	bytes[0] = event << 6 | x >> 8;
	bytes[1] = x;
	bytes[2] = id << 4 | y >> 8;
	bytes[3] = y;
}

int main(void)
{
	struct thor_touch_finger fingers[THOR_TOUCH_FINGERS];
	struct panel panel = empty(), next;
	int i;

	/* Nothing there. */
	CHECK(thor_touch_read_frame(read_panel, &panel, fingers) == 0);
	CHECK(panel.reads == 2);

	/* One finger takes 6 reads instead of 33. */
	panel = empty();
	panel.registers[2] = 1;
	entry(&panel, 0, 2, 0, 1079, 1239);
	CHECK(thor_touch_read_frame(read_panel, &panel, fingers) == 1);
	CHECK(fingers[0].id == 0 && fingers[0].x == 1079 && fingers[0].y == 1239);
	CHECK(panel.reads == 6);

	/* One lifts, the other stays. */
	panel = empty();
	panel.registers[2] = 1;
	entry(&panel, 0, 1, 0, 100, 200);
	entry(&panel, 1, 2, 1, 300, 400);
	CHECK(thor_touch_read_frame(read_panel, &panel, fingers) == 1);
	CHECK(fingers[0].id == 1 && fingers[0].x == 300 && fingers[0].y == 400);

	/* A gap in the list. */
	panel = empty();
	panel.registers[2] = 1;
	entry(&panel, 3, 0, 3, 300, 400);
	CHECK(thor_touch_read_frame(read_panel, &panel, fingers) == 1);
	CHECK(fingers[0].id == 3);

	/* All five, with a count that makes no sense. */
	panel = empty();
	panel.registers[2] = 0x0f;
	for (i = 0; i < 5; i++)
		entry(&panel, i, 2, i, i, i);
	CHECK(thor_touch_read_frame(read_panel, &panel, fingers) == 5);

	/* The count is wrong for good: the list decides. */
	panel = empty();
	entry(&panel, 0, 2, 0, 10, 20);
	CHECK(thor_touch_read_frame(read_panel, &panel, fingers) == 1);

	/* A second finger lands while we read. */
	next = empty();
	next.registers[2] = 2;
	entry(&next, 0, 2, 0, 10, 20);
	entry(&next, 1, 0, 1, 30, 40);
	for (i = 0; i < 12; i++) {
		panel = empty();
		panel.registers[2] = 1;
		entry(&panel, 0, 2, 0, 10, 20);
		panel.next = &next;
		panel.change_after = i;
		CHECK(thor_touch_read_frame(read_panel, &panel, fingers) == (i < 6 ? 2 : 1));
	}

	panel = empty();
	panel.broken = 1;
	CHECK(thor_touch_read_frame(read_panel, &panel, fingers) == -5);

	if (!failures)
		printf("touch frames: ok\n");
	return failures != 0;
}
