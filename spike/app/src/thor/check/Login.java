package thor.check;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.text.InputType;
import android.util.Log;
import android.widget.*;

/** Throwaway: name and password, then the code step. */
public class Login extends Activity {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        EditText name = new EditText(this), secret = new EditText(this);
        name.setHint("name"); name.setAutofillHints("username"); name.setId(1001);
        secret.setHint("password"); secret.setAutofillHints("password"); secret.setId(1002);
        secret.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        Button in = new Button(this);
        in.setText("SIGN IN");
        in.setOnClickListener(v -> { Log.i("thorcheck", "signs in"); startActivity(new Intent(this, Plain.class)); finish(); });
        box.addView(name); box.addView(secret); box.addView(in, new LinearLayout.LayoutParams(-1, -1));
        setContentView(box);
        name.requestFocus();
        Log.i("thorcheck", "login opened");
    }
}
