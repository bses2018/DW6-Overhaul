"""PS2 movie archives (LINKMOV0/LINKMOV1) of Dynasty Warriors 6 (SLUS-21774).

The disc is a dual-layer DVD9. Layer 0 holds LINKMOV0.BIN; layer 1 has its own
ISO9660 volume (descriptor at absolute sector 1975056, so the layer's LBA 0 is
absolute sector 1975040) that holds LINKMOV1.BIN. Both .IDX files use the
"SM4L" index (see docs/formats/linkdata.md): u32 count, u32 total sectors,
then [sector_offset, sector_count, size, 0] per entry.

Each entry is an MPEG-2 program stream (PS2 PSS: pack 0x000001BA, MPEG-2 video
plus Sony ADPCM audio in private stream 1). Archive index n = LINKMOV0[n] for
n < 116, else LINKMOV1[n - 116]. This is NOT the logical movie id the game
uses (PC ids); movie_ids.py maps logical id -> archive index. Output files are
named movieNNN.pss by archive index.

The disc may also be an extracted folder of its files: then the movies are read from LINKMOV0.BIN and
LINKMOV1.BIN in that folder (offset in each .BIN = index sector * 2048). LINKMOV1.BIN is on the second layer, so
a folder copied from a single-layer read lacks it: then the PS2 movies need the full dual-layer ISO or that file.

usage:
  python -I movies.py list    <ps2.iso | disc folder> <ps2_disc dir>
  python -I movies.py extract <ps2.iso | disc folder> <ps2_disc dir> <out dir> [ids, e.g. 192-256]
(<ps2_disc dir> holds LINKMOV0/1.IDX, as disc_extract.py writes it; for a disc folder, its own .IDX files are used
when the ps2_disc dir has none.)
"""
import os
import struct
import sys

SECTOR = 2048
L1_BASE = 1975040  # absolute sector of layer 1's LBA 0


