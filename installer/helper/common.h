// What the installer's two helpers share: how they answer, and how they read a handheld's storage.
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

#define F2FS_IOC_RESIZE_FS _IOW(0xf5, 16, uint64_t)
#define F2FS_IOC_SHUTDOWN _IOR('X', 125, uint32_t)
#define F2FS_MAGIC 0xf2f52010
#define BLKSSZGET _IO(0x12, 104)
#define BLKGETSIZE64 _IOR(0x12, 114, size_t)

static const char *by_name = "/dev/block/by-name";
static const char *data_dir = "/data";

static uint32_t le32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static uint64_t le64(const uint8_t *p) { return le32(p) | (uint64_t)le32(p + 4) << 32; }

static void put(const char *key, const char *format, ...) __attribute__((format(printf, 2, 3)));
static void put(const char *key, const char *format, ...)
{
	char value[512];
	va_list args;

	va_start(args, format);
	vsnprintf(value, sizeof(value), format, args);
	va_end(args);
	for (char *c = value; *c; c++)
		if (*c == '|' || (unsigned char)*c < ' ')
			*c = ' ';
	printf("%s=%s|", key, value);
}

static int read_text(const char *path, char *text, size_t size)
{
	int fd = open(path, O_RDONLY | O_CLOEXEC);
	ssize_t n = fd < 0 ? -1 : read(fd, text, size - 1);

	if (fd >= 0)
		close(fd);
	text[n > 0 ? n : 0] = 0;
	text[strcspn(text, "\n")] = 0;
	return n > 0 ? 0 : -1;
}

static int read_at(int fd, void *buffer, size_t size, uint64_t at)
{
	for (size_t done = 0; done < size;) {
		ssize_t n = pread(fd, (char *)buffer + done, size - done, at + done);
		if (n <= 0) {
			// The end of it is no error for the kernel, which leaves an old one there.
			if (!n)
				errno = ENODATA;
			return -1;
		}
		done += n;
	}
	return 0;
}

static uint32_t crc32(const uint8_t *p, size_t size)
{
	uint32_t crc = ~0u;

	while (size--) {
		crc ^= *p++;
		for (int bit = 0; bit < 8; bit++)
			crc = crc >> 1 ^ (crc & 1 ? 0xedb88320 : 0);
	}
	return ~crc;
}

// The kernel's name of a block device, whatever its node is called.
static int kernel_name(const char *node, char name[NAME_MAX + 1])
{
	struct stat st;
	char link[64], target[PATH_MAX];
	ssize_t n;

	if (stat(node, &st) || !S_ISBLK(st.st_mode))
		return -1;
	snprintf(link, sizeof(link), "/sys/dev/block/%u:%u", major(st.st_rdev), minor(st.st_rdev));
	n = readlink(link, target, sizeof(target) - 1);
	if (n <= 0)
		return -1;
	target[n] = 0;
	return snprintf(name, NAME_MAX + 1, "%s", strrchr(target, '/') ? strrchr(target, '/') + 1 : target) > NAME_MAX ? -1 : 0;
}

static uint64_t sectors_of(const char *name)
{
	char path[PATH_MAX], text[64];

	snprintf(path, sizeof(path), "/sys/class/block/%s/size", name);
	return read_text(path, text, sizeof(text)) ? 0 : strtoull(text, NULL, 10);
}

// The one device that a mapping (dm-N) lies on, or an error if there are none or several.
static int only_slave(const char *name, char slave[NAME_MAX + 1])
{
	char path[PATH_MAX];
	int count = 0;
	struct dirent *entry;
	DIR *dir;

	snprintf(path, sizeof(path), "/sys/class/block/%s/slaves", name);
	dir = opendir(path);
	while (dir && (entry = readdir(dir)))
		if (entry->d_name[0] != '.') {
			snprintf(slave, NAME_MAX + 1, "%s", entry->d_name);
			count++;
		}
	if (dir)
		closedir(dir);
	return count == 1 ? 0 : -1;
}

// The device that is mounted as Android's storage, and its file system. Both stay empty if there is none.
static void data_mount(char source[PATH_MAX], char type[64])
{
	char line[PATH_MAX * 2];
	FILE *mounts = fopen("/proc/self/mounts", "re");

	*source = *type = 0;
	while (mounts && fgets(line, sizeof(line), mounts)) {
		char from[PATH_MAX], at[PATH_MAX], kind[64];
		if (sscanf(line, "%4095s %4095s %63s", from, at, kind) == 3 && !strcmp(at, data_dir)) {
			strcpy(source, from);
			strcpy(type, kind);
		}
	}
	if (mounts)
		fclose(mounts);
}

// The disk that a partition is on: its parent in sysfs.
static int disk_of(const char *partition, char disk[PATH_MAX])
{
	char path[PATH_MAX], link[PATH_MAX];
	ssize_t n;

	snprintf(path, sizeof(path), "/sys/class/block/%s", partition);
	n = *partition ? readlink(path, link, sizeof(link) - 1) : -1;
	if (n <= 0)
		return -1;
	link[n] = 0;
	*strrchr(link, '/') = 0;
	return snprintf(disk, PATH_MAX, "/dev/block/%s", strrchr(link, '/') + 1) >= PATH_MAX ? -1 : 0;
}

struct table {
	uint8_t header[4096], *entries;
	uint64_t entries_at, first, last, other;
	uint32_t count, size;
};

static int read_table(int fd, uint32_t sector, uint64_t at, struct table *t)
{
	uint32_t length, crc;

	t->entries = NULL;
	if (read_at(fd, t->header, sector, at * sector) || memcmp(t->header, "EFI PART", 8))
		return -1;
	length = le32(t->header + 12);
	crc = le32(t->header + 16);
	if (length < 92 || length > sector || le64(t->header + 24) != at)
		return -1;
	memset(t->header + 16, 0, 4);
	if (crc32(t->header, length) != crc)
		return -1;
	t->other = le64(t->header + 32);
	t->first = le64(t->header + 40);
	t->last = le64(t->header + 48);
	t->entries_at = le64(t->header + 72);
	t->count = le32(t->header + 80);
	t->size = le32(t->header + 84);
	if (t->size < 128 || t->size > 4096 || !t->count || t->count > 1024)
		return -1;
	t->entries = malloc((size_t)t->count * t->size);
	if (!t->entries || read_at(fd, t->entries, (size_t)t->count * t->size, t->entries_at * sector) ||
	    crc32(t->entries, (size_t)t->count * t->size) != le32(t->header + 88)) {
		free(t->entries);
		t->entries = NULL;
		return -1;
	}
	return 0;
}

static int same_tables(const struct table *a, const struct table *b)
{
	return a->count == b->count && a->size == b->size && a->first == b->first && a->last == b->last &&
	       !memcmp(a->header + 56, b->header + 56, 16) && !memcmp(a->entries, b->entries, (size_t)a->count * a->size);
}

// A partition's name, with '?' for anything that isn't plain ASCII.
static void entry_name(const uint8_t *entry, char name[37])
{
	for (int c = 0; c < 36; c++) {
		uint8_t low = entry[56 + 2 * c], high = entry[57 + 2 * c];
		name[c] = high || low > '~' ? '?' : low;
	}
	name[36] = 0;
}
