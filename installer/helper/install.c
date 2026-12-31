// The installer's steps that need root. Every step can be run again after it was interrupted, and none of them is started
// by anything but the app. See usage() for the steps, and check.c for how answers look.
//
// Until "commit" the partition table is the old one, so Android starts as before whatever happened to the other steps.
#define _GNU_SOURCE
#include <dirent.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/random.h>
#include <sys/reboot.h>
#include <sys/statvfs.h>

#include "common.h"
#ifndef TEST
#include "f2fs.h"
#endif
#include "sha256.h"

#define BLKZEROOUT _IO(0x12, 127)
#define MIB (1ull << 20)
#define CHUNK MIB

enum { ESP, BOOT, ROOT, PARTS };
static const char *part_names[PARTS] = {"ARMADA", "ARMADA_BOOT", "ARMADA_ROOT"};
// "EFI system" and "Linux file system", as a partition table stores them.
static const uint8_t part_types[PARTS][16] = {
	{0x28, 0x73, 0x2a, 0xc1, 0x1f, 0xf8, 0xd2, 0x11, 0xba, 0x4b, 0x00, 0xa0, 0xc9, 0x3e, 0xc9, 0x3b},
	{0xaf, 0x3d, 0xc6, 0x0f, 0x83, 0x84, 0x72, 0x47, 0x8e, 0x79, 0x3d, 0x69, 0xd8, 0x47, 0x7d, 0xe4},
	{0xaf, 0x3d, 0xc6, 0x0f, 0x83, 0x84, 0x72, 0x47, 0x8e, 0x79, 0x3d, 0x69, 0xd8, 0x47, 0x7d, 0xe4},
};

static struct {
	int fd;
	char node[PATH_MAX];
	uint32_t sector;
	uint64_t sectors;
} disk = {.fd = -1};

// Where Linux goes, in bytes. Android's storage ends where it starts.
struct layout {
	int replaces;
	uint32_t userdata;
	uint64_t userdata_at, at[PARTS], size[PARTS];
};

static void fail(const char *error, const char *format, ...) __attribute__((noreturn, format(printf, 2, 3)));
static void fail(const char *error, const char *format, ...)
{
	char detail[256];
	va_list args;

	va_start(args, format);
	vsnprintf(detail, sizeof(detail), format, args);
	va_end(args);
	put("error", "%s", error);
	put("detail", "%s", detail);
	puts("end=1");
	exit(0);
}

static uint64_t number(const char *text)
{
	char *end;
	uint64_t value;

	errno = 0;
	value = strtoull(text, &end, 10);
	if (errno || *end || *text < '0' || *text > '9')
		fail("usage", "not a number: %s", text);
	return value;
}

static void put_le(uint8_t *p, uint64_t value, int bytes)
{
	while (bytes--) {
		*p++ = value;
		value >>= 8;
	}
}

static void *buffer(size_t size)
{
	void *p = NULL;

	if (posix_memalign(&p, 4096, size))
		fail("io", "out of memory");
	return memset(p, 0, size);
}

// Every change to the handheld goes through here.
static void write_at(int fd, const void *data, size_t size, uint64_t at)
{
#ifdef TEST
	// Cuts the power in the middle of write number CUT.
	static int writes;
	const char *cut = getenv("CUT");

	for (size_t done = 0; cut && done < size; done += 4096) {
		size_t part = size - done < 4096 ? size - done : 4096;
		int now = writes++ == atoi(cut);
		if (pwrite(fd, (const char *)data + done, now ? part / 2 : part, at + done) < 0 || now)
			_exit(99);
	}
	if (cut)
		return;
#endif
	for (size_t done = 0; done < size;) {
		ssize_t n = pwrite(fd, (const char *)data + done, size - done, at + done);
		if (n < 0 && errno == EINTR)
			continue;
		if (n <= 0)
			fail("io", "writing: %s", strerror(n ? errno : EIO));
		done += n;
	}
}

static void flush(int fd)
{
	if (fsync(fd))
		fail("io", "flushing: %s", strerror(errno));
}

static int open_or_fail(const char *path, int flags)
{
	int fd = open(path, flags | O_CLOEXEC);

	if (fd < 0)
		fail("io", "%s: %s", path, strerror(errno));
	return fd;
}

// Opens a device a second time to read what is really on it, and not what the kernel still has in memory.
static int open_again(const char *node, int fd)
{
	int direct = open(node, O_RDONLY | O_DIRECT | O_CLOEXEC);

	// Not every file system in the tests has this.
	if (direct < 0)
		direct = open_or_fail(node, O_RDONLY);
	posix_fadvise(fd, 0, 0, POSIX_FADV_DONTNEED);
	return direct;
}

static void read_or_fail(int fd, void *data, size_t size, uint64_t at)
{
	if (read_at(fd, data, size, at))
		fail("io", "reading at %" PRIu64 ": %s", at, strerror(errno));
}

static void hash(int fd, uint64_t at, uint64_t size, char hex[65])
{
	uint8_t *data = buffer(CHUNK);
	struct sha256 state;

	sha256_start(&state);
	for (uint64_t done = 0; done < size; done += CHUNK) {
		size_t part = size - done < CHUNK ? size - done : CHUNK;
		read_or_fail(fd, data, part, at + done);
		sha256_add(&state, data, part);
	}
	sha256_end(&state, hex);
	free(data);
}

