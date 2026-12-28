package thor.check;

import android.app.*;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.text.InputType;
import android.util.Log;
import android.view.*;
import android.widget.*;

/** Throwaway: what sign-in screens do when they ask for a code. */
public class Main extends Activity {
    LinearLayout box;
    String screen;
    boolean pasted;

    EditText field(int type) {
        EditText e = new EditText(this);
        e.setInputType(type);
        e.setAutofillHints("smsOTPCode");
        e.setHint("code");
        return e;
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        screen = android.provider.Settings.Global.getString(getContentResolver(), "thorscreen");
        if (screen == null) screen = "plain";
        box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(40, 40, 40, 40);
        setContentView(box);
        EditText first = field(InputType.TYPE_CLASS_NUMBER);
        switch (screen) {
            case "secret": first.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD); break;
            case "phone": first.setInputType(InputType.TYPE_CLASS_PHONE); break;
            case "secure": getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE); break;
            case "dialog": new AlertDialog.Builder(this).setTitle("Code").setView(field(InputType.TYPE_CLASS_NUMBER)).setPositiveButton("OK", null).show(); break;
            case "tab": startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://example.com"))); break;
            case "listen": ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).addPrimaryClipChangedListener(() -> Log.i("thorcheck", "clipboard changed")); break;
        }
        box.addView(first);
        for (int i = 0; i < 5; i++) box.addView(field(InputType.TYPE_CLASS_NUMBER));
        first.requestFocus();
        ((android.view.inputmethod.InputMethodManager) getSystemService(INPUT_METHOD_SERVICE)).showSoftInput(first, 0);
        Log.i("thorcheck", "opened " + screen);
    }

    /** As in Android's own guide to copy and paste. */
    @Override public void onWindowFocusChanged(boolean focused) {
        if (focused && screen.equals("clear")) ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).clearPrimaryClip();
        if (focused && screen.equals("copy")) ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("mine", "from Android"));
        if (!focused || !(screen.equals("clipboard") || screen.equals("listen"))) return;
        ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        Log.i("thorcheck", "has=" + clipboard.hasPrimaryClip() + " description=" + clipboard.getPrimaryClipDescription());
        if (clipboard.hasPrimaryClip() && clipboard.getPrimaryClipDescription().hasMimeType(ClipDescription.MIMETYPE_TEXT_PLAIN)) {
            CharSequence text = clipboard.getPrimaryClip().getItemAt(0).getText();
            ((EditText) box.getChildAt(0)).setText(text);
            Log.i("thorcheck", "pasted " + text);
        }
    }
}
