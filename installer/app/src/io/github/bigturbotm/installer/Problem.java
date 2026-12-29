package io.github.bigturbotm.installer;

/** Why the install stopped: a short code that the app has words for, and details for whoever looks into it. */
final class Problem extends Exception {
    private static final long serialVersionUID = 1;

    final String code;

    Problem(String code, String detail) {
        super(detail);
        this.code = code;
    }

    /** What to tell the person. */
    String words() {
        switch (code) {
            case "stopped": return "Stopped. You can go on from here at any time.";
            case "network": return "The download doesn't get through. Check the connection and try again.";
            case "image": return "The download is made for another version of this app. Get the newest one.";
            case "space": return "The app needs 1 GB of free space in Android while it installs.";
            case "full": return "Android needs its space. Free some up, or choose less for Linux, and try again.";
            case "small": return "There is too little space for Linux.";
            case "big": return "There isn't that much space.";
            case "mounted": return "Something is using the Linux that would be replaced. Restart Android and try again.";
            case "unknown": return "There are partitions that this app doesn't know, so it leaves everything as it is.";
            case "root": return "The firmware stopped giving the app admin access. Restart Android and try again.";
            case "busy": return "An earlier step is still running. Try again in a few minutes.";
            case "check": return "Android has to check its storage first, which it does when it starts. Restart, then open this app again.";
            case "restart": return "The handheld didn't restart by itself. Restart it now, then open this app again.";
            case "discard": return "Android was too busy with its storage. Try again.";
            default: return "Something unexpected happened, so the app stopped here.";
        }
    }
}
