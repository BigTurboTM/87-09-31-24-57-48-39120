package io.github.bigturbotm.installer;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.zip.GZIPInputStream;

/**
 * Installs the system, step by step. It can be killed at any point: run again, it takes it from there. Until the last
 * step, the partition table stays as it was, so Android starts as before.
 */
final class Installer {
    /** Runs one step of the root helper and returns its answer. */
    interface Helper {
        String run(String... step) throws Problem;
    }

    /** Keeps copies of what gets replaced where the person finds them. */
    interface Backup {
        void keep(List<File> files) throws IOException;
    }

    interface Listener {
        void progress(String what, long done, long total);

        boolean stopped();
    }

    private static final String TAG = "install", STATE = "install.properties";
    /** Room for one piece, packed and unpacked. */
    private static final long SPARE = 600L << 20;

    private final Registry registry;
    private final Helper helper;
    private final Backup backup;
    private final Listener listener;
    private final File folder;
    private final Properties state = new Properties();

    Installer(Registry registry, Helper helper, Backup backup, Listener listener, File folder) {
        this.registry = registry;
        this.helper = helper;
        this.backup = backup;
        this.listener = listener;
        this.folder = folder;
    }

    /** Whether an install was begun in this folder and not finished. */
    static boolean begun(File folder) {
        return new File(folder, STATE).exists();
    }

    /** Whether the install restarted Android itself, and should go on by itself. */
    static boolean restarted(File folder) {
        Properties state = new Properties();
        try (InputStream in = new FileInputStream(new File(folder, STATE))) {
            state.load(in);
        } catch (IOException e) {
            return false;
        }
        return state.containsKey("restart");
    }

    /** `linux` is how much space Linux gets. It has no meaning when a Linux is replaced, or an install goes on. */
    void run(long linux, File menu, String menuSha256, String deviceTree, String slot) throws Problem {
        load();
        if (state.remove("restart") != null) save();
        if (!state.containsKey("linux")) state.setProperty("linux", "" + linux);
        listener.progress("Getting ready", 0, 0);
        // An install that was cut off while it wrote the partition table is repaired first.
        root("repair");
        Image image = describe();
        String esp = "" + image.sizes.get("ARMADA"), boot = "" + image.sizes.get("ARMADA_BOOT");
        Map<String, String> plan = root("plan", state.getProperty("linux"), esp, boot, "" + image.sizes.get("ARMADA_ROOT"));
        boolean replace = plan.get("mode").equals("replace");
        // The place that was chosen when the install began, unless something else is there by now.
        String start = replace || state.getProperty("start") == null ? plan.get("start") : state.getProperty("start");
        if (!start.equals(state.getProperty("start"))) state.remove("done");
        state.setProperty("start", start);
        save();
        String[] layout = {start, esp, boot};

        if (state.getProperty("saved") == null) {
            keepOld();
            state.setProperty("saved", "yes");
            save();
        }
        if (replace) {
            // Half of a Linux can't start, so Android has to be what starts by itself from here on.
            menu(menu, menuSha256, deviceTree, slot);
        } else {
            listener.progress("Making room. The screen freezes, then Android restarts once", 0, 0);
            // This ends here if there is something to change, as the helper then restarts Android.
            state.setProperty("restart", "yes");
            save();
            root(with("shrink", layout));
            state.remove("restart");
            save();
        }
        write(image, layout);
        if (!replace) menu(menu, menuSha256, deviceTree, slot);
        stopIfAsked();
        listener.progress("Finishing", 0, 0);
        root(with("commit", layout));
        for (File file : files()) file.delete();
    }

    private void menu(File menu, String sha256, String deviceTree, String slot) throws Problem {
        stopIfAsked();
        listener.progress("Installing the boot menu", 0, 0);
        root("bootmenu", menu.getPath(), sha256, slot);
        root("settings", deviceTree);
    }

    /** Fetches the description of the system: the same one as before when an install goes on, if it is still there. */
    private Image describe() throws Problem {
        try {
            String manifest = state.getProperty("image");
            if (manifest != null) {
                try {
                    return new Image(registry.config(manifest));
                } catch (Registry.Missing e) {
                    forget();
                }
            }
            manifest = registry.resolve(TAG);
            Image image = new Image(registry.config(manifest));
            state.setProperty("image", manifest);
            return image;
        } catch (IOException e) {
            throw new Problem("network", e.toString());
        }
    }

    private void keepOld() throws Problem {
        listener.progress("Saving the old boot menu", 0, 0);
        List<File> files = new ArrayList<>();
        try {
            for (String what : new String[] {"abl_a", "abl_b", "settings", "table", "spare-table"}) {
                // The helper only writes into files that are there, so that they stay the app's own.
                File file = new File(folder, what + ".img");
                new FileOutputStream(file).close();
                root("save", what, file.getPath());
                files.add(file);
            }
            backup.keep(files);
        } catch (IOException e) {
            throw new Problem("backup", e.toString());
        } finally {
            for (File file : files) file.delete();
        }
    }