static void open_disk(int flags)
{
	char userdata[NAME_MAX + 1], path[PATH_MAX];
	uint64_t bytes;

#ifdef TEST
	const char *dir = getenv("TEST_DIR");
	struct stat st;

	(void)userdata;
	(void)path;
	(void)disk_of;
	by_name = dir;
	snprintf(disk.node, sizeof(disk.node), "%s/disk", dir);
	disk.fd = open_or_fail(disk.node, flags);
	fstat(disk.fd, &st);
	bytes = st.st_size;
	disk.sector = atoi(getenv("SECTOR"));
#else
	snprintf(path, sizeof(path), "%s/userdata", by_name);
	if (kernel_name(path, userdata) || disk_of(userdata, disk.node))
		fail("io", "userdata not found");
	disk.fd = open_or_fail(disk.node, flags);
	if (ioctl(disk.fd, BLKGETSIZE64, &bytes) || ioctl(disk.fd, BLKSSZGET, &disk.sector))
		fail("io", "%s: %s", disk.node, strerror(errno));
#endif
	disk.sectors = bytes / disk.sector;
	// Some systems lock a disk themselves for a moment after it was changed.
	for (int tries = 0; flock(disk.fd, LOCK_EX | LOCK_NB); tries++) {
		if (tries == 20)
			fail("busy", "another step is still running");
		usleep(100 * 1000);
	}
}

// The partition table

static uint64_t entry_sectors(const struct table *t)
{
	return ((uint64_t)t->count * t->size + disk.sector - 1) / disk.sector;
}

static int read_copy(int spare, struct table *t)
{
	return read_table(disk.fd, disk.sector, spare ? disk.sectors - 1 : 1, t);
}

// Reads the table, of which both copies have to be good and say the same.
static void load_table(struct table *t)
{
	static struct table spare;

	if (read_copy(0, t))
		fail("table", "the main copy is damaged");
	if (read_copy(1, &spare))
		fail("table", "the spare copy is damaged");
	if (!same_tables(t, &spare) || t->other != disk.sectors - 1)
		fail("table", "the copies differ");
	free(spare.entries);
}

// Writes one copy of a table, and makes sure that it arrived.
static void write_copy(int spare, const struct table *t)
{
	uint64_t here = spare ? disk.sectors - 1 : 1, count = entry_sectors(t);
	uint64_t entries_at = spare ? disk.sectors - 1 - count : 2;
	size_t size = (size_t)t->count * t->size;
	uint8_t *entries = buffer(count * disk.sector), *header = buffer(disk.sector);
	struct table now;
	int fd;

	if (spare ? entries_at <= t->last : entries_at + count > t->first)
		fail("table", "no room for it");
	memcpy(entries, t->entries, size);
	memcpy(header, t->header, disk.sector);
	put_le(header + 16, 0, 4);
	put_le(header + 24, here, 8);
	put_le(header + 32, spare ? 1 : disk.sectors - 1, 8);
	put_le(header + 72, entries_at, 8);
	put_le(header + 88, crc32(t->entries, size), 4);
	put_le(header + 16, crc32(header, le32(header + 12)), 4);
	write_at(disk.fd, entries, count * disk.sector, entries_at * disk.sector);
	write_at(disk.fd, header, disk.sector, here * disk.sector);
	flush(disk.fd);
	fd = open_again(disk.node, disk.fd);
	read_or_fail(fd, entries, count * disk.sector, entries_at * disk.sector);
	if (memcmp(entries, t->entries, size) || read_copy(spare, &now) || !same_tables(&now, t))
		fail("io", "the partition table can't be read back");
	close(fd);
	free(now.entries);
	free(entries);
	free(header);
}

static uint8_t *entry(const struct table *t, uint32_t i)
{
	return t->entries + (size_t)i * t->size;
}

static int used(const uint8_t *entry)
{
	static const uint8_t none[16];

	return memcmp(entry, none, 16) != 0;
}

static uint32_t find_userdata(const struct table *t)
{
	uint32_t found = t->count;
	char name[37];

	for (uint32_t i = 0; i < t->count; i++) {
		entry_name(entry(t, i), name);
		if (!used(entry(t, i)) || strcmp(name, "userdata"))
			continue;
		if (found != t->count)
			fail("table", "userdata is there twice");
		found = i;
	}
	if (found == t->count)
		fail("table", "userdata is not there");
	return found;
}

static uint64_t up(uint64_t bytes)
{
	return (bytes + MIB - 1) / MIB * MIB;
}

// Works out where Linux goes. If there is one already, it is replaced where it is, and `start` has to be that place. If
// `start` is 0, the place is chosen: for a new Linux, `want` bytes at the end of Android's storage.
static struct layout make_layout(const struct table *t, uint64_t start, uint64_t want, uint64_t esp, uint64_t boot)
{
	struct layout l = {.userdata = find_userdata(t)};
	uint64_t userdata_last = le64(entry(t, l.userdata) + 40), first = UINT64_MAX, last = 0, end;
	int seen[PARTS] = {0};

