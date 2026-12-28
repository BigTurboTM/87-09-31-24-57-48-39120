import android.os.Binder;
import android.os.IBinder;
import android.os.Looper;
import android.os.Parcel;

/** Stands in for the root service of AYN's firmware, in the emulator. */
public final class FakeRoot extends Binder {
    @Override
    protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) {
        if (code != 0) return false;
        String[] command = data.createStringArray();
        try {
            Process process = new ProcessBuilder("sh", "-c", command[0]).redirectErrorStream(true).start();
            byte[] output = process.getInputStream().readAllBytes();
            System.out.println(command[0] + " -> " + new String(output));
            reply.writeByteArray(output);
        } catch (java.io.IOException e) {
            reply.writeByteArray(e.toString().getBytes());
        }
        return true;
    }

    public static void main(String[] args) throws Exception {
        Looper.prepareMainLooper();
        Class.forName("android.os.ServiceManager").getMethod("addService", String.class, IBinder.class)
            .invoke(null, "PServerBinder", new FakeRoot());
        System.out.println("ready");
        Looper.loop();
    }
}
