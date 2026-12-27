"""Test: Orochi's own weapon (Warriors Orochi 3 Ultimate) in Lu Bu's hands, with the moves of orochi_chain.py.

  python -I tools/wo3u/orochi_weapon.py <WO3U folder> <stock DW6 files> <WeaponData.bin> <WeaponModelData.bin> <out folder>
  <stock DW6 files> = folder with the extracted action/unit/motion/16Ryofu.bin and action/unit/model/P16_Ryofu.g1m.
  <WeaponData.bin>, <WeaponModelData.bin> = the tables the game uses NOW (mods/action/weapon/model, if the PS2 officers
  are installed).  Only Lu Bu's rows change in the copies.

Writes a tree for mods/tests/orochi_chain/: motion file, three weapon models and textures (all three of Lu Bu's weapons
look the same), both tables.  Reads the player's own files only; the output is game data, never commit it.
docs/re/import_orochi.md, "Test build, part 3".
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', x) for x in ('weapon', 'g1t', 'anim')]
import g1m_write  # noqa: E402
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402
import orochi_chain  # noqa: E402
import wo3u  # noqa: E402

WEAPON = 10587                                      # LINKFILE_000
ROWS = {48: 51, 49: 52, 50: 53}                     # Lu Bu: WeaponData row -> weapon model
NAMES = {51: 'W051_Ryofu0', 52: 'W052_Ryofu1', 53: 'W053_Ryofu2'}
NONE = 0xFF
# Hit box: shaft from end to end; sideways about half of the blade (it reaches 149), as stock boxes of one-sided blades.
BOX = (-48.0, -4.0, -15.0, 255.0, 8.0, 90.0)


def split(entry):
    """a weapon entry of WO3U: u32 count, count sizes, padding; the parts lie one behind the other from 0x40"""
    n = struct.unpack_from('<I', entry)[0]
    at, out = 4 + 4 * n + 63 & ~63, []
    for size in struct.unpack_from('<%dI' % n, entry, 4):
        if size:
            out.append(entry[at:at + size])
            at += size
    if len(out) != 2 or out[0][:4] != b'_M1G' or out[1][:4] != b'GT1G' or at > len(entry):
        raise ValueError('entry %d is not a weapon with one model and one texture' % WEAPON)
    return out


def geometry(model):
    """[(see-through?, vertices (place, normal, colour, uv), triangles)] of a GM1G 4400 with one joint"""
    at, _, n = struct.unpack_from('<3I', model, 12)
    for _ in range(n):
        magic, version, size = struct.unpack_from('<4s4sI', model, at)
        if magic == b'GM1G':
            break
        at += size
    if magic != b'GM1G' or version != b'4400':
        raise ValueError('no mesh of the known kind')
    end, at, sec = at + size, at + 48, {}
    while at < end:
        kind, size, count = struct.unpack_from('<3I', model, at)
        sec[kind] = count, model[at + 12:at + size]
        at += size

    buffers, at = [], 0
    count, raw = sec[0x10004]
    for _ in range(count):
        stride, nv = struct.unpack_from('<2I', raw, at + 4)
        buffers.append((stride, nv, raw[at + 16:at + 16 + stride * nv]))
        at += 16 + stride * nv
    layouts, at = [], 0
    count, raw = sec[0x10005]
    for _ in range(count):
        refs = struct.unpack_from('<%dI' % struct.unpack_from('<I', raw, at)[0], raw, at + 4)
        at += 4 + 4 * len(refs)
        n = struct.unpack_from('<I', raw, at)[0]
        fields = {}
        for k in range(n):
            _, offset, kind, _, use, layer = struct.unpack_from('<2H4B', raw, at + 4 + 8 * k)
            fields.setdefault(use, (offset, kind))
        layouts.append((refs[0], fields))
        at += 4 + 8 * n
    indices, at = [], 0
    count, raw = sec[0x10007]
    for _ in range(count):
        n, bits = struct.unpack_from('<2I', raw, at)
        if bits != 16:
            raise ValueError('unexpected index size')
        indices.append(struct.unpack_from('<%dH' % n, raw, at + 12))
        at += 12 + (2 * n + 3 & ~3)
    out = []
    count, raw = sec[0x10008]
    for k in range(count):
        s = struct.unpack_from('<14I', raw, 56 * k)
        if s[9] != 3:
            raise ValueError('not a triangle list')
        buffer, fields = layouts[s[1]]
        stride, nv, data = buffers[buffer]
        if [fields[u][1] for u in (0, 3, 10, 5)] != [2, 2, 13, 1]:
            raise ValueError('unexpected vertex fields')
        idx = indices[s[7]][s[12]:s[12] + s[13]]
        used = sorted(set(idx))
        new = {v: i for i, v in enumerate(used)}
        get = lambda v, use, form: struct.unpack_from(form, data, v * stride + fields[use][0])  # noqa: E731
        vertices = [(get(v, 0, '<3f'), get(v, 3, '<3f'), get(v, 10, '<4B'), get(v, 5, '<2f')) for v in used]
        triangles = [tuple(new[v] for v in idx[i:i + 3]) for i in range(0, len(idx), 3)]
        out.append((bool(s[0] & 8), vertices, [t for t in triangles if len(set(t)) == 3]))
    return out


def convert_model(model):
    parts = sorted(geometry(model), key=lambda p: p[0])
    out = g1m_write.write(g1m_write.build_rigid(
        [{'verts': v, 'idx': g1m_write.build_strip(t), 'alpha': see} for see, v, t in parts]))
    back = g1m_write.sections(g1m_write.parse(out))
    for (_, _, triangles), strip in zip(parts, back[0x10007]):
        turn = lambda t: min(t, t[1:] + t[:1], t[2:] + t[:2])  # noqa: E731
        if sorted(map(turn, triangles)) != sorted(map(turn, g1m_write.strip_triangles(strip['idx']))):
            raise ValueError('the strip has other triangles than the list')
    return out


def convert_texture(g1t):
    """the colour page (DXT5, one level) with the seven levels and the header of a stock weapon texture"""
    table = struct.unpack_from('<I', g1t, 12)[0]
    at = table + struct.unpack_from('<I', g1t, table)[0]
    size = g1t[at + 2]
    if g1t[:8] != b'GT1G0600' or g1t[at + 1] != 0x5B or size not in (0x88, 0x78):
        raise ValueError('not a DXT5 page of 256 x 256 or 256 x 128')
    w, h = 1 << (size & 15), 1 << (size >> 4)
    at += 8 + struct.unpack_from('<I', g1t, at + 8)[0]
    top = g1t[at:at + w * h]
    rgba = g1t_dump.decode('dxt5', w, h, top)
    pixels = [tuple(rgba[k:k + 4]) for k in range(0, len(rgba), 4)]
    levels = g1t_write.mip_chain(w, h, pixels, 128)
    data = top + b''.join(g1t_write.encode_dxt5(*x) for x in levels[1:])
    body = struct.pack('<I4BI', 4, len(levels) << 4, 8, size, 0, 0x00211000) + data
    return b'GT1G0500' + struct.pack('<6I', 32 + len(body), 32, 1, 0, 0, 1) + body


def tables(data, boxes):
    """both tables with Lu Bu's rows for one weapon in the right hand"""
    if len(data) != 174 * 16 or len(boxes) != 193 * 32:
        raise ValueError('the tables have an unexpected size')
    data, boxes = bytearray(data), bytearray(boxes)
    for row, model in ROWS.items():
        if data[row * 16 + 1] != model:
            raise ValueError('WeaponData row %d is not Lu Bu\'s' % row)
        data[row * 16] = NONE
        struct.pack_into('<6f', boxes, model * 32, *BOX)
    return bytes(data), bytes(boxes)


