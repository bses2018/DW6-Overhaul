"""Sharp 2x versions of the officers' pictures that the stock texture run does not reach: the portrait on the loading screen, on the
screen after a battle and in the station (texture 0 of the officer's menu pack), and the face beside a message.

  python -I tools/upscale/officer_pictures.py <mods folder> <output folder> [<file>[:<texture>] ...]

<file>, below the mods folder: a menu pack (guests/<officer>/chara<n>.lzp, movesets/<officer>/<set>/cards.lzp, ui/chara/chara<n>.lzp),
ui/station_e.lzp, or another bank with DXT5 pages.  Without files: every pack of an added officer, their sets, the packs and the
narration pictures of the six officers with PS2 weapons, and ui/station_e.lzp.  Writes only the 2x files, under the names the pages have.

Two cases:
- The page has a 2x version, but the converters drew a small picture into it, several times as large as it is (IN_PACK, IN_FACES).  This place
  goes back to the size of its source, through Real-ESRGAN, and into the page again.  The rest stays as it is, byte for byte.
- The page has none: Meng Huo's pack and the packs with PS2 weapons.  The whole page goes through Real-ESRGAN, as the stock ones did.

A place must not go through twice; the file does not tell whether it did.  The installer keeps a record (sharpen_pictures in mgr_mods.py).
One picture at a time, about six seconds each.  Needs dw6tex.exe and Real-ESRGAN, as select_portraits.py does.
"""
import glob
import os
import re
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import select_portraits as sp  # noqa: E402
import upscale as up  # noqa: E402

# The model of the stock officers' portraits, so that all look alike on these screens; the other one is for the alpha channel
# (docs/re/texture_upscale.md 4.1).  With it on the colours too, eyes and lips get drawn outlines.
PAINTED, FLAT = 'realesrgan-x4plus', 'realesrgan-x4plus-anime'
PORTRAIT = 0, 0, 712, 712               # in a menu pack
STATION, FACES, FACE = 'ui/station_e.lzp', 42, (256, 128)       # the faces of officers 43 and up; one line has four
STOCK_FACES, OROCHI = 30, 62            # his face has a free cell of the stock sheet
FROM_WO3U = 'orochi', 'jiangwei', 'daqiao', 'orochix', 'daji', 'kiyomori', 'wukong', 'tadakatsu', 'keiji'      # officers 42-50
# how much larger than its source a picture stands in the 2x page: tools/newchars/art.py, tools/wo3u/orochi_art.py (`posed`)
IN_PACK, IN_FACES, GROW = 4.0, 1.92, {'daqiao': .95}
# the menu files with a picture of an officer, of those the mods bring
BANK = re.compile(r'guests/\w+/chara\d+\.lzp$|movesets/\w+/\w+/cards\.lzp$|ui/station_e\.lzp$')
PS2_WEAPONS = 20, 22, 23, 27, 30, 40


def esrgan(rgb, alpha, tmp, model):
    """two pictures -> the same four times as large"""
    out = []
    for path, name in ((rgb, model), (alpha, FLAT)):
        out.append(os.path.join(tmp, 'large_' + os.path.basename(path)))
        sp.run(sp.ESRGAN, '-i', path, '-o', out[-1], '-n', name, '-s', 4, '-f', 'png')
    return out


def dxt5(rgb, alpha, w, h, tmp):
    raw = os.path.join(tmp, 'part.bin')
    sp.run(sp.TOOL, 'convert', '--rgb', rgb, '--alpha', alpha, '--size', '%dx%d' % (w, h), '--filter', 'lanczos3', '--alpha-mode',
           'smooth', '--mips', 1, '--fmt', 'dxt5', '--raw', raw)
    with open(raw, 'rb') as f:
        return f.read()


def whole(page, w, h, tmp, model=PAINTED):
    """a page of the game -> its 2x version"""
    p = [os.path.join(tmp, n) for n in ('page.bin', 'rgb.png', 'alpha.png')]
    with open(p[0], 'wb') as f:
        f.write(page)
    sp.run(sp.TOOL, 'decode', p[0], 0, 'dxt5', w, h, '--rgb', p[1], '--alpha', p[2], '--bleed')
    return bytearray(dxt5(*esrgan(p[1], p[2], tmp, model), 2 * w, 2 * h, tmp))


