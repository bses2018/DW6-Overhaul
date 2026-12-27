"""How large are the pictures of an attack effect?  Reads the effect bank and says, for each effect, the smallest and the
largest sprite, and the same times the size that a bullet row gives it.  Only reads.

  python -I tools/moveset/effect_size.py <folder with effg1e.bin, effg1eidx.bin, efffix.bin> <effect[:size x 0.1]> ...
  python -I tools/moveset/effect_size.py extracted/pc/effect 287:10 224:10

It is for the choice of a stand-in: Yue Ying's bolts had 287 up to release 1.0.2, a wave of 2,200-2,400 units
(docs/re/weapons_hits_effects.md 8.4).
"""
import os
import struct
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'woz'))
import orochi_effects as E  # noqa: E402


def measure(folder, effect):
    """([(width, height)] of all sprites, copies at one time) of one effect of the bank"""
    def read(name):
        with open(os.path.join(folder, name), 'rb') as f:
            return f.read()
    index, counts = read('effg1eidx.bin'), read('efffix.bin')
    at, size = struct.unpack_from('<2I', index, 8 + 8 * effect)
    with open(os.path.join(folder, 'effg1e.bin'), 'rb') as f:
        f.seek(at)
        record = f.read(size)
    found = [struct.unpack_from('<2f', record, m + 12)
             for m in (E.material(record, e) for e in E.sprites(record)) if m is not None]
    return found, struct.unpack_from('<I', counts, 512 + 8 * effect)[0]


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    for word in argv[1:]:
        effect, _, scale = word.partition(':')
        found, copies = measure(argv[0], int(effect))
        times = int(scale or 10) / 10
        low, high = min(min(s) for s in found), max(max(s) for s in found)
        print('effect %s: %d sprites, %g to %g units, at size %.1f: %g to %g; %d at one time; %s'
              % (effect, len(found), low, high, times, round(low * times, 1), round(high * times, 1), copies,
                 ' '.join('%gx%g' % s for s in found)))


if __name__ == '__main__':
    main(sys.argv[1:])
