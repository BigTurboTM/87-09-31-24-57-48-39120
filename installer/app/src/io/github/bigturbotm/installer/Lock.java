package io.github.bigturbotm.installer;

import android.app.Activity;
import android.app.ActivityManager;

/**
 * Keeps the person in the app while it installs, with what Android has for kiosks: Home, the recent apps, notifications and
 * the power menu do nothing. Only the system may allow an app that, so a part of this runs as root. Android forgets it all
 * when it restarts.
 */
public final class Lock {
    private static final String ALLOWED = "allowed";
    private static boolean asked;
    private static volatile boolean allowed;

    private Lock() {}

    /** As root: allows the package that it is given to keep the person in. */
    public static void main(String[] args) throws Exception {
        Object tasks = Class.forName("android.app.ActivityTaskManager").getMethod("getService").invoke(null);
        Class<?> service = Class.forName("android.app.IActivityTaskManager");
        int person = Integer.parseInt(args[0]);
        // Without any extras, such as the power menu.
        service.getMethod("updateLockTaskFeatures", int.class, int.class).invoke(tasks, person, 0);
        service.getMethod("updateLockTaskPackages", int.class, String[].class).invoke(tasks, person, new String[] {args[1]});
        System.out.println(ALLOWED);
    }

    static boolean holds(Activity activity) {
        return activity.getSystemService(ActivityManager.class).getLockTaskModeState() != ActivityManager.LOCK_TASK_MODE_NONE;
    }

    /** Closes the way out, if it isn't yet. This is called again and again, as Android only does it for what is in front. */
    static void close(Activity activity) {
        if (holds(activity)) return;
        if (allowed) {
            if (!activity.hasWindowFocus()) return;
            try {
                activity.startLockTask();
            } catch (IllegalArgumentException e) {
                // Something else came to the front just now.
            }
        }
        if (asked) return;
        asked = true;
        int task = activity.getTaskId();
        String command = "CLASSPATH='" + activity.getPackageCodePath() + "' app_process / " + Lock.class.getName() + " "
            + android.os.Process.myUid() / 100000 + " " + activity.getPackageName();
        new Thread(() -> {
            try {
                allowed = Root.run(command).contains(ALLOWED);
                // The next best thing. Holding Back and the recent apps button ends that.
                if (!allowed) Root.run("am task lock " + task);
            } catch (Root.Refused e) {
                // The install says so itself, as it needs root for everything.
            }
        }).start();
    }

    static void open(Activity activity) {
        if (holds(activity)) activity.stopLockTask();
    }
}
