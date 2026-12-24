"""Put Empires' real projectile effects on the six PS2 characters (Zhang He, Yue Ying, Ma Chao, Taishi Ci).

  python -I tools/ps3/effects_ps3.py <iso|folder> <extracted/pc> <base mods folder> <out mods folder>

The PS2 kits (tools/moveset/build_kits.py) need only the PS2 disc and give these bullets the closest
PC effect. With an Empires disc this layer goes on top of them: it changes the effect number of each bullet
row (and the size of Yue Ying's bolts) and adds the effects to unused slots of the PC bank. menghuo_kit.py uses the
same functions. See docs/re/character_import.md section 10.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import empires  # noqa: E402
import g1fx_ps3  # noqa: E402
import g1m_ps3  # noqa: E402

PS3_TEXTURES, PS3_COUNTS, PS3_INDEX, PS3_BANK = 690, 692, 693, 694   # effg1t, efffix, effg1eidx, effg1e
PS3_BULLETS = 5515
COUNTS_AT, EFFECTS = 512, 291         # efffix: (count, flags) per effect
BULLETS = 'action/unit/motion/BulletData.bin'

# Empires effect -> PC slot (count 0 in the stock game, used by no bullet row; the slots of SM5MOD)
SIX_EFFECT = {199: 273, 200: 274, 232: 270, 274: 271, 289: 272}
# PC bullet row -> (Empires effect, Empires row that proves it)
SIX_ROW = {75: (199, 75), 76: (200, 76), 77: (200, 77), 82: (289, 82), 179: (232, 179), 180: (232, 180)}
SIX_ROW.update({r: (274, r) for r in (12, 42, 48, 58, 70, 90, 134, 216)})
SIX_ROW[54] = (274, None)             # PS2 row 49, moved; Empires has another bullet there. Same PS2 effect (294) as the rest
BOLT, BOLT_SCALE = 274, 2             # her bolts' size (x 0.1), as on the PS2 and in Empires; the kits' stand-in has another
STAND_IN = 287                        # the kits raise its count, for a stand-in they no longer use


def reader(*roots):
    """read(rel): the file from the first folder that has it."""
    def read(rel):
        for root in roots:
            path = os.path.join(root, rel)
            if os.path.exists(path):
                with open(path, 'rb') as f:
                    return f.read()
        raise SystemExit(f'{rel}: not found in {", ".join(roots)}')
    return read


def write_files(out, files):
    for rel, blob in files.items():
        path = os.path.join(out, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(blob)
        print(f'{len(blob):>9,}  {rel}')


def pack_effects(records, index):
    idx, out = bytearray(index[:8]), bytearray()
    for blob in records:
        idx += struct.pack('<2I', len(out), len(blob))
        out += blob + bytes(-len(blob) % 16)
    return bytes(idx) + index[len(idx):], bytes(out)


def split_textures(bank):
    """Texture records of one PC G1T bank."""
    end, head, count = struct.unpack_from('<3I', bank, 8)
    offs = [head + o for o in struct.unpack_from(f'<{count}I', bank, head)] + [end]
    return [bank[a:b] for a, b in zip(offs, offs[1:])]


def pack_textures(stock, textures):
    """The bank with this list of textures; `stock` gives the header and the per-texture words."""
    head, count = struct.unpack_from('<2I', stock, 12)
    words = stock[28:head] + stock[head - 4:head] * (len(textures) - count)
    head = 28 + len(words)
    offs, pos = [], len(textures) * 4
    for t in textures:
        offs.append(pos)
        pos += len(t)
    return (stock[:8] + struct.pack('<3I', head + pos, head, len(textures)) + stock[20:28] + words
            + struct.pack(f'<{len(offs)}I', *offs) + b''.join(textures))


def add_textures(archive, read, need):
    """effg1t/effg1tidx with Empires' textures appended up to number `need` (same numbers)."""
    index, bank = read('effect/effg1tidx.bin'), read('effect/effg1t.bin')
    n, _, o0, s0, o1, s1 = struct.unpack_from('<6I', index, 0)
    first, second = bank[o0:o0 + s0], bank[o1:o1 + s1]
    textures = split_textures(first)

    def pack(items):
        blob = pack_textures(first, items)
        at = len(blob) + -len(blob) % 16
        whole = blob + bytes(at - len(blob)) + second
        return struct.pack('<6I', n, 0, 0, len(blob), at, s1) + index[24:], whole + bytes(-len(whole) % 16)

    if n != 2 or pack(textures) != (index, bank):
        raise SystemExit('the effect texture bank does not rebuild byte for byte')
    if need < len(textures):
        return {}
    settings = {t[4:8] for t in textures}
    if len(settings) != 1:
        raise SystemExit('the PC effect textures do not share one set of header flags')
    theirs = split_textures(g1m_ps3.convert_g1t(archive.load(PS3_TEXTURES)))
    for k in range(len(textures), need + 1):
        textures.append(theirs[k][:4] + next(iter(settings)) + theirs[k][8:])
    new_index, new_bank = pack(textures)
    return {'effect/effg1tidx.bin': new_index, 'effect/effg1t.bin': new_bank}


