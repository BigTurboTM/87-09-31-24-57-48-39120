package io.github.bigturbotm.installer;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Goes on with an install that restarted Android. After any other restart in the middle of one, it only makes sure that both
    copies of the partition table are good. */
public final class StartReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction()) || !Installer.begun(App.folder(context))) return;
        if (Installer.restarted(App.folder(context))) {
            context.startForegroundService(new Intent(context, InstallService.class));
            return;
        }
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
