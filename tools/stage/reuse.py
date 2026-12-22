"""Asset reuse between PS2 stages: texture-bank TIM2 images and part-3 object models.

Static analysis, standard library only. Run with `python -I`.

    python -I reuse.py tex   [k ...]   share of each stage's TIM2 pixel blocks that occur in other banks
    python -I reuse.py model [k ...]   share of each stage's part-3 model blobs that occur in other stages

Texture bank 1004+k: u32 n, {u16 w, u16 h, u32 off, u32 0, u16 1, u16 4}[n] (16 B), then TIM2 files.
A texture is keyed by the hash of its pixel bytes (palette ignored) and, separately, pixels + palette.
Geometry entry 1032+k, OFS part 3: u32 first_off, ... model table of 48-byte records
{u32 offset, u32 0, u32 flags (0 / 0x200 / 0x80000000), u32 0, f32 bbox_min[4], f32 bbox_max[4]};
the record count is first_off / 48. A model is keyed by the hash of its bytes up to the next offset.
Shared prop textures (884-888) and the PC stage folder are listed for reference.
"""
import collections
import hashlib
import os
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))
import ps2fmt  # noqa: E402

NEW = (23, 24, 25, 26, 27)


def tim2_blobs(d):
    """-> list of (pixel_hash, pixel+clut hash, w, h, bpp) for every TIM2 in d."""
    out = []
    pos = d.find(b'TIM2')
    while pos >= 0:
        cnt, = struct.unpack_from('<H', d, pos + 6)
        p = pos + 16
        for _ in range(max(1, cnt)):
            total, clut_size, img_size, hdr_size = struct.unpack_from('<IIIH', d, p)
            clut_colors, fmt, mip, clut_type, img_type = struct.unpack_from('<HBBBB', d, p + 14)
            w, h = struct.unpack_from('<HH', d, p + 20)
            img = d[p + hdr_size:p + hdr_size + img_size]
            clut = d[p + hdr_size + img_size:p + hdr_size + img_size + clut_size]
            out.append((hashlib.md5(img).hexdigest(), hashlib.md5(img + clut).hexdigest(), w, h, img_type))
            p += total
        pos = d.find(b'TIM2', max(p, pos + 4))
    return out


def models(k):
    d = ps2fmt.load(1032 + k)
    o, s = ps2fmt.parse_ofs(d)[3]
    p = d[o:o + s]
    first, = struct.unpack_from('<I', p, 0)
    n = first // 48
    recs = [struct.unpack_from('<4I8f', p, 48 * i) for i in range(n)]
    offs = [r[0] for r in recs] + [s]
    out = []
    for i in range(n):
        blob = p[offs[i]:offs[i + 1]]
        out.append((hashlib.md5(blob).hexdigest(), len(blob), recs[i][2], recs[i][4:12]))
    return out


def report(kind, per, ks):
    allk = list(per)
    for k in ks:
        mine = per[k]
        others = collections.defaultdict(set)
        for j in allk:
            if j == k:
                continue
            for key in set(per[j]):
                others[key].add(j)
        hit = [m for m in mine if m in others]
        by_src = collections.Counter(j for m in set(hit) for j in others[m])
        base_hit = [m for m in mine if any(j == "shared" or j < 23 for j in others.get(m, ()))]
        print('stage %d: %d %s, %d unique; %d (%.0f%%) occur in another stage, %d (%.0f%%) in a base map 0-22; top sources %s' % (
            k, len(mine), kind, len(set(mine)), len(hit), 100.0 * len(hit) / max(1, len(mine)),
            len(base_hit), 100.0 * len(base_hit) / max(1, len(mine)), by_src.most_common(5)))


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    ks = [int(x) for x in a[1:]] or list(NEW)
    if a[0] == 'tex':
        per_px, per_full = {}, {}
        for k in range(28):
            b = tim2_blobs(ps2fmt.load(1004 + k))
            per_px[k] = [x[0] for x in b]
            per_full[k] = [x[1] for x in b]
        shared = []
        for e in range(884, 889):
            shared += [x[0] for x in tim2_blobs(ps2fmt.load(e))]
        per_px['shared'] = shared
        print('-- pixel data only (palette ignored); "shared" = prop banks 884-888')
        report('textures', per_px, [k for k in ks])
        print('-- pixels + palette')
        report('textures', per_full, ks)
        print('-- calibration (base maps):')
        report('textures', per_px, [1, 7, 20, 21])
    elif a[0] == 'model':
        per = {}
        for k in range(28):
            per[k] = [m[0] for m in models(k)]
        report('models', per, ks)
        print('-- calibration (base maps):')
        report('models', per, [1, 7, 20, 21])


if __name__ == '__main__':
    main()
