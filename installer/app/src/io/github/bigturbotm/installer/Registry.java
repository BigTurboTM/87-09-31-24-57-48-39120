package io.github.bigturbotm.installer;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Map;
import java.util.function.LongConsumer;

/** Downloads from a container registry, going on where a connection broke off. */
final class Registry {
    /** Something that isn't there, as opposed to a connection that doesn't work. */
    static final class Missing extends IOException {
        private static final long serialVersionUID = 1;

        Missing(String what) {
            super(what);
        }
    }

    private static final String MANIFEST = "application/vnd.oci.image.manifest.v1+json";
    private static final int TRIES = 8, SMALL = 4 << 20;

    private final String server, name;
    /** Milliseconds to wait after the first failure. It doubles with each one after that. */
    long patience = 1000;
    private String token;

    Registry(String server, String name) {
        this.server = server;
        this.name = name;
    }

    /** What a tag points to at the moment. */
    String resolve(String tag) throws IOException {
        return digest(fetch("manifests/" + tag, null));
    }

    /** The configuration of the image with this manifest. */
    String config(String manifest) throws IOException {
        byte[] data = fetch("manifests/" + manifest, manifest);
        try {
            String digest = (String) ((Map<?, ?>) ((Map<?, ?>) Json.parse(text(data))).get("config")).get("digest");
            return text(fetch("blobs/" + digest, digest));
        } catch (IllegalArgumentException | ClassCastException | NullPointerException e) {
            throw new IOException("the manifest has no config");
        }
    }

    /** Something small. If its digest is known, it has to fit. */
    private byte[] fetch(String path, String digest) throws IOException {
        return retry(() -> {
            HttpURLConnection connection = open(path, 0);
            try (InputStream in = connection.getInputStream()) {
                byte[] data = read(in);
                // Java doesn't always say that a connection broke off.
                if (data.length < connection.getContentLength()) throw new IOException("the connection broke off");
                if (digest != null && !digest(data).equals(digest)) throw new IOException(path + " is damaged");
                return data;
            }
        });
    }

    /** Downloads into a file, which may already have the beginning. Tells how much is there after each bit. */
    void download(String digest, long size, File file, LongConsumer progress) throws IOException {
        // A damaged download is tried once more from the beginning.
        for (int damaged = 0; ; damaged++) {
            while (file.length() < size) {
                retry(() -> {
                    long before = file.length();
                    try {
                        append(digest, size, file, progress);
                    } catch (Missing e) {
                        throw e;
                    } catch (IOException e) {
                        // Bits that did arrive are progress, not one more failure.
                        if (file.length() == before) throw e;
                    }
                    return null;
                });
            }
            if (file.length() == size && digest(file).equals(digest)) return;
            if (!file.delete()) throw new IOException("can't delete " + file);
            if (damaged > 0) throw new IOException("the download is damaged");
        }
    }

    private void append(String digest, long size, File file, LongConsumer progress) throws IOException {
        HttpURLConnection connection = open("blobs/" + digest, file.length());
        boolean resumed = connection.getResponseCode() == HttpURLConnection.HTTP_PARTIAL;
        try (InputStream in = connection.getInputStream(); OutputStream out = new FileOutputStream(file, resumed)) {
            byte[] buffer = new byte[1 << 16];
            long have = resumed ? file.length() : 0;
            for (int n; have < size && (n = in.read(buffer, 0, (int) Math.min(buffer.length, size - have))) >= 0; ) {
                out.write(buffer, 0, n);
                have += n;
                progress.accept(have);
            }
            if (have < size) throw new IOException("the connection broke off");
        } finally {
            connection.disconnect();
        }
    }

    private HttpURLConnection open(String path, long start) throws IOException {
        if (token == null) token = fetchToken();
        HttpURLConnection connection = connect(server + "/v2/" + name + "/" + path, start);
        connection.setRequestProperty("Authorization", "Bearer " + token);
        connection.setRequestProperty("Accept", MANIFEST);
        int status = connection.getResponseCode();
        // The files are elsewhere, where the token doesn't belong.
        for (int hops = 0; hops < 5 && status >= 301 && status <= 308; hops++) {
            connection = connect(new URL(connection.getURL(), connection.getHeaderField("Location")).toString(), start);
            status = connection.getResponseCode();
        }
        if (status == HttpURLConnection.HTTP_OK || status == HttpURLConnection.HTTP_PARTIAL) return connection;
        // It is only good for a few minutes.
        token = null;
        if (status == HttpURLConnection.HTTP_NOT_FOUND) throw new Missing(path);
        throw new IOException("status " + status + " for " + path);
    }

    private HttpURLConnection connect(String url, long start) throws IOException {
        if (server.startsWith("https:") && !url.startsWith("https:")) throw new IOException("not https: " + url);
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        connection.setInstanceFollowRedirects(false);
        connection.setConnectTimeout(20_000);
        connection.setReadTimeout(30_000);
        connection.setRequestProperty("Accept-Encoding", "identity");
        if (start > 0) connection.setRequestProperty("Range", "bytes=" + start + "-");
        return connection;
    }

    private String fetchToken() throws IOException {
        HttpURLConnection connection = connect(server + "/token?scope=repository:" + name + ":pull", 0);
        try (InputStream in = connection.getInputStream()) {
            return (String) ((Map<?, ?>) Json.parse(text(read(in)))).get("token");
        } catch (IllegalArgumentException | ClassCastException e) {
            throw new IOException("no token");
        }
    }

    private interface Action<T> {
        T run() throws IOException;
    }

    private <T> T retry(Action<T> action) throws IOException {
        for (int tries = 1; ; tries++) {
            try {
                return action.run();
            } catch (Missing e) {
                throw e;
            } catch (IOException e) {
                if (tries == TRIES) throw e;
                try {
                    Thread.sleep(Math.min(patience << (tries - 1), 30_000));
                } catch (InterruptedException interrupted) {
                    throw e;
                }
            }
        }
    }

    private static byte[] read(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        for (int n; (n = in.read(buffer)) >= 0; ) {
            out.write(buffer, 0, n);
            if (out.size() > SMALL) throw new IOException("too long");
        }
        return out.toByteArray();
    }

    private static String text(byte[] data) {
        return new String(data, StandardCharsets.UTF_8);
    }

    private static String digest(byte[] data) {
        return hex(sha256().digest(data));
    }

    private static String digest(File file) throws IOException {
        MessageDigest digest = sha256();
        try (InputStream in = new FileInputStream(file)) {
            byte[] buffer = new byte[1 << 16];
            for (int n; (n = in.read(buffer)) >= 0; ) digest.update(buffer, 0, n);
        }
        return hex(digest.digest());
    }

    private static MessageDigest sha256() {
        try {
            return MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String hex(byte[] data) {
        StringBuilder out = new StringBuilder("sha256:");
        for (byte b : data) out.append(Character.forDigit(b >> 4 & 15, 16)).append(Character.forDigit(b & 15, 16));
        return out.toString();
    }
}