	if (!esp || !boot || esp % MIB || boot % MIB || esp > 1024 * MIB || boot > 16384 * MIB)
		fail("usage", "sizes");
	for (uint32_t i = 0; i < t->count; i++) {
		char name[37];
		int known = 0;

		if (!used(entry(t, i)) || le64(entry(t, i) + 32) <= userdata_last)
			continue;
		entry_name(entry(t, i), name);
		for (int p = 0; p < PARTS; p++)
			known |= !strcmp(name, part_names[p]) && !seen[p]++;
		if (!known)
			fail("unknown", "%s", name);
		if (le64(entry(t, i) + 32) < first)
			first = le64(entry(t, i) + 32);
		if (le64(entry(t, i) + 40) > last)
			last = le64(entry(t, i) + 40);
	}
	l.userdata_at = le64(entry(t, l.userdata) + 32) * disk.sector;
	l.replaces = last != 0;
	end = ((l.replaces ? last : userdata_last) + 1) * disk.sector;
	if (l.replaces) {
		uint64_t place = up(first * disk.sector);
		if (start && start != place)
			fail("layout", "Linux is somewhere else");
		start = place;
	} else if (!start) {
		if (want >= end || end - want <= l.userdata_at + MIB)
			fail("big", "more than there is");
		start = (end - want) / MIB * MIB;
	} else if (start % MIB || start <= l.userdata_at || start >= end) {
		fail("layout", "not in Android's storage");
	}
	if (end <= start || end - start <= esp + boot)
		fail("layout", "no room for Linux");
	l.at[ESP] = start;
	l.size[ESP] = esp;
	l.at[BOOT] = start + esp;
	l.size[BOOT] = boot;
	l.at[ROOT] = start + esp + boot;
	l.size[ROOT] = end - l.at[ROOT];
	return l;
}

static uint64_t android_end(const struct table *t, const struct layout *l)
{
	return l->replaces ? (le64(entry(t, l->userdata) + 40) + 1) * disk.sector : l->at[ESP];
}

// Android's storage

struct f2fs {
	char node[PATH_MAX];
	uint64_t blocks, section;
};

static struct f2fs read_f2fs(void)
{
	struct f2fs fs = {0};
	uint8_t sb[4096];
	char type[64];
	int fd;

#ifdef TEST
	(void)type;
	(void)data_mount;
	(void)data_dir;
	(void)kernel_name;
	(void)sectors_of;
	(void)only_slave;
	snprintf(fs.node, sizeof(fs.node), "%s/data", by_name);
#else
	data_mount(fs.node, type);
	if (strcmp(type, "f2fs"))
		fail("android", "its storage is not F2FS");
#endif
	fd = open_or_fail(fs.node, O_RDONLY);
	read_or_fail(fd, sb, sizeof(sb), 0);
	close(fd);
	fs.blocks = le64(sb + 1024 + 36);
	fs.section = 512 * (uint64_t)le32(sb + 1024 + 24);
	if (le32(sb + 1024) != F2FS_MAGIC || !fs.blocks || !fs.section)
		fail("android", "its storage has an unknown description");
	return fs;
}

// Android's storage has to end before Linux starts. When Android starts before the table was changed, it grows its
// storage back to the whole partition, over anything that was written there.
static void check_android(const struct layout *l)
{
	struct f2fs fs;

	if (l->replaces)
		return;
	fs = read_f2fs();
	if (fs.blocks > (l->at[ESP] - l->userdata_at) / 4096)
		fail("android", "its storage is still in the way");
}

#ifdef TEST
// The tests of the other steps have no real F2FS. This only changes the size in its description.
static void shrink(const struct layout *l, int test)
{
	struct f2fs fs = read_f2fs();
	uint64_t room = (l->at[ESP] - l->userdata_at) / 4096;
	int fd = open_or_fail(fs.node, O_RDWR);
	uint8_t size[8];

	(void)test;
	if (l->replaces)
		fail("layout", "there is a Linux to replace");
	put_le(size, room / fs.section * fs.section, 8);
	if (fs.blocks > room)
		write_at(fd, size, 8, 1024 + 36);
	close(fd);
	put("changed", "%d", fs.blocks > room);
}
#else
static int write_text(const char *path, const char *text)
{
	int fd = open(path, O_WRONLY | O_CLOEXEC), ok = fd >= 0 && write(fd, text, strlen(text)) > 0;

	if (fd >= 0)
		close(fd);
	return ok;
}

