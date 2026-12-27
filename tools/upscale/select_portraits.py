"""The large portraits of the officer select screen at four times the stock size.

The game draws a portrait of 680 x 512 texels 1.2 times as large on its 1280 x 720 screen (0x5A8A2A..0x5A8AAC), which is
2448 x 1843 pixels at 3840 x 2160: the 2x sheets of the texture pack are stretched 1.8 times there.  This tool writes
textures 2 to 10 of the installed ui/charasel_e.lzp at 8192 x 4096 for mods/textures, under the names they have now.

  python -I tools/upscale/select_portraits.py <mods folder> <output mods folder> [--stock <charasel_e.lzp of the game>]
                                              [--places 8:0,9:2]

--places: only these places of added officers (texture:place), in the sheets they are on; everything else there stays as it is.
A stock sheet comes from the Real-ESRGAN pictures that "upscale.py export" and run_gpu.ps1 left in extracted/upscale/work, or
with --places from the installed larger version.
The place of an added officer is not a stock picture: it is made from the installed sheet.  Its portrait was drawn from a
smaller picture, so it goes back to that size first, then through Real-ESRGAN.  One process at a time, 32 MB for each sheet.
Needs dw6tex.exe and Real-ESRGAN (DW6TEX and DW6_ESRGAN say where), so a graphics card with Vulkan.
"""
import argparse
import os
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import upscale as up  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
TOOL = os.environ.get('DW6TEX') or os.path.join(ROOT, 'build/x86/Release/dw6tex.exe')
ESRGAN = os.environ.get('DW6_ESRGAN') or os.path.join(ROOT, 'external/realesrgan/realesrgan-ncnn-vulkan.exe')
WORK = os.path.join(ROOT, 'extracted/upscale/work/ui_menu')
STOCK = os.path.join(ROOT, 'extracted/pc/ui/charasel_e.lzp')
W, H, CW, CH = 2048, 1024, 680, 512
CELLS = [(c * CW, r * CH) for r in (0, 1) for c in (0, 1, 2)]
# how much larger than its source the art tools drew a portrait into the 2x sheet
# (tools/ps3/menghuo_art.py: 1.54; tools/wo3u/orochi_art.py and tools/newchars/art.py: 3)
DRAWN = {8: 1.54, 9: 3.0, 10: 3.0}


def run(*args):
    args = [*up.tool_cmd(TOOL), *args[1:]] if args[0] == TOOL else args
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True, errors='replace')
    if r.returncode or 'failed' in r.stderr:            # Real-ESRGAN reports a lost device, yet ends with 0
        raise SystemExit('%s failed: %s' % (os.path.basename(str(args[0])), (r.stdout + r.stderr).strip()[-400:]))


def sheets(path):
    buf = up.unwrap(open(path, 'rb').read())
    return {r['index']: buf[r['data']:r['data'] + r['level0']] for b in up.find_banks(buf) for r in b['records']
            if (r['fmt'], r['w'], r['h']) == ('dxt5', W, H)}


