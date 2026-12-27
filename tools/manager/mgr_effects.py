"""The attack effects of the added officers, put together from what each of them needs (used by mgr_mods.py).

Every officer's effects are made alone, in the clean effect bank (tools/woz/orochi_effects.py): records in effect slots that
nothing else uses, their count in efffix.bin, and textures behind those of the game.  Here all of them go into one bank, on top of
the mods that change the bank for everybody (the Empires effects, Meng Huo).  So any choice of officers can be put together
without making anything again.  A texture that two officers use is there once, and the numbers in the records follow.
Standard library only.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _d in ('ps3', 'woz'):
    _p = os.path.join(os.path.dirname(HERE), _d)
    if _p not in sys.path:
        sys.path.insert(1, _p)

FILES = ('effect/efffix.bin', 'effect/effg1eidx.bin', 'effect/effg1e.bin', 'effect/effg1tidx.bin', 'effect/effg1t.bin')
READS = FILES + ('action/unit/motion/BulletData.bin',)     # what the converter looks at


class Bank:
    def __init__(self, files):
        """files: the bytes of FILES"""
        import effects_ps3 as fx
        import orochi_effects as oe
        self.counts, self.index, bank, self.tidx, tbank = files
        self.counts = bytearray(self.counts)
        self.records = oe.records_of(self.index, bank)
        n, _, o0, s0, o1, s1 = struct.unpack_from('<6I', self.tidx, 0)
        self.first, self.second = tbank[o0:o0 + s0], tbank[o1:o1 + s1]
        self.textures = fx.split_textures(self.first)
        if n != 2 or fx.pack_effects(self.records, self.index) != (self.index, bank) \
                or fx.pack_textures(self.first, self.textures) != self.first:
            raise ValueError('the effect bank does not rebuild byte for byte')

    def count(self, slot):
        import effects_ps3 as fx
        return struct.unpack_from('<2I', self.counts, fx.COUNTS_AT + slot * 8)

    def files(self):
        import effects_ps3 as fx
        index, bank = fx.pack_effects(self.records, self.index)
        blob = fx.pack_textures(self.first, self.textures)
        at = len(blob) + -len(blob) % 16
        whole = blob + bytes(at - len(blob)) + self.second
        tidx = struct.pack('<6I', 2, 0, 0, len(blob), at, len(self.second)) + self.tidx[24:]
        return dict(zip(FILES, (bytes(self.counts), index, bank, tidx, whole + bytes(-len(whole) % 16))))


def compose(base, clean, parts):
    """base: the five files as the other mods leave them; clean: as they are without any mod; parts: [the five files with one
    officer in the clean ones].  Returns {file: bytes}.  An effect that two officers bring stays as the first one has it."""
    import effects_ps3 as fx
    import orochi_effects as oe
    out, clean = Bank(base), Bank(clean)
    game, taken = oe.STOCK_TEXTURES, set()
    for part in parts:
        part = Bank(part)
        for slot in range(fx.EFFECTS):
            if part.records[slot] == clean.records[slot] and part.count(slot) == clean.count(slot) or slot in taken:
                continue
            if out.count(slot)[0]:
                raise ValueError('effect slot %d is in use' % slot)
            taken.add(slot)
            record = bytearray(part.records[slot])
            for m in filter(None, (oe.material(record, e) for e in oe.sprites(record))):
                k, = struct.unpack_from('<H', record, m + 4)
                if k < game:
                    continue
                if len(out.textures) == game:       # the first number after the game's belongs to the Empires effects
                    out.textures.append(out.textures[0])
                picture = part.textures[k]
                if picture not in out.textures[oe.EMPIRES_TEXTURES:]:
                    out.textures.append(picture)
                struct.pack_into('<H', record, m + 4, out.textures.index(picture, oe.EMPIRES_TEXTURES))
            out.records[slot] = bytes(record)
            struct.pack_into('<2I', out.counts, fx.COUNTS_AT + slot * 8, *part.count(slot))
    return out.files()
