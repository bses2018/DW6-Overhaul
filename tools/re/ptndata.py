"""Decode action/unit/motion/PtnData.bin (parsed by FUN_00509c30).
Container: u32 n=5; u32 size[5]; pad to 0x20; sections:
 s0: u8 groups, u8 slots_per_group, u8 variants_per_group, u8 nsets(0x41)
 s1: groups x slots u16 motion-slot ids (0x1ff = end), rows padded to 16 B
 s2: groups x variants u8 (0xff = end), rows padded to 16 B
 s3: 65 motion sets x groups u8 = variant chosen for that set (0xff = none)
 s4: u8 nfiles?, then u16[8] per PtnMotion file: group ids held
usage: python -I ptndata.py <PtnData.bin>"""
import struct, sys
d = open(sys.argv[1], 'rb').read()
n = struct.unpack_from('<I', d)[0]
sz = struct.unpack_from('<%dI' % n, d, 4)
off = ((n + 4) & ~3) * 4  # header words = (n+4)&~3, as the loader computes
S = []
for s in sz:
    S.append(d[off:off + s]); off += s
G, SL, V, NS = S[0][:4]
print('groups', G, 'slots/group', SL, 'variants/group', V, 'sets', NS)
rs = (SL * 2 + 15) // 16 * 16
for g in range(G):
    ids = struct.unpack_from('<%dH' % SL, S[1], g * rs)
    ids = [i for i in ids if i != 0x1ff]
    var = [b for b in S[2][g * 16:g * 16 + V]]
    print('group %2d slots(%d)=%s variants=%s' % (g, len(ids), ids, var))
rw = (G + 15) // 16 * 16
for m in range(NS):
    row = list(S[3][m * rw:m * rw + G])
    print('set %2d: %s' % (m, ' '.join('%3s' % ('-' if x == 255 else x) for x in row)))
print('s4', S[4].hex(' '))
