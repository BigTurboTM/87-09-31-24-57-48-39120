package thor.check;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.util.Log;
import android.view.ViewGroup;
import android.widget.Button;

/** Throwaway: the mail address step. A tap goes on to the code step that is asked for. */
public class Main extends Activity {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        Button next = new Button(this);
        next.setText("NEXT");
        next.setOnClickListener(v -> {
            String screen = Settings.Global.getString(getContentResolver(), "thorscreen");
            Log.i("thorcheck", "next " + screen);
            try {
                switch (screen) {
                    case "Browser": startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("http://127.0.0.1:8123/"))); break;
                    case "Chooser": startActivityForResult(android.accounts.AccountManager.newChooseAccountIntent(null, null, null, null, null, null, null), 1); break;
                    default:
                        startActivity(new Intent().setClassName(this, "thor.check." + screen));
                        if (!screen.equals("Clear") && !screen.equals("Dialog")) finish();
                }
            } catch (Exception e) { Log.e("thorcheck", "failed", e); }
        });
        setContentView(next, new ViewGroup.LayoutParams(-1, -1));
    }
    @Override protected void onActivityResult(int request, int result, Intent data) { Log.i("thorcheck", "chosen " + result); }
}