// F2FS tells the disk to forget blocks some time after it stopped using them. It must not do so any more for the part it
// gave up once Linux is there, so this waits until there is nothing left to forget. After the shrinking, nothing new for
// that part can come up. Normally F2FS takes minutes for this, so it is told to hurry meanwhile.
static void finish_discards(const char *name)
{
	static const char *hurry[][2] = {{"max_discard_request", "256"}, {"min_discard_issue_time", "1"},
		{"mid_discard_issue_time", "10"}, {"max_discard_issue_time", "100"}, {"gc_urgent_sleep_time", "60000"}};
	enum { SETTINGS = sizeof(hurry) / sizeof(*hurry), SECONDS = 120 };
	char path[PATH_MAX], before[SETTINGS][64], text[64];
	int left = 0, first = -1;

	for (int i = 0; i < SETTINGS; i++) {
		snprintf(path, sizeof(path), "/sys/fs/f2fs/%s/%s", name, hurry[i][0]);
		if (read_text(path, before[i], sizeof(*before)) || !write_text(path, hurry[i][1]))
			*before[i] = 0;
	}
	// This wakes it up, and has it go on while Android is busy. It is also meant to clean up all of Android's storage, which
	// would leave ever more to forget. The last setting above has that take a break after its first step.
	snprintf(path, sizeof(path), "/sys/fs/f2fs/%s/gc_urgent", name);
	write_text(path, "1");
	snprintf(path, sizeof(path), "/sys/fs/f2fs/%s/pending_discard", name);
	for (int tries = 0; tries < SECONDS * 200; tries++) {
		if (read_text(path, text, sizeof(text))) {
			left = -1;
			break;
		}
		left = atoi(text);
		if (first < 0)
			first = left;
		if (!left)
			break;
		usleep(5000);
	}
	snprintf(path, sizeof(path), "/sys/fs/f2fs/%s/gc_urgent", name);
	write_text(path, "0");
	for (int i = 0; i < SETTINGS; i++) {
		snprintf(path, sizeof(path), "/sys/fs/f2fs/%s/%s", name, hurry[i][0]);
		if (*before[i])
			write_text(path, before[i]);
	}
	if (left)
		fail("discard", "%d of %d left", left, first);
	put("discards", "%d", first);
}

static pid_t paused[4096];
static int paused_count;

static void resume_others(void)
{
	while (paused_count)
		kill(paused[--paused_count], SIGCONT);
}

// Whether a process is an app, or has a file open for writing in Android's storage.
static int writes_data(const char *pid, dev_t data)
{
	char path[PATH_MAX], text[256], *flags;
	struct dirent *entry;
	ssize_t size;
	struct stat st;
	DIR *files;
	int fd, found = 0;

	snprintf(path, sizeof(path), "/proc/%s", pid);
	if (!stat(path, &st) && st.st_uid % 100000 >= 10000)
		return 1;
	snprintf(path, sizeof(path), "/proc/%s/fd", pid);
	files = opendir(path);
	while (files && !found && (entry = readdir(files))) {
		snprintf(path, sizeof(path), "/proc/%s/fd/%s", pid, entry->d_name);
		if (*entry->d_name == '.' || stat(path, &st) || st.st_dev != data)
			continue;
		snprintf(path, sizeof(path), "/proc/%s/fdinfo/%s", pid, entry->d_name);
		fd = open(path, O_RDONLY | O_CLOEXEC);
		size = fd < 0 ? 0 : read(fd, text, sizeof(text) - 1);
		text[size > 0 ? size : 0] = 0;
		if (fd >= 0)
			close(fd);
		found = (flags = strstr(text, "flags:")) && (strtoul(flags + 6, NULL, 8) & O_ACCMODE) != O_RDONLY;
	}
	if (files)
		closedir(files);
	return found;
}

// Keeps everything that writes to Android's storage from running until the restart, or until this ends.
static void pause_others(int data)
{
	pid_t mine[32];
	int depth = 0;
	struct dirent *entry;
	struct stat st;
	DIR *all;

	if (fstat(data, &st))
		fail("io", "%s", strerror(errno));
	// Not this one, nor those that wait for it.
	for (pid_t pid = getpid(); pid > 1 && depth < 32;) {
		char path[64], text[1024], *end;

		mine[depth++] = pid;
		snprintf(path, sizeof(path), "/proc/%d/stat", pid);
		if (read_text(path, text, sizeof(text)) || !(end = strrchr(text, ')')))
			break;
		pid = atoi(end + 4);
	}
	atexit(resume_others);
	all = opendir("/proc");
	while (all && (entry = readdir(all)) && paused_count < 4096) {
		pid_t pid = atoi(entry->d_name);
		int skip = pid <= 1;

		for (int i = 0; i < depth; i++)
			skip |= pid == mine[i];
		if (!skip && writes_data(entry->d_name, st.st_dev) && !kill(pid, SIGSTOP))
			paused[paused_count++] = pid;
	}
	if (all)
		closedir(all);
}

// Restarts the handheld without giving F2FS a chance to write anything more. The tests only stop the F2FS that way.
static void restart(int data, int test)
{
	uint32_t without_sync = 2;

	if (test ? ioctl(data, F2FS_IOC_SHUTDOWN, &without_sync) : reboot(RB_AUTOBOOT))
		fail("restart", "%s", strerror(errno));
	put("restart", "1");
}

