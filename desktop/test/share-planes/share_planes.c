// SPDX-License-Identifier: GPL-2.0-only
/*
 * For the test only. Lets every plane of a graphics card serve any of its
 * screens, like the Thor's display chip. The virtual driver can't be set up that
 * way, and compositors have to pick the right plane when it is so.
 * Usage: insmod share_planes.ko card=/dev/dri/card1
 */
#include <drm/drm_crtc.h>
#include <drm/drm_device.h>
#include <drm/drm_file.h>
#include <drm/drm_plane.h>
#include <linux/fs.h>
#include <linux/module.h>

static char *card;
module_param(card, charp, 0444);

static int __init share_planes_init(void)
{
	struct file *file = filp_open(card, O_RDWR, 0);
	struct drm_file *priv;
	struct drm_plane *plane;

	if (IS_ERR(file))
		return PTR_ERR(file);
	priv = file->private_data;
	drm_for_each_plane(plane, priv->minor->dev)
		plane->possible_crtcs = (1u << priv->minor->dev->mode_config.num_crtc) - 1;
	filp_close(file, NULL);
	return 0;
}

static void __exit share_planes_exit(void)
{
}

module_init(share_planes_init);
module_exit(share_planes_exit);
MODULE_DESCRIPTION("Lets every plane of a graphics card serve any of its screens");
MODULE_LICENSE("GPL");
