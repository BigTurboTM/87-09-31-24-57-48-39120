// SPDX-License-Identifier: GPL-2.0
/*
 * The touch panel of the AYN Thor's bottom screen.
 *
 * Linux's own driver, edt-ft5x06, always reads all 33 bytes that the panel has,
 * and on the Thor that only works byte by byte. It takes longer than a quick
 * tap, so fingers that lift and land in the meantime get mixed up, and one can
 * stay down for good. This reads only the bytes in use, lifts every finger that
 * the panel doesn't list anymore, and looks again if it hears nothing about a
 * finger that is down.
 *
 * Powering the panel up and down is the same as in edt-ft5x06.c,
 * Copyright (C) 2012 Simon Budig and others.
 */

#include <linux/delay.h>
#include <linux/devm-helpers.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/input.h>
#include <linux/input/mt.h>
#include <linux/input/touchscreen.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/property.h>
#include <linux/regulator/consumer.h>
#include <linux/workqueue.h>

#include "thor-touch-frame.h"

#define MODE_REGISTER		0xa5
#define MODE_HIBERNATE		0x03
/* The panel reports a finger that is down much more often. */
#define SILENCE_MS		100
#define MAX_FAILURES		3
#define MAKER_REGISTER		0xa8
#define MAKER_EVERVISION	0x59

struct thor_touch {
	struct i2c_client *client;
	struct input_dev *input;
	struct touchscreen_properties prop;
	struct gpio_desc *reset;
	struct regulator_bulk_data supplies[2];
	/* Held while reading a frame. */
	struct mutex mutex;
	struct delayed_work silence;
	int failures;
	/* This maker's panels send y first. */
	bool y_first;
};

static int thor_touch_read(void *context, int reg)
{
	struct i2c_client *client = context;
	int tries, value = -EIO;

	for (tries = 0; tries < 3; tries++) {
		value = i2c_smbus_read_byte_data(client, reg);
		if (value >= 0)
			break;
		if (value == -ETIMEDOUT || value == -EAGAIN)
			usleep_range(2000, 4000);
	}
	return value;
}

static void thor_touch_report(struct thor_touch *touch,
			      const struct thor_touch_finger *fingers, int count)
{
	int i;

	for (i = 0; i < count; i++) {
		input_mt_slot(touch->input, fingers[i].id);
		input_mt_report_slot_state(touch->input, MT_TOOL_FINGER, true);
		touchscreen_report_pos(touch->input, &touch->prop,
				       touch->y_first ? fingers[i].y : fingers[i].x,
				       touch->y_first ? fingers[i].x : fingers[i].y, true);
	}
	/* Lifts the others. */
	input_mt_sync_frame(touch->input);
	input_sync(touch->input);
}

static void thor_touch_look(struct thor_touch *touch)
{
	struct thor_touch_finger fingers[THOR_TOUCH_FINGERS];
	int count;

	mutex_lock(&touch->mutex);
	count = thor_touch_read_frame(thor_touch_read, touch->client, fingers);
	if (count >= 0) {
		touch->failures = 0;
		thor_touch_report(touch, fingers, count);
	} else {
		dev_err_ratelimited(&touch->client->dev,
				    "Unable to read the panel: %d\n", count);
		if (++touch->failures >= MAX_FAILURES)
			thor_touch_report(touch, fingers, 0);
	}
	if (count > 0 || (count < 0 && touch->failures < MAX_FAILURES))
		mod_delayed_work(system_percpu_wq, &touch->silence,
				 msecs_to_jiffies(SILENCE_MS));
	else
		cancel_delayed_work(&touch->silence);
	mutex_unlock(&touch->mutex);
}

static irqreturn_t thor_touch_irq(int irq, void *data)
{
	thor_touch_look(data);
	return IRQ_HANDLED;
}

static void thor_touch_silence(struct work_struct *work)
{
	thor_touch_look(container_of(to_delayed_work(work), struct thor_touch, silence));
}

static int thor_touch_power_on(struct thor_touch *touch)
{
	int error;

	gpiod_set_value_cansleep(touch->reset, 1);
	usleep_range(5000, 6000);
	error = regulator_enable(touch->supplies[0].consumer);
	if (error)
		return error;
	/* The second supply has to follow the first one by 10 us. */
	usleep_range(10, 100);
	error = regulator_enable(touch->supplies[1].consumer);
	if (error) {
		regulator_disable(touch->supplies[0].consumer);
		return error;
	}
	usleep_range(5000, 6000);
	gpiod_set_value_cansleep(touch->reset, 0);
	msleep(300);
	return 0;
}

static void thor_touch_power_off(void *data)
{
	struct thor_touch *touch = data;

	gpiod_set_value_cansleep(touch->reset, 1);
	usleep_range(1000, 2000);
	regulator_disable(touch->supplies[1].consumer);
	regulator_disable(touch->supplies[0].consumer);
}