// Ends with a restart if it changed something. Doing it again after that finds nothing to do.
static void shrink(const struct layout *l, int test)
{
	struct f2fs fs = read_f2fs();
	uint64_t room = (l->at[ESP] - l->userdata_at) / 4096, before = fs.blocks;
	// The kernel wants a size in whole sections, but then takes away only the whole sections between that and the size
	// now. What the size has over a whole section stays.
	uint64_t rest = before % fs.section, target = (room - rest) / fs.section * fs.section;
	char name[NAME_MAX + 1], below[NAME_MAX + 1], userdata[NAME_MAX + 1], path[PATH_MAX];
	struct f2fs_state state;
	struct statvfs space;
	int data, raw, error = 0;

	if (l->replaces)
		fail("layout", "there is a Linux to replace");
	if (room <= rest + fs.section)
		fail("layout", "nothing would be left of Android");
	snprintf(path, sizeof(path), "%s/userdata", by_name);
	if (kernel_name(fs.node, name) || kernel_name(path, userdata) || sectors_of(name) != sectors_of(userdata) ||
	    (strcmp(name, userdata) && (only_slave(name, below) || strcmp(below, userdata))))
		fail("android", "its storage is laid out in an unknown way");
	data = open_or_fail(data_dir, O_RDONLY | O_DIRECTORY);
	raw = open_or_fail(fs.node, O_RDWR | O_DIRECT);
	if (before > room) {
		// The kernel refuses too if it doesn't fit. This keeps some room for Android to go on working.
		if (fstatvfs(data, &space))
			fail("io", "%s", strerror(errno));
		uint64_t needs = (before - rest - target) * 4096 + 1024 * MIB, unused = (uint64_t)space.f_bfree * space.f_frsize;
		if (needs > unused)
			fail("full", "bytes missing: %" PRIu64, needs - unused);
		pause_others(data);
		syncfs(data);
		// Busy only means that Android is cleaning up there right now.
		for (int tries = 0; tries < 60; tries++) {
			error = ioctl(data, F2FS_IOC_RESIZE_FS, &target) ? errno : 0;
			if (error != EAGAIN && error != EINTR)
				break;
			sleep(1);
		}
		// Every moment counts from here to the restart.
		if (!error && !f2fs_look(raw, &state, 1)) {
			put("gone", "%d", state.gone);
			put("changed", "1");
			restart(data, test);
			return;
		}
		fs = read_f2fs();
		if (error || fs.blocks != target + rest || fs.blocks > room)
			fail(error == ENOSPC ? "full" : error == EUCLEAN ? "check" : "shrink", "%s", strerror(error));
	}
	syncfs(data);
	if (f2fs_look(raw, &state, 1))
		fail("shrink", "its journal can't be read");
	if (state.gone) {
		// This ended too early before.
		put("changed", "1");
		restart(data, test);
		return;
	}
	// If F2FS asks for a check, it sends no more discards until Android starts again. Then it has none left for this part.
	if (!state.need_fsck)
		finish_discards(name);
	put("changed", "0");
}
#endif

// Linux's partitions

// Makes sure that nothing uses the Linux that is about to be replaced.
static void check_unused(const struct table *t, const struct layout *l)
{
#ifndef TEST
	for (uint32_t i = 0; l->replaces && i < t->count; i++) {
		char node[PATH_MAX + 16];
		int fd;

		if (!used(entry(t, i)) || le64(entry(t, i) + 32) * disk.sector < l->at[ESP])
			continue;
		snprintf(node, sizeof(node), "%s%s%u", disk.node,
			 disk.node[strlen(disk.node) - 1] >= '0' && disk.node[strlen(disk.node) - 1] <= '9' ? "p" : "", i + 1);
		fd = open(node, O_RDONLY | O_EXCL | O_CLOEXEC);
		if (fd < 0 && errno == EBUSY)
			fail("mounted", "%s", node);
		if (fd >= 0)
			close(fd);
	}
#else
	(void)t;
	(void)l;
#endif
}

// Where a piece of a partition is on the disk.
static uint64_t place(const struct layout *l, const char *name, uint64_t offset, uint64_t size)
{
	for (int p = 0; p < PARTS; p++)
		if (!strcmp(name, part_names[p])) {
			if (!size || size % disk.sector || offset % disk.sector || offset > l->size[p] || size > l->size[p] - offset)
				break;
			return l->at[p] + offset;
		}
	fail("range", "%s %" PRIu64 " %" PRIu64, name, offset, size);
}

static void check_piece(uint64_t at, uint64_t size, const char *want)
{
	int fd = open_again(disk.node, disk.fd);
	char hex[65];

	hash(fd, at, size, hex);
	close(fd);
	if (strcmp(hex, want))
		fail("differs", "%s", hex);
}

static void write_piece(uint64_t at, uint64_t size, const char *want, const char *path)
{
	int fd = open_or_fail(path, O_RDONLY);
	uint8_t *data = buffer(CHUNK);
	struct stat st;
	char hex[65];

	if (fstat(fd, &st) || (uint64_t)st.st_size != size)
		fail("piece", "its size is wrong");
	hash(fd, 0, size, hex);
	if (strcmp(hex, want))
		fail("piece", "its checksum is wrong");
	for (uint64_t done = 0; done < size; done += CHUNK) {
		size_t part = size - done < CHUNK ? size - done : CHUNK;
		read_or_fail(fd, data, part, done);
		write_at(disk.fd, data, part, at + done);
	}
	free(data);
	close(fd);
	flush(disk.fd);
	check_piece(at, size, want);
}

