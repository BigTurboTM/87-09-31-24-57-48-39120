package io.github.bigturbotm.installer;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** The description of an install image: Linux's partitions, and the pieces they are downloaded in. */
final class Image {
    static final List<String> PARTITIONS = List.of("ARMADA", "ARMADA_BOOT", "ARMADA_ROOT");
    private static final long LARGEST_PIECE = 256L << 20, LARGEST_PARTITION = 1L << 40, SECTOR = 4096;

    /** A stretch of a partition. One without a digest is all zeros. */
    static final class Piece {
        final String partition, sha256, digest;
        final long offset, size, packed;

        Piece(String partition, long offset, long size, String sha256, String digest, long packed) {
            this.partition = partition;
            this.offset = offset;
            this.size = size;
            this.sha256 = sha256;
            this.digest = digest;
            this.packed = packed;
        }
    }

    final String version;
    final Map<String, Long> sizes = new LinkedHashMap<>();
    final List<Piece> pieces = new ArrayList<>(), zeros = new ArrayList<>();

    /** Trusts nothing in it, because its numbers say where things are written. */
    Image(String json) throws Problem {
        try {
            Map<?, ?> config = (Map<?, ?>) Json.parse(json);
            need(config.get("format").equals(1L), "format " + config.get("format"));
            need(config.get("sector_size").equals(SECTOR), "sectors of " + config.get("sector_size"));
            version = (String) config.get("version");
            need(version.matches("[A-Za-z0-9._-]{1,100}"), "version");

            for (Object item : (List<?>) config.get("partitions")) {
                Map<?, ?> partition = (Map<?, ?>) item;
                long size = (Long) partition.get("size");
                need(size > 0 && size % SECTOR == 0 && size <= LARGEST_PARTITION, "size " + size);
                sizes.put((String) partition.get("name"), size);
            }
            need(new ArrayList<>(sizes.keySet()).equals(PARTITIONS), "partitions " + sizes.keySet());

            for (Object item : (List<?>) config.get("pieces")) {
                Map<?, ?> map = (Map<?, ?>) item;
                Piece piece = new Piece((String) map.get("partition"), (Long) map.get("offset"), (Long) map.get("size"),
                    (String) map.get("sha256"), (String) map.get("digest"), (Long) map.get("compressed_size"));
                need(sizes.containsKey(piece.partition), "partition " + piece.partition);
                need(piece.size > 0 && piece.size <= LARGEST_PIECE && piece.size % SECTOR == 0, "piece of " + piece.size);
                need(piece.offset >= 0 && piece.offset % SECTOR == 0
                    && piece.offset <= sizes.get(piece.partition) - piece.size, "piece at " + piece.offset);
                need(piece.sha256.matches("[0-9a-f]{64}") && piece.digest.matches("sha256:[0-9a-f]{64}"), "checksum");
                need(piece.packed > 0 && piece.packed <= 2 * LARGEST_PIECE, "download of " + piece.packed);
                pieces.add(piece);
            }
        } catch (IllegalArgumentException | ClassCastException | NullPointerException e) {
            throw new Problem("image", e.toString());
        }

        pieces.sort(Comparator.<Piece>comparingInt(piece -> PARTITIONS.indexOf(piece.partition))
            .thenComparingLong(piece -> piece.offset));
        for (Map.Entry<String, Long> partition : sizes.entrySet()) {
            long end = 0;
            for (Piece piece : pieces) {
                if (!piece.partition.equals(partition.getKey())) continue;
                need(piece.offset >= end, "pieces that overlap");
                addZeros(partition.getKey(), end, piece.offset);
                end = piece.offset + piece.size;
            }
            addZeros(partition.getKey(), end, partition.getValue());
        }
    }

    /** What the pieces leave out, in parts that don't take long each. */
    private void addZeros(String partition, long from, long to) {
        for (long part = 4 * LARGEST_PIECE; from < to; from += part)
            zeros.add(new Piece(partition, from, Math.min(part, to - from), null, null, 0));
    }

    long download() {
        long total = 0;
        for (Piece piece : pieces) total += piece.packed;
        return total;
    }

    List<Piece> piecesFor(List<String> digests) {
        List<Piece> found = new ArrayList<>();
        for (Piece piece : pieces) if (digests.contains(key(piece))) found.add(piece);
        return Collections.unmodifiableList(found);
    }

    /** What a piece is called in the list of finished ones. */
    static String key(Piece piece) {
        return piece.partition + "@" + piece.offset;
    }

    private static void need(boolean right, String what) throws Problem {
        if (!right) throw new Problem("image", what);
    }
}
