package io.github.bigturbotm.installer;

/** Why the install stopped: a short code that the app has words for, and details for whoever looks into it. */
final class Problem extends Exception {
    private static final long serialVersionUID = 1;

    final String code;

    Problem(String code, String detail) {
        super(detail);
        this.code = code;
    }

    /** What the person can do about it, or null if there is nothing but to try again. */
    String words() {
        switch (code) {
            case "stopped":
            case "discard": return null;
            case "network": return "Check the connection.";
            case "image": return "Get the newest version of this app.";
            case "space": return "Free up 1 GB in Android.";
            case "full":
            case "small": return "Free up space in Android.";
            case "mounted":
            case "root": return "Restart Android.";
            case "busy": return "Wait a few minutes.";
            case "check":
            case "restart": return "Restart Android, then open this app again.";
            default: return "Open Debug to see why.";
        }
    }
}
