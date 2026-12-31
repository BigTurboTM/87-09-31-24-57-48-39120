package io.github.bigturbotm.installer;

/** Why the install stopped: a short code that the app has words for, and details for whoever looks into it. */
final class Problem extends Exception {
    private static final long serialVersionUID = 1;

    final String code;

    Problem(String code, String detail) {
        super(detail);
        this.code = code;
    }

    /** Whether the person stopped it, so that nothing failed. */
    boolean asked() {
        return code.equals("stopped");
    }

    /** One plain sentence: what the person can do about it, or else what is wrong. Null if they stopped it. */
    String words() {
        switch (code) {
            case "stopped": return null;
            case "network": return "Check the connection.";
            case "image": return "Get the newest version of this app.";
            case "space": return "Free up 1 GB in Android.";
            case "full":
            case "small": return "Free up " + Report.more(missing()) + " in Android.";
            case "mounted":
            case "root": return "Restart Android.";
            case "busy":
            case "discard": return "Wait a few minutes.";
            case "check":
            case "restart": return "Restart Android, then open this app again.";
            case "unknown": return Report.OTHER_SYSTEM;
            case "handheld": return Report.UNSUPPORTED;
            case "android": return Report.STORAGE;
            case "shrink": return Report.NO_ROOM;
            case "table": return Report.TABLE;
            case "layout":
            case "big": return "The storage isn't divided as expected.";
            case "io": return "The storage can't be read or written.";
            case "differs": return "The storage didn't keep what was written.";
            case "piece": return "The download is damaged.";
            case "lost": return "The app's files keep disappearing.";
            case "state": return "The app can't save how far it is.";
            case "backup": return "The old boot menu can't be saved in Downloads.";
            case "file":
            case "settings": return "The boot menu can't be installed.";
            default: return "Something in this app went wrong.";
        }
    }

    /** How many bytes are missing, which some steps give as the details, or 0. */
    private long missing() {
        try {
            return Long.parseLong(getMessage().substring(getMessage().lastIndexOf(' ') + 1));
        } catch (NumberFormatException e) {
            return 0;
        }
    }
}