static void write_zeros(uint64_t at, uint64_t size)
{
	uint64_t range[2] = {at, size};
	uint8_t *data = buffer(CHUNK), *none = buffer(CHUNK);
	int fd;

	if (ioctl(disk.fd, BLKZEROOUT, range))
		for (uint64_t done = 0; done < size; done += CHUNK)
			write_at(disk.fd, none, size - done < CHUNK ? size - done : CHUNK, at + done);
	flush(disk.fd);
	fd = open_again(disk.node, disk.fd);
	for (uint64_t done = 0; done < size; done += CHUNK) {
		size_t part = size - done < CHUNK ? size - done : CHUNK;
		read_or_fail(fd, data, part, at + done);
		if (memcmp(data, none, part))
			fail("differs", "not zero");
	}
	close(fd);
	free(data);
	free(none);
}

// Whether the table already says what the layout does.
static int committed(const struct table *t, const struct layout *l)
{
	int right = 0;

	for (uint32_t i = 0; i < t->count; i++) {
		char name[37];

		if (!used(entry(t, i)) || le64(entry(t, i) + 32) * disk.sector < l->at[ESP])
			continue;
		entry_name(entry(t, i), name);
		for (int p = 0; p < PARTS; p++)
			right += !strcmp(name, part_names[p]) && !memcmp(entry(t, i), part_types[p], 16) &&
				 le64(entry(t, i) + 32) * disk.sector == l->at[p] &&
				 (le64(entry(t, i) + 40) + 1) * disk.sector == l->at[p] + l->size[p];
	}
	return right == PARTS;
}

static void commit(struct table *t, const struct layout *l)
{
	uint8_t *userdata = entry(t, l->userdata);
	uint32_t slot = l->userdata;

	if (committed(t, l)) {
		put("changed", "0");
		return;
	}
	for (uint32_t i = 0; i < t->count; i++)
		if (used(entry(t, i)) && le64(entry(t, i) + 32) > le64(userdata + 40))
			memset(entry(t, i), 0, t->size);
	// Exactly as big as its F2FS. If resize.f2fs finds more room, it lays the F2FS out anew for that size, and as it can't
	// do so for one that was shrunk in use, it destroys it.
	if (!l->replaces)
		put_le(userdata + 40, (l->userdata_at + read_f2fs().blocks * 4096) / disk.sector - 1, 8);
	for (int p = 0; p < PARTS; p++) {
		uint32_t tries = 0;
		uint8_t *new;

		// The slots after userdata's if they are free, and otherwise any.
		do
			slot = (slot + 1) % t->count;
		while (used(entry(t, slot)) && ++tries < t->count);
		if (tries == t->count)
			fail("table", "it is full");
		new = entry(t, slot);
		memset(new, 0, t->size);
		memcpy(new, part_types[p], 16);
		if (getrandom(new + 16, 16, 0) != 16)
			fail("io", "no random numbers");
		// Marks it as a random UUID.
		new[16 + 7] = (new[16 + 7] & 0x0f) | 0x40;
		new[16 + 8] = (new[16 + 8] & 0x3f) | 0x80;
		put_le(new + 32, l->at[p] / disk.sector, 8);
		put_le(new + 40, (l->at[p] + l->size[p]) / disk.sector - 1, 8);
		for (int c = 0; part_names[p][c]; c++)
			new[56 + 2 * c] = part_names[p][c];
	}
	// One after the other, so that one copy is good at any time. The handheld goes by the main one while that is good.
	write_copy(1, t);
	write_copy(0, t);
	put("changed", "1");
}

// Makes the copies the same again after the power was cut while they were written, or after other damage.
static void repair(void)
{
	static struct table main_copy, spare;
	int main_bad = read_copy(0, &main_copy), spare_bad = read_copy(1, &spare);

	if (main_bad && spare_bad)
		fail("table", "both copies are damaged");
	if (!main_bad && !spare_bad && same_tables(&main_copy, &spare)) {
		put("changed", "0");
		return;
	}
	if (main_bad)
		write_copy(0, &spare);
	else
		write_copy(1, &main_copy);
	put("changed", "1");
}

// OpenABL, the boot menu

static int open_partition(const char *name, int flags, char node[PATH_MAX], uint64_t *size)
{
	off_t end;
	int fd;

	snprintf(node, PATH_MAX, "%s/%s", by_name, name);
	fd = open_or_fail(node, flags);
	end = lseek(fd, 0, SEEK_END);
	if (end <= 0)
		fail("io", "%s: %s", node, strerror(errno));
	*size = end;
	return fd;
}

