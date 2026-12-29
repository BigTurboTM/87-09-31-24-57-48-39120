package io.github.bigturbotm.installer;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** What the helper found, and what it means for installing. No Android classes, so that it can be tested anywhere. */
final class Report {
    enum State { GOOD, NOTE, BAD }

    static final class Row {
        final State state;
        final String title, text;

        Row(State state, String title, String text) {
            this.state = state;
            this.title = title;
            this.text = text;
        }
    }

    private static final long GB = 1000L * 1000 * 1000;
    /** What Android keeps free, and the least that Linux needs. */
    static final long ANDROID_SPARE = 32 * GB, LINUX_LEAST = 32 * GB;

    final List<Row> rows = new ArrayList<>();
    final Map<String, String> found;
    /** What this is, or null. */
    final Handheld handheld;

    /** The helper's answer, or null if it is missing or was cut off. */
    static Map<String, String> parse(String answer) {
        Map<String, String> found = new HashMap<>();
        if (answer == null) return null;
        for (String pair : answer.trim().split("\\|")) {
            int equals = pair.indexOf('=');
            if (equals > 0) found.put(pair.substring(0, equals), pair.substring(equals + 1));
        }
        return "1".equals(found.get("end")) ? found : null;
    }

    Report(List<Handheld> known, String model, String chip, Map<String, String> found) {
        this.found = found;
        handheld = Handheld.find(known, model, chip);
        add(handheld != null ? State.GOOD : State.BAD, "Handheld",
            model + ", " + chip + (handheld != null ? "" : ". Known so far: " + Handheld.names(known) + "."));

        boolean root = is("uid", "0");
        add(root ? State.GOOD : State.BAD, "Admin access", root ? "Works without rooting" : "Not granted");

        bootMenu();
        table();
        boolean linux = linux();
        storage(linux);
        shrink(linux);
        room(linux);
    }

    boolean ready() {
        for (Row row : rows) if (row.state == State.BAD) return false;
        return true;
    }

    /** Whether there is a Linux that would be replaced. */
    boolean replaces() {
        return hasLinux(after());
    }

    /** Whether an earlier install had Android make room and then stopped. Linux gets just that then, as Android can't grow again. */
    boolean shrunk() {
        return !replaces() && unused() >= LINUX_LEAST;
    }

    /** What Android's partition has behind its storage. */
    private long unused() {
        long blocks = number("f2fs_blocks");
        return blocks > 0 ? number("userdata_size") - blocks * 4096 : 0;
    }

    /** The most that Linux can get. */
    long most() {
        return replaces() ? number("after_size") : shrunk() ? unused() : number("data_size") - number("data_used") - ANDROID_SPARE;
    }

    /** What Android keeps if Linux gets this much. */
    long androidKeeps(long linux) {
        return number("data_size") - (shrunk() ? 0 : linux);
    }

    private static boolean hasLinux(List<String> after) {
        return after.size() == Image.PARTITIONS.size() && after.containsAll(Image.PARTITIONS);
    }

    private void bootMenu() {
        String a = get("write_abl_a"), b = get("write_abl_b"), settings = get("write_misc");
        if (!a.equals("yes") || !b.equals("yes") || !settings.equals("yes")) {
            add(State.BAD, "Boot menu", "Can't be written: " + a + ", " + b + ", " + settings);
            return;
        }
        boolean there = is("abl_a", "OpenABL") && is("abl_b", "OpenABL");
        add(State.GOOD, "Boot menu", there ? "OpenABL is already installed" : "Can be installed or updated");
    }

    private void table() {
        if (!is("table", "good")) add(State.BAD, "Partition table", get("table"));
        else if (!is("userdatas", "1")) add(State.BAD, "Partition table", "Android's storage was not found in it");
        else if (!is("write_disk", "yes")) add(State.BAD, "Partition table", "Can't be written: " + get("write_disk"));
        else if (number("free_slots") + after().size() < 3) add(State.BAD, "Partition table", "Has no room for Linux");
        else add(State.GOOD, "Partition table", "Both copies are good, and it can be changed");
    }

    private List<String> after() {
        String names = found.getOrDefault("after_userdata", "");
        return names.isEmpty() ? new ArrayList<>() : Arrays.asList(names.split(","));
    }

    /** Whether there is a Linux to replace. Partitions we don't know are never taken for one. */
    private boolean linux() {
        List<String> after = after();
        if (after.isEmpty()) {
            boolean known = found.containsKey("after_userdata");
            add(known ? State.GOOD : State.BAD, "Linux on this handheld", known ? "None" : "Unknown");
            return false;
        }
        if (hasLinux(after)) {
            add(State.NOTE, "Linux on this handheld", "Found, " + gb(number("after_size")) + ". It would be erased and replaced.");
            return true;
        }
        add(State.BAD, "Linux on this handheld", "Unknown partitions: " + String.join(", ", after));
        return false;
    }

    private void storage(boolean linux) {
        // Replacing a Linux leaves Android's storage alone.
        State bad = linux ? State.NOTE : State.BAD;
        String map = get("data_map");
        long section = number("f2fs_section"), blocks = number("f2fs_blocks");
        if (!is("data_type", "f2fs")) add(bad, "Android's storage", "Is " + get("data_type") + ", not F2FS");
        else if (!map.equals("encrypted") && !map.equals("direct")) add(bad, "Android's storage", "Unknown layout: " + map);
        else if (!is("f2fs_copies", "same") || section <= 0 || blocks <= 0)
            add(bad, "Android's storage", "Its description is damaged or unknown");
        else add(State.GOOD, "Android's storage", "F2FS, " + gb(number("data_size")) + ", " + gb(number("data_used")) + " used");
    }

    private void shrink(boolean linux) {
        boolean works = is("shrink", "yes");
        // Replacing a Linux doesn't need it.
        add(works ? State.GOOD : linux ? State.NOTE : State.BAD, "Shrinking Android",
            works ? "Android can shrink and keep its data" : "Refused: " + get("shrink"));
    }

    private void room(boolean linux) {
        long size = most();
        boolean enough = size >= LINUX_LEAST;
        add(enough ? State.GOOD : State.BAD, "Space for Linux",
            linux ? gb(size) + ", the same as now"
                : shrunk() ? gb(size) + ", which Android has made free already" : enough ? "Up to " + gb(size) : "Free up " + gb(LINUX_LEAST - size) + " in Android first");
    }

    private void add(State state, String title, String text) {
        rows.add(new Row(state, title, text));
    }

    private boolean is(String key, String value) {
        return value.equals(found.get(key));
    }

    private String get(String key) {
        String value = found.get(key);
        return value == null || value.isEmpty() ? "no answer" : value;
    }

    private long number(String key) {
        try {
            return Long.parseLong(found.getOrDefault(key, "0"));
        } catch (NumberFormatException e) {
            return 0;
        }
    }

    static String gb(long bytes) {
        return Math.max(0, Math.round((double) bytes / GB)) + " GB";
    }
}
