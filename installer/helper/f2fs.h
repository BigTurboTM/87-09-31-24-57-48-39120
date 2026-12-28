// Repairs what a bug in Linux leaves in an F2FS that was shrunk while in use (seen in 5.15.119 and in 6.17, fixed later).
//
// The latest changes of the segment table are kept in a short list, the journal, at the end of a checkpoint. If a shrink
// finds nothing else to save, it forgets to clear that list, which may still name segments that are gone. An F2FS like
// that can't be mounted. While it stays mounted, the kernel stumbles over them once the list is full: it either asks for
// a check at the next start or crashes. So they are removed on the disk, and the handheld restarts at once, before the
// kernel writes its own list again.

#define F2FS_JOURNAL 507
#define F2FS_JOURNAL_MAX 6
#define F2FS_NEED_FSCK 0x10

struct f2fs_state {
	int gone;      // how many segments that don't exist the journal names, or named before they were removed
	int need_fsck; // whether the flag is set
};

// One of the two checkpoints. Returns its version, or 0 if it isn't complete.
static uint64_t f2fs_checkpoint(int fd, uint64_t at, uint8_t *cp)
{
	_Alignas(4096) uint8_t end[4096];
	uint32_t blocks;

	if (read_at(fd, cp, 4096, at * 4096))
		return 0;
	blocks = le32(cp + 136);
	if (blocks < 2 || blocks > 512 || read_at(fd, end, 4096, (at + blocks - 1) * 4096))
		return 0;
	return le64(cp) == le64(end) ? le64(cp) : 0;
}

// The F2FS may be in use, so this is only right for what was there before the last sync. Returns -1 if it can't tell. With
// `repair`, it also removes the segments that don't exist, in the one block that names them.
static int f2fs_look(int fd, struct f2fs_state *state, int repair)
{
	for (int tries = 0; tries < 20; tries++) {
		_Alignas(4096) uint8_t sb[4096], cp[2][4096], again[4096], sum[4096];
		uint8_t *journal = sum;
		uint64_t version[2], at, block;
		uint32_t flags, segments, entries, kept = 0;
		int newest;

		if (read_at(fd, sb, sizeof(sb), 0))
			return -1;
		at = le32(sb + 1024 + 76);
		segments = le32(sb + 1024 + 68);
		for (int i = 0; i < 2; i++)
			version[i] = f2fs_checkpoint(fd, at + i * 512, cp[i]);
		if (!version[0] && !version[1])
			continue;
		newest = version[1] > version[0];
		at += newest * 512;
		flags = le32(cp[newest] + 132);
		// Where the summary of the segment for cold data is, which the journal is in.
		if (flags & 4) {
			block = at + le32(cp[newest] + 140);
			journal += F2FS_JOURNAL;
		} else {
			block = at + le32(cp[newest] + 136) - (flags & 1 ? 7 : 4) + 2;
			journal += 4096 - F2FS_JOURNAL - 5;
		}
		if (read_at(fd, sum, sizeof(sum), block * 4096))
			return -1;
		if (f2fs_checkpoint(fd, at, again) != version[newest])
			continue;
		entries = journal[0] | journal[1] << 8;
		if (entries > F2FS_JOURNAL_MAX)
			return -1;
		state->gone = 0;
		state->need_fsck = !!(flags & F2FS_NEED_FSCK);
		for (uint32_t i = 0; i < entries; i++) {
			uint8_t *entry = journal + 2 + i * 78;

			if (le32(entry) >= segments)
				state->gone++;
			else
				memmove(journal + 2 + kept++ * 78, entry, 78);
		}
		if (!state->gone || !repair)
			return 0;
		journal[0] = kept;
		return pwrite(fd, sum, sizeof(sum), block * 4096) == sizeof(sum) && !fsync(fd) ? 0 : -1;
	}
	return -1;
}
