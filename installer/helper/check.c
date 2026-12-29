// Looks at a handheld's storage from Android, as root, and says whether our OS could be installed on it.
// It never writes: block devices are opened for writing only to see whether that is allowed, and the kernel's
// "shrink F2FS" call is made with a size it has to refuse.
//
// Prints one line of key=value pairs separated by '|', because some root services return only the first line.
#define _GNU_SOURCE
#include <sys/statvfs.h>
#include <sys/utsname.h>

#include "common.h"

#define BLKROGET _IO(0x12, 94)

// F2FS keeps two copies of its description. Android's fsck notes the kernel's version and the time in only one of them,
// so on a healthy device they differ there, and in the checksum if there is one.
static int same_f2fs(uint8_t *a, uint8_t *b)
{
	enum { VERSION = 1668, VERSION_SIZE = 256, CHECKSUM = 3068, SIZE = 3072 };

	for (int i = 0; i < SIZE; i++)
		if (a[i] != b[i] && !(i >= VERSION && i < VERSION + VERSION_SIZE) && i < CHECKSUM)
			return 0;
	return 1;
}

static void check_data(const char *userdata)
{
	char source[PATH_MAX], type[64], name[NAME_MAX + 1] = "", below[NAME_MAX + 1] = "";
	uint64_t impossible = UINT64_MAX;
	struct statvfs space;
	int fd;

	data_mount(source, type);
	put("data_type", "%s", type);
	if (!kernel_name(source, name)) {
		uint64_t mapped = sectors_of(name), whole = sectors_of(userdata);
		const char *map = "other";

		if (!strcmp(name, userdata))
			map = "direct";
		else if (!strncmp(name, "dm-", 3) && !only_slave(name, below) && !strcmp(below, userdata))
			map = mapped == whole ? "encrypted" : "partial";
		put("data_map", "%s", map);
	}
	if (!statvfs(data_dir, &space)) {
		put("data_size", "%" PRIu64, (uint64_t)space.f_blocks * space.f_frsize);
		put("data_used", "%" PRIu64, (uint64_t)(space.f_blocks - space.f_bfree) * space.f_frsize);
	}
	if (strcmp(type, "f2fs"))
		return;

	fd = open(source, O_RDONLY | O_CLOEXEC);
	if (fd >= 0) {
		uint8_t sb[8192];
		if (!read_at(fd, sb, sizeof(sb), 0) && le32(sb + 1024) == F2FS_MAGIC) {
			put("f2fs_blocks", "%" PRIu64, le64(sb + 1024 + 36));
			put("f2fs_section", "%u", 512 * le32(sb + 1024 + 24));
			put("f2fs_copies", "%s", same_f2fs(sb + 1024, sb + 5120) ? "same" : "differ");
		}
		close(fd);
	}

	// Only root can make this call, and F2FS refuses to grow with EINVAL before it does anything. So EINVAL means that
	// the kernel has the call and that we may use it.
	fd = open(data_dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (fd >= 0) {
		int error = ioctl(fd, F2FS_IOC_RESIZE_FS, &impossible) ? errno : 0;
		put("shrink", "%s", error == EINVAL ? "yes" : strerror(error));
		close(fd);
	} else {
		put("shrink", "%s", strerror(errno));
	}
}

static void check_table(const char *disk)
{
	static struct table main_copy, spare;
	static const uint8_t none[16];
	uint64_t bytes = 0, userdata_first = 0, userdata_last = 0, after_sectors = 0;
	int fd = open(disk, O_RDONLY | O_CLOEXEC), main_ok, spare_ok, free_slots = 0, userdatas = 0;
	uint32_t sector = 0;
	char after[400] = "";
	struct table *t;
	struct stat st;

	if (fd < 0) {
		put("table", "%s", strerror(errno));
		return;
	}
	if (ioctl(fd, BLKGETSIZE64, &bytes) || ioctl(fd, BLKSSZGET, &sector)) {
		// A disk image, in the tests.
		bytes = fstat(fd, &st) ? 0 : st.st_size;
		sector = getenv("SECTOR") ? atoi(getenv("SECTOR")) : 512;
	}
	put("disk_size", "%" PRIu64, bytes);
	put("disk_sector", "%u", sector);
	if (sector != 512 && sector != 4096) {
		close(fd);
		return;
	}
	main_ok = !read_table(fd, sector, 1, &main_copy);
	spare_ok = !read_table(fd, sector, bytes / sector - 1, &spare);
	put("table", "%s", !main_ok && !spare_ok ? "none" : !main_ok ? "main copy damaged" : !spare_ok ? "spare copy damaged"
		: !same_tables(&main_copy, &spare) ? "copies differ" : "good");
	t = main_ok ? &main_copy : &spare;
	if (main_ok || spare_ok) {
		for (int pass = 0; pass < 2; pass++)
			for (uint32_t i = 0; i < t->count; i++) {
				const uint8_t *entry = t->entries + (size_t)i * t->size;
				char name[37];

				if (!memcmp(entry, none, 16)) {
					free_slots += !pass;
					continue;
				}
				entry_name(entry, name);
				if (!pass && !strcmp(name, "userdata")) {
					userdatas++;
					userdata_first = le64(entry + 32);
					userdata_last = le64(entry + 40);
				} else if (pass && userdatas == 1 && le64(entry + 32) > userdata_last) {
					after_sectors += le64(entry + 40) - le64(entry + 32) + 1;
					if (strlen(after) + sizeof(name) + 2 < sizeof(after))
						strcat(strcat(after, *after ? "," : ""), *name ? name : "unnamed");
				}
			}
		put("free_slots", "%d", free_slots);
		put("userdatas", "%d", userdatas);
		put("userdata_size", "%" PRIu64, userdatas ? (userdata_last - userdata_first + 1) * sector : 0);
		put("after_userdata", "%s", after);
		put("after_size", "%" PRIu64, after_sectors * sector);
	}
	free(main_copy.entries);
	free(spare.entries);
	close(fd);
}

// Whether we may write to a device. Nothing is written.
static void check_writable(const char *key, const char *node)
{
	int fd = open(node, O_RDWR | O_CLOEXEC), protected = 0;

	if (fd < 0) {
		put(key, "%s", strerror(errno));
		return;
	}
	ioctl(fd, BLKROGET, &protected);
	put(key, "%s", protected ? "write-protected" : "yes");
	close(fd);
}

static void check_bootloader(const char *key, const char *node)
{
	static uint8_t buffer[8 << 20];
	int fd = open(node, O_RDONLY | O_CLOEXEC);
	ssize_t size = fd < 0 ? -1 : read(fd, buffer, sizeof(buffer));

	if (fd >= 0)
		close(fd);
	// OpenABL marks its images with this and the chip's name, as in OABLIMG1SM8550.
	put(key, "%s", size <= 0 ? "unreadable" : memmem(buffer, size, "OABLIMG1", 8) ? "OpenABL" : "other");
}

int main(int argc, char **argv)
{
	char userdata[NAME_MAX + 1] = "", disk[PATH_MAX] = "", path[PATH_MAX], text[256];
	struct utsname kernel;

	if (argc == 3 && !strcmp(argv[1], "table")) {
		check_table(argv[2]);
		puts("end=1");
		return 0;
	}
	put("uid", "%d", (int)getuid());
	read_text("/proc/self/attr/current", text, sizeof(text));
	put("context", "%s", text);
	if (!read_text("/sys/fs/selinux/enforce", text, sizeof(text)))
		put("enforcing", "%s", text);
	if (!uname(&kernel))
		put("kernel", "%s", kernel.release);

	snprintf(path, sizeof(path), "%s/userdata", by_name);
	if (kernel_name(path, userdata))
		put("userdata", "%s", "not found");
	else
		put("userdata", "%s", userdata);
	check_data(userdata);

	if (!disk_of(userdata, disk)) {
		put("disk", "%s", disk);
		check_table(disk);
		check_writable("write_disk", disk);
	}
	for (int i = 0; i < 3; i++) {
		static const char *names[] = {"abl_a", "abl_b", "misc"};
		char key[32];

		snprintf(path, sizeof(path), "%s/%s", by_name, names[i]);
		snprintf(key, sizeof(key), "write_%s", names[i]);
		check_writable(key, path);
		if (i < 2)
			check_bootloader(names[i], path);
	}
	// So that a cut-off answer is noticed.
	puts("end=1");
	return 0;
}
