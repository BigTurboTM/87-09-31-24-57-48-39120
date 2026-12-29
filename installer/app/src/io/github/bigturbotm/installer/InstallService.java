package io.github.bigturbotm.installer;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.net.Uri;
import android.net.wifi.WifiManager;
import android.os.Environment;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.SystemClock;
import android.provider.MediaStore;
import android.provider.Settings;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Runs the install, also while another app is open or the screens are off. */
public final class InstallService extends Service {
    /** How far the install is. The activity looks at this. */
    static final class Status {
        final String what;
        final long done, total;
        final Problem problem;
        final boolean running;

        Status(String what, long done, long total, Problem problem, boolean running) {
            this.what = what;
            this.done = done;
            this.total = total;
            this.problem = problem;
            this.running = running;
        }
    }

    static final String LINUX = "linux";
    /** Kept for later: the copy of the old boot menu in Downloads, and the start of Android in which an install finished. */
    private static final String BACKUP = "backup", FINISHED = "finished";
    private static final String CHANNEL = "install";

    /** Null if nothing was started since the app was. */
    static volatile Status status;
    static volatile boolean stop;

    /** Whether an install runs. Only used on the main thread. */
    private static boolean working;

    private String shown;

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int id) {
        NotificationManager notifications = getSystemService(NotificationManager.class);
        notifications.createNotificationChannel(new NotificationChannel(CHANNEL, "Install", NotificationManager.IMPORTANCE_LOW));
        startForeground(1, notification("Getting ready", 0, 0), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        if (working) return START_NOT_STICKY;
        working = true;
        notifications.cancel(2);
        stop = false;
        status = new Status("Getting ready", 0, 0, null, true);
        long linux = intent.getLongExtra(LINUX, 0);
        new Thread(() -> {
            PowerManager.WakeLock awake = getSystemService(PowerManager.class)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "installer:install");
            WifiManager.WifiLock wifi = getSystemService(WifiManager.class)
                .createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "installer:install");
            awake.acquire();
            wifi.acquire();
            Problem problem = null;
            App.log(this, "started, " + SystemClock.elapsedRealtime() / 1000 + " s after Android");
            try {
                install(linux);
            } catch (Problem e) {
                problem = e;
            } catch (IOException | RuntimeException e) {
                problem = new Problem("app", e.toString());
            } finally {
                wifi.release();
                awake.release();
            }
            Problem result = problem;
            App.log(this, result == null ? "installed" : "stopped: " + result.code + ": " + result.getMessage());
            getMainExecutor().execute(() -> {
                working = false;
                status = new Status(null, 0, 0, result, false);
                if (result == null) kept(this).edit().putInt(FINISHED, starts(this)).commit();
                stopForeground(STOP_FOREGROUND_REMOVE);
                // Nobody may be looking, above all after the restart.
                if (result == null) finished("Linux is installed", "Open this for the last step.");
                else if (!result.code.equals("stopped")) finished("The install stopped", result.words());
                stopSelf();
            });
        }).start();
        return START_NOT_STICKY;
    }

    private void install(long linux) throws Problem, IOException {
        Handheld handheld = Handheld.find(App.handhelds(this), App.model(), App.chip());
        if (handheld == null) throw new Problem("handheld", App.model() + ", " + App.chip());
        Installer.Listener listener = new Installer.Listener() {
            @Override
            public void progress(String what, long done, long total) {
                status = new Status(what, done, total, null, true);
                // Android drops notifications that change too often.
                String now = what + (total > 0 ? done * 100 / total : "");
                if (now.equals(shown)) return;
                shown = now;
                getSystemService(NotificationManager.class).notify(1, notification(what, done, total));
            }

            @Override
            public boolean stopped() {
                return stop;
            }
        };
        new Installer(App.registry(this), App.helper(this), files -> backup(handheld, files), listener, App.folder(this))
            .run(linux, App.bootMenu(this, handheld), handheld.bootMenuSha256, handheld.deviceTree, App.slot());
    }

    /** The name of the copy in Downloads, or null. */
    static String backupName(Context context) {
        return kept(context).getString(BACKUP, null);
    }

    /** Whether an install finished and Android wasn't restarted since. */
    static boolean justFinished(Context context) {
        return kept(context).getInt(FINISHED, -1) == starts(context);
    }

    private static SharedPreferences kept(Context context) {
        return context.getSharedPreferences("install", MODE_PRIVATE);
    }

    private static int starts(Context context) {
        return Settings.Global.getInt(context.getContentResolver(), Settings.Global.BOOT_COUNT, 0);
    }

    private PendingIntent open() {
        return PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
    }

    private void finished(String title, String text) {
        getSystemService(NotificationManager.class).notify(2, new Notification.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.stat_sys_download_done).setContentTitle(title).setContentText(text)
            .setContentIntent(open()).setAutoCancel(true).build());
    }

    private Notification notification(String what, long done, long total) {
        return new Notification.Builder(this, CHANNEL).setSmallIcon(android.R.drawable.stat_sys_download).setContentTitle("Installing Linux")
            .setContentText(what).setProgress(1000, total > 0 ? (int) (done * 1000 / total) : 0, total <= 0).setOngoing(true)
            .setContentIntent(open()).build();
    }

    /** Puts the old boot menu and partition table into Downloads. */
    private void backup(Handheld handheld, List<File> files) throws IOException {
        String name = handheld.name + " backup " + new SimpleDateFormat("yyyy-MM-dd HH.mm", Locale.ROOT).format(new Date()) + ".zip";
        ContentValues values = new ContentValues();
        values.put(MediaStore.Downloads.DISPLAY_NAME, name);
        values.put(MediaStore.Downloads.MIME_TYPE, "application/zip");
        values.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
        ContentResolver resolver = getContentResolver();
        Uri place = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
        if (place == null) throw new IOException("no place in Downloads");
        try (ZipOutputStream zip = new ZipOutputStream(resolver.openOutputStream(place))) {
            for (File file : files) {
                zip.putNextEntry(new ZipEntry(file.getName()));
                try (InputStream in = new FileInputStream(file)) {
                    App.copy(in, zip);
                }
                zip.closeEntry();
            }
        }
        kept(this).edit().putString(BACKUP, name).commit();
    }
}
