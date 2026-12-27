"""Copy the Xbox 360 FMV files into the PC game's mods\\movie folder.

The 360 disc carries the same 192 movieNNN.wmv files as the PC release, but at
1280x720 and 60 frames a second (PC: mostly 1024x576 at 30), a somewhat higher
bitrate (WMV3/VC-1) and 5.1 WMA Pro audio. The overhaul DLL plays mods\\movie\\movieNNN.wmv in
place of movie\\movieNNN.wmv (src/game/movies.cpp).

    python tools/x360/extract_movies.py "Dynasty Warriors 6 Xbox 360.iso" "DW6 PC"
    python tools/x360/extract_movies.py <iso> --list

The first argument may also be the extracted disc folder (default.xex and movie\\movieNNN.wmv): the movies are
then copied from its movie folder. Reads XDVDFS (XGD1/XGD2/XGD3 partition offsets probed) with no dependencies.
"""
import argparse
import os
import struct
import sys

SECTOR = 2048
MAGIC = b"MICROSOFT*XBOX*MEDIA"
PARTITIONS = (0, 0xFD90000, 0x2080000, 0x18300000)


def find_partition(f):
    for base in PARTITIONS:
        f.seek(base + 32 * SECTOR)
        if f.read(20) == MAGIC:
            return base
    raise SystemExit("not an Xbox (XDVDFS) image")


def list_files(f, base):
    f.seek(base + 32 * SECTOR + 20)
    root_sector, root_size = struct.unpack("<II", f.read(8))
    files = {}

    def walk(sector, size, prefix):
        f.seek(base + sector * SECTOR)
        data = f.read(size)

        def node(index):
            off = index * 4
            if off + 14 > len(data):
                return
            left, right, start, length, attr, name_len = struct.unpack_from("<HHIIBB", data, off)
            if left == 0xFFFF:
                return
            name = data[off + 14:off + 14 + name_len].decode("latin-1")
            if left:
                node(left)
            if attr & 0x10:
                walk(start, length, prefix + name + "/")
            else:
                files[prefix + name] = (start, length)
            if right:
                node(right)

        node(0)

    walk(root_sector, root_size, "/")
    return files


def folder_movies(folder):
    """{movieNNN.wmv as on disk: (path, size)} in an extracted disc folder's movie\\ (names compared
    case-insensitively). Empty when there is no movie folder."""
    sub = next((n for n in os.listdir(folder) if n.lower() == "movie" and os.path.isdir(os.path.join(folder, n))), None)
    if not sub:
        return {}
    d = os.path.join(folder, sub)
    return {n: (os.path.join(d, n), os.path.getsize(os.path.join(d, n))) for n in os.listdir(d)
            if n.lower().endswith(".wmv") and os.path.isfile(os.path.join(d, n))}


def copy_range(f, start, length, dest, name):
    with open(dest + ".part", "wb") as o:
        f.seek(start)
        remaining = length
        while remaining:
            chunk = f.read(min(remaining, 8 << 20))
            if not chunk:
                raise SystemExit(f"short read in {name}")
            o.write(chunk)
            remaining -= len(chunk)
    os.replace(dest + ".part", dest)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("iso")
    ap.add_argument("game_dir", nargs="?", help="PC game folder (DW6_WIN.exe)")
    ap.add_argument("--list", action="store_true", help="list the movies and exit")
    ap.add_argument("--force", action="store_true", help="overwrite existing files")
    ap.add_argument("--out", help="movie folder to write (default: GAME_DIR\\mods\\movie)")
    args = ap.parse_args()

    folder = os.path.isdir(args.iso)
    f = None if folder else open(args.iso, "rb")
    try:
        if folder:    # name -> (source file, byte offset, length)
            movies = {"/movie/" + n: (p, 0, size) for n, (p, size) in folder_movies(args.iso).items()}
            if not movies:
                raise SystemExit("no movie\\*.wmv in this folder")
        else:
            base = find_partition(f)
            movies = {k: (None, base + v[0] * SECTOR, v[1]) for k, v in list_files(f, base).items()
                      if k.lower().startswith("/movie/") and k.lower().endswith(".wmv")}
            if not movies:
                raise SystemExit("no /movie/*.wmv on this image")
        if args.list or not args.game_dir:
            for name, (_, _, length) in sorted(movies.items()):
                print(f"{length:>12,}  {name}")
            print(f"{len(movies)} movies, {sum(v[2] for v in movies.values()) / 2**30:.2f} GiB")
            return
        if not os.path.isfile(os.path.join(args.game_dir, "DW6_WIN.exe")):
            raise SystemExit(f"{args.game_dir} does not contain DW6_WIN.exe")
        out_dir = args.out or os.path.join(args.game_dir, "mods", "movie")
        os.makedirs(out_dir, exist_ok=True)
        copied = 0
        for name, (src, start, length) in sorted(movies.items()):
            dest = os.path.join(out_dir, name.rsplit("/", 1)[1].lower() if folder else name.rsplit("/", 1)[1])
            if not args.force and os.path.exists(dest) and os.path.getsize(dest) == length:
                continue
            if folder:
                with open(src, "rb") as sf:
                    copy_range(sf, 0, length, dest, name)
            else:
                copy_range(f, start, length, dest, name)
            copied += 1
            print(f"  {name} ({length / 2**20:.1f} MiB)")
        print(f"{copied} copied, {len(movies) - copied} already present -> {out_dir}")
    finally:
        if f:
            f.close()


if __name__ == "__main__":
    sys.exit(main())