def effect_files(archive, read, new_effects):
    """The effect files with Empires' effects {Empires id: PC slot} in unused slots.
    A slot another layer already filled with the same effect is left as it is."""
    counts, index, bank = bytearray(read('effect/efffix.bin')), read('effect/effg1eidx.bin'), read('effect/effg1e.bin')
    records = []
    for k in range(EFFECTS):
        off, size = struct.unpack_from('<2I', index, 8 + k * 8)
        records.append(bank[off:off + size])
    if pack_effects(records, index) != (index, bank):
        raise SystemExit('the effect bank does not rebuild byte for byte')
    ps3_counts, ps3_index, ps3_bank = (archive.load(i) for i in (PS3_COUNTS, PS3_INDEX, PS3_BANK))
    limit, = struct.unpack_from('>I', archive.load(PS3_TEXTURES), 16)
    top = 0
    for src, dst in new_effects.items():
        off, size = struct.unpack_from('>2I', ps3_index, 8 + src * 8)
        blob = g1fx_ps3.convert_g1fx_0017_to_0016(ps3_bank[off:off + size])
        top = max(top, g1fx_ps3.validate_pc_xf1g_strict(blob, f'effect {src}', limit)['max_tex'])
        pool = struct.unpack_from('>2I', ps3_counts, COUNTS_AT + src * 8)
        if not pool[0]:
            raise SystemExit(f'effect {src} has count 0 in Empires')
        if struct.unpack_from('<I', counts, COUNTS_AT + dst * 8)[0] and records[dst] != blob:
            raise SystemExit(f'effect slot {dst} is in use')
        records[dst] = blob
        struct.pack_into('<2I', counts, COUNTS_AT + dst * 8, *pool)
    new_index, new_bank = pack_effects(records, index)
    return {'effect/efffix.bin': bytes(counts), 'effect/effg1eidx.bin': new_index, 'effect/effg1e.bin': new_bank,
            **add_textures(archive, read, top)}


def main():
    if len(sys.argv) != 5:
        print(__doc__)
        return 2
    archive, pc_dir, base, out = empires.Archive(sys.argv[1]), *sys.argv[2:]
    read, stock = reader(base, pc_dir), reader(pc_dir)
    table, ps3 = bytearray(read(BULLETS)), archive.load(PS3_BULLETS)
    for row, (effect, proof) in SIX_ROW.items():
        if table[row * 96:row * 96 + 96] == stock(BULLETS)[row * 96:row * 96 + 96]:
            raise SystemExit(f'bullet row {row} is the stock one: the base folder has no PS2 kits')
        if proof is not None and ps3[proof * 96 + 0x53] + 125 != effect:
            raise SystemExit(f'Empires bullet {proof} does not use effect {effect}')
        table[row * 96 + 0x51] = SIX_EFFECT[effect] - 124
        if effect == BOLT:
            table[row * 96 + 0x52] = BOLT_SCALE
    files = {BULLETS: bytes(table), **effect_files(archive, read, SIX_EFFECT)}
    counts = bytearray(files['effect/efffix.bin'])
    at = COUNTS_AT + STAND_IN * 8
    counts[at:at + 8] = stock('effect/efffix.bin')[at:at + 8]
    files['effect/efffix.bin'] = bytes(counts)
    write_files(out, files)
    return 0


if __name__ == '__main__':
    sys.exit(main())
