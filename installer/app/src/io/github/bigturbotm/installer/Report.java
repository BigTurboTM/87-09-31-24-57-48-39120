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
        /** One plain sentence for the person if this is bad, or null. */
        final String advice;

        Row(State state, String title, String text, String advice) {
            this.state = state;
            this.title = title;
            this.text = text;
            this.advice = advice;
        }
    }

    private static final long GB = 1000L * 1000 * 1000;
    /** What Android keeps on top of what it uses now, and the least that Linux needs. */
    static final long ANDROID_SPARE = 16 * GB, LINUX_LEAST = 32 * GB;

    /** What is said here and by an install that stops for the same reason. */
    static final String UNSUPPORTED = "This device isn't supported yet.", OTHER_SYSTEM = "Remove the other installed system first.",
        TABLE = "The partition table can't be used.", STORAGE = "Android's storage has a format that this app can't change.",
        NO_ROOM = "Android can't make room.";
    /** For anything that this firmware keeps from the app. */
    static final String FIRMWARE = "This firmware doesn't let the app install.";
    private static final String UNREADABLE = "The storage can't be read.";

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
        add(handheld != null ? State.GOOD : State.BAD, "Device",
            handheld != null ? handheld.name : model + ", " + chip + ", unknown", UNSUPPORTED);

        boolean root = is("uid", "0");
        add(root ? State.GOOD : State.BAD, "Root", root ? "Available" : "Not available", FIRMWARE);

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

    /** What to tell the person if this isn't ready, or null if it is. */
    String advice() {
        // The first one, as the others may only follow from it.
        for (Row row : rows) if (row.state == State.BAD) return row.advice;
        return null;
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

    /** What Linux gets. */
    long most() {
        return replaces() ? number("after_size") : shrunk() ? unused() : number("data_size") - number("data_used") - ANDROID_SPARE;
    }

    private static boolean hasLinux(List<String> after) {
        return after.size() == Image.PARTITIONS.size() && after.containsAll(Image.PARTITIONS);
    }

    private void bootMenu() {
        String a = get("write_abl_a"), b = get("write_abl_b"), settings = get("write_misc");
        if (!a.equals("yes") || !b.equals("yes") || !settings.equals("yes")) {
            add(State.BAD, "Boot menu", "Can't be written: " + a + ", " + b + ", " + settings, FIRMWARE);
            return;
        }
        boolean there = is("abl_a", "OpenABL") && is("abl_b", "OpenABL");
        add(State.GOOD, "Boot menu", there ? "OpenABL" : "Can be installed");
    }

    private void table() {
        if (!is("table", "good")) add(State.BAD, "Partitions", get("table"), found.containsKey("table") ? TABLE : UNREADABLE);
        else if (!is("userdatas", "1")) add(State.BAD, "Partitions", "Android storage not found", TABLE);
        else if (!is("write_disk", "yes")) add(State.BAD, "Partitions", "Can't be written: " + get("write_disk"), FIRMWARE);
        else if (number("free_slots") + after().size() < 3) add(State.BAD, "Partitions", "Full", "The partition table is full.");
        else add(State.GOOD, "Partitions", "Good");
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
            add(known ? State.GOOD : State.BAD, "Installed system", known ? "None" : "Unknown", UNREADABLE);
            return false;
        }
        if (hasLinux(after)) {
            add(State.NOTE, "Installed system", gb(number("after_size")) + ", gets erased");
            return true;
        }
        add(State.BAD, "Installed system", "Unknown partitions: " + String.join(", ", after), OTHER_SYSTEM);
        return false;
    }

    private void storage(boolean linux) {
        // Replacing a Linux leaves Android's storage alone.
        State bad = linux ? State.NOTE : State.BAD;
        String map = get("data_map");
        long section = number("f2fs_section"), blocks = number("f2fs_blocks");
        if (!is("data_type", "f2fs")) add(bad, "Android storage", "Is " + get("data_type") + ", not F2FS", STORAGE);
        else if (!map.equals("encrypted") && !map.equals("direct")) add(bad, "Android storage", "Unknown layout: " + map, STORAGE);
        else if (!is("f2fs_copies", "same") || section <= 0 || blocks <= 0)
            add(bad, "Android storage", "Damaged or unknown", STORAGE);
        else add(State.GOOD, "Android storage", Math.round((double) number("data_used") / GB) + " of " + gb(number("data_size")) + " used");
    }

    private void shrink(boolean linux) {
        boolean works = is("shrink", "yes");
        // Replacing a Linux doesn't need it.
        add(works ? State.GOOD : linux ? State.NOTE : State.BAD, "Shrinking",
            works ? "Supported" : "Refused: " + get("shrink"), NO_ROOM);
    }

    private void room(boolean linux) {
        long size = most();
        boolean enough = size >= LINUX_LEAST;
        add(enough ? State.GOOD : State.BAD, "Space",
            enough ? gb(size) : more(LINUX_LEAST - size) + " too little",
            // Android's space is no help to a system that is replaced in its place.
            linux ? "The space of the installed system is " + more(LINUX_LEAST - size) + " too small."
                : "Free up " + more(LINUX_LEAST - size) + " in Android.");
    }

    private void add(State state, String title, String text) {
        add(state, title, text, null);
    }

    private void add(State state, String title, String text, String advice) {
        rows.add(new Row(state, title, text, state == State.BAD ? advice : null));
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

    /** A size that is missing. Rounded up, as a little less would not do. */
    static String more(long bytes) {
        return Math.max(1, (bytes + GB - 1) / GB) + " GB";
    }

    static String gb(long bytes) {
        return Math.max(0, Math.round((double) bytes / GB)) + " GB";
    }
}