    private void write(Image image, String[] layout) throws Problem {
        List<String> done = new ArrayList<>(Arrays.asList(state.getProperty("done", "").split(",")));
        long total = image.download(), ready = 0;

        // Pieces of an earlier try. A look at them takes seconds, and a download minutes.
        for (Image.Piece piece : image.piecesFor(done)) {
            stopIfAsked();
            listener.progress("Checking what is there already", ready, total);
            if (answer("verify", layout, piece, piece.sha256).containsKey("error")) done.remove(Image.key(piece));
            else ready += piece.packed;
        }
        for (Image.Piece piece : image.zeros) {
            stopIfAsked();
            listener.progress("Clearing the space", 0, 0);
            fine("zero", answer("zero", layout, piece));
        }
        int lost = 0;
        for (Image.Piece piece : image.pieces) {
            if (done.contains(Image.key(piece))) continue;
            // Something else may clear the app's files while it works.
            while (!fetchAndWrite(piece, layout, ready, total))
                if (++lost > 5) throw new Problem("lost", "the files of the app disappear");
            ready += piece.packed;
            done.add(Image.key(piece));
            state.setProperty("done", String.join(",", done));
            save();
            packed(piece).delete();
            raw().delete();
        }
    }

    /** Returns whether the piece was written, and not lost on the way. */
    private boolean fetchAndWrite(Image.Piece piece, String[] layout, long ready, long total) throws Problem {
        stopIfAsked();
        // What is left of another piece's download is of no use any more.
        File raw = raw(), packed = packed(piece);
        for (File file : files()) if (file.getName().endsWith(".gz") && !file.equals(packed)) file.delete();
        if (folder.getUsableSpace() < SPARE) throw new Problem("space", folder.getUsableSpace() + " bytes left");
        try {
            registry.download(piece.digest, piece.packed, packed, have -> {
                listener.progress("Downloading", ready + have, total);
                if (listener.stopped()) throw new Stopped();
            });
            unpack(packed, raw, piece.size);
        } catch (Stopped e) {
            stopIfAsked();
        } catch (IOException e) {
            if (e instanceof FileNotFoundException && !packed.exists()) return false;
            throw new Problem("network", e.toString());
        }
        listener.progress("Downloading", ready + piece.packed, total);
        Map<String, String> answer = answer("write", layout, piece, piece.sha256, raw.getPath());
        if (answer.containsKey("error") && !raw.exists()) return false;
        fine("write", answer);
        return true;
    }

    private File packed(Image.Piece piece) {
        return new File(folder, piece.digest.substring(7) + ".gz");
    }

    private File raw() {
        return new File(folder, "piece");
    }

    private static final class Stopped extends RuntimeException {
        private static final long serialVersionUID = 1;
    }

    private static void unpack(File packed, File raw, long size) throws IOException {
        try (InputStream in = new GZIPInputStream(new FileInputStream(packed), 1 << 16); OutputStream out = new FileOutputStream(raw)) {
            byte[] buffer = new byte[1 << 16];
            long have = 0;
            for (int n; (n = in.read(buffer)) >= 0; out.write(buffer, 0, n))
                if ((have += n) > size) throw new IOException("the piece is too long");
        }
    }

    private void stopIfAsked() throws Problem {
        if (listener.stopped()) throw new Problem("stopped", "");
    }

    // The root helper

    private static String[] with(String step, String[] layout, String... more) {
        List<String> all = new ArrayList<>(List.of(step));
        all.addAll(Arrays.asList(layout));
        all.addAll(Arrays.asList(more));
        return all.toArray(new String[0]);
    }

    private Map<String, String> answer(String step, String[] layout, Image.Piece piece, String... more) throws Problem {
        List<String> all = new ArrayList<>(List.of(piece.partition, "" + piece.offset, "" + piece.size));
        all.addAll(Arrays.asList(more));
        return ask(with(step, layout, all.toArray(new String[0])));
    }

    private Map<String, String> root(String... step) throws Problem {
        return fine(step[0], ask(step));
    }

    private static Map<String, String> fine(String step, Map<String, String> answer) throws Problem {
        if (answer.containsKey("error")) throw new Problem(answer.get("error"), step + ": " + answer.get("detail"));
        return answer;
    }

    /** Asks until it isn't busy: a step goes on when Android stops the app, and the next one has to wait for it. */
    private Map<String, String> ask(String... step) throws Problem {
        for (int tries = 0; ; tries++) {
            String raw = helper.run(step);
            Map<String, String> answer = Report.parse(raw);
            if (answer == null || !answer.containsKey("ok") && !answer.containsKey("error")) throw new Problem("root", step[0] + ": " + raw);
            if (!"busy".equals(answer.get("error")) || tries == 300) return answer;
            stopIfAsked();
            try {
                Thread.sleep(2000);
            } catch (InterruptedException e) {
                throw new Problem("stopped", "");
            }
        }
    }

    // What is remembered between tries

    private File[] files() {
        File[] files = folder.listFiles();
        return files == null ? new File[0] : files;
    }

    private void forget() throws Problem {
        state.remove("done");
        save();
    }

    private void load() throws Problem {
        state.clear();
        if (!begun(folder)) return;
        try (InputStream in = new FileInputStream(new File(folder, STATE))) {
            state.load(in);
        } catch (IOException | IllegalArgumentException e) {
            throw new Problem("state", e.toString());
        }
    }

    private void save() throws Problem {
        File next = new File(folder, STATE + ".new");
        try (FileOutputStream out = new FileOutputStream(next)) {
            state.store(out, null);
            out.getFD().sync();
        } catch (IOException e) {
            throw new Problem("state", e.toString());
        }
        if (!next.renameTo(new File(folder, STATE))) throw new Problem("state", "can't be renamed");
    }
}
