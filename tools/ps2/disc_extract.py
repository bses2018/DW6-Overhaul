"""Copy root files of the PS2 DVD (SLUS-21774, dual layer) into a folder: what extracted/ps2_disc holds.

    python -I disc_extract.py "Dynasty Warriors 6 PS2.iso" extracted/ps2_disc [NAME ...]
    (the first argument may also be a folder that already holds the disc's root files)

Without names it copies the files the tools read: the ELF, SYSTEM.CNF and the LINKVOI/LINKBGM/LINKSE archives,
plus the LINKMOV0/1 index files (movies.py reads the movie data straight from the ISO or the disc folder's
LINKMOV0/1.BIN, so those, 3.1 and 3.6 GB, are left out; name them to copy them). The two index files are only
needed for the PS2 movies: a disc folder without them still gives the rest (a note is printed). Both layers' root
directories are searched (layer 1 starts at movies.L1_BASE). A file that already exists with the right size is
skipped. Standard library only.
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import movies  # noqa: E402

DEFAULT = ['SLUS_217.74', 'SYSTEM.CNF', 'LINKVOI.IDX', 'LINKVOI.BIN', 'LINKBGM.IDX', 'LINKBGM.BIN',
           'LINKSE.IDX', 'LINKSE.BIN', 'LINKMOV0.IDX', 'LINKMOV1.IDX']
MOVIES_ONLY = {'LINKMOV0.IDX', 'LINKMOV1.IDX'}      # optional in a disc folder: only the PS2 movies need them


def root_files(iso):
    """{NAME: (absolute sector, size)} over both layers (layer 0 wins on a name clash)."""
    with open(iso, 'rb') as f:
        out = movies.iso_files(f, 0)
        try:
            for k, v in movies.iso_files(f, movies.L1_BASE).items():
                out.setdefault(k, v)
        except ValueError:  # single-layer image: no volume at the layer-1 base
            pass
    return {k.upper(): v for k, v in out.items()}


def extract(iso, dest, names=None):
    optional = set() if names else MOVIES_ONLY
    names = [n.upper() for n in (names or DEFAULT)]
    if os.path.isdir(iso):          # already a folder of the disc's root files: copy them
        os.makedirs(dest, exist_ok=True)
        have = {n.upper(): n for n in os.listdir(iso)}
        skip = [n for n in names if n not in have and n in optional]
        if skip:
            print('not in %s: %s (only the PS2 movies need them)' % (iso, ', '.join(skip)))
            names = [n for n in names if n not in skip]
        missing = [n for n in names if n not in have]
        if missing:
            raise SystemExit('not in %s: %s' % (iso, ', '.join(missing)))
        for n in names:
            src, dst = os.path.join(iso, have[n]), os.path.join(dest, n)
            if os.path.abspath(src) != os.path.abspath(dst) and not (os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(src)):
                shutil.copyfile(src, dst)
        return 0
    files = root_files(iso)
    missing = [n for n in names if n not in files]
    if missing:
        raise SystemExit('not in the ISO root: %s' % ', '.join(missing))
    os.makedirs(dest, exist_ok=True)
    with open(iso, 'rb') as f:
        for n in names:
            sec, size = files[n]
            dst = os.path.join(dest, n)
            if os.path.exists(dst) and os.path.getsize(dst) == size:
                print('%-14s %11d  exists' % (n, size))
                continue
            f.seek(sec * movies.SECTOR)
            left = size
            with open(dst + '.part', 'wb') as o:
                while left:
                    b = f.read(min(left, 1 << 22))
                    if not b:
                        raise SystemExit('%s: ISO truncated' % n)
                    o.write(b)
                    left -= len(b)
            os.replace(dst + '.part', dst)
            print('%-14s %11d  copied' % (n, size))
    return 0


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    return extract(argv[0], argv[1], argv[2:] or None)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