def place(two, w, box, drawn, tmp, model=PAINTED):
    """a place (x, y, width, height at 1x) of a 2x page with a picture that stands there `drawn` times as large as it was"""
    p = {n: os.path.join(tmp, n) for n in ('two.bin', 'rgb.png', 'alpha.png', 'small.png', 'small_rgb.png', 'small_alpha.png')}
    with open(p['two.bin'], 'wb') as f:
        f.write(two)
    x, y, bw, bh = (2 * v for v in box)
    sp.run(sp.TOOL, 'decode', p['two.bin'], 0, 'dxt5', 2 * w, len(two) // (2 * w), '--rgb', p['rgb.png'], '--alpha', p['alpha.png'], '--bleed')
    sp.run(sp.TOOL, 'convert', '--rgb', p['rgb.png'], '--alpha', p['alpha.png'], '--crop', '%d,%d,%d,%d' % (x, y, bw, bh), '--size',
           '%dx%d' % (round(bw / drawn), round(bh / drawn)), '--filter', 'lanczos3', '--alpha-mode', 'smooth', '--fmt', 'rgba8', '--png', p['small.png'])
    sp.run(sp.TOOL, 'split', p['small.png'], '--rgb', p['small_rgb.png'], '--alpha', p['small_alpha.png'], '--bleed')
    part = dxt5(*esrgan(p['small_rgb.png'], p['small_alpha.png'], tmp, model), bw, bh, tmp)
    sp.paste(two, 2 * w, x, y, sp.blocks(part, bw, 0, 0, bw, bh))


def places(rel, texture, w, h, data):
    """[(box, times)] of the pictures from Warriors Orochi 3 Ultimate on a page"""
    parts = rel.split('/')
    if parts[0] in ('guests', 'movesets'):
        return [(PORTRAIT, IN_PACK * GROW.get(parts[1], 1))] if texture == 0 and parts[1] in FROM_WO3U else []
    if rel != STATION or texture not in (FACES, STOCK_FACES):
        return []
    cells = ((n, FROM_WO3U[n + 1]) for n in range(len(FROM_WO3U) - 1)) if texture == FACES else ((OROCHI, 'orochi'),)
    boxes = [((n % 4 * FACE[0], n // 4 * FACE[1], *FACE), IN_FACES * GROW.get(who, 1)) for n, who in cells]
    return [b for b in boxes if any(any(row) for row in sp.blocks(data, w, *b[0]))]


def pages(path):
    """[(number, name of the 2x file, width, height, data)] of the DXT5 pages of a bank"""
    with open(path, 'rb') as f:
        buf = up.unwrap(f.read())
    return [(r['index'], '%s_dxt5_%dx%d.dds' % (up.key_of(r['fmt'], r['w'], r['h'], sp.zlib.crc32(d) & 0xFFFFFFFF).split('_')[0], r['w'], r['h']),
             r['w'], r['h'], d) for b in up.find_banks(buf) for r in b['records'] if r['fmt'] == 'dxt5'
            for d in [buf[r['data']:r['data'] + r['level0']]]]


def textures(rel):
    """the folder of the 2x versions: a set has its own"""
    return rel.rsplit('/', 1)[0] + '/textures' if rel.startswith('movesets/') else 'textures'


def header(w, h, size):
    head = struct.pack('<4s7I44x', b'DDS ', 124, 0xA1007, h, w, size, 0, 1)
    return head + struct.pack('<2I4s20x4I4x', 32, 4, b'DXT5', 0x1000, 0, 0, 0)


def wanted(path, rel, find, only=None):
    """What there is to do for the bank `rel`, which lies at `path`: [(number, 2x file below the mods folder, width, height, data,
    places, path of the 2x file there is, or None)].  find: that file below the mods folder -> its path, or None"""
    out = []
    for n, name, w, h, data in pages(path):
        if only is not None and n != only or only is None and rel == STATION and n not in (FACES, STOCK_FACES):
            continue
        target = textures(rel) + '/' + name
        there, boxes = find(target), places(rel, n, w, h, data)
        if boxes if there else rel != STATION:
            out.append((n, target, w, h, data, boxes, there))
    return out


def sharpen(mods, out, rel, only=None):
    """-> [2x file made, below the mods folder]"""
    def find(target):
        p = os.path.join(mods, *target.split('/'))
        return p if os.path.isfile(p) else None
    made = []
    for n, name, w, h, data, boxes, path in wanted(os.path.join(mods, *rel.split('/')), rel, find, only):
        with tempfile.TemporaryDirectory() as tmp:
            if path:
                with open(path, 'rb') as f:
                    old = f.read()
                if len(old) != 128 + 4 * len(data) or struct.unpack_from('<2I', old, 12) != (2 * h, 2 * w):
                    print('%s: left as it is, its large version is not a 2x one' % name)
                    continue
                head, two = old[:128], bytearray(old[128:])
            else:
                two = whole(data, w, h, tmp)
                head = header(2 * w, 2 * h, len(two))
            for box, times in boxes:
                place(two, w, box, times, tmp)
        target = os.path.join(out, *name.split('/'))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, 'wb') as f:
            f.write(head + bytes(two))
        made.append(name)
        print('%s, texture %d: %s%s' % (rel, n, name, '' if path else ' (new)'), flush=True)
    return made


def everything(mods):
    found = [p for pattern in ('guests/*/chara*.lzp', 'movesets/*/*/cards.lzp') for p in glob.glob(os.path.join(mods, *pattern.split('/')))]
    found += [os.path.join(mods, 'ui', d, 'chara%02d.lzp' % n) for d in ('chara', 'narration') for n in PS2_WEAPONS]
    return [os.path.relpath(p, mods).replace('\\', '/') for p in found + [os.path.join(mods, *STATION.split('/'))] if os.path.isfile(p)]


def main(mods, out, files=()):
    missing = [n for n, path in (('dw6tex.exe', sp.TOOL), ('Real-ESRGAN', sp.ESRGAN)) if not os.path.isfile(path)]
    if missing:
        raise SystemExit('%s not found: the pictures stay as they are' % ' and '.join(missing))
    for f in files or everything(mods):
        rel, _, only = f.partition(':')
        sharpen(mods, out, rel, int(only) if only else None)


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