def blocks(data, width, x, y, w, h):
    """the DXT5 blocks of a rectangle, row by row"""
    line = width // 4 * 16
    return [data[(y // 4 + r) * line + x // 4 * 16:(y // 4 + r) * line + (x + w) // 4 * 16] for r in range(h // 4)]


def paste(data, width, x, y, rows):
    line = width // 4 * 16
    for r, row in enumerate(rows):
        o = (y // 4 + r) * line + x // 4 * 16
        data[o:o + len(row)] = row


def name(data):
    return '%08x_dxt5_%dx%d' % (zlib.crc32(data) & 0xFFFFFFFF, W, H)


def dds(data):
    head = struct.pack('<4s7I44x', b'DDS ', 124, 0xA1007, 4 * H, 4 * W, len(data), 0, 1)
    return head + struct.pack('<2I4s5I5I', 32, 4, b'DXT5', 0, 0, 0, 0, 0, 0x1000, 0, 0, 0, 0) + data


def stock_sheet(key, tmp):
    rgb, alpha = (os.path.join(WORK, d, key + '.png') for d in ('up', 'up_alpha'))
    if not (os.path.exists(rgb) and os.path.exists(alpha)):
        return None
    raw = os.path.join(tmp, 'sheet.bin')
    run(TOOL, 'convert', '--rgb', rgb, '--alpha', alpha, '--size', '%dx%d' % (4 * W, 4 * H), '--filter', 'lanczos3',
        '--alpha-mode', 'smooth', '--mips', 1, '--fmt', 'dxt5', '--raw', raw)
    return bytearray(open(raw, 'rb').read())


def enlarged(two, tmp):
    """the installed larger version of a sheet at 4x: as it is, or stretched without Real-ESRGAN"""
    with open(two, 'rb') as f:
        d = f.read()
    k = struct.unpack_from('<2I', d, 12)[1] // W
    if k == 4:
        return bytearray(d[128:128 + 16 * W * H])
    rgb, alpha, raw = (os.path.join(tmp, n) for n in ('rgb.png', 'alpha.png', 'sheet.bin'))
    run(TOOL, 'decode', two, 128, 'dxt5', k * W, k * H, '--rgb', rgb, '--alpha', alpha, '--bleed')
    run(TOOL, 'convert', '--rgb', rgb, '--alpha', alpha, '--size', '%dx%d' % (4 * W, 4 * H), '--filter', 'lanczos3',
        '--alpha-mode', 'smooth', '--mips', 1, '--fmt', 'dxt5', '--raw', raw)
    with open(raw, 'rb') as f:
        return bytearray(f.read())


def added(two, index, cell, tmp):
    """the place of an added officer: 2x sheet -> the blocks of 2720 x 2048.  The sheet may also be 4x, from an earlier run"""
    with open(two, 'rb') as f:
        k = struct.unpack_from('<2I', f.read(20), 12)[1] // W
    p = {n: os.path.join(tmp, n) for n in ('rgb.png', 'alpha.png', 'small.png', 'in/rgb.png', 'in/alpha.png', 'out/rgb.png',
                                           'out/alpha.png', 'cell.bin')}
    for d in ('in', 'out'):
        os.makedirs(os.path.join(tmp, d), exist_ok=True)
    x, y = CELLS[cell]
    w, h = (round(2 * v / DRAWN[index]) for v in (CW, CH))
    run(TOOL, 'decode', two, 128, 'dxt5', k * W, k * H, '--rgb', p['rgb.png'], '--alpha', p['alpha.png'], '--bleed')
    run(TOOL, 'convert', '--rgb', p['rgb.png'], '--alpha', p['alpha.png'], '--crop', '%d,%d,%d,%d' % (k * x, k * y, k * CW, k * CH),
        '--size', '%dx%d' % (w, h), '--filter', 'lanczos3', '--alpha-mode', 'smooth', '--fmt', 'rgba8', '--png', p['small.png'])
    run(TOOL, 'split', p['small.png'], '--rgb', p['in/rgb.png'], '--alpha', p['in/alpha.png'], '--bleed')
    run(ESRGAN, '-i', os.path.join(tmp, 'in'), '-o', os.path.join(tmp, 'out'), '-n', 'realesrgan-x4plus-anime', '-s', 4, '-f', 'png')
    run(TOOL, 'convert', '--rgb', p['out/rgb.png'], '--alpha', p['out/alpha.png'], '--size', '%dx%d' % (4 * CW, 4 * CH),
        '--filter', 'lanczos3', '--alpha-mode', 'smooth', '--mips', 1, '--fmt', 'dxt5', '--raw', p['cell.bin'])
    return blocks(open(p['cell.bin'], 'rb').read(), 4 * CW, 0, 0, 4 * CW, 4 * CH)


def main(mods, out, stock_file=STOCK, places=None):
    """places: {texture: [places]}, or None for every sheet and every added officer"""
    missing = [n for n, path in (('dw6tex.exe', TOOL), ('Real-ESRGAN', ESRGAN)) if not os.path.isfile(path)]
    if missing:
        raise SystemExit('%s not found: the large portraits stay as they are' % ' and '.join(missing))
    stock, now = sheets(stock_file), sheets(os.path.join(mods, 'ui/charasel_e.lzp'))
    os.makedirs(os.path.join(out, 'textures'), exist_ok=True)
    empty = bytes(W * H)
    for index, data in sorted(now.items()):
        if places is not None and index not in places:
            continue
        old = stock.get(index, empty)
        changed = [c for c, (x, y) in enumerate(CELLS) if blocks(data, W, x, y, CW, CH) != blocks(old, W, x, y, CW, CH)]
        with tempfile.TemporaryDirectory() as tmp:
            two = os.path.join(mods, 'textures', name(data) + '.dds')
            if places is None:
                big = stock_sheet(name(old), tmp) if index in stock else bytearray(16 * W * H)
            else:
                big = enlarged(two, tmp) if os.path.exists(two) else None
                changed = [c for c in changed if c in places[index]]
            if big is None or changed and not os.path.exists(two):
                print('texture %d: left as it is, no %s' % (index, 'upscaled stock picture' if big is None and places is None else '2x version'))
                continue
            for c in changed:
                paste(big, 4 * W, 4 * CELLS[c][0], 4 * CELLS[c][1], added(two, index, c, tmp))
        with open(os.path.join(out, 'textures', name(data) + '.dds'), 'wb') as f:
            f.write(dds(bytes(big)))
        print('texture %d: %s.dds%s' % (index, name(data), ', places of added officers: %s' % changed if changed else ''), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('mods')
    p.add_argument('out')
    p.add_argument('--stock', default=STOCK)
    p.add_argument('--places', help='texture:place, with commas')
    a, wanted = p.parse_args(), {}
    for part in a.places.split(',') if a.places else ():
        wanted.setdefault(int(part.split(':')[0]), []).append(int(part.split(':')[1]))
    main(a.mods, a.out, a.stock, wanted or None)