static void write_menu(const char *path, const char *want, const char *slot)
{
	int fd = open_or_fail(path, O_RDONLY), changed = 0;
	uint8_t *image, *now;
	struct stat st;
	char hex[65];
	size_t size, padded;

	if (strcmp(slot, "a") && strcmp(slot, "b"))
		fail("usage", "slot");
	if (fstat(fd, &st) || st.st_size < 4096 || st.st_size > (off_t)(64 * MIB))
		fail("file", "its size is wrong");
	size = st.st_size;
	hash(fd, 0, size, hex);
	padded = (size + 4095) / 4096 * 4096;
	image = buffer(padded);
	now = buffer(padded);
	read_or_fail(fd, image, size, 0);
	close(fd);
	if (strcmp(hex, want) || memcmp(image, "\177ELF", 4) || !memmem(image, size, "OABLIMG1", 8))
		fail("file", "it is not the boot menu");

	// First the copy that isn't in use. The other one only once that one is whole.
	for (int pass = 0; pass < 2; pass++) {
		char name[] = "abl_x", node[PATH_MAX];
		uint64_t room;
		int again;

		name[4] = (*slot == 'a') ^ pass ? 'b' : 'a';
		fd = open_partition(name, O_RDWR, node, &room);
		if (room < padded)
			fail("file", "it doesn't fit");
		read_or_fail(fd, now, size, 0);
		if (memcmp(now, image, size)) {
			write_at(fd, image, padded, 0);
			flush(fd);
			again = open_again(node, fd);
			read_or_fail(again, now, padded, 0);
			close(again);
			if (memcmp(now, image, size))
				fail("differs", "%s", name);
			changed = 1;
		}
		close(fd);
	}
	free(image);
	free(now);
	put("changed", "%d", changed);
}

// OpenABL keeps its settings in the last 4 KiB of misc: the mark, a version, the size, a checksum of the rest, and then
// records of a name with its length and a value with its length.
enum { STORE = 4096, STORE_CRC = 12, STORE_RECORDS = 16 };
static const uint8_t store_start[] = {'O', 'A', 'B', 'L', 'V', 'A', 'R', 'S', 1, 0, 0, 16};

static size_t add_setting(uint8_t *store, size_t at, const void *name, uint8_t name_size, const void *value, uint16_t size)
{
	if (at + 1 + name_size + 2 + size >= STORE)
		fail("settings", "they are full");
	store[at++] = name_size;
	memcpy(store + at, name, name_size);
	put_le(store + at + name_size, size, 2);
	memcpy(store + at + name_size + 2, value, size);
	return at + name_size + 2 + size;
}

static void write_settings(const char *model)
{
	static const uint8_t android = 1;
	uint8_t *old = buffer(STORE), *new = buffer(STORE);
	size_t at = STORE_RECORDS, to = STORE_RECORDS;
	int has_model = 0, sound, fd, again;
	char node[PATH_MAX];
	uint64_t size;

	if (!*model || strlen(model) > 128)
		fail("usage", "model");
	fd = open_partition("misc", O_RDWR, node, &size);
	if (size < 2 * STORE)
		fail("settings", "misc is too small");
	read_or_fail(fd, old, STORE, size - STORE);
	sound = !memcmp(old, store_start, sizeof(store_start)) &&
		le32(old + STORE_CRC) == crc32(old + STORE_RECORDS, STORE - STORE_RECORDS);
	// Keeps what someone has set, but for the mode.
	while (sound && at < STORE && old[at]) {
		uint8_t *name = old + at + 1, *value = name + old[at] + 2;
		size_t length;

		sound = value <= old + STORE && value + (length = value[-2] | value[-1] << 8) <= old + STORE;
		if (!sound)
			break;
		if (old[at] == 11 && !memcmp(name, "DeviceModel", 11))
			has_model = length > 0;
		if (old[at] != 8 || memcmp(name, "BootMode", 8))
			to = add_setting(new, to, name, old[at], value, length);
		at = value + length - old;
	}
	if (!sound) {
		memset(new, 0, STORE);
		to = STORE_RECORDS;
		has_model = 0;
	}
	if (!has_model)
		to = add_setting(new, to, "DeviceModel", 11, model, strlen(model));
	add_setting(new, to, "BootMode", 8, &android, 1);
	memcpy(new, store_start, sizeof(store_start));
	put_le(new + STORE_CRC, crc32(new + STORE_RECORDS, STORE - STORE_RECORDS), 4);
	write_at(fd, new, STORE, size - STORE);
	flush(fd);
	again = open_again(node, fd);
	read_or_fail(again, old, STORE, size - STORE);
	if (memcmp(old, new, STORE))
		fail("differs", "misc");
	close(again);
	close(fd);
	free(old);
	free(new);
}

// Copies something the installer changes into a file, which has to exist, so that it belongs to the app.
static void save(const char *what, const char *path)
{
	int out, in = disk.fd;
	uint64_t at = 0, size;
	uint8_t *data = buffer(CHUNK);
	char node[PATH_MAX];

	if (!strcmp(what, "abl_a") || !strcmp(what, "abl_b")) {
		in = open_partition(what, O_RDONLY, node, &size);
	} else if (!strcmp(what, "settings")) {
		in = open_partition("misc", O_RDONLY, node, &size);
		at = size - STORE;
		size = STORE;
	} else if (!strcmp(what, "table") || !strcmp(what, "spare-table")) {
		struct table t;

		load_table(&t);
		size = (2 + entry_sectors(&t)) * disk.sector;
		if (*what == 's') {
			size -= disk.sector;
			at = disk.sectors * disk.sector - size;
		}
	} else {
		fail("usage", "%s", what);
	}
	out = open_or_fail(path, O_WRONLY | O_TRUNC);
	for (uint64_t done = 0; done < size; done += CHUNK) {
		size_t part = size - done < CHUNK ? size - done : CHUNK;
		read_or_fail(in, data, part, at + done);
		write_at(out, data, part, done);
	}
	flush(out);
	close(out);
	free(data);
}

