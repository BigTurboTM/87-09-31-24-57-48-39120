package io.github.bigturbotm.installer;

import android.annotation.SuppressLint;
import android.os.IBinder;
import android.os.Parcel;

import java.nio.charset.StandardCharsets;

/** The service in AYN's and Retroid's firmware that runs a command as root, the one behind "Run script as Root". */
final class Root {
    static final class Refused extends Exception {
        Refused(String message) {
            super(message);
        }
    }

    /** How long a command can be. */
    private static final int LIMIT = 255;

    /** Runs a command and returns what it printed. */
    @SuppressLint({"PrivateApi", "DiscouragedPrivateApi"})
    static String run(String command) throws Refused {
        // The service would cut it off without a word, and run what is left.
        if (command.getBytes(StandardCharsets.UTF_8).length > LIMIT) throw new Refused("too long: " + command);
        IBinder service;
        try {
            service = (IBinder) Class.forName("android.os.ServiceManager").getMethod("getService", String.class)
                .invoke(null, "PServerBinder");
        } catch (ReflectiveOperationException e) {
            throw new Refused("no way to look for the service");
        }
        if (service == null) throw new Refused("no such service");

        Parcel data = Parcel.obtain(), reply = Parcel.obtain();
        try {
            // "1" asks for the command's output.
            data.writeStringArray(new String[] {command, "1"});
            // Some firmware lets only its own apps in, which shows as a dead object.
            if (!service.transact(0, data, reply, 0)) throw new Refused("the service said no");
            byte[] output = reply.createByteArray();
            return output == null ? "" : new String(output, StandardCharsets.UTF_8);
        } catch (Refused e) {
            throw e;
        } catch (Exception e) {
            throw new Refused(e.getClass().getSimpleName());
        } finally {
            data.recycle();
            reply.recycle();
        }
    }
}