def main(a):
    if len(a) != 5:
        print(__doc__)
        return 2
    folder, stock, out = a[0], a[1], a[4]
    if wo3u.index(folder, '000')[WEAPON][1] != wo3u.KNOWN[WEAPON][0]:
        print('this version of Warriors Orochi 3 Ultimate has other entry numbers')
        return 1
    read = lambda *p: open(os.path.join(*p), 'rb').read()  # noqa: E731
    motion, info, _ = orochi_chain.build(folder, read(stock, 'action/unit/motion/16Ryofu.bin'),
                                         read(stock, 'action/unit/model/P16_Ryofu.g1m'), True, True)
    model, texture = split(wo3u.read_entry(folder, '000', WEAPON))
    model, texture = convert_model(model), convert_texture(texture)
    data, boxes = tables(read(a[2]), read(a[3]))
    files = {'action/unit/motion/16Ryofu.bin': motion, 'action/weapon/model/WeaponData.bin': data,
             'action/weapon/model/WeaponModelData.bin': boxes}
    for name in NAMES.values():
        files['action/weapon/model/%s.g1m' % name] = model
        files['action/weapon/model/%s.g1t' % name] = texture
    for name, blob in files.items():
        path = os.path.join(out, *name.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(blob)
        print('%9d  %s' % (len(blob), name))
    print('hits changed for one piece: ' + ', '.join('%X' % s for s, _ in info['one piece']))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