static void usage(void)
{
	fail("usage", "%s",
	     "plan SIZE ESP BOOT ROOT; shrink LAYOUT; write LAYOUT PART OFFSET SIZE SHA256 FILE; zero LAYOUT PART OFFSET SIZE; "
	     "verify LAYOUT PART OFFSET SIZE SHA256; commit LAYOUT; repair; bootmenu FILE SHA256 SLOT; settings MODEL; "
	     "save WHAT FILE. LAYOUT is START ESP BOOT, all in bytes");
}

// The root service on some handhelds cuts off commands after 255 characters. So the app gives a file with the step and its
// details, a line each and "end" after them, to show that nothing is missing.
static int read_step(const char *path, char **words, int most)
{
	static char text[4096];
	int fd = open_or_fail(path, O_RDONLY), count = 0;
	ssize_t size = read(fd, text, sizeof(text) - 1);

	close(fd);
	if (size < 5 || strcmp(text + size - 5, "\nend\n"))
		fail("usage", "the step is incomplete");
	text[size - 4] = 0;
	for (char *word = text, *end; (end = strchr(word, '\n')); word = end + 1) {
		*end = 0;
		if (count == most)
			fail("usage", "too many details");
		words[count++] = word;
	}
	return count;
}

int main(int argc, char **argv)
{
	char *words[16];
	const char *step;
	struct table t;
	struct layout l;

	umask(077);
	if (argc == 2 && *argv[1] == '@') {
		argc = 1 + read_step(argv[1] + 1, words + 1, 15);
		argv = words;
	}
	step = argc > 1 ? argv[1] : "";
	argc -= 2;
	argv += 2;
	if (!strcmp(step, "save") && argc == 2) {
		open_disk(O_RDONLY);
		save(argv[0], argv[1]);
	} else if (!strcmp(step, "repair") && !argc) {
		open_disk(O_RDWR);
		repair();
	} else if (!strcmp(step, "bootmenu") && argc == 3) {
		open_disk(O_RDONLY);
		write_menu(argv[0], argv[1], argv[2]);
	} else if (!strcmp(step, "settings") && argc == 1) {
		open_disk(O_RDONLY);
		write_settings(argv[0]);
	} else if (!strcmp(step, "plan") && argc == 4) {
		uint64_t root = number(argv[3]);

		open_disk(O_RDONLY);
		load_table(&t);
		l = make_layout(&t, 0, number(argv[0]), number(argv[1]), number(argv[2]));
		// An earlier try may have shrunk Android's storage already. It can't grow again, so Linux gets all that is free.
		if (!l.replaces) {
			uint64_t free_at = up(l.userdata_at + read_f2fs().blocks * 4096);
			// The place was rounded down, so asking for just that much comes out a little before it.
			if (free_at <= l.at[ESP] + MIB)
				l = make_layout(&t, free_at, 0, number(argv[1]), number(argv[2]));
		}
		if (l.size[ROOT] < root)
			fail(l.replaces ? "layout" : "small", "bytes missing: %" PRIu64, root - l.size[ROOT]);
		put("mode", "%s", l.replaces ? "replace" : "new");
		put("start", "%" PRIu64, l.at[ESP]);
		put("linux", "%" PRIu64, l.at[ROOT] + l.size[ROOT] - l.at[ESP]);
		put("android", "%" PRIu64, android_end(&t, &l) - l.userdata_at);
	} else if (argc >= 3) {
		uint64_t start = number(argv[0]);

		open_disk(strcmp(step, "verify") ? O_RDWR : O_RDONLY);
		load_table(&t);
		if (!start)
			usage();
		l = make_layout(&t, start, 0, number(argv[1]), number(argv[2]));
		if (!strcmp(step, "shrink") && (argc == 3 || (argc == 4 && !strcmp(argv[3], "test")))) {
			shrink(&l, argc == 4);
		} else if (!strcmp(step, "commit") && argc == 3) {
			check_android(&l);
			check_unused(&t, &l);
			commit(&t, &l);
		} else if (!strcmp(step, "write") && argc == 8) {
			uint64_t size = number(argv[5]), at = place(&l, argv[3], number(argv[4]), size);
			check_android(&l);
			check_unused(&t, &l);
			write_piece(at, size, argv[6], argv[7]);
		} else if (!strcmp(step, "zero") && argc == 6) {
			uint64_t size = number(argv[5]), at = place(&l, argv[3], number(argv[4]), size);
			check_android(&l);
			check_unused(&t, &l);
			write_zeros(at, size);
		} else if (!strcmp(step, "verify") && argc == 7) {
			uint64_t size = number(argv[5]);
			check_piece(place(&l, argv[3], number(argv[4]), size), size, argv[6]);
		} else {
			usage();
		}
	} else {
		usage();
	}
	put("ok", "1");
	puts("end=1");
	return 0;
}