def iso_files(f, base):
    f.seek((base + 16) * SECTOR)
    pvd = f.read(SECTOR)
    if pvd[1:6] != b'CD001':
        raise ValueError('no ISO9660 volume at sector %d' % (base + 16))
    lba, size = struct.unpack_from('<I', pvd, 158)[0], struct.unpack_from('<I', pvd, 166)[0]
    f.seek((base + lba) * SECTOR)
    d = f.read(size)
    out, p = {}, 0
    while p < len(d):
        n = d[p]
        if n == 0:
            p = (p // SECTOR + 1) * SECTOR
            continue
        r = d[p:p + n]
        name = r[33:33 + r[32]].decode('latin1').split(';')[0]
        out[name] = (base + struct.unpack_from('<I', r, 2)[0], struct.unpack_from('<I', r, 10)[0])
        p += n
    return out


def read_idx(path):
    return parse_idx(open(path, 'rb').read())


def parse_idx(d):
    mag, cnt = struct.unpack_from('<4sI', d, 0)
    assert mag == b'SM4L'
    return [struct.unpack_from('<4I', d, 16 + i * 16) for i in range(cnt)]


ARCHIVES = ('LINKMOV0', 'LINKMOV1')
MISSING_L1 = ('the folder has no LINKMOV1.BIN, the movie file of the disc\'s second layer: the PS2 movies need the '
              'full dual-layer ISO, or that file copied into the folder')


def folder_names(folder):
    """{NAME.EXT upper case: path} of a folder's files."""
    return {n.upper(): os.path.join(folder, n) for n in os.listdir(folder)}


def folder_status(folder):
    """(True, None) when a disc folder holds both movie archives with their indexes and every entry fits in its
    .BIN; else (False, reason)."""
    names = folder_names(folder)
    for name in ARCHIVES:
        miss = [name + e for e in ('.BIN', '.IDX') if name + e not in names]
        if miss:
            if name == 'LINKMOV1' and miss == ['LINKMOV1.BIN']:
                return False, MISSING_L1
            return False, 'the folder has no %s' % ' / '.join(miss)
        try:
            need = max((sec * SECTOR + size for sec, _n, size, _f in read_idx(names[name + '.IDX'])), default=0)
        except (AssertionError, struct.error, OSError) as ex:
            return False, '%s.IDX is not a movie index (%s)' % (name, ex or type(ex).__name__)
        have = os.path.getsize(names[name + '.BIN'])
        if have < need:
            return False, '%s.BIN is %d bytes, its index needs %d: an incomplete copy' % (name, have, need)
    return True, None


def sources(src, disc_dir):
    """[(archive name, file the movie bytes are in, byte offset of the archive in that file, its index entries)].
    The index comes from <disc_dir>, else from the disc (both .IDX files are in layer 0's root, or in the folder)."""
    if os.path.isdir(src):
        names = folder_names(src)
        out = []
        for name in ARCHIVES:
            if name + '.BIN' not in names:
                raise SystemExit(MISSING_L1 if name == 'LINKMOV1' else 'the folder has no %s.BIN' % name)
            idx = os.path.join(disc_dir, name + '.IDX')
            if not os.path.isfile(idx):
                idx = names.get(name + '.IDX')
            if not idx:
                raise SystemExit('no %s.IDX in %s or %s' % (name, disc_dir, src))
            out.append((name, names[name + '.BIN'], 0, read_idx(idx)))
        return out
    out = []
    with open(src, 'rb') as f:
        l0 = iso_files(f, 0)
        try:
            l1 = iso_files(f, L1_BASE)
        except (ValueError, struct.error):
            raise SystemExit('no second layer in %s: LINKMOV1.BIN is on layer 1, so the PS2 movies need a full '
                             'dual-layer dump' % src)
        for name, files in (('LINKMOV0', l0), ('LINKMOV1', l1)):
            idx = os.path.join(disc_dir, name + '.IDX')
            if os.path.isfile(idx):
                entries = read_idx(idx)
            else:
                sec, size = l0[name + '.IDX']
                f.seek(sec * SECTOR)
                entries = parse_idx(f.read(size))
            out.append((name, src, files[name + '.BIN'][0] * SECTOR, entries))
    return out


def movies(iso, disc_dir):
    """Return [(movie_id, file, byte offset in that file, size)]: the ISO and an absolute offset, or a disc
    folder's LINKMOVn.BIN and the offset inside it."""
    out = []
    for name, path, base, entries in sources(iso, disc_dir):
        if base == 0 and entries:       # a folder's .BIN: refuse a truncated copy with a clear message
            need = max(sec * SECTOR + size for sec, _n, size, _f in entries)
            if os.path.getsize(path) < need:
                raise SystemExit('%s is %d bytes, its index needs %d: an incomplete copy' % (path, os.path.getsize(path), need))
        for sec, _n, size, _fl in entries:
            out.append((len(out), path, base + sec * SECTOR, size))
    return out


def scr_seconds(pack):
    # MPEG-2 pack header SCR base (33 bits) at bytes 4..9
    b = pack[4:10]
    base = ((b[0] >> 3) & 7) << 30 | (b[0] & 3) << 28 | b[1] << 20 | (b[2] >> 3) << 15 | (b[2] & 3) << 13 | b[3] << 5 | b[4] >> 3
    return base / 90000.0


def duration(f, off, size):
    f.seek(off)
    first = f.read(16)
    tail_len = min(size, 1 << 20)
    f.seek(off + size - tail_len)
    tail = f.read(tail_len)
    i = tail.rfind(b'\x00\x00\x01\xba')
    if first[:4] != b'\x00\x00\x01\xba' or i < 0:
        return None
    return scr_seconds(tail[i:i + 16]) - scr_seconds(first)


def main():
    cmd, iso, disc = sys.argv[1:4]
    ms = movies(iso, disc)
    files = {}

    def fh(path):
        if path not in files:
            files[path] = open(path, 'rb')
        return files[path]
    if cmd == 'list':
        for mid, path, off, size in ms:
            print('%3d %11d %8.2f s' % (mid, size, duration(fh(path), off, size) or -1))
    elif cmd == 'extract':
        out = sys.argv[4]
        want = set(range(len(ms)))
        if len(sys.argv) > 5:
            want = set()
            for part in sys.argv[5].split(','):
                a, _, b = part.partition('-')
                want.update(range(int(a), int(b or a) + 1))
        os.makedirs(out, exist_ok=True)
        for mid, path, off, size in ms:
            if mid not in want:
                continue
            f = fh(path)
            f.seek(off)
            with open(os.path.join(out, 'movie%03d.pss' % mid), 'wb') as o:
                left = size
                while left:
                    chunk = f.read(min(left, 1 << 24))
                    if not chunk:
                        raise SystemExit('movie%03d: %s ends early' % (mid, path))
                    o.write(chunk)
                    left -= len(chunk)
            print('movie%03d.pss %d' % (mid, size))
    for f in files.values():
        f.close()


if __name__ == '__main__':
    main()
