package io.github.bigturbotm.installer;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.File;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.List;
import java.util.Map;

/** Checks whether our OS can be installed on this handheld. It only looks and changes nothing. */
public final class MainActivity extends Activity {
    private static final int TEXT = 0xffe8eaed, DIM = 0xff9aa0a6, CARD = 0xff202225, BUTTON = 0xff33363a;
    private static final int GOOD = 0xff81c995, NOTE = 0xfffdd663, BAD = 0xfff28b82;
    private static final String SCRIPT = "check-for-linux.sh";

    private LinearLayout page;
    private String refusal = "";
    private boolean waitingForScript;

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
        check();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (waitingForScript) readScriptResult();
    }

    private String helper() {
        return getApplicationInfo().nativeLibraryDir + "/libcheck.so";
    }

    private File result() {
        return new File(getExternalFilesDir(null), "result.txt");
    }

    private void check() {
        page.removeAllViews();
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
                else show(found, raw);
            });
        }).start();
    }

    // Some firmware lets only its own apps run things as root. Its settings can still run a script.
    private void offerScript(String saved) {
        page.removeAllViews();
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
            show(found, answer);
        } catch (IOException e) {
            // Not run yet. The steps stay on the screen.
        }
    }

    private void show(Map<String, String> found, String raw) {
        String chip = Build.VERSION.SDK_INT >= 31 ? Build.SOC_MODEL : Build.BOARD;
        Report report = new Report(Build.MODEL, chip, found);
        page.removeAllViews();
        title(report.ready() ? "This handheld can take the install" : "Not ready for the install",
            "Nothing was changed. Please send a photo of this screen.");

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

        String details = Build.MODEL + " / " + Build.DEVICE + " / " + chip + " / Android " + Build.VERSION.RELEASE + " / "
            + Build.DISPLAY + "\n" + raw.trim().replace("|", "  ");
        TextView small = text(details, 10, DIM);
        small.setTypeface(Typeface.MONOSPACE);
        LinearLayout buttons = row();
        buttons.addView(button("Copy the details", view -> getSystemService(ClipboardManager.class)
            .setPrimaryClip(ClipData.newPlainText("Check", details))));
        buttons.addView(button("Check again", view -> check()));
    }

    private View card(Report.Row row) {
        LinearLayout card = new LinearLayout(this);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPadding(dp(12), dp(6), dp(12), dp(6));
        card.setBackground(rounded(CARD));
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-1, -2);
        size.bottomMargin = dp(6);
        card.setLayoutParams(size);

        TextView mark = new TextView(this);
        mark.setText(row.state == Report.State.GOOD ? "✓" : row.state == Report.State.NOTE ? "!" : "✕");
        mark.setTextColor(row.state == Report.State.GOOD ? GOOD : row.state == Report.State.NOTE ? NOTE : BAD);
        mark.setTextSize(17);
        mark.setGravity(Gravity.CENTER);
        card.addView(mark, new LinearLayout.LayoutParams(dp(22), -2));

        TextView words = new TextView(this);
        words.setPadding(dp(10), 0, 0, 0);
        words.setTextSize(13);
        words.setTextColor(DIM);
        android.text.SpannableString both = new android.text.SpannableString(row.title + "\n" + row.text);
        both.setSpan(new android.text.style.ForegroundColorSpan(TEXT), 0, row.title.length(), 0);
        words.setText(both);
        card.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        return card;
    }

    private void title(String title, String below) {
        TextView view = text(title, 21, TEXT);
        view.setPadding(0, 0, 0, 0);
        text(below, 13, DIM).setPadding(0, 0, 0, dp(10));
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
        button.setText(words);
        button.setTextSize(14);
        button.setTextColor(TEXT);
        button.setGravity(Gravity.CENTER);
        button.setMinHeight(dp(40));
        button.setPadding(dp(18), 0, dp(18), 0);
        button.setBackground(rounded(BUTTON));
        button.setFocusable(true);
        button.setOnClickListener(action);
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-2, -2);
        size.topMargin = dp(6);
        size.rightMargin = dp(8);
        button.setLayoutParams(size);
        return button;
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
