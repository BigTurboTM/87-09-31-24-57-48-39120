package io.github.bigturbotm.installer;

/** What the root service in AYN's firmware makes of a command. */
public final class ThorService {
    private ThorService() {}

    /** Seen on a Thor: it copies each text into 256 bytes and leaves out the end if one is longer. So the next text, which is
     *  "1", follows right after the first 256 characters. */
    public static String understands(String[] texts) {
        return texts[0].length() < 256 ? texts[0] : texts[0].substring(0, 256) + texts[1];
    }
}
