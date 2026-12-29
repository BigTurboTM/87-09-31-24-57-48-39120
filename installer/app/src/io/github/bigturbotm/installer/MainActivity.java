package io.github.bigturbotm.installer;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;

import java.io.File;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** Checks whether our OS can be installed on this handheld, and shows the install. Without a press on Install, nothing changes. */
public final class MainActivity extends Activity {
    private static final int TEXT = 0xffe8eaed, DIM = 0xff9aa0a6, CARD = 0xff202225, BUTTON = 0xff33363a;
    private static final int GOOD = 0xff81c995, NOTE = 0xfffdd663, BAD = 0xfff28b82;
    private static final int ERASE = 0xff5c2b29, ERASE_HELD = 0xffb3423b, INSTALL = 0xff1f4a33, INSTALL_HELD = 0xff2f8a5b;
    private static final String SCRIPT = "check-for-linux.sh";
    private static final long GB = 1000L * 1000 * 1000, STEP = 8 * GB;

    private LinearLayout page;
    private String refusal = "";
    private boolean waitingForScript;
    private final Handler clock = new Handler(Looper.getMainLooper());
    /** Keeps the screen that is shown up to date, or null if it doesn't change. */
    private Runnable update;
    private Report report;
    private String details;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(28), dp(14), dp(28), dp(14));
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setFitsSystemWindows(true);
        scroll.addView(page);
        setContentView(scroll);
        if (InstallService.status != null) showInstall();
        else if (InstallService.justFinished(this)) showDone();
        else check();
    }

    /** Clears the screen for another one, which may want to be updated twice a second. */
    private void begin(Runnable update) {
        page.removeAllViews();
        waitingForScript = false;
        this.update = update;
        clock.removeCallbacksAndMessages(null);
    }

    private void tick() {
        clock.removeCallbacksAndMessages(null);
        if (update == null) return;
        update.run();
        clock.postDelayed(this::tick, 500);
    }

    @Override
    protected void onPause() {
        super.onPause();
        clock.removeCallbacksAndMessages(null);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (waitingForScript) readScriptResult();
        tick();
    }

    private String helper() {
        return App.program(this, "check");
    }

    private File result() {
        return new File(getExternalFilesDir(null), "result.txt");
    }

    private void check() {
        begin(null);
        title("Checking this handheld", "This only looks. Nothing is changed.");
        new Thread(() -> {
            String answer = null;
            try {
                answer = Root.run(helper());
                if (Report.parse(answer) == null) refusal = answer.isEmpty() ? "the check gave no answer" : answer;
            } catch (Root.Refused e) {
                refusal = e.getMessage();
            }
            Map<String, String> found = Report.parse(answer);
            String raw = answer, script = found == null ? saveScript() : null;
            runOnUiThread(() -> {
                if (found == null) offerScript(script);
                else checked(found, raw, true);
            });
        }).start();
    }

    // Some firmware lets only its own apps run things as root. Its settings can still run a script.
    private void offerScript(String saved) {
        begin(null);
        title("One more step", "This firmware doesn't let the app look by itself (" + shorten(refusal) + ").");
        if (saved == null) {
            text("The script for it could not be saved either.", 15, BAD);
            return;
        }
        text("1.  Open Settings, then Thor settings or Odin settings, then Run script as Root.", 15, TEXT);
        text("2.  Pick " + saved + " in the Download folder.", 15, TEXT);
        text("3.  Come back here.", 15, TEXT);
        text("The script only looks and changes nothing. You can delete it afterwards.", 13, DIM);
        LinearLayout buttons = row();
        buttons.addView(button("I ran it", view -> readScriptResult()));
        buttons.addView(button("Try again without it", view -> check()));
        waitingForScript = true;
    }

    private String saveScript() {
        ContentResolver resolver = getContentResolver();
        try {
            Files.deleteIfExists(result().toPath());
            // Kept to one plain command: longer scripts have failed silently there.
            byte[] script = (helper() + " > " + result() + "\n").getBytes(StandardCharsets.UTF_8);
            ContentValues values = new ContentValues();
            values.put(MediaStore.Downloads.DISPLAY_NAME, SCRIPT);
            values.put(MediaStore.Downloads.MIME_TYPE, "application/x-sh");
            values.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
            resolver.delete(MediaStore.Downloads.EXTERNAL_CONTENT_URI, MediaStore.Downloads.DISPLAY_NAME + " LIKE ?",
                new String[] {"check-for-linux%"});
            Uri file = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
            if (file == null) return null;
            try (OutputStream out = resolver.openOutputStream(file)) {
                out.write(script);
            }
            try (android.database.Cursor cursor = resolver.query(file,
                    new String[] {MediaStore.Downloads.DISPLAY_NAME}, null, null, null)) {
                return cursor != null && cursor.moveToFirst() ? cursor.getString(0) : SCRIPT;
            }
        } catch (IOException | RuntimeException e) {
            return null;
        }
    }

    private void readScriptResult() {
        try {
            String answer = new String(Files.readAllBytes(result().toPath()), StandardCharsets.UTF_8);
            Map<String, String> found = Report.parse(answer);
            if (found == null) return;
            waitingForScript = false;
            checked(found, answer, false);
        } catch (IOException e) {
            // Not run yet. The steps stay on the screen.
        }
    }

    /** `root` is whether the app may run things as root itself. A script can look, but it can't install. */
    private void checked(Map<String, String> found, String raw, boolean root) {
        report = new Report(App.handhelds(this), App.model(), App.chip(), found);
        details = App.model() + " / " + Build.DEVICE + " / " + App.chip() + " / Android " + Build.VERSION.RELEASE + " / "
            + Build.DISPLAY + "\n" + raw.trim().replace("|", "  ");
        // After a power cut the table can need a repair, which going on with the install does first.
        if (root && (report.ready() || Installer.begun(App.folder(this)))) offerInstall();
        else showDetails(root);
    }

    private void offerInstall() {
        boolean goesOn = Installer.begun(App.folder(this)), replaces = report.replaces();
        TextView[] condition = {null};
        HoldButton[] install = {null};
        long[] linux = {report.most() / GB * GB};
        begin(() -> {
            String missing = missing();
            say(condition[0], missing == null ? "" : missing);
            condition[0].setVisibility(missing == null ? View.GONE : View.VISIBLE);
            install[0].setEnabled(missing == null);
            install[0].setAlpha(missing == null ? 1 : 0.4f);
        });
        title(goesOn ? "Go on with the install" : "Ready to install Linux", goesOn
            ? "The last one was not finished. It goes on where it stopped."
            : replaces ? "Android keeps its apps, files and space." : "Android keeps its apps and files.");

        if (replaces) {
            page.addView(card(NOTE, "!", "The Linux on this handheld is erased", "Its games, files and settings are lost. The new one gets the same "
                + Report.gb(report.most()) + "."));
        } else if (!goesOn) {
            TextView split = text("", 15, TEXT);
            SeekBar slider = new SeekBar(this);
            int steps = (int) ((report.most() - Report.LINUX_LEAST) / STEP);
            SeekBar.OnSeekBarChangeListener moved = new SeekBar.OnSeekBarChangeListener() {
                @Override
                public void onProgressChanged(SeekBar bar, int step, boolean byPerson) {
                    linux[0] = step == steps ? report.most() / GB * GB : Report.LINUX_LEAST + step * STEP;
                    split.setText(String.format(Locale.ROOT, "Linux gets %s, Android keeps %s", Report.gb(linux[0]),
                        Report.gb(report.androidKeeps(linux[0]))));
                }

                @Override
                public void onStartTrackingTouch(SeekBar bar) {}

                @Override
                public void onStopTrackingTouch(SeekBar bar) {}
            };
            slider.setMax(steps);
            slider.setProgress(steps);
            slider.setPadding(dp(14), dp(8), dp(14), dp(8));
            slider.setOnSeekBarChangeListener(moved);
            moved.onProgressChanged(slider, steps, false);
            page.addView(slider, new LinearLayout.LayoutParams(-1, -2));
            text("This can't be changed later without installing again.", 12, DIM);
        }
        text("The download is about 7 GB. You can use other apps meanwhile, but keep the handheld on. The old boot menu is "
            + "saved to Downloads first. Only the last step changes what starts.", 13, DIM);
        if (!replaces && !goesOn) text("First, room is made. The screen freezes meanwhile, which can take some minutes. Don't turn the "
            + "handheld off then: Android restarts by itself, and the install goes on.", 13, DIM);
        condition[0] = text("", 13, NOTE);

        LinearLayout buttons = row();
        install[0] = new HoldButton(this, replaces ? ERASE : INSTALL, replaces ? ERASE_HELD : INSTALL_HELD, dp(10),
            () -> install(linux[0]));
        dress(install[0], goesOn ? "Hold to go on" : replaces ? "Hold to erase and install" : "Hold to install");
        buttons.addView(install[0]);
        buttons.addView(button("Details", view -> showDetails(true)));
        if (goesOn) buttons.addView(button("Start over", view -> {
            for (File file : App.folder(this).listFiles()) file.delete();
            check();
        }));
        tick();
    }

    /** What has to be done before an install can start, or null. */
    private String missing() {
        Intent battery = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (battery != null && battery.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) == 0
            && battery.getIntExtra(BatteryManager.EXTRA_LEVEL, 0) * 2 < battery.getIntExtra(BatteryManager.EXTRA_SCALE, 100))
            return "Connect the charger, or charge to 50 percent first.";
        ConnectivityManager network = getSystemService(ConnectivityManager.class);
        NetworkCapabilities now = network.getNetworkCapabilities(network.getActiveNetwork());
        if (now == null || !now.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)) return "Connect to Wi-Fi first.";
        return null;
    }

    private void install(long linux) {
        if (Build.VERSION.SDK_INT >= 33) requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 1);
        startForegroundService(new Intent(this, InstallService.class).putExtra(InstallService.LINUX, linux));
        InstallService.status = new InstallService.Status("Getting ready", 0, 0, null, true);
        showInstall();
    }

    private void showInstall() {
        InstallService.Status first = InstallService.status;
        if (!first.running) {
            if (first.problem == null) showDone();
            else showProblem(first.problem);
            return;
        }
        TextView[] words = new TextView[2];
        ProgressBar bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        begin(() -> {
            InstallService.Status now = InstallService.status;
            if (!now.running) {
                showInstall();
                return;
            }
            say(words[0], InstallService.stop ? "Stopping" : now.what);
            say(words[1], now.total > 0 ? String.format(Locale.ROOT, "%.1f of %.1f GB", now.done / (double) GB, now.total / (double) GB) : "");
            bar.setIndeterminate(now.total <= 0);
            bar.setProgress(now.total > 0 ? (int) (now.done * 1000 / now.total) : 0);
        });
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        title("Installing Linux", "You can use other apps, but keep the handheld on.");
        words[0] = text("", 15, TEXT);
        bar.setMax(1000);
        page.addView(bar, new LinearLayout.LayoutParams(-1, dp(16)));
        words[1] = text("", 13, DIM);
        row().addView(button("Stop", view -> {
            InstallService.stop = true;
            tick();
        }));
        tick();
    }

    private void showProblem(Problem problem) {
        begin(null);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        title("The install stopped", "Android starts as before.");
        text(problem.words(), 15, TEXT);
        if (!problem.code.equals("stopped"))
            text(problem.code + (problem.getMessage().isEmpty() ? "" : ": " + problem.getMessage()), 11, DIM).setTypeface(Typeface.MONOSPACE);
        row().addView(button("Try again", view -> {
            InstallService.status = null;
            check();
        }));
    }

    private void showDone() {
        begin(null);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        title("Linux is installed", "One thing is left to do.");
        text("Restart, and the boot menu opens. Set Boot mode to Linux there, then choose Start. The volume buttons move, and "
            + "Power selects.", 15, TEXT);
        text("To get to that menu later, hold Volume Down while the handheld starts.", 13, DIM);
        String backup = InstallService.backupName(this);
        if (backup != null) text("The old boot menu is in Downloads as \"" + backup
            + "\". Copy it to another device: it is the way back if the boot menu ever makes trouble.", 13, NOTE);
        row().addView(button("Restart", view -> new Thread(() -> {
            try {
                Root.run("reboot bootloader");
            } catch (Root.Refused e) {
                runOnUiThread(() -> text("Restart it with the power button instead, and hold Volume Down while it starts.", 13, NOTE));
            }
        }).start()));
    }

    /** Puts the boot menu back, which an update of Android may have replaced. */
    private void repairBootMenu() {
        begin(null);
        title("Putting the boot menu back", "This takes a few seconds.");
        new Thread(() -> {
            String result;
            try {
                Map<String, String> answer = Report.parse(App.helper(this).run("bootmenu",
                    App.bootMenu(this, report.handheld).getPath(), report.handheld.bootMenuSha256, App.slot()));
                result = answer == null ? "The helper gave no answer." : answer.containsKey("error") ? answer.get("error") + ": "
                    + answer.get("detail") : answer.get("changed").equals("1") ? null : "It was there already.";
            } catch (Problem | IOException e) {
                result = e.getMessage();
            }
            String said = result;
            runOnUiThread(() -> {
                begin(null);
                title(said == null ? "The boot menu is back" : "Nothing was changed", said == null
                    ? "Hold Volume Down while the handheld starts to open it." : said);
                row().addView(button("Back", view -> check()));
            });
        }).start();
    }

    private void showDetails(boolean root) {
        begin(null);
        title(!report.ready() ? "Not ready for the install" : root ? "This handheld can take the install"
            : "Everything fits, but the app needs admin access to install", "This only looked. Nothing was changed.");

        LinearLayout columns = row();
        List<Report.Row> rows = report.rows;
        for (int column = 0; column < 2; column++) {
            LinearLayout list = new LinearLayout(this);
            list.setOrientation(LinearLayout.VERTICAL);
            LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(0, -2, 1);
            if (column == 1) size.leftMargin = dp(8);
            columns.addView(list, size);
            int half = (rows.size() + 1) / 2;
            for (Report.Row row : rows.subList(column * half, Math.min(rows.size(), (column + 1) * half))) list.addView(card(row));
        }

        TextView small = text(details, 10, DIM);
        small.setTypeface(Typeface.MONOSPACE);
        LinearLayout buttons = row();
        buttons.addView(button("Copy the details", view -> getSystemService(ClipboardManager.class)
            .setPrimaryClip(ClipData.newPlainText("Check", details))));
        buttons.addView(button("Check again", view -> check()));
        if (report.ready() && report.replaces()) buttons.addView(button("Put the boot menu back", view -> repairBootMenu()));
    }

    private View card(Report.Row row) {
        return card(row.state == Report.State.GOOD ? GOOD : row.state == Report.State.NOTE ? NOTE : BAD,
            row.state == Report.State.GOOD ? "✓" : row.state == Report.State.NOTE ? "!" : "✕", row.title, row.text);
    }

    private View card(int color, String sign, String title, String text) {
        LinearLayout card = new LinearLayout(this);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPadding(dp(12), dp(6), dp(12), dp(6));
        card.setBackground(rounded(CARD));
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-1, -2);
        size.bottomMargin = dp(6);
        card.setLayoutParams(size);

        TextView mark = new TextView(this);
        mark.setText(sign);
        mark.setTextColor(color);
        mark.setTextSize(17);
        mark.setGravity(Gravity.CENTER);
        card.addView(mark, new LinearLayout.LayoutParams(dp(22), -2));

        TextView words = new TextView(this);
        words.setPadding(dp(10), 0, 0, 0);
        words.setTextSize(13);
        words.setTextColor(DIM);
        android.text.SpannableString both = new android.text.SpannableString(title + "\n" + text);
        both.setSpan(new android.text.style.ForegroundColorSpan(TEXT), 0, title.length(), 0);
        words.setText(both);
        card.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        return card;
    }

    private void title(String title, String below) {
        TextView view = text(title, 21, TEXT);
        view.setPadding(0, 0, 0, 0);
        text(below, 13, DIM).setPadding(0, 0, 0, dp(10));
    }

    /** Changes a text if it is another one. Screen readers hear of every change. */
    private static void say(TextView view, String words) {
        if (!words.contentEquals(view.getText())) view.setText(words);
    }

    private TextView text(String words, int size, int color) {
        TextView view = new TextView(this);
        view.setText(words);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setPadding(0, dp(4), 0, dp(4));
        page.addView(view);
        return view;
    }

    private LinearLayout row() {
        LinearLayout row = new LinearLayout(this);
        page.addView(row, new LinearLayout.LayoutParams(-1, -2));
        return row;
    }

    private TextView button(String words, View.OnClickListener action) {
        TextView button = new TextView(this);
        dress(button, words);
        button.setBackground(rounded(BUTTON));
        button.setFocusable(true);
        button.setOnClickListener(action);
        return button;
    }

    private void dress(TextView button, String words) {
        button.setText(words);
        button.setTextSize(14);
        button.setTextColor(TEXT);
        button.setGravity(Gravity.CENTER);
        button.setMinHeight(dp(40));
        button.setPadding(dp(18), 0, dp(18), 0);
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-2, -2);
        size.topMargin = dp(6);
        size.rightMargin = dp(8);
        button.setLayoutParams(size);
    }

    private GradientDrawable rounded(int color) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(10));
        return shape;
    }

    private static String shorten(String words) {
        return words.length() > 80 ? words.substring(0, 80) + "…" : words;
    }

    private int dp(int size) {
        return Math.round(size * getResources().getDisplayMetrics().density);
    }
}
