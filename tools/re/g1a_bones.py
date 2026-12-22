"""Max bone id used by the G1A animations in a motion pack (section 2..4) vs the
joint-index table size of G1M models.  G1A header: +0x30 u16 bone_info_count,
+0x32 u16 max_bone_id (layout inferred from the data).
usage: python -I g1a_bones.py <motion.bin> [model.g1m ...]"""
import struct, sys


def cont(d, o=0):
    n = struct.unpack_from('<I', d, o)[0]
    sz = struct.unpack_from('<%dI' % n, d, o + 4)
    p = o + ((n + 4) & ~3) * 4
    out = []
    for s in sz:
        out.append((p, s)); p += s
    return out


d = open(sys.argv[1], 'rb').read()
mx = {}
for k, (p, s) in enumerate(cont(d)):
    if k < 2 or s <= 0x810 and struct.unpack_from('<I', d, p)[0] == 0x200 and not any(struct.unpack_from('<512I', d, p + 4)):
        continue
    for slot, (q, t) in enumerate(cont(d, p)):
        if t and d[q:q + 4] == b'_A1G':
            mx[(k, slot)] = struct.unpack_from('<H', d, q + 0x32)[0]
if mx:
    top = max(mx.values())
    print('%s: %d G1A, max bone id %d (slots at max: %s)' % (sys.argv[1], len(mx), top,
          [s for s, v in mx.items() if v == top][:8]))
for m in sys.argv[2:]:
    g = open(m, 'rb').read()
    i = g.find(b'SM1G')
    off, unk, jc, jic, layer = struct.unpack_from('<IIHHH', g, i + 12)
    idx = struct.unpack_from('<%dH' % jic, g, i + 0x18 + 4) if False else None
    print('%s: joints %d, joint-index entries %d' % (m, jc, jic))
