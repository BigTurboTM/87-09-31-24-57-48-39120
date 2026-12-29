package io.github.bigturbotm.installer;

import android.app.Activity;
import android.app.Presentation;
import android.graphics.drawable.ColorDrawable;
import android.hardware.display.DisplayManager;
import android.os.Bundle;
import android.util.Log;
import android.view.Display;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;

import java.util.HashMap;
import java.util.Map;

/** The background on every screen but the one the app is on, so that nothing else can be used there. */
final class Covers {
    private static final class Cover extends Presentation {
        boolean refused;

        Cover(Activity activity, Display display) {
            super(activity, display);
        }

        @Override
        protected void onCreate(Bundle state) {
            super.onCreate(state);
            setCancelable(false);
            // The app's own screen keeps the focus, for the controller.
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            getWindow().setBackgroundDrawable(new ColorDrawable(Tone.of(getContext()).plain));
            setContentView(new Steel(getContext()));
            getWindow().setLayout(-1, -1);
            fill(getWindow());
        }
    }

    private final Activity activity;
    private final Map<Integer, Cover> covers = new HashMap<>();

    Covers(Activity activity) {
        this.activity = activity;
    }

    /** Lets a window have the whole screen. */
    static void fill(Window window) {
        window.setDecorFitsSystemWindows(false);
        window.getAttributes().layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS;
        WindowInsetsController bars = window.getInsetsController();
        if (bars == null) return;
        bars.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
        bars.hide(WindowInsets.Type.systemBars());
    }

    /** Covers the screens that aren't yet, such as one that was off. */
    void show() {
        for (Display display : activity.getSystemService(DisplayManager.class).getDisplays()) {
            int id = display.getDisplayId();
            Cover there = covers.get(id);
            if (id == activity.getDisplay().getDisplayId() || there != null && (there.refused || there.isShowing())) continue;
            Cover cover = new Cover(activity, display);
            covers.put(id, cover);
            try {
                cover.show();
            } catch (WindowManager.InvalidDisplayException | WindowManager.BadTokenException e) {
                cover.refused = true;
                Log.w("Installer", "Screen " + id + " can't be covered: " + e.getMessage());
            }
        }
    }

    void hide() {
        for (Cover cover : covers.values()) cover.dismiss();
        covers.clear();
    }
}
