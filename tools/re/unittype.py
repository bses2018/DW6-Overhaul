"""Dump common/unittype.bin: 467 records x 18 s32 (0x48 B), copied by
FUN_00423f10 into the table at VA 0x76AC28 (accessor FUN_00423e90).
usage: python -I unittype.py <unittype.bin> [first] [last]"""
import struct, sys
d = open(sys.argv[1], 'rb').read()
n = len(d) // 0x48
a = int(sys.argv[2]) if len(sys.argv) > 2 else 0
b = int(sys.argv[3]) if len(sys.argv) > 3 else n - 1
print('records', n, 'rem', len(d) % 0x48)
print('idx  ' + ' '.join('%5s' % ('f%d' % i) for i in range(18)))
for i in range(a, b + 1):
    r = struct.unpack_from('<18i', d, i * 0x48)
    print('%3d: ' % i + ' '.join('%5d' % x for x in r))
