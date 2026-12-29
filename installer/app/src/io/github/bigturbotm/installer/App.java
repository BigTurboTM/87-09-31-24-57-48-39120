package io.github.bigturbotm.installer;

import android.content.Context;
import android.content.res.AssetManager;
import android.os.Build;
import android.util.Log;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** What the app's parts share: its bundled files, and the way to its helpers. */
final class App {
    private App() {}

    static String model() {
        return Build.MODEL;
    }

    static String chip() {
        return Build.VERSION.SDK_INT >= 31 ? Build.SOC_MODEL : Build.BOARD;
    }

    /** Where an install keeps what it needs until it is done. */
    static File folder(Context context) {
        File folder = new File(context.getFilesDir(), "install");
        folder.mkdirs();
        return folder;
    }

    static String program(Context context, String name) {
        return context.getApplicationInfo().nativeLibraryDir + "/lib" + name + ".so";
    }

    /** Runs a step of the install as root. */
    static Installer.Helper helper(Context context) {
        String program = program(context, "install");
        return step -> {
            StringBuilder command = new StringBuilder(program);
            for (String part : step) {
                if (part.indexOf('\'') >= 0) throw new Problem("root", "a quote in " + part);
                command.append(" '").append(part).append('\'');
            }
            // Before it too, as the handheld may restart in the middle of a step.
            log(context, String.join(" ", step));
            try {
                String answer = Root.run(command.toString());
                log(context, step[0] + " answered " + answer.trim());
                return answer;
            } catch (Root.Refused e) {
                throw new Problem("root", step[0] + ": " + e.getMessage());
            }
        };
    }

    /** Notes what an install does, for finding out later why one failed. Outlives the install and restarts. */
    static synchronized void log(Context context, String line) {
        Log.i("Installer", line);
        File log = logFile(context);
        // A whole install is about 20 KB.
        if (log.length() > 200_000) log.delete();
        try (FileOutputStream out = new FileOutputStream(log, true)) {
            out.write((new SimpleDateFormat("MM-dd HH:mm:ss ", Locale.ROOT).format(new Date()) + line + "\n").getBytes(StandardCharsets.UTF_8));
        } catch (IOException e) {
            Log.w("Installer", e);
        }
    }

    /** What log() noted, or "". */
    static synchronized String log(Context context) {
        try (InputStream in = new FileInputStream(logFile(context))) {
            return read(in);
        } catch (IOException e) {
            return "";
        }
    }

    private static File logFile(Context context) {
        return new File(context.getFilesDir(), "log.txt");
    }

    static List<Handheld> handhelds(Context context) {
        try {
            AssetManager assets = context.getAssets();
            List<Handheld> all = new ArrayList<>();
            for (String name : assets.list("handhelds")) all.add(new Handheld(read(context, "handhelds/" + name)));
            return all;
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
    }

    static Registry registry(Context context) throws IOException {
        Map<?, ?> source = (Map<?, ?>) Json.parse(read(context, "source.json"));
        return new Registry((String) source.get("registry"), (String) source.get("image"));
    }

    /** The boot menu as a file, because the helper can't look into the app. */
    static File bootMenu(Context context, Handheld handheld) throws IOException {
        File file = new File(context.getFilesDir(), "boot-menu.elf");
        try (InputStream in = context.getAssets().open("boot-menu/" + handheld.bootMenu); OutputStream out = new FileOutputStream(file)) {
            copy(in, out);
        }
        return file;
    }

    /** The boot slot that is in use, a or b. */
    static String slot() throws IOException {
        Process process = new ProcessBuilder("getprop", "ro.boot.slot_suffix").start();
        try (InputStream in = process.getInputStream()) {
            return read(in).trim().equals("_b") ? "b" : "a";
        }
    }

    private static String read(Context context, String asset) throws IOException {
        try (InputStream in = context.getAssets().open(asset)) {
            return read(in);
        }
    }

    // InputStream.transferTo came with Android 13.
    static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] buffer = new byte[1 << 16];
        for (int n; (n = in.read(buffer)) >= 0; ) out.write(buffer, 0, n);
    }

    private static String read(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        copy(in, out);
        return new String(out.toByteArray(), StandardCharsets.UTF_8);
    }
}
