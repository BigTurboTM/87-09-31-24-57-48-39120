#!/usr/bin/python3 -I
"""Cut partition images into pieces for a container registry, and put them back.

Usage: pack.py pack <version> <image@digest> <new dir> <name>=<file>...
       pack.py unpack <dir> <name>=<file or device>...

A piece is at most 256 MiB of one partition, compressed on its own with gzip and
stored as a layer. So a download that breaks off costs one piece at most, and
each can be checked and written without room for the rest. Pieces that are all
zeros are left out: what the partition held there before may stay.

The image's config is JSON:
  format      1. A reader has to refuse any other.
  version     our version, image: the container it was made from
  sector_size the partitions' sector size, always 4096
  partitions  name and size in bytes, in the order they have on the disk. The
              last one may be bigger on the device: it grows at the first start.
  pieces      partition, offset in it, size and sha256 of the raw data, and
              digest and compressed_size of the layer
"""

import hashlib
import json
import os
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

PIECE = 256 * 1024**2
CHUNK = 4 * 1024**2
SECTOR = 4096
FORMAT = 1
MANIFEST_TYPE = "application/vnd.oci.image.manifest.v1+json"
CONFIG_TYPE = "application/vnd.oci.image.config.v1+json"
PIECE_TYPE = "application/vnd.bigturbotm.install.piece.v1+gzip"


def has_data(fd, offset, size):
    """Whether the file has anything but a hole there."""
    try:
        return os.lseek(fd, offset, os.SEEK_DATA) < offset + size
    except OSError:  # Nothing up to the end of the file.
        return False


def pack_piece(path, name, offset, size, blobs):
    """Compress one piece, or return None if it is all zeros."""
    fd = os.open(path, os.O_RDONLY)
    temporary = Path(blobs, f".{name}-{offset}")
    try:
        if not has_data(fd, offset, size):
            return None
        raw, packed, zeros = hashlib.sha256(), hashlib.sha256(), True
        gzip = zlib.compressobj(6, zlib.DEFLATED, 31)
        with open(temporary, "wb") as out:
            for start in range(offset, offset + size, CHUNK):
                want = min(CHUNK, offset + size - start)
                data = os.pread(fd, want, start)
                if len(data) != want:
                    raise OSError(f"{path} ended early")
                zeros = zeros and data.count(0) == want
                raw.update(data)
                part = gzip.compress(data)
                packed.update(part)
                out.write(part)
            part = gzip.flush()
            packed.update(part)
            out.write(part)
        if zeros:
            temporary.unlink()
            return None
        compressed = temporary.stat().st_size
        temporary.rename(Path(blobs, packed.hexdigest()))
        return {"partition": name, "offset": offset, "size": size, "sha256": raw.hexdigest(),
                "digest": f"sha256:{packed.hexdigest()}", "compressed_size": compressed}
    finally:
        os.close(fd)


def write_blob(blobs, value):
    data = json.dumps(value, separators=(",", ":")).encode()
    digest = hashlib.sha256(data).hexdigest()
    Path(blobs, digest).write_bytes(data)
    return {"digest": f"sha256:{digest}", "size": len(data)}


def pack(version, image, target, files):
    blobs = Path(target, "blobs/sha256")
    blobs.mkdir(parents=True)
    partitions, jobs = [], []
    with ProcessPoolExecutor() as pool:
        for name, path in files:
            size = os.stat(path).st_size
            if not size or size % SECTOR:
                sys.exit(f"ERROR: {path} is not made of {SECTOR}-byte sectors")
            partitions.append({"name": name, "size": size})
            jobs += [pool.submit(pack_piece, path, name, offset, min(PIECE, size - offset), blobs)
                     for offset in range(0, size, PIECE)]
        pieces = [piece for piece in (job.result() for job in jobs) if piece]
    config = write_blob(blobs, {
        "architecture": "arm64", "os": "linux",
        "rootfs": {"type": "layers", "diff_ids": [f"sha256:{p['sha256']}" for p in pieces]},
        "format": FORMAT, "version": version, "image": image, "sector_size": SECTOR,
        "partitions": partitions, "pieces": pieces})
    manifest = write_blob(blobs, {
        "schemaVersion": 2, "mediaType": MANIFEST_TYPE,
        "config": {"mediaType": CONFIG_TYPE, **config},
        "layers": [{"mediaType": PIECE_TYPE, "digest": p["digest"], "size": p["compressed_size"]} for p in pieces],
        "annotations": {"org.opencontainers.image.version": version}})
    Path(target, "oci-layout").write_text('{"imageLayoutVersion":"1.0.0"}', encoding="utf-8")
    Path(target, "index.json").write_text(json.dumps(
        {"schemaVersion": 2, "manifests": [{"mediaType": MANIFEST_TYPE, **manifest}]}), encoding="utf-8")
    total = sum(p["compressed_size"] for p in pieces)
    print(f"{len(pieces)} pieces of {len(jobs)}, a download of {total / 1e9:.2f} GB")


def read_config(source):
    blobs = Path(source, "blobs/sha256")

    def blob(digest):
        data = Path(blobs, digest.removeprefix("sha256:")).read_bytes()
        if f"sha256:{hashlib.sha256(data).hexdigest()}" != digest:
            sys.exit(f"ERROR: {digest} is damaged")
        return json.loads(data)

    index = json.loads(Path(source, "index.json").read_text(encoding="utf-8"))
    config = blob(blob(index["manifests"][0]["digest"])["config"]["digest"])
    if config["format"] != FORMAT:
        sys.exit(f"ERROR: unknown format {config['format']}")
    return config


def unpack_piece(source, piece, path):
    raw, gzip = hashlib.sha256(), zlib.decompressobj(31)
    fd = os.open(path, os.O_WRONLY)
    try:
        position = piece["offset"]
        with open(Path(source, "blobs/sha256", piece["digest"].removeprefix("sha256:")), "rb") as packed:
            while part := packed.read(CHUNK):
                data = gzip.decompress(part)
                raw.update(data)
                view = memoryview(data)
                while view:
                    done = os.pwrite(fd, view, position)
                    position += done
                    view = view[done:]
        if not gzip.eof or raw.hexdigest() != piece["sha256"] or position != piece["offset"] + piece["size"]:
            sys.exit(f"ERROR: {piece['digest']} is damaged")
    finally:
        os.close(fd)


def unpack(source, files):
    config, files = read_config(source), dict(files)
    if set(files) != {p["name"] for p in config["partitions"]}:
        sys.exit("ERROR: other partitions than in the image")
    with ProcessPoolExecutor() as pool:
        for job in [pool.submit(unpack_piece, source, p, files[p["partition"]]) for p in config["pieces"]]:
            job.result()


def pairs(arguments):
    return [tuple(argument.split("=", 1)) for argument in arguments]


if __name__ == "__main__":
    if len(sys.argv) > 5 and sys.argv[1] == "pack":
        pack(*sys.argv[2:5], pairs(sys.argv[5:]))
    elif len(sys.argv) > 3 and sys.argv[1] == "unpack":
        unpack(sys.argv[2], pairs(sys.argv[3:]))
    else:
        sys.exit(__doc__)
