package thor.check;

import android.hardware.biometrics.*;
import android.os.*;

/** Throwaway: unlocks with Android's PIN, as password managers do. */
public class Pin extends Step {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        big.setText("locked");
        big.setOnClickListener(v -> ask());
        ask();
    }
    void ask() {
        say("asks");
        new BiometricPrompt.Builder(this).setTitle("Unlock Check").setAllowedAuthenticators(BiometricManager.Authenticators.DEVICE_CREDENTIAL).build()
            .authenticate(new CancellationSignal(), getMainExecutor(), new BiometricPrompt.AuthenticationCallback() {
                @Override public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult r) { say("UNLOCKED"); big.setText("unlocked"); }
                @Override public void onAuthenticationError(int code, CharSequence why) { say("error " + code + " " + why); big.setText("error " + code); }
                @Override public void onAuthenticationFailed() { say("wrong"); }
            });
    }
}
