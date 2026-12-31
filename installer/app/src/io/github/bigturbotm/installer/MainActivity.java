package io.github.bigturbotm.installer;

import android.app.Activity;
import android.app.ActivityOptions;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.res.Configuration;
import android.graphics.Typeface;
import android.graphics.text.LineBreaker;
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
import android.util.TypedValue;
import android.view.Display;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.File;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;

/** Checks whether our OS can be installed on this handheld, and shows the install. Without a press on Install, nothing changes. */
public final class MainActivity extends Activity {
    /** How wide the texts and bars in the middle may get. */
    private static final int COLUMN = 360;
    /** The same for numbered steps, which each stay on one line. */
    private static final int STEPS = 480;
    private static final String SCRIPT = "check.sh";
    private static final double GB = 1e9;
    /** What to do in the boot menu, to be kept word for word. "Linux" is what the menu calls it. */
    private static final String MENU = "1.\u2002Use the volume keys to go all the way down to Boot Mode\n"
        + "2.\u2002Use the power button to change Boot Mode to Linux\n"
        + "3.\u2002Go back up and use the power button to select Start";

    private final Map<String, Typeface> fonts = new HashMap<>();
    private Tone tone;
    private LinearLayout page;
    /** What isn't in the middle of a page. */
    private FrameLayout beside;
    private Covers covers;
    /** What the Back button does, or null for what it always does. */
    private Runnable back;
    private String refusal = "";
    private boolean waitingForScript;
    private final Handler clock = new Handler(Looper.getMainLooper());
    /** Whether the person has to stay in the app. */
    private boolean closed;
    private boolean inFront;
    /** Keeps the screen that is shown up to date, or null if it doesn't change. */
    private Runnable update;
    private Report report;
    private String details = "";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (getDisplay().getDisplayId() != Display.DEFAULT_DISPLAY) {
            // Opened on the lower screen. This belongs on the main one, and the lower one gets covered.
            startActivity(new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK),
                ActivityOptions.makeBasic().setLaunchDisplayId(Display.DEFAULT_DISPLAY).toBundle());
        }
        tone = Tone.of(this);
        covers = new Covers(this);
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setGravity(Gravity.CENTER);
        page.setPadding(dp(24), dp(12), dp(24), dp(12));
        // The ring around a focused button reaches beyond it.
        page.setClipChildren(false);
        page.setClipToPadding(false);
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setVerticalScrollBarEnabled(false);
        scroll.addView(page);
        FrameLayout all = new FrameLayout(this);
        all.addView(new Steel(this));
        all.addView(scroll);
        beside = new FrameLayout(this);
        beside.setClipChildren(false);
        all.addView(beside);
        setContentView(all);
        Covers.fill(getWindow());
        if (InstallService.status != null) showInstall();
        else if (InstallService.justFinished(this)) showDone();
        else check();
    }

    /** Clears the screen for another one, which may want to be updated twice a second. */
    private void begin(boolean closed, Runnable update) {
        page.removeAllViews();
        beside.removeAllViews();
        waitingForScript = false;
        back = null;
        this.closed = closed;
        this.update = update;
        if (closed) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        clock.removeCallbacksAndMessages(null);
        // Once the new screen is made.
        clock.post(this::tick);
    }

    private void tick() {
        clock.removeCallbacksAndMessages(null);
        if (!inFront) return;
        covers.show();
        if (closed) Lock.close(this);
        else Lock.open(this);
        if (update != null) update.run();
        clock.postDelayed(this::tick, 500);
    }

    @Override
    public void onConfigurationChanged(Configuration now) {
        super.onConfigurationChanged(now);
        if (Tone.of(now) != tone) recreate();
    }

    @Override
    protected void onPause() {
        super.onPause();
        inFront = false;
        clock.removeCallbacksAndMessages(null);
    }

    @Override
    protected void onResume() {
        super.onResume();
        inFront = true;
        if (waitingForScript) readScriptResult();
        tick();
    }

    @Override
    protected void onStop() {
        super.onStop();
        covers.hide();
    }

    @Override
    public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) Covers.fill(getWindow());
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (back != null) back.run();
        else if (!closed) super.onBackPressed();
    }

    private String helper() {
        return App.program(this, "check");
    }

    private File result() {
        return new File(getExternalFilesDir(null), "result.txt");
    }

    private void check() {
        begin(false, null);
        title("Checking…");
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
        begin(false, null);
        if (saved == null) {
            title("Not ready");
            text("Free up 1 GB in Android.");
            button(row(), GlassButton.Look.MAIN, false, "Check again", this::check);
        } else {
            title("One more step");
            text("1.\u2002Open Settings, " + (App.model().contains("Odin") ? "Odin" : "Thor") + " settings, Run script as Root.\n2.\u2002Pick "
                + saved + " in Download.");
            LinearLayout buttons = row();
            button(buttons, GlassButton.Look.OTHER, false, "Skip", this::check);
            button(buttons, GlassButton.Look.MAIN, false, "Done", this::readScriptResult);
        }
        debug(() -> offerScript(saved));
        waitingForScript = saved != null;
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
                new String[] {"check%.sh"});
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
        else showNotReady(root);
    }

    private void showNotReady(boolean root) {
        begin(false, null);
        title("Not ready");
        text(!report.ready() ? report.advice() : root ? "Check again." : Report.FIRMWARE);
        button(row(), GlassButton.Look.MAIN, false, "Check again", this::check);
        debug(() -> showNotReady(root));
    }

    private void offerInstall() {
        boolean goesOn = Installer.begun(App.folder(this));
        String missing = missing();
        begin(false, () -> {
            // After a restart, the install may go on by itself while this is open.
            if (InstallService.status != null && InstallService.status.running) showInstall();
            else if (!Objects.equals(missing(), missing)) offerInstall();
        });
        title(missing != null ? missing : goesOn ? "Ready to continue" : "Ready to install");
        if (missing == null)
            button(row(), GlassButton.Look.MAIN, true, goesOn ? "Hold to continue" : report.replaces() ? "Hold to erase and install"
                : "Hold to install", this::install);
        debug(this::offerInstall);
    }

    /** What has to be done before an install can start, or null. */
    private String missing() {
        Intent battery = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (battery != null && battery.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) == 0
            && battery.getIntExtra(BatteryManager.EXTRA_LEVEL, 0) * 2 < battery.getIntExtra(BatteryManager.EXTRA_SCALE, 100))
            return "Keep the device plugged in";
        ConnectivityManager network = getSystemService(ConnectivityManager.class);
        NetworkCapabilities now = network.getNetworkCapabilities(network.getActiveNetwork());
        if (now == null || !now.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)) return "Connect to Wi-Fi";
        return null;
    }

    private void install() {
        startForegroundService(new Intent(this, InstallService.class).putExtra(InstallService.LINUX, report.most()));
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
        // The screen freezes in this step, so everything has to be said before.
        boolean room = makesRoom(first);
        TextView[] words = {null, null};
        GlassBar[] bar = {null};
        begin(true, () -> {
            InstallService.Status now = InstallService.status;
            if (!now.running || makesRoom(now) != room) {
                showInstall();
                return;
            }
            if (room) return;
            say(words[0], InstallService.stop ? "Stopping" : now.what);
            say(words[1], now.total > 0 ? String.format(Locale.ROOT, "%.1f of %.1f GB", now.done / GB, now.total / GB) : "");
            bar[0].show(now.total > 0 ? now.done / (float) now.total : -1);
        });
        title(room ? "Making room…" : "Installing…");
        if (room) {
            text("The screen will freeze for a few minutes. Leave the device on.");
            return;
        }
        LinearLayout.LayoutParams wide = new LinearLayout.LayoutParams(dp(COLUMN), -2);
        words[0] = plain("", 14, 20, tone.ink, "Medium");
        page.addView(words[0], wide);
        bar[0] = new GlassBar(this);
        LinearLayout.LayoutParams thin = new LinearLayout.LayoutParams(dp(COLUMN), dp(6));
        thin.topMargin = dp(9);
        thin.bottomMargin = dp(8);
        page.addView(bar[0], thin);
        words[1] = plain("", 13, 20, tone.dim, "Regular");
        // So that the numbers don't move while they count up.
        words[1].setFontFeatureSettings("tnum");
        page.addView(words[1], wide);
        button(row(), GlassButton.Look.OTHER, true, "Hold to stop", () -> {
            InstallService.stop = true;
            tick();
        });
    }

    private static boolean makesRoom(InstallService.Status status) {
        return status.what != null && status.what.startsWith("Making room");
    }

    // The way out is open here, so that nobody is stuck with an install that can't work.
    private void showProblem(Problem problem) {
        begin(false, null);
        title("Install stopped");
        if (problem.words() != null) text(problem.words());
        LinearLayout buttons = row();
        button(buttons, GlassButton.Look.OTHER, false, "Leave", this::finishAndRemoveTask);
        button(buttons, GlassButton.Look.MAIN, false, problem.asked() ? "Continue" : "Try again", () -> {
            InstallService.status = null;
            check();
        });
        debug(() -> showProblem(problem));
    }

    private void showDone() {
        begin(true, null);
        TextView title = title("Installed");
        text("Restart the device and\n\n" + MENU, STEPS);
        LinearLayout buttons = row();
        button(buttons, GlassButton.Look.MAIN, false, "Restart", () -> {
            title.setText("Restarting…");
            buttons.getChildAt(0).setEnabled(false);
            new Thread(() -> {
                try {
                    Root.run("reboot bootloader");
                    // It is still on, so nothing happened.
                    Thread.sleep(20_000);
                } catch (Root.Refused | InterruptedException e) {
                    // The same as if nothing happened.
                }
                runOnUiThread(this::showRestart);
            }).start();
        });
    }

    private void showRestart() {
        begin(false, null);
        title("Restart the device");
        text("Hold Volume Down while it starts and\n\n" + MENU, STEPS);
    }

    /** Puts the boot menu back, which an update of Android may have replaced. */
    private void repairBootMenu() {
        begin(false, null);
        title("Restoring boot menu…");
        new Thread(() -> {
            String result;
            try {
                Map<String, String> answer = Report.parse(App.helper(this).run("bootmenu",
                    App.bootMenu(this, report.handheld).getPath(), report.handheld.bootMenuSha256, App.slot()));
                result = answer == null ? new Problem("root", "").words()
                    : answer.containsKey("error") ? new Problem(answer.get("error"), answer.get("detail")).words() : null;
            } catch (Problem e) {
                result = e.words();
            } catch (IOException e) {
                result = new Problem("file", e.toString()).words();
            }
            String said = result;
            runOnUiThread(() -> {
                begin(false, null);
                title(said == null ? "Boot menu restored" : "Boot menu not restored");
                if (said != null) text(said);
                button(row(), GlassButton.Look.MAIN, false, "Done", this::check);
            });
        }).start();
    }

    private void showDebug(Runnable from) {
        begin(false, null);
        back = from;
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        // The buttons have their place below it.
        list.setPadding(0, dp(22), 0, dp(20 + 38 + 12));
        list.setClipChildren(false);
        list.setClipToPadding(false);
        beside.addView(list, new FrameLayout.LayoutParams(dp(624), -1, Gravity.CENTER_HORIZONTAL));
        TextView title = plain("Debug", 20, 24, tone.ink, "Bold");
        title.setGravity(Gravity.CENTER);
        title.setPadding(0, 0, 0, dp(12));
        list.addView(title);
        if (report != null) {
            GlassPane card = new GlassPane(this, false);
            card.setPadding(0, dp(5), 0, dp(5));
            LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-1, -2);
            size.bottomMargin = dp(10);
            list.addView(card, size);
            LinearLayout pair = null;
            for (Report.Row row : report.rows) {
                if (pair == null || pair.getChildCount() == 2) card.addView(pair = new LinearLayout(this));
                pair.addView(line(row), new LinearLayout.LayoutParams(0, -2, 1));
            }
        }
        String all = (App.log(this) + "\n" + details).trim();
        TextView log = plain(all, 10, 15, tone.dim, "Regular");
        log.setTypeface(Typeface.MONOSPACE);
        ScrollView scroll = new ScrollView(this);
        scroll.setPadding(dp(16), dp(12), dp(16), dp(12));
        scroll.setClipToPadding(false);
        scroll.addView(log);
        GlassPane card = new GlassPane(this, false);
        card.addView(scroll, new LinearLayout.LayoutParams(-1, -1));
        list.addView(card, new LinearLayout.LayoutParams(-1, 0, 1));

        LinearLayout buttons = new LinearLayout(this);
        buttons.setClipChildren(false);
        FrameLayout.LayoutParams low = new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER_HORIZONTAL | Gravity.BOTTOM);
        low.bottomMargin = dp(20);
        beside.addView(buttons, low);
        GlassPane rail = new GlassPane(this, true);
        rail.setClipChildren(false);
        buttons.addView(rail);
        button(rail, GlassButton.Look.RAIL, false, "Copy", () -> getSystemService(ClipboardManager.class)
            .setPrimaryClip(ClipData.newPlainText("Installer", all)));
        button(rail, GlassButton.Look.RAIL, false, "Check again", this::check);
        if (report != null && report.ready() && report.replaces())
            button(rail, GlassButton.Look.RAIL, false, "Restore boot menu", this::repairBootMenu);
        button(buttons, GlassButton.Look.MAIN, false, "Done", from);
    }

    private LinearLayout line(Report.Row row) {
        boolean good = row.state == Report.State.GOOD, note = row.state == Report.State.NOTE;
        LinearLayout line = new LinearLayout(this);
        line.setPadding(dp(16), dp(9), dp(18), dp(9));
        TextView mark = plain(good ? "\u2713" : note ? "!" : "\u00d7", 13, 18, good ? tone.good : note ? tone.note : tone.bad, "Bold");
        line.addView(mark, new LinearLayout.LayoutParams(dp(22), -2));
        line.addView(plain(row.title, 13, 18, tone.ink, "Medium"));
        boolean saved = row.title.equals("Boot menu") && good && InstallService.backupName(this) != null;
        TextView text = plain(saved ? "Backup in Downloads" : row.text, 13, 18, tone.dim, "Regular");
        text.setGravity(Gravity.END);
        text.setPadding(dp(12), 0, 0, 0);
        line.addView(text, new LinearLayout.LayoutParams(0, -2, 1));
        return line;
    }

    // What the pages are made of: everything is centered but for texts, which are as narrow as the rest and start at the left.

    private TextView title(String words) {
        TextView view = plain(words, 28, 34, tone.ink, "Bold");
        view.setLetterSpacing(-.018f);
        view.setGravity(Gravity.CENTER);
        view.setPadding(0, 0, 0, dp(10));
        view.setAccessibilityHeading(true);
        page.addView(view, new LinearLayout.LayoutParams(-2, -2));
        return view;
    }

    private void text(String words) {
        text(words, COLUMN);
    }

    private void text(String words, int most) {
        TextView view = plain(words, 14, 20, tone.dim, "Regular");
        view.setBreakStrategy(LineBreaker.BREAK_STRATEGY_BALANCED);
        view.setMaxWidth(dp(most));
        // No wider than its longest line, or it would not look centered.
        view.measure(0, 0);
        float wide = 0;
        for (int i = 0; i < view.getLineCount(); i++) wide = Math.max(wide, view.getLayout().getLineWidth(i));
        view.setMaxWidth((int) Math.ceil(wide) + 1);
        page.addView(view, new LinearLayout.LayoutParams(-2, -2));
    }

    private TextView plain(CharSequence words, int size, int height, int color, String weight) {
        TextView view = new TextView(this);
        view.setText(words);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setTypeface(fonts.computeIfAbsent(weight, missing -> Steel.font(this, "InterDisplay-" + missing)));
        view.setIncludeFontPadding(false);
        view.setLineHeight(Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, height, getResources().getDisplayMetrics())));
        return view;
    }

    /** A place for the page's buttons, which are never on top of each other. */
    private LinearLayout row() {
        LinearLayout row = new LinearLayout(this);
        row.setClipChildren(false);
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-2, -2);
        // The title has some space below it already.
        size.topMargin = dp(page.getChildCount() > 1 ? 24 : 14);
        page.addView(row, size);
        return row;
    }

    private void button(LinearLayout place, GlassButton.Look look, boolean holds, String words, Runnable action) {
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-2, -2);
        if (place.getChildCount() > 0 && look != GlassButton.Look.RAIL) size.leftMargin = dp(10);
        place.addView(new GlassButton(this, look, holds, words, action), size);
    }

    /** The way to the Debug page, off to the side. */
    private void debug(Runnable from) {
        FrameLayout.LayoutParams corner = new FrameLayout.LayoutParams(-2, -2, Gravity.END | Gravity.BOTTOM);
        corner.rightMargin = dp(14);
        corner.bottomMargin = dp(12);
        beside.addView(new GlassButton(this, GlassButton.Look.SIDE, false, "Debug", () -> showDebug(from)), corner);
    }

    /** Changes a text if it is another one. Screen readers hear of every change. */
    private static void say(TextView view, String words) {
        if (!words.contentEquals(view.getText())) view.setText(words);
    }

    private int dp(int size) {
        return Math.round(size * getResources().getDisplayMetrics().density);
    }
}