static int thor_touch_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct thor_touch *touch;
	struct input_dev *input;
	const char *label;
	int error;

	/* Other handhelds have the same panel, but nobody tried this there. */
	if (!of_machine_is_compatible("ayn,thor"))
		return -ENODEV;

	touch = devm_kzalloc(dev, sizeof(*touch), GFP_KERNEL);
	input = devm_input_allocate_device(dev);
	if (!touch || !input)
		return -ENOMEM;
	touch->client = client;
	touch->input = input;
	i2c_set_clientdata(client, touch);
	error = devm_mutex_init(dev, &touch->mutex);
	if (error)
		return error;

	touch->supplies[0].supply = "iovcc";
	touch->supplies[1].supply = "vcc";
	error = devm_regulator_bulk_get(dev, ARRAY_SIZE(touch->supplies), touch->supplies);
	if (error)
		return dev_err_probe(dev, error, "No power supply\n");
	touch->reset = devm_gpiod_get(dev, "reset", GPIOD_OUT_HIGH);
	if (IS_ERR(touch->reset))
		return dev_err_probe(dev, PTR_ERR(touch->reset), "No reset pin\n");
	error = thor_touch_power_on(touch);
	if (error)
		return dev_err_probe(dev, error, "The panel has no power\n");
	error = devm_add_action_or_reset(dev, thor_touch_power_off, touch);
	if (error)
		return error;
	error = thor_touch_read(client, THOR_TOUCH_COUNT);
	if (error < 0)
		return dev_err_probe(dev, error, "The panel doesn't answer\n");
	touch->y_first = thor_touch_read(client, MAKER_REGISTER) == MAKER_EVERVISION;

	/* Programs know the screen by this name. */
	if (device_property_read_string(dev, "label", &label))
		label = "bottom_touchscreen";
	input->name = label;
	input->id.bustype = BUS_I2C;
	input_set_abs_params(input, ABS_MT_POSITION_X, 0, 0, 0, 0);
	input_set_abs_params(input, ABS_MT_POSITION_Y, 0, 0, 0, 0);
	touchscreen_parse_properties(input, true, &touch->prop);
	if (!touch->prop.max_x || !touch->prop.max_y)
		return dev_err_probe(dev, -EINVAL, "The panel's size is missing\n");
	error = input_mt_init_slots(input, THOR_TOUCH_FINGERS,
				    INPUT_MT_DIRECT | INPUT_MT_DROP_UNUSED);
	if (error)
		return error;

	/* Before the interrupt, so that this is gone after it. */
	error = devm_delayed_work_autocancel(dev, &touch->silence, thor_touch_silence);
	if (error)
		return error;
	error = input_register_device(input);
	if (error)
		return error;
	error = devm_request_threaded_irq(dev, client->irq, NULL, thor_touch_irq,
					  IRQF_ONESHOT, client->name, touch);
	if (error)
		return dev_err_probe(dev, error, "No interrupt\n");
	dev_info(dev, "Reading only the fingers that are there\n");
	return 0;
}

static int thor_touch_suspend(struct device *dev)
{
	struct thor_touch *touch = dev_get_drvdata(dev);

	disable_irq(touch->client->irq);
	cancel_delayed_work_sync(&touch->silence);
	thor_touch_report(touch, NULL, 0);
	i2c_smbus_write_byte_data(touch->client, MODE_REGISTER, MODE_HIBERNATE);
	thor_touch_power_off(touch);
	return 0;
}

static int thor_touch_resume(struct device *dev)
{
	struct thor_touch *touch = dev_get_drvdata(dev);
	int error = thor_touch_power_on(touch);

	if (error)
		dev_err(dev, "The panel has no power: %d\n", error);
	else
		enable_irq(touch->client->irq);
	return error;
}

static DEFINE_SIMPLE_DEV_PM_OPS(thor_touch_pm, thor_touch_suspend, thor_touch_resume);

/*
 * Without a module alias, so that nothing loads this before edt-ft5x06 had its
 * turn: /usr/libexec/thor/use-touch-driver swaps them.
 */
static const struct of_device_id thor_touch_match[] = {
	{ .compatible = "focaltech,ft5452" },
	{ }
};

static struct i2c_driver thor_touch_driver = {
	.driver = {
		.name = "thor-touch",
		.of_match_table = thor_touch_match,
		.pm = pm_sleep_ptr(&thor_touch_pm),
	},
	.probe = thor_touch_probe,
};
module_i2c_driver(thor_touch_driver);

MODULE_DESCRIPTION("Touch panel of the AYN Thor's bottom screen");
MODULE_LICENSE("GPL");
