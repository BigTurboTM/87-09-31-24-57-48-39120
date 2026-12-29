package thor.check;

import android.app.KeyguardManager;
import android.content.Intent;
import android.os.*;

/** Throwaway: the older way to ask for the PIN. */
public class Confirm extends Step {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        big.setText("locked");
        say("asks");
        startActivityForResult(getSystemService(KeyguardManager.class).createConfirmDeviceCredentialIntent("Unlock Check", "older"), 1);
    }
    @Override protected void onActivityResult(int request, int result, Intent data) { say(result == RESULT_OK ? "UNLOCKED" : "error " + result); big.setText("result " + result); }
}
