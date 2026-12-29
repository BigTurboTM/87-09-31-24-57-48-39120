package thor.check;

import android.app.Activity;
import android.content.*;
import android.content.res.Configuration;
import android.graphics.*;
import android.os.*;
import android.text.*;
import android.util.Log;
import android.view.*;
import android.webkit.*;
import android.widget.*;

/** Throwaway: the step that asks for a code. Counts taps, in the log and in its picture. */
public class Step extends Activity {
    int taps;
    String name = getClass().getSimpleName();
    TextView big;

    void say(String what) { Log.i("thorcheck", name + " " + what); }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        LinearLayout row = new LinearLayout(this);
        // Six fields that pass the focus on.
        EditText[] all = new EditText[6];
        for (int i = 0; i < 6; i++) {
            EditText e = all[i] = new EditText(this);
            e.setInputType(InputType.TYPE_CLASS_NUMBER);
            e.setAutofillHints("smsOTPCode");
            e.setHint("0");
            final int at = i;
            e.addTextChangedListener(new TextWatcher() {
                public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
                public void onTextChanged(CharSequence s, int a, int b, int c) {}
                public void afterTextChanged(Editable s) { say("typed " + at); if (at < 5 && s.length() > 0) all[at + 1].requestFocus(); }
            });
            row.addView(e, new LinearLayout.LayoutParams(0, -2, 1));
        }
        box.addView(row);
        big = new TextView(this);
        big.setTextSize(60); big.setGravity(Gravity.CENTER); big.setText("0"); big.setBackgroundColor(Color.rgb(200, 220, 255));
        big.setOnClickListener(v -> { taps++; big.setText("" + taps); big.setBackgroundColor(taps % 2 == 0 ? Color.rgb(200, 220, 255) : Color.rgb(255, 200, 120)); say("tap " + taps); });
        if (name.equals("Web")) {
            WebView web = new WebView(this);
            web.getSettings().setJavaScriptEnabled(true);
            web.loadData("<input type=tel autocomplete=one-time-code style='font-size:3em' autofocus>", "text/html", "utf-8");
            box.addView(web, new LinearLayout.LayoutParams(-1, 300));
        }
        if (name.equals("Surface")) {
            SurfaceView s = new SurfaceView(this);
            s.getHolder().addCallback(new SurfaceHolder.Callback() {
                public void surfaceCreated(SurfaceHolder h) { new Thread(() -> { for (int i = 0; ; i++) { Canvas c = h.lockCanvas(); if (c == null) return; c.drawColor(Color.rgb(i % 256, 90, 90)); h.unlockCanvasAndPost(c); SystemClock.sleep(30); } }).start(); }
                public void surfaceChanged(SurfaceHolder h, int f, int w, int hh) {}
                public void surfaceDestroyed(SurfaceHolder h) {}
            });
            box.addView(s, new LinearLayout.LayoutParams(-1, 200));
        }
        box.addView(big, new LinearLayout.LayoutParams(-1, name.equals("Dialog") ? 500 : 0, name.equals("Dialog") ? 0 : 1));
        // Android would hide its prompt for a new field that it knows.
        if (name.equals("Plain")) box.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        setContentView(box);
        all[0].requestFocus();
        say("opened");
    }
    @Override public void onWindowFocusChanged(boolean f) { say("focus " + f); }
    @Override protected void onResume() { super.onResume(); say("resume"); }
    @Override protected void onPause() { super.onPause(); say("pause"); }
    @Override protected void onStop() { super.onStop(); say("stop"); }
    @Override protected void onDestroy() { super.onDestroy(); say("destroy"); }
    @Override public void onConfigurationChanged(Configuration c) { super.onConfigurationChanged(c); say("config " + c); }
}
