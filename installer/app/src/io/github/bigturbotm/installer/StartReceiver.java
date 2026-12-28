package io.github.bigturbotm.installer;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** After a restart in the middle of an install, makes sure that both copies of the partition table are good. */
public final class StartReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction()) || !Installer.begun(App.folder(context))) return;
        PendingResult result = goAsync();
        new Thread(() -> {
            try {
                App.helper(context).run("repair");
            } catch (Problem e) {
                // The app does the same before it goes on, and says what is wrong.
            } finally {
                result.finish();
            }
        }).start();
    }
}
