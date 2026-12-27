"""Texture-upscale pipeline for DW6 PC (stdlib only; pixels go through build/x86/Release/dw6tex.exe).

    python -I tools/upscale/upscale.py inventory                   manifest + inventory + memory budget
    python -I tools/upscale/upscale.py export   --cat C,.. [--limit N] | --all | --bench   textures -> upscaler input PNGs
    python -I tools/upscale/upscale.py gpu-script                  writes extracted/upscale/run_gpu.ps1 (not run)
    python -I tools/upscale/upscale.py standin  [--cat C,..] [--limit N]     CPU Lanczos x4 in place of the GPU
    python -I tools/upscale/upscale.py import   [--cat C,..] [--deliver dds|g1t] [--scale S] [--limit N]
                                                [--up up|up_standin] [--force]
    python -I tools/upscale/upscale.py ps2art   export | build [--standin]
    python -I tools/upscale/upscale.py check    [--cat C,..] [--dir D] [--min-rgb DB] [--min-a DB]
                                                built DDS against stock (catches failed GPU runs)
    python -I tools/upscale/upscale.py verify                      identity checks on a handful of textures
    python -I tools/upscale/upscale.py effects                     score effect detail (which effects get the model)
    python -I tools/upscale/upscale.py aura                        Renbu aura texture rebuilt at 4x on the CPU
                                                                   ([Quality] renbu_aura=2), check + previews

The design, the memory budget and the run order are in docs/re/texture_upscale.md.

Layout under extracted/upscale/ (gitignored):
    manifest.json      every texture: source, archive entry/path, bank offset, index, 8-byte header, flag,
                       format, size, mips, data offset, CRC32 key, category; alpha.json: alpha class per key
    inventory.csv, budget.md
    cache/             LZP2-wrapped banks unwrapped (dw6tex reads textures at file offsets)
    work/<cat>/in/<key>.png        RGB, transparent texels bled, wrap-padded for tiling categories
    work/<cat>/in_alpha/<key>.png  alpha as grey RGB (only textures whose alpha is not all 255)
    work/<cat>/up/, up_alpha/      Real-ESRGAN x4 output (written by run_gpu.ps1)
    out/textures/<key>.dds         replacement textures for the D3D9 replacement hook (delivery a)
    out/g1t/<archive path>         rebuilt banks for the loose-file path (delivery b, same-size only for UI)
    ps2art/                        PS2-port art: inputs, upscaled outputs, and the --src folders of tools/ui

Texture key = "<crc32 of the level-0 bytes as stored in the G1T, 8 hex>_<fmt>_<w>x<h>", the name the
replacement hook looks up (mods\\textures\\<key>.dds). zlib.crc32 here, the IEEE table in dw6tex/the DLL.
"""
import collections
import csv
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
for _sub in ('tools/linkdata', 'tools/g1t', 'tools/ui', 'tools/ps2', 'tools/weapon'):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), _sub))
import lzp2  # noqa: E402

OUT = os.path.join(ROOT, 'extracted', 'upscale')
STOCK = os.path.join(ROOT, 'extracted', 'pc')
PORT = os.environ.get('DW6_MODS') or os.path.join(os.environ.get('DW6_GAME') or os.path.join(ROOT, 'DW6 PC'), 'mods')  # read only
PC_CSV = os.path.join(ROOT, 'extracted', 'lists', 'pc.csv')
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))                   # code checkout (build/, external/)
DW6TEX = os.environ.get('DW6TEX') or os.path.join(REPO, 'build', 'x86', 'Release', 'dw6tex.exe')
ESRGAN = os.environ.get('DW6_ESRGAN') or os.path.join(REPO, 'external', 'realesrgan', 'realesrgan-ncnn-vulkan.exe')
TEX_JOBS = max(1, int(os.environ.get('DW6_TEX_JOBS') or 1))              # dw6tex processes side by side
ONLY = None             # hd_pack.py: the keys to work on, a set; None is all


def tool_cmd(path=None):
    """The texture tool as the first words of a command: dw6tex.exe, or the launcher, which has the same tool built in."""
    path = path or DW6TEX
    return [path] if os.path.basename(path).lower().startswith('dw6tex') else [path, '--texture-tool']

FMT = {0x01: 'rgba8', 0x06: 'dxt1', 0x07: 'dxt3', 0x08: 'dxt5'}
# G1T 0x01 is named rgba8 in the repo, but the exe creates it as D3DFMT_A8R8G8B8 (table 0x70E2F0[1] = 21) and
# streams the file bytes straight into the locked level (FUN_00628B70), so the bytes are B,G,R,A. Decoded that
# way the portraits get natural skin and sepia frames (as R,G,B,A they are all blue). dw6tex calls it bgra8.


def tf(fmt):
    """dw6tex format name for a manifest format."""
    return 'bgra8' if fmt == 'rgba8' else fmt
MB = 1024 * 1024

# ------------------------------------------------------------------------------------------- categories
# scale: recommended factor with the replacement hook (delivery a) and LAA; scale_nolaa: the same
# without LAA (a keeps the 32-bit address space flat, so it only matters for delivery b).
# model: Real-ESRGAN model for RGB; alpha: 'model' = alpha also goes through the model (as grey),
# 'filter' = Lanczos from the stock alpha; pad: wrap-around border (texels) for tiling textures.
CATS = collections.OrderedDict([
    ('stage_obj',    dict(desc='stage banks stage/obj/SNN-Model.g1t', scale=2, scale_nolaa=2,
                          model='realesrgan-x4plus', alpha='filter', pad=8)),
    ('stage_ground', dict(desc='terrain stage/ground/stageNN*.g1t', scale=2, scale_nolaa=2,
                          model='realesrgan-x4plus', alpha='filter', pad=8)),
    ('stage_env',    dict(desc='sky/clouds/sun stage/env', scale=2, scale_nolaa=2,
                          model='realesrgan-x4plus', alpha='filter', pad=8)),
    ('briefing',     dict(desc='briefing maps stage/briefing', scale=2, scale_nolaa=2,
                          model='realesrgan-x4plus', alpha='filter', pad=0)),
    ('officer',      dict(desc='officers action/unit P*/N*', scale=4, scale_nolaa=2,
                          model='realesrgan-x4plus', alpha='filter', pad=0)),
    ('generic',      dict(desc='generic officers action/unit G*', scale=2, scale_nolaa=2,
                          model='realesrgan-x4plus', alpha='filter', pad=0)),
    ('crowd',        dict(desc='soldiers action/unit S*', scale=2, scale_nolaa=1,
                          model='realesrgan-x4plus', alpha='filter', pad=0)),
    ('mount_siege',  dict(desc='horses/beasts/siege action/unit H*/B*/A*', scale=2, scale_nolaa=2,
                          model='realesrgan-x4plus', alpha='filter', pad=0)),
    ('weapon',       dict(desc='weapons action/weapon', scale=4, scale_nolaa=2,
                          model='realesrgan-x4plus', alpha='filter', pad=0)),
    ('added',        dict(desc='added officers, outfits, weapons and horses', scale=2, scale_nolaa=1,
                          model='realesrgan-x4plus', alpha='filter', pad=0)),
    ('item',         dict(desc='items action/item/item.bin2', scale=2, scale_nolaa=2,
                          model='realesrgan-x4plus', alpha='filter', pad=0)),
    ('effect',       dict(desc='effects effect/effg1t.bin', scale=4, scale_nolaa=2,
                          model='realesrgan-x4plus', alpha='model', pad=0)),
    ('ui_menu',      dict(desc='menu/HUD atlases ui/*.lzp', scale=2, scale_nolaa=1,
                          model='realesrgan-x4plus-anime', alpha='model', pad=0)),
    ('ui_font',      dict(desc='fonts ui/ascii.lzp, ui/name_e.lzp', scale=2, scale_nolaa=1,
                          model='realesrgan-x4plus-anime', alpha='model', pad=0)),
    ('ui_portrait',  dict(desc='portraits/cards ui/chara, ui/narration', scale=2, scale_nolaa=1,
                          model='realesrgan-x4plus', alpha='model', pad=0)),
    ('ui_banner',    dict(desc='loading banners ui/battle', scale=2, scale_nolaa=1,
                          model='realesrgan-x4plus', alpha='model', pad=0)),
    ('ui_minimap',   dict(desc='minimaps ui/minimap', scale=2, scale_nolaa=1,
                          model='realesrgan-x4plus-anime', alpha='model', pad=0)),
])


def coverage_alpha(r):
    """True when alpha is coverage (UI, DXT1 1-bit): RGB under alpha 0 is invisible, so it is bled and
    filtered premultiplied. Elsewhere alpha is data (weapon/unit specular mask, terrain blend height, ...):
    RGB stays as is and both are filtered straight."""
    return r['cat'].startswith('ui_') or r['fmt'] == 'dxt1'
# Assumed Real-ESRGAN ncnn-vulkan throughput on the user's RTX 4090, input megapixels per second (low, high).
# NOT measured: run_gpu.ps1 -Bench measures it; replace these and re-run "inventory" for real estimates.
THROUGHPUT = {'realesrgan-x4plus': (0.25, 1.5), 'realesrgan-x4plus-anime': (1.0, 4.0)}


# Effects: only sprites with real detail (rocks, leaves, petals, debris, lightning, sparks, fire sheets,
# glyphs) go through the model. Soft glows, rings and gradient ramps stay stock: a GAN adds noise to them
# and a filter adds nothing. Score = mean |Laplacian| of alpha-weighted luma at 1x ("effects" command,
# extracted/upscale/effect_detail.json); on the stock set glows score 1.7-6, detailed sprites 8-93.
EFFECT_DETAIL_MIN = 8.0
_effect_detail = None


def effect_detail():
    global _effect_detail
    if _effect_detail is None:
        p = os.path.join(OUT, 'effect_detail.json')
        _effect_detail = json.load(open(p)) if os.path.exists(p) else {}
    return _effect_detail


def policy(r, ainfo=None):
    """How one texture is upscaled: 'model' (Real-ESRGAN), 'plain' (Lanczos only) or 'skip' (stays stock)."""
    if r['cat'] == 'effect':
        return 'model' if effect_detail().get(r['key'], 0.0) >= EFFECT_DETAIL_MIN else 'skip'
    if not CATS.get(r['cat'], {}).get('model'):
        return 'skip'
    if r['cat'] == 'stage_ground' and r['fmt'] == 'dxt3':
        return 'skip'        # terrain blend-weight maps (pure R/G/B splats): no detail to add
    if max(r['w'], r['h']) <= 16 or (ainfo or {}).get('normal'):
        return 'plain'       # tiny ramps/LUTs, normal maps: a GAN would invent structure
    if min(r['w'], r['h']) < 16:
        return 'plain'       # 8-px strips (ui_menu 059cba95 8x64) make realesrgan-ncnn-vulkan lose the device
    return 'model'


def category(path):
    p = path.lower()
    name = os.path.basename(p)
    if p.startswith('stage/obj/'):
        return 'stage_obj'
    if p.startswith('stage/ground/'):
        return 'stage_ground'
    if p.startswith('stage/env/'):
        return 'stage_env'
    if p.startswith('stage/briefing/'):
        return 'briefing'
    if p.startswith('action/unit/'):
        return {'p': 'officer', 'n': 'officer', 'g': 'generic', 's': 'crowd'}.get(name[:1], 'mount_siege')
    if p.startswith('action/weapon/'):
        return 'weapon'
    if p.startswith('action/item/'):
        return 'item'
    if p.startswith('effect/'):
        return 'effect'
    if p.startswith('ui/chara/') or p.startswith('ui/narration/chara'):
        return 'ui_portrait'
    if p.startswith('ui/battle/'):
        return 'ui_banner'
    if p.startswith('ui/minimap/'):
        return 'ui_minimap'
    if name in ('ascii.lzp', 'name_e.lzp'):
        return 'ui_font'
    if p.split('/')[0] in ('guests', 'outfits', 'movesets', 'mythic', 'horses'):
        return 'added' if name.endswith(('.g1t', '.g1m')) else 'other'
    if p.startswith('ui/'):
        return 'ui_menu'
    return 'other'

# ------------------------------------------------------------------------------------------- G1T


def level_size(fmt, w, h):
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    return {'dxt1': bw * bh * 8, 'dxt3': bw * bh * 16, 'dxt5': bw * bh * 16}.get(fmt, w * h * 4)


def chain_size(fmt, w, h, mips):
    total = 0
    for _ in range(mips):
        total += level_size(fmt, w, h)
        w, h = max(1, w // 2), max(1, h // 2)
    return total


def unwrap(data):
    """LZP2 entry -> plain bytes (every block; the UI banks are one block, stock ones several)."""
    if data[:4] != b'LZP2':
        return data
    total, pos = 0, 0
    while pos + 16 <= len(data) and data[pos:pos + 4] == b'LZP2':
        bsize, bzsize = struct.unpack_from('<II', data, pos + 8)
        total += bsize
        pos = (pos + 16 + bzsize + 0x7FF) & ~0x7FF
    return lzp2.decompress(data, total)


def parse_bank(buf, base=0):
    """A G1T v0500 bank at `base`: dict with the header fields and one record per texture, or None when the
    layout does not check out (every texture must span exactly 8 + its mip chain)."""
    if buf[base:base + 8] != b'GT1G0500':
        return None
    size, table, count, platform, z = struct.unpack_from('<5I', buf, base + 8)
    if base + size > len(buf) or table < 0x1C or count > 4096:
        return None
    flags = list(struct.unpack_from('<%dI' % count, buf, base + 0x1C))
    offs = list(struct.unpack_from('<%dI' % count, buf, base + table))
    recs = []
    for i, o in enumerate(offs):
        h = base + table + o
        end = base + table + offs[i + 1] if i + 1 < count else base + size
        b = buf[h:h + 8]
        mips, fid, dims = b[0] >> 4, b[1], b[2]
        w, hh = 1 << (dims & 15), 1 << (dims >> 4)
        fmt = FMT.get(fid)
        if fmt is None or end - h != 8 + chain_size(fmt, w, hh, mips):
            return None
        recs.append(dict(index=i, hdr=b.hex(), flag=flags[i], fmt=fmt, w=w, h=hh, mips=mips, data=h + 8,
                         level0=level_size(fmt, w, hh), total=chain_size(fmt, w, hh, mips)))
    return dict(base=base, size=size, table=table, platform=platform, z=z, flags=flags, records=recs)


def find_banks(buf):
    out, pos = [], 0
    while True:
        i = buf.find(b'GT1G0500', pos)
        if i < 0:
            return out
        bank = parse_bank(buf, i)
        if bank:
            out.append(bank)
            pos = i + bank['size']
        else:
            pos = i + 8


def rebuild_bank(buf, bank, replace=None):
    """Bytes of the bank with texture bodies replaced ({index: (8-byte header, data)}); the layout is the
    stock one (table right after the flags, bodies back to back), so an empty `replace` is byte-exact."""
    replace = replace or {}
    n = len(bank['records'])
    bodies = []
    for r in bank['records']:
        if r['index'] in replace:
            hdr, data = replace[r['index']]
            bodies.append(bytes(hdr) + bytes(data))
        else:
            bodies.append(bytes(buf[r['data'] - 8:r['data'] + r['total']]))
    table = 0x1C + 4 * n
    offs, pos = [], 4 * n
    for b in bodies:
        offs.append(pos)
        pos += len(b)
    out = bytearray(b'GT1G0500' + struct.pack('<5I', table + pos, table, n, bank['platform'], bank['z']))
    out += struct.pack('<%dI' % n, *bank['flags']) + struct.pack('<%dI' % n, *offs)
    for b in bodies:
        out += b
    return bytes(out)

# ------------------------------------------------------------------------------------------- sources


def archive_ids():
    ids = {}
    if os.path.exists(PC_CSV):
        for r in csv.DictReader(open(PC_CSV, newline='')):
            ids[r['name']] = int(r['id'])
    return ids


def scan_files():
    """(source, archive path, path under mods, file path) for every texture container: stock extraction, then the installed
    port files (DW6 PC\\mods, read only; mods\\ps2\\X is the virtual file standing for archive path X)."""
    for src, root in (('stock', STOCK), ('port', PORT)):
        if not os.path.isdir(root):
            continue
        for dp, dn, fn in os.walk(root):
            dn.sort()
            for f in sorted(fn):
                full = os.path.join(dp, f)
                rel = os.path.relpath(full, root).replace('\\', '/')
                mod = rel
                if src == 'port':
                    if rel.startswith('movie/') or rel.startswith('textures/'):
                        continue
                    if rel.startswith('ps2/'):
                        rel = rel[4:]
                if os.path.getsize(full) == 0:
                    continue
                with open(full, 'rb') as fp:
                    head = fp.read(0x20)
                if head[:8] == b'GT1G0500' or (head[:4] == b'LZP2' and b'GT1G' in head) or \
                        rel == 'action/item/item.bin2' or rel == 'effect/effg1t.bin':
                    yield src, rel, mod, full


def load_container(full):
    raw = open(full, 'rb').read()
    return ('lzp2' if raw[:4] == b'LZP2' else 'raw'), unwrap(raw)


def cache_path(rec):
    """File that dw6tex reads the texture from (the plain file, or the unwrapped copy of an LZP2 one)."""
    if rec['container'] == 'raw':
        return rec['file']
    return os.path.join(OUT, 'cache', rec['source'], rec['path'] + '.g1t')


def ensure_cache(rec):
    p = cache_path(rec)
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(load_container(rec['file'])[1])
    return p


def key_of(fmt, w, h, crc):
    return '%08x_%s_%dx%d' % (crc, fmt, w, h)

# ------------------------------------------------------------------------------------------- inventory


def build_manifest():
    ids = archive_ids()
    recs, stock_keys = [], set()
    for src, rel, mod, full in scan_files():
        container, buf = load_container(full)
        for bank in find_banks(buf):
            for r in bank['records']:
                crc = zlib.crc32(buf[r['data']:r['data'] + r['level0']]) & 0xFFFFFFFF
                key = key_of(r['fmt'], r['w'], r['h'], crc)
                rec = dict(source=src, path=rel, mod=mod, entry=ids.get(rel), file=full, container=container,
                           bank=bank['base'], index=r['index'], hdr=r['hdr'], flag=r['flag'], fmt=r['fmt'],
                           w=r['w'], h=r['h'], mips=r['mips'], data=r['data'], level0=r['level0'],
                           total=r['total'], key=key, cat=category(rel))
                if src == 'stock':
                    stock_keys.add(key)
                    rec['new'] = True
                else:
                    rec['new'] = key not in stock_keys      # port texture not identical to a stock one
                recs.append(rec)
    return recs


def load_manifest():
    p = os.path.join(OUT, 'manifest.json')
    if not os.path.exists(p):
        raise SystemExit('run "upscale.py inventory" first')
    return json.load(open(p))


def load_alpha():
    p = os.path.join(OUT, 'alpha.json')
    return json.load(open(p)) if os.path.exists(p) else {}


def fmt_mb(b):
    return '%.1f' % (b / MB)


def scene_budget(recs):
    """Resident texture bytes of a worst-case battle (stock maps and the five PS2 maps), from the inventory.
    Bank-level figures are measured; the unit/weapon counts per battle are assumptions (see the doc)."""
    banks = collections.defaultdict(int)
    for r in recs:
        banks[(r['source'], r['path'])] += r['total']

    def max_bank(pred):
        vals = [v for (s, p), v in banks.items() if pred(p)]
        return max(vals) if vals else 0

    def avg_bank(pred):
        vals = [v for (s, p), v in banks.items() if pred(p) and s == 'stock']
        return sum(vals) / len(vals) if vals else 0

    ground = 0
    for nn in range(29):
        ground = max(ground, banks.get(('stock', 'stage/ground/stage%02d.g1t' % nn), 0)
                     + banks.get(('stock', 'stage/ground/stage%02dfar.g1t' % nn), 0))
    unit = lambda c: (lambda p: p.startswith('action/unit/') and category(p) == c)  # noqa: E731
    rows = [
        ('stage_obj', 'largest SNN-Model.g1t (stock or port)', 1, max_bank(lambda p: p.startswith('stage/obj/'))),
        ('stage_ground', 'largest stageNN.g1t + stageNNfar.g1t', 1, ground),
        ('stage_env', 'one cloud backdrop + sun/moon/flare', 1,
         banks.get(('stock', 'stage/env/CloudBackdrop0.g1t'), 0) + sum(
             banks.get(('stock', 'stage/env/%s.g1t' % n), 0) for n in ('sun', 'moon', 'lensflare'))),
        ('officer', 'unique officers, one costume bank each [assumed 16]', 16, avg_bank(unit('officer'))),
        ('generic', 'generic officer banks [assumed 6]', 6, avg_bank(unit('generic'))),
        ('crowd', 'soldier banks [assumed 12]', 12, avg_bank(unit('crowd'))),
        ('mount_siege', 'horse/beast/siege banks [assumed 4]', 4, avg_bank(unit('mount_siege'))),
        ('weapon', 'weapon banks [assumed 22]', 22, avg_bank(lambda p: p.startswith('action/weapon/'))),
        ('item', 'all of item.bin2', 1, sum(v for (s, p), v in banks.items() if s == 'stock' and p.startswith('action/item/'))),
        ('effect', 'all of effg1t.bin', 1, sum(v for (s, p), v in banks.items() if s == 'stock' and p.startswith('effect/'))),
        ('ui_menu', 'station_e (global pack) + ascii', 1,
         banks.get(('stock', 'ui/station_e.lzp'), 0) + banks.get(('stock', 'ui/ascii.lzp'), 0)),
        ('ui_minimap', 'one minimap', 1, max_bank(lambda p: p.startswith('ui/minimap/'))),
    ]
    return [(c, d, n, n * v) for c, d, n, v in rows]


def cmd_inventory(args):
    os.makedirs(OUT, exist_ok=True)
    recs = build_manifest()
    json.dump(recs, open(os.path.join(OUT, 'manifest.json'), 'w'), indent=0)
    with open(os.path.join(OUT, 'inventory.csv'), 'w', newline='') as f:
        cols = ['key', 'source', 'new', 'cat', 'entry', 'path', 'container', 'bank', 'index', 'hdr', 'flag', 'fmt',
                'w', 'h', 'mips', 'data', 'level0', 'total']
        wr = csv.writer(f, lineterminator='\n')
        wr.writerow(cols)
        for r in recs:
            wr.writerow([r[c] for c in cols])

    lines = ['# Texture inventory and memory budget (generated by tools/upscale/upscale.py inventory)', '']
    stock = [r for r in recs if r['source'] == 'stock']
    port_new = [r for r in recs if r['source'] == 'port' and r['new']]
    uniq = {r['key'] for r in stock}
    lines.append('Stock: %d textures in %d banks, %d unique (CRC32 of level 0), %s MB stored (with mips).' % (
        len(stock), len({(r['path'], r['bank']) for r in stock}), len(uniq), fmt_mb(sum(r['total'] for r in stock))))
    lines.append('PS2 port (installed DW6 PC\\mods, textures not identical to stock): %d textures, %d unique, %s MB.'
                 % (len(port_new), len({r['key'] for r in port_new}), fmt_mb(sum(r['total'] for r in port_new))))
    lines.append('')

    # by format and size
    lines += ['## By format', '', '| format | textures | unique | MB stored |', '|---|---:|---:|---:|']
    for fmt in ('dxt1', 'dxt3', 'dxt5', 'rgba8'):
        sel = [r for r in stock + port_new if r['fmt'] == fmt]
        lines.append('| %s | %d | %d | %s |' % (fmt, len(sel), len({r['key'] for r in sel}),
                                               fmt_mb(sum(r['total'] for r in sel))))
    lines += ['', '## By level-0 size (longest side)', '', '| side | textures | unique |', '|---|---:|---:|']
    sizes = collections.Counter(max(r['w'], r['h']) for r in stock + port_new)
    usz = collections.defaultdict(set)
    for r in stock + port_new:
        usz[max(r['w'], r['h'])].add(r['key'])
    for s in sorted(sizes):
        lines.append('| %d | %d | %d |' % (s, sizes[s], len(usz[s])))

    # by category, unique textures (what the GPU step processes and the hook would replace)
    lines += ['', '## By category (unique textures; MB = stored bytes with mips, as in VRAM)', '',
              '| category | contents | textures | unique | MB 1x | MB 2x | MB 4x | input MP | rec. scale LAA / no LAA | model |',
              '|---|---|---:|---:|---:|---:|---:|---:|---|---|']
    tot = [0, 0, 0, 0, 0]
    for cat, info in list(CATS.items()) + [('port', dict(desc='PS2 port textures (new)', scale='-', scale_nolaa='-', model='-'))]:
        sel = port_new if cat == 'port' else [r for r in stock if r['cat'] == cat]
        u = {}
        for r in sel:
            u.setdefault(r['key'], r)
        b1 = sum(r['total'] for r in u.values())
        mp = sum(r['w'] * r['h'] for r in u.values()) / 1e6
        lines.append('| %s | %s | %d | %d | %s | %s | %s | %.1f | %s / %s | %s |' % (
            cat, info['desc'], len(sel), len(u), fmt_mb(b1), fmt_mb(4 * b1), fmt_mb(16 * b1), mp,
            info['scale'], info['scale_nolaa'], info['model'] or 'none (plain filter)'))
        if cat != 'port':
            tot = [tot[0] + len(sel), tot[1] + len(u), tot[2] + b1, tot[3] + mp, 0]
    lines.append('| **all stock** | | %d | %d | %s | %s | %s | %.1f | | |' % (
        tot[0], tot[1], fmt_mb(tot[2]), fmt_mb(4 * tot[2]), fmt_mb(16 * tot[2]), tot[3]))

    # GPU step: textures that go through Real-ESRGAN (policy 'model'), unique, stock + new port textures
    lines += ['', '## GPU step (Real-ESRGAN x4), estimated', '',
              'Throughput is ASSUMED (%s input MP/s); calibrate with run_gpu.ps1 -Bench. Alpha passes through the '
              'anime model for UI categories (counted). Disk: x4 PNG output at ~2 bytes/pixel.' % ', '.join(
                  '%s %.2g-%.2g' % (m, lo, hi) for m, (lo, hi) in THROUGHPUT.items()), '',
              '| category | model | textures | input MP | x4 output MP | est. minutes | x4 PNG GB |',
              '|---|---|---:|---:|---:|---:|---:|']
    gt = [0, 0.0, 0.0, 0.0, 0.0]
    allr = stock + port_new
    for cat, info in CATS.items():
        u = {}
        for r in allr:
            if r['cat'] == cat and policy(r) == 'model':
                u.setdefault(r['key'], r)
        if not u:
            continue
        mp = sum((r['w'] + 2 * info['pad']) * (r['h'] + 2 * info['pad']) for r in u.values()) / 1e6
        amp = sum(r['w'] * r['h'] for r in u.values() if r['fmt'] != 'dxt1') / 1e6 if info['alpha'] == 'model' else 0
        lo, hi = THROUGHPUT[info['model']]
        alo, ahi = THROUGHPUT['realesrgan-x4plus-anime']
        tmin, tmax = (mp / hi + amp / ahi) / 60, (mp / lo + amp / alo) / 60
        disk = (mp + amp) * 16 * 2 / 1024
        lines.append('| %s | %s | %d | %.1f | %.0f | %.0f-%.0f | %.1f |' % (cat, info['model'], len(u), mp + amp,
                                                                         16 * (mp + amp), tmin, tmax, disk))
        gt = [gt[0] + len(u), gt[1] + mp + amp, gt[2] + tmin, gt[3] + tmax, gt[4] + disk]
    lines.append('| **total** | | %d | %.1f | %.0f | %.0f-%.0f | %.1f |' % (gt[0], gt[1], 16 * gt[1], gt[2], gt[3], gt[4]))

    # worst battle
    sb = scene_budget(recs)
    lines += ['', '## Worst-case battle: resident textures', '',
              'Each texture costs its bytes once in VRAM and, being D3DPOOL_MANAGED (DW6_WIN.exe 0x628B17), once '
              'more as the runtime\'s system-memory copy inside the 32-bit address space (VA).', '',
              '| category | what is resident | MB 1x | MB 2x | MB 4x | rec. scale LAA | MB | rec. scale no LAA | MB |',
              '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    t1 = trec = tno = 0
    for cat, desc, n, b in sb:
        s, sn = CATS[cat]['scale'], CATS[cat]['scale_nolaa']
        lines.append('| %s | %s | %s | %s | %s | %dx | %s | %dx | %s |' % (
            cat, desc, fmt_mb(b), fmt_mb(4 * b), fmt_mb(16 * b), s, fmt_mb(b * s * s), sn, fmt_mb(b * sn * sn)))
        t1 += b
        trec += b * s * s
        tno += b * sn * sn
    lines.append('| **total** | | %s | %s | %s | | %s | | %s |' % (fmt_mb(t1), fmt_mb(4 * t1), fmt_mb(16 * t1),
                                                                   fmt_mb(trec), fmt_mb(tno)))
    big = max(b for c, d, n, b in sb if c == 'stage_obj')        # the largest single file loaded at once
    lines += ['', 'Address space (VA) the upscale adds in that battle, per delivery. Baseline: ~540 MB working set '
              '(measured, F10 overlay); committed+reserved VA is larger [assumed ~0.8-1 GB]. User space: 4096 MB with '
              'the LAA bit (set 2026-12-13), 2048 MB without.', '',
              '| delivery | scale | persistent VA | transient peak (load) | with LAA (4 GB) | without LAA (2 GB) |',
              '|---|---|---:|---:|---|---|']
    for label, k, tr in (('2x everywhere', 4, 4 * big), ('4x everywhere', 16, 16 * big),
                         ('rec. mix, LAA', None, 4 * big), ('rec. mix, no LAA', 0, 4 * big)):
        pers = (trec - t1) if k is None else (tno - t1) if k == 0 else (k - 1) * t1
        tot = 540 * MB + pers + tr
        lines.append('| (b) bigger G1T via mods\\ (MANAGED: sysmem copy; loader buffer) | %s | +%s MB | +%s MB | %s | %s |' % (
            label, fmt_mb(pers), fmt_mb(tr), 'fits (%.1f GB)' % (tot / 1024 / MB) if tot < 3.0 * 1024 * MB else 'no (%.1f GB)' % (tot / 1024 / MB),
            'fits (%.1f GB)' % (tot / 1024 / MB) if tot < 1.4 * 1024 * MB else 'no (%.1f GB)' % (tot / 1024 / MB)))
    lines.append('| (a) replacement hook (D3DPOOL_DEFAULT; stock textures stay as today) | any | ~0 [assumed] | 2 x largest DDS (<= 64 MB) | fits | fits |')
    lines.append('| (a) if DEFAULT-pool textures do cost VA (driver-dependent, to measure) | rec. mix | as (b) without the loader buffer | <= 64 MB | fits | use the no-LAA mix |')
    lines += ['', '(b) is in any case capped by the loose-file window: ~2 GB left below 0xFFFFF800 (map_extension.md '
              '5.1). Fit thresholds used: 3.0 GB of 4 GB, 1.4 GB of 2 GB (fragmentation, '
              'driver and runtime reserve).', '']
    lines.append('VRAM at the recommended mix: %s MB for the worst battle (stock %s MB).' % (fmt_mb(trec + t1), fmt_mb(t1)))
    open(os.path.join(OUT, 'budget.md'), 'w', newline='\n').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    print('\nwrote', os.path.relpath(os.path.join(OUT, 'manifest.json'), ROOT), 'inventory.csv budget.md')

# ------------------------------------------------------------------------------------------- export


def dw6tex_batch(jobs, tag):
    """Runs dw6tex over a jobs list (each a list of args); returns stdout lines."""
    if not os.path.exists(DW6TEX):
        raise SystemExit('build the tool first: cmake --build build/x86 --config Release --target dw6tex')
    os.makedirs(os.path.join(OUT, 'jobs'), exist_ok=True)
    n = min(TEX_JOBS, len(jobs)) or 1
    parts, run = [jobs[len(jobs) * i // n:len(jobs) * (i + 1) // n] for i in range(n)], []
    code = 'mbcs' if os.name == 'nt' else 'utf-8'           # the tool opens files by the names of the system's code page
    for i, part in enumerate(parts):
        path = os.path.join(OUT, 'jobs', tag + ('.%d' % i if i else '') + '.txt')
        with open(path, 'w', newline='\n', encoding=code) as f:
            for j in part:
                # below the project folder by relative names: that one may have letters the code page lacks
                f.write('\t'.join(os.path.relpath(a, ROOT) if isinstance(a, str) and under_root(a) else str(a) for a in j) + '\n')
        out = open(path + '.out', 'w+b')        # not a pipe: nobody reads the others while one is waited for
        run.append((out, subprocess.Popen([*tool_cmd(), 'batch', os.path.relpath(path, ROOT)], cwd=ROOT, stdout=out,
                                          stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)))
    lines = []
    for out, p in run:
        err = p.communicate()[1]
        if err:
            sys.stderr.write(err.decode(code, 'replace'))
        with out:
            out.seek(0)
            lines += out.read().decode(code, 'replace').splitlines()
        os.remove(out.name)
    return lines


def under_root(path):
    return os.path.isabs(path) and os.path.normcase(path).startswith(os.path.normcase(os.path.join(ROOT, '')))


def pick(recs, cats, limit):
    """Unique textures (first occurrence of each key) of the categories, stock + new port ones; `limit` is
    per category (for samples)."""
    seen, out, per = set(), [], collections.Counter()
    for r in recs:
        if r['key'] in seen or (r['source'] == 'port' and not r['new']):
            continue
        if cats and r['cat'] not in cats or ONLY is not None and r['key'] not in ONLY:
            continue
        if limit and per[r['cat']] >= limit:
            continue
        seen.add(r['key'])
        per[r['cat']] += 1
        out.append(r)
    return out


def opt(args, name, default=None):
    if name in args:
        i = args.index(name)
        v = args[i + 1]
        del args[i:i + 2]
        return v
    return default


def cmd_export(args):
    cats = [c for c in (opt(args, '--cat') or '').split(',') if c]
    limit = int(opt(args, '--limit', 0))
    recs = load_manifest()
    todo = pick(recs, cats, limit)
    bench = '--bench' in args
    if bench:        # calibration set for run_gpu.ps1 -Bench: two opaque-ish textures of each size 256..1024
        todo, per = [], collections.Counter()
        for r in pick(recs, ['stage_obj', 'officer', 'ui_portrait'], 0):
            if r['w'] == r['h'] and r['w'] in (256, 512, 1024) and per[r['w']] < 2 and policy(r) == 'model':
                per[r['w']] += 1
                todo.append(r)
    elif cats == [] and not limit and '--all' not in args:
        raise SystemExit('export of every texture is a long job: pass --cat (and --limit for a sample) or --all')
    alpha = load_alpha()
    todo = [r for r in todo if policy(r) != 'skip']
    jobs = []
    for r in todo:
        info = CATS.get(r['cat'], dict(pad=0))
        d = os.path.join(OUT, 'work', 'bench' if bench else r['cat'])
        sub = 'in' if policy(r) == 'model' else 'plain'
        for x in ('in', 'plain', 'in_alpha'):
            os.makedirs(os.path.join(d, x), exist_ok=True)
        jobs.append(['decode', ensure_cache(r), r['data'], tf(r['fmt']), r['w'], r['h'], '--pad', info['pad']]
                    + (['--bleed'] if coverage_alpha(r) else [])     # data alpha: RGB under a=0 is visible
                    + ['--rgb', os.path.join(d, sub, r['key'] + '.png'),
                       '--alpha', os.path.join(d, 'in_alpha', r['key'] + '.png')])
    out = dw6tex_batch(jobs, 'export')
    stats = [ln for ln in out if ln.startswith('alpha ')]
    if len(stats) != len(todo):
        raise SystemExit('dw6tex: %d results for %d textures' % (len(stats), len(todo)))
    for r, ln in zip(todo, stats):
        f = ln.split()
        kind, mean = f[1], [float(x) for x in f[-3:]]
        normal = abs(mean[0] - 128) < 24 and abs(mean[1] - 128) < 24 and mean[2] > 200
        alpha[r['key']] = dict(alpha=kind, min=int(f[3]), max=int(f[5]), mean=mean, normal=normal)
        wd = os.path.join(OUT, 'work', 'bench' if bench else r['cat'])
        src = os.path.join(wd, 'in', r['key'] + '.png')
        if normal and os.path.exists(src) and not bench:   # normal map: Lanczos only
            os.replace(src, os.path.join(wd, 'plain', r['key'] + '.png'))
        if kind == 'opaque':      # no alpha PNG for opaque textures
            os.remove(os.path.join(wd, 'in_alpha', r['key'] + '.png'))
    json.dump(alpha, open(os.path.join(OUT, 'alpha.json'), 'w'), indent=0)
    print(out[-1] if out else '', '- %d textures exported to extracted/upscale/work/' % len(todo))

# ------------------------------------------------------------------------------------------- check

CHECK_MIN_RGB, CHECK_MIN_A = '12', '12'   # dB; calibrated in texture_upscale.md 3.6


def run_checks(recs, dds_dir, tag, min_rgb=CHECK_MIN_RGB, min_a=CHECK_MIN_A):
    """dw6tex check for every record whose <key>.dds is in dds_dir: level 0, box-filtered to the stock size,
    against the stock level 0 (RGB weighted by stock alpha). Writes jobs/<tag>.csv (all) and
    jobs/<tag>_rejected.txt; returns the rejected keys."""
    jobs, keys = [], []
    for r in recs:
        dds = os.path.join(dds_dir, r['key'] + '.dds')
        if not os.path.exists(dds):
            continue
        jobs.append(['check', dds, ensure_cache(r), r['data'], tf(r['fmt']), r['w'], r['h'],
                     '--min-rgb', min_rgb, '--min-a', min_a])
        keys.append(r['key'])
    if not jobs:
        return []
    res = {}
    line = re.compile(r'^check (.+) \d+x\d+->\d+x\d+ psnr_rgb ([\d.]+) psnr_a ([\d.]+)( BLANK)?( REJECTED)?$')
    for ln in dw6tex_batch(jobs, tag):
        m = line.match(ln)
        if m:   # the path may contain spaces
            res[os.path.splitext(os.path.basename(m.group(1)))[0]] = (float(m.group(2)), float(m.group(3)),
                                                                       bool(m.group(4)), bool(m.group(5)))
    # A job that could not run at all (unreadable file, size mismatch) has no line: reject it too.
    bad = [k for k in keys if k not in res or res[k][3]]
    with open(os.path.join(OUT, 'jobs', tag + '.csv'), 'w', newline='\n') as f:
        f.write('key,psnr_rgb,psnr_a,blank,rejected\n')
        for k in keys:
            v = res.get(k)
            f.write('%s,%s\n' % (k, '%.2f,%.2f,%d,%d' % v if v else ',,,1'))
    with open(os.path.join(OUT, 'jobs', tag + '_rejected.txt'), 'w', newline='\n') as f:
        f.write(''.join(k + '\n' for k in bad))
    return bad


def cmd_check(args):
    """Checks built replacements against their stock textures; read-only. --dir defaults to out/textures
    (point it at DW6 PC\\mods\\textures to audit an install)."""
    cats = [c for c in (opt(args, '--cat') or '').split(',') if c]
    d = opt(args, '--dir', os.path.join(OUT, 'out', 'textures'))
    min_rgb, min_a = opt(args, '--min-rgb', CHECK_MIN_RGB), opt(args, '--min-a', CHECK_MIN_A)
    recs = pick(load_manifest(), cats, 0)
    bad = set(run_checks(recs, d, 'check', min_rgb, min_a))
    rows = list(csv.DictReader(open(os.path.join(OUT, 'jobs', 'check.csv'))))
    cat_of = {r['key']: r['cat'] for r in recs}
    per = collections.defaultdict(list)
    for row in rows:
        per[cat_of[row['key']]].append(row)
    print('%-14s %6s %8s %6s %10s %10s' % ('category', 'files', 'rejected', 'blank', 'min rgb dB', 'p5 rgb dB'))
    for cat in sorted(per):
        v = sorted(float(x['psnr_rgb']) for x in per[cat] if x['psnr_rgb'])
        print('%-14s %6d %8d %6d %10.1f %10.1f' % (cat, len(per[cat]), sum(x['key'] in bad for x in per[cat]),
                                                    sum(x['blank'] == '1' for x in per[cat]),
                                                    v[0] if v else 0, v[len(v) // 20] if v else 0))
    print('check: %d of %d rejected (min rgb %s dB, min alpha %s dB); keys in %s' % (
        len(bad), len(rows), min_rgb, min_a, os.path.relpath(os.path.join(OUT, 'jobs', 'check_rejected.txt'), ROOT)))

# ------------------------------------------------------------------------------------------- GPU script


def cmd_gpu_script(args):
    """run_gpu.ps1: one realesrgan-ncnn-vulkan call per category folder, each timed; not run here."""
    recs = load_manifest()
    lines = ['# Generated by tools/upscale/upscale.py gpu-script. Runs Real-ESRGAN (GPU heavy) on the exported',
             '# textures. Run from the project root:  powershell -ExecutionPolicy Bypass -File extracted\\upscale\\run_gpu.ps1 [-Only cat1,cat2] [-Bench]',
             'param([string[]]$Only = @(), [switch]$Bench, [int]$Gpu = 0, [int]$Tile = 0)',
             '$ErrorActionPreference = "Stop"',
             '$esrgan = "%s"' % ESRGAN,
             '$work = "%s"' % os.path.join(OUT, 'work'),
             '$log = Join-Path $work "gpu_times.csv"',
             'function Run-Model($in, $out, $model) {',
             '  if (-not (Test-Path $in) -or -not (Get-ChildItem $in -Filter *.png)) { return }',
             '  New-Item -ItemType Directory -Force $out | Out-Null',
             '  $n = (Get-ChildItem $in -Filter *.png).Count',
             '  # Real-ESRGAN reports a lost Vulkan device ("vkQueueSubmit failed -4") on stderr, yet writes black',
             '  # PNGs and exits 0 (the 2026-12-13 ui_menu run). Watch its output and stop on any Vulkan error.',
             '  $eap = $ErrorActionPreference',
             '  $ErrorActionPreference = "Continue"',
             '  $sw = [Diagnostics.Stopwatch]::StartNew()',
             '  & $esrgan -i $in -o $out -n $model -s 4 -t $Tile -g $Gpu -j 2:2:2 -f png 2>&1 | ForEach-Object { "$_" } | Tee-Object -Variable lines | Out-Host',
             '  $code = $LASTEXITCODE',
             '  $sw.Stop()',
             '  $ErrorActionPreference = $eap',
             '  "{0},{1},{2},{3:N1}" -f $in, $model, $n, $sw.Elapsed.TotalSeconds | Add-Content $log',
             '  Write-Host ("{0}: {1} images, {2:N1} s" -f $in, $n, $sw.Elapsed.TotalSeconds)',
             '  $vk = @($lines | Where-Object { $_ -match "vk\\w+ failed|failed -\\d+" })',
             '  $got = @(Get-ChildItem $out -Filter *.png).Count',
             '  if ($code -ne 0 -or $vk.Count -gt 0 -or $got -lt $n) {',
             '    $first = if ($vk.Count) { $vk[0] } else { "none" }',
             '    $msg = ("Real-ESRGAN failed on {0}: exit {1}, {2} Vulkan error line(s) (first: {3}), {4} of {5} outputs. " +',
             '            "The PNGs in {6} are not usable: delete that folder and rerun this category (add -Tile 256 if " +',
             '            "it fails again).") -f $in, $code, $vk.Count, $first, $got, $n, $out',
             '    throw $msg',
             '  }',
             '}',
             'if ($Bench) {',
             '  # calibration: work\\bench\\in holds 2 textures each of 256, 512, 1024 (made by "upscale.py export --bench")',
             '  foreach ($m in "realesrgan-x4plus", "realesrgan-x4plus-anime") {',
             '    Run-Model (Join-Path $work "bench\\in") (Join-Path $work "bench\\up_$m") $m',
             '  }',
             '  return',
             '}']
    for cat, info in CATS.items():
        if not info['model']:
            continue
        mp = sum((r['w'] + 2 * info['pad']) * (r['h'] + 2 * info['pad'])
                 for r in pick(recs, [cat], 0) if policy(r) == 'model') / 1e6
        lines.append('if (-not $Only -or $Only -contains "%s") {  # %.1f input MP (RGB)' % (cat, mp))
        lines.append('  Run-Model (Join-Path $work "%s\\in") (Join-Path $work "%s\\up") "%s"' % (cat, cat, info['model']))
        if info['alpha'] == 'model':
            lines.append('  Run-Model (Join-Path $work "%s\\in_alpha") (Join-Path $work "%s\\up_alpha") "realesrgan-x4plus-anime"'
                         % (cat, cat))
        lines.append('}')
    lines.append('if (-not $Only -or $Only -contains "ps2art") {')
    lines.append('  Run-Model "%s" "%s" "realesrgan-x4plus"' % (os.path.join(OUT, 'ps2art', 'in'),
                                                              os.path.join(OUT, 'ps2art', 'up')))
    lines.append('  Run-Model "%s" "%s" "realesrgan-x4plus-anime"' % (os.path.join(OUT, 'ps2art', 'in_alpha'),
                                                                   os.path.join(OUT, 'ps2art', 'up_alpha')))
    lines.append('}')
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, 'run_gpu.ps1')
    open(p, 'w', newline='\r\n').write('\n'.join(lines) + '\n')
    print('wrote', os.path.relpath(p, ROOT), '(not run)')

def cmd_standin(args):
    """Dry run without the GPU: fills work/<cat>/up_standin (and up_standin_alpha) with a Lanczos x4 of the
    exported inputs, so that "import --up up_standin" exercises the whole CPU path."""
    cats = [c for c in (opt(args, '--cat') or '').split(',') if c]
    limit = int(opt(args, '--limit', 0))
    jobs = []
    for cat in cats or list(CATS):
        for sub, dst in (('in', 'up_standin'), ('in_alpha', 'up_standin_alpha')):
            src = os.path.join(OUT, 'work', cat, sub)
            if not os.path.isdir(src) or (sub == 'in_alpha' and CATS[cat]['alpha'] != 'model'):
                continue
            os.makedirs(os.path.join(OUT, 'work', cat, dst), exist_ok=True)
            for f in sorted(os.listdir(src))[:limit or None]:
                w, h = png_size(os.path.join(src, f))
                jobs.append(['convert', '--rgb', os.path.join(src, f), '--size', '%dx%d' % (4 * w, 4 * h),
                             '--png', os.path.join(OUT, 'work', cat, dst, f)])
    out = dw6tex_batch(jobs, 'standin')
    print(out[-1] if out else 'nothing to do')

# ------------------------------------------------------------------------------------------- import


def alpha_mode(r, info):
    a = info.get('alpha', 'opaque') if info else 'opaque'
    if a == 'opaque':
        return 'opaque'
    if r['fmt'] == 'dxt1':
        return 'punch'
    if a == 'binary':
        return 'binary'      # cut-out: premultiplied filter, re-thresholded at 128
    return 'smooth' if coverage_alpha(r) else 'spec'


def cmd_import(args):
    cats = [c for c in (opt(args, '--cat') or '').split(',') if c]
    deliver = opt(args, '--deliver', 'dds')
    scale_override = opt(args, '--scale')
    limit = int(opt(args, '--limit', 0))
    up_dir = opt(args, '--up', 'up')          # folder name under work/<cat>/ with the x4 outputs
    recs = load_manifest()
    alpha = load_alpha()
    todo, per = [], collections.Counter()
    for r in pick(recs, cats, 0):
        d = os.path.join(OUT, 'work', r['cat'])
        if any(os.path.exists(os.path.join(d, x, r['key'] + '.png')) for x in (up_dir, 'plain')):
            if not limit or per[r['cat']] < limit:
                todo.append(r)
                per[r['cat']] += 1
    jobs, built = [], {}
    for r in todo:
        info = CATS[r['cat']]
        s = int(scale_override) if scale_override else info['scale']
        pad = info['pad']
        d = os.path.join(OUT, 'work', r['cat'])
        up = os.path.join(d, up_dir, r['key'] + '.png')
        k = 4                                   # Real-ESRGAN output is x4 (padding included)
        if not os.path.exists(up):
            up, k = os.path.join(d, 'plain', r['key'] + '.png'), 1
        ai = alpha.get(r['key'], {})
        mode = alpha_mode(r, ai)
        mips = r['mips'] + int(math.log2(s)) if r['mips'] > 1 else 1
        j = ['convert', '--rgb', up, '--crop', '%d,%d,%d,%d' % (k * pad, k * pad, k * r['w'], k * r['h']),
             '--size', '%dx%d' % (s * r['w'], s * r['h']), '--filter', 'lanczos3', '--alpha-mode', mode,
             '--mips', mips, '--fmt', tf(r['fmt'])]
        if mode != 'opaque':
            ua = os.path.join(d, up_dir + '_alpha', r['key'] + '.png')
            j += ['--alpha', ua if k == 4 and info['alpha'] == 'model' and os.path.exists(ua)
                  else os.path.join(d, 'in_alpha', r['key'] + '.png')]
        if deliver == 'dds':
            dst = os.path.join(OUT, 'out', 'textures', r['key'] + '.dds')
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            j += ['--dds', dst]
        else:
            if r['cat'].startswith('ui_') and s != 1 and '--force' not in args:
                raise SystemExit('%s: UI sprites address texels (descriptors carry w/h); g1t delivery only at '
                                 '--scale 1 (use --force to override)' % r['key'])
            dst = os.path.join(OUT, 'jobs', 'raw', r['key'] + '.bin')
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            j += ['--raw', dst]
            built[r['key']] = (dst, s, mips)
        jobs.append(j)
    out = dw6tex_batch(jobs, 'import')
    print('\n'.join(out[-3:]))
    if deliver == 'dds' and todo:
        # A failed GPU run (Vulkan device lost) leaves black or garbage PNGs that build "fine": the
        # 2026-12-13 ui_menu import shipped 270 such DDS and the menu drew black. Never deliver one.
        bad = run_checks(todo, os.path.join(OUT, 'out', 'textures'), 'import_check')
        for k in bad:
            os.remove(os.path.join(OUT, 'out', 'textures', k + '.dds'))
        if bad:
            print('import: %d of %d DDS rejected and deleted (failed upscale?); keys in jobs/import_check_rejected.txt.'
                  ' Rerun the GPU step for their category (run_gpu.ps1 -Only <cat> -Tile 256), then import again.'
                  % (len(bad), len(todo)))
        write_aliases(todo)
    if deliver == 'g1t':
        write_banks(recs, built)


def write_aliases(todo):
    """out/textures/aliases.txt: "<key of G1T level L>\t<key>" for L = 1, 2. FUN_00628880 can skip the top
    mip levels (a texture-quality setting), and then D3D level 0 is G1T level L, so the hook hashes a
    different level; the alias lets it find the same replacement."""
    path = os.path.join(OUT, 'out', 'textures', 'aliases.txt')
    lines = {}
    if os.path.exists(path):
        for ln in open(path):
            if '\t' in ln:
                k, v = ln.rstrip('\n').split('\t')
                lines[k] = v
    for r in todo:
        buf = open(cache_path(r), 'rb').read() if r['container'] != 'raw' else open(r['file'], 'rb').read()
        off, w, h = r['data'], r['w'], r['h']
        for lvl in range(1, min(3, r['mips'])):
            off += level_size(r['fmt'], w, h)
            w, h = max(1, w // 2), max(1, h // 2)
            crc = zlib.crc32(buf[off:off + level_size(r['fmt'], w, h)]) & 0xFFFFFFFF
            lines[key_of(r['fmt'], w, h, crc)] = r['key']
    with open(path, 'w', newline='\n') as f:
        for k in sorted(lines):
            f.write('%s\t%s\n' % (k, lines[k]))


def write_banks(recs, built):
    """Rebuilds every bank that holds a rebuilt texture (all its copies), LZP2-wrapped like the original."""
    by_file = collections.defaultdict(list)
    for r in recs:
        if r['key'] in built and (r['source'] == 'stock' or r['new']):
            by_file[(r['mod'], r['file'], r['container'])].append(r)
    for (mod, full, container), rs in by_file.items():
        buf = bytearray(load_container(full)[1])
        for base in sorted({r['bank'] for r in rs}, reverse=True):
            bank = parse_bank(buf, base)
            rep = {}
            for r in rs:
                if r['bank'] != base:
                    continue
                raw, s, mips = built[r['key']]
                h = bytearray(bytes.fromhex(r['hdr']))
                w, hh = r['w'] * s, r['h'] * s
                h[0] = (mips << 4) | (h[0] & 15)
                h[2] = (int(math.log2(hh)) << 4) | int(math.log2(w))
                rep[r['index']] = (h, open(raw, 'rb').read())
            nb = rebuild_bank(buf, bank, rep)
            buf[base:base + bank['size']] = nb
        data = bytes(buf)
        if container == 'lzp2':
            data = lzp2.compress(data, block_size=len(data))
        dst = os.path.join(OUT, 'out', 'g1t', mod)       # path under <game>\\mods (mods\\ps2\\... for virtual files)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(data)
        print('wrote', os.path.relpath(dst, ROOT))

# ------------------------------------------------------------------------------------------- PS2 art


def ps2art_sources():
    """(name, w, h, rgba) of the PS2-port art that tools/ui builds from (each has a --src hook)."""
    import battle_banners
    import stsel_art
    import weapon_cards
    import ps2fmt
    import tim2png
    out = []
    pics = stsel_art.ps2_renders()
    for r in stsel_art.NEW_ROWS:                       # select ring (main menu story wheel), 512x512
        w, h, rgba, _ = pics[3 + (r - 1)]
        out.append(('row%02d' % r, w, h, rgba))
    for bid, row in sorted(battle_banners.NEW.items()):   # loading banners, 512x384
        w, h, rgba = battle_banners.ps2_art(row[0])
        out.append(('btl%02d' % bid, w, h, rgba))
    cards = weapon_cards.ps2_cards()
    for c in weapon_cards.SIX:                          # weapon cards, 128x88
        for v in range(3):
            w, h, rgba, _ = cards[3 * c + v]
            out.append(('c%02d_v%d' % (c, v), w, h, rgba))
    narr = list(tim2png.pictures(ps2fmt.load(1437)))
    for c in weapon_cards.SIX:                          # Musou narration art, 256x256
        w, h, rgba, _ = narr[c]
        out.append(('n%02d' % c, w, h, rgba))
    return out


def cmd_ps2art(args):
    import pngio
    sub = args[0] if args else ''
    base = os.path.join(OUT, 'ps2art')
    if sub == 'export':
        for d in ('orig', 'in', 'in_alpha'):
            os.makedirs(os.path.join(base, d), exist_ok=True)
        jobs = []
        for name, w, h, rgba in ps2art_sources():
            p = os.path.join(base, 'orig', name + '.png')
            pngio.write_png(p, w, h, rgba)
            jobs.append(['split', p, '--bleed', '--rgb', os.path.join(base, 'in', name + '.png'),
                         '--alpha', os.path.join(base, 'in_alpha', name + '.png')])
        out = dw6tex_batch(jobs, 'ps2art_export')
        print('\n'.join(out[-1:]), '- inputs in', os.path.relpath(os.path.join(base, 'in'), ROOT))
        return
    if sub != 'build':
        print(__doc__)
        return
    standin = '--standin' in args
    up, upa = os.path.join(base, 'up'), os.path.join(base, 'up_alpha')
    if standin:   # no GPU: a Lanczos x4 stands in for Real-ESRGAN to prove the path end to end
        up, upa = os.path.join(base, 'standin_up'), os.path.join(base, 'standin_up_alpha')
        os.makedirs(up, exist_ok=True)
        os.makedirs(upa, exist_ok=True)
        jobs = []
        for f in sorted(os.listdir(os.path.join(base, 'in'))):
            if '--only' in args and not f.startswith(args[args.index('--only') + 1]):
                continue
            for src, dst in ((os.path.join(base, 'in', f), os.path.join(up, f)),
                             (os.path.join(base, 'in_alpha', f), os.path.join(upa, f))):
                w, h = png_size(src)
                jobs.append(['convert', '--rgb', src, '--size', '%dx%d' % (4 * w, 4 * h), '--png', dst])
        dw6tex_batch(jobs, 'ps2art_standin')
    import stsel_art
    import battle_banners
    dst = os.path.join(base, 'standin_src' if standin else 'src')
    for d in ('stsel', 'battle', 'cards', 'narration'):
        os.makedirs(os.path.join(dst, d), exist_ok=True)
    jobs = []
    for name in sorted(os.listdir(os.path.join(base, 'orig'))):
        stem = name[:-4]
        rgb, a = os.path.join(up, name), os.path.join(upa, name)
        if not os.path.exists(rgb):
            continue
        alpha = ['--alpha', a] if os.path.exists(a) else ['--alpha', os.path.join(base, 'in_alpha', name)]
        uw, uh = png_size(rgb)
        if stem.startswith('row'):           # stsel_art --src: rowRR_1024.png, figure placed on 1024 canvas
            ow, oh, orgba = pngio.read_png(os.path.join(base, 'orig', name))
            x0, y0, x1, y1 = stsel_art.bbox(ow, oh, orgba[3::4])
            ox, oy = stsel_art.OFF_X, stsel_art.OFF_Y
            sc, mg = stsel_art.SCALE, stsel_art.MARGIN
            if x0 * sc + ox < mg:
                ox = mg - x0 * sc
            if x1 * sc + ox > 511 - mg:
                ox = 511 - mg - x1 * sc
            if y0 * sc + oy < mg:
                oy = mg - y0 * sc
            if y1 * sc + oy > 511 - mg:
                oy = 511 - mg - y1 * sc
            n = round(ow * 2 * sc)
            jobs.append(['convert', '--rgb', rgb] + alpha + ['--size', '%dx%d' % (n, n), '--canvas', '1024x1024',
                         '--at', '%d,%d' % (int(round(2 * ox)), int(round(2 * oy))), '--alpha-mode', 'smooth',
                         '--png', os.path.join(dst, 'stsel', stem + '_1024.png')])
        elif stem.startswith('btl'):         # battle_banners --src: btlNN_art.png 1280x720 (used as is)
            y0 = int(round(battle_banners.CROP_Y * uh / 384.0))
            ch = int(round(288 * uh / 384.0))
            jobs.append(['convert', '--rgb', rgb, '--crop', '0,%d,%d,%d' % (y0, uw, ch), '--size', '1280x720',
                         '--alpha-mode', 'opaque', '--png', os.path.join(dst, 'battle', stem + '_art.png')])
        elif stem.startswith('c'):           # weapon_cards --src: cCC_vV_256x168.png from the top 128x84
            jobs.append(['convert', '--rgb', rgb] + alpha + ['--crop', '0,0,%d,%d' % (uw, uh * 84 // 88),
                         '--size', '256x168', '--alpha-mode', 'smooth',
                         '--png', os.path.join(dst, 'cards', stem + '_256x168.png')])
        elif stem.startswith('n'):           # weapon_cards --narration --src: nCC_512x512.png
            jobs.append(['convert', '--rgb', rgb] + alpha + ['--size', '512x512', '--alpha-mode', 'smooth',
                         '--png', os.path.join(dst, 'narration', stem + '_512x512.png')])
    out = dw6tex_batch(jobs, 'ps2art_build')
    print('\n'.join(out[-1:]))
    print('hook inputs in', os.path.relpath(dst, ROOT), '- then run (each with --out to try them first):')
    print('  python -I tools/ui/stsel_art.py --src %s' % os.path.relpath(os.path.join(dst, 'stsel'), ROOT))
    print('  python -I tools/ui/battle_banners.py build --src %s' % os.path.relpath(os.path.join(dst, 'battle'), ROOT))
    print('  python -I tools/ui/weapon_cards.py --src %s' % os.path.relpath(os.path.join(dst, 'cards'), ROOT))
    print('  python -I tools/ui/weapon_cards.py --narration --src %s' % os.path.relpath(os.path.join(dst, 'narration'), ROOT))


def read_png(path):
    """8-bit RGB/RGBA non-interlaced PNG (what dw6tex writes) -> (w, h, channels, bytearray)."""
    d = open(path, 'rb').read()
    pos, idat, w, h, ct = 8, b'', 0, 0, 6
    while pos < len(d):
        n, t = struct.unpack('>I4s', d[pos:pos + 8])
        c = d[pos + 8:pos + 8 + n]
        pos += 12 + n
        if t == b'IHDR':
            w, h, _, ct = struct.unpack('>IIBB', c[:10])
        elif t == b'IDAT':
            idat += c
    bpp = 4 if ct == 6 else 3
    raw, st = zlib.decompress(idat), w * bpp
    out, prev, p = bytearray(), bytearray(st), 0
    for _ in range(h):
        f, line = raw[p], bytearray(raw[p + 1:p + 1 + st])
        p += 1 + st
        for x in range(st):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += line
        prev = line
    return w, h, bpp, out


def detail_score(path):
    """Mean |4-neighbour Laplacian| of alpha-weighted luma over the non-black texels."""
    w, h, bpp, px = read_png(path)
    lum = [0.0] * (w * h)
    for k in range(w * h):
        q = k * bpp
        al = (px[q + 3] if bpp == 4 else 255) / 255.0
        lum[k] = (0.3 * px[q] + 0.59 * px[q + 1] + 0.11 * px[q + 2]) * al
    tot = n = 0
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            k = y * w + x
            v = lum[k]
            if v < 4 and lum[k - 1] < 4 and lum[k + 1] < 4:
                continue
            tot += abs(4 * v - lum[k - 1] - lum[k + 1] - lum[k - w] - lum[k + w])
            n += 1
    return tot / n if n else 0.0


def cmd_effects(args):
    """Scores every effect texture for detail -> effect_detail.json (read by policy())."""
    recs = pick(load_manifest(), ['effect'], 0)
    tmp = os.path.join(OUT, 'work', 'effect', 'score')
    os.makedirs(tmp, exist_ok=True)
    jobs = [['decode', ensure_cache(r), r['data'], tf(r['fmt']), r['w'], r['h'],
             '--rgba', os.path.join(tmp, r['key'] + '.png')] for r in recs]
    dw6tex_batch(jobs, 'effects')
    scores = {r['key']: round(detail_score(os.path.join(tmp, r['key'] + '.png')), 2) for r in recs}
    with open(os.path.join(OUT, 'effect_detail.json'), 'w', newline='\n') as f:
        json.dump(scores, f, indent=1, sort_keys=True)
    shutil.rmtree(tmp, ignore_errors=True)
    n = sum(1 for v in scores.values() if v >= EFFECT_DETAIL_MIN)
    print('effects: %d textures scored, %d at or above %.1f go through the model (effect_detail.json)'
          % (len(scores), n, EFFECT_DETAIL_MIN))


# ------------------------------------------------------------------------------------------- renbu aura
# The Renbu aura (docs/re/texture_upscale.md section 9) is effects 139/140 (Renbu levels 1-2) and 135/136 (level 3). All
# four draw their smoke layers with effect texture 64, 6115c22d_dxt5_512x256: two 256x256 frames of curling
# wisps, a soft glow that the model pass leaves stock (detail 4.05 < EFFECT_DETAIL_MIN). Its RGB is grey and a
# function of alpha (mean RGB 129 at alpha 0 up to 254 at 192, per-level sd < 6). Level 3 also uses texture 69
# (ce0e4ce0, lightning), which is a detailed sprite: the model pass handles that one through mods\textures.
#
# "aura" rebuilds texture 64 at 4x on the CPU, for [Quality] renbu_aura=2 (texture_replace.cpp serves
# mods\renbu_aura\<key>.dds whatever texture_replace says):
#   1. decode the stock DXT5;
#   2. remove the DXT5 alpha block noise with a small bilateral filter (it would be sharpened otherwise);
#   3. Catmull-Rom x4;
#   4. unsharp mask at the scale of one stock texel, which tightens the wisps' ridges;
#   5. RGB from alpha through the stock's own alpha->grey curve (so RGB carries no DXT noise either);
#   6. dw6tex encodes DXT5 (the hook needs the stock format) with a full mip chain, which costs nothing when
#      the sampler ignores mips and avoids shimmer when it does not (the frames are minified at 1080p).
# Outputs: work/effect/aura/ (x4 PNGs), out/renbu_aura/<key>.dds, verify/renbu_aura/ (previews).
AURA_KEYS = ['6115c22d_dxt5_512x256']
AURA_SCALE = 4
AURA_BILATERAL = (1.0, 6.0, 2)     # spatial sigma (texels), range sigma (alpha levels), radius, at 1x
AURA_UNSHARP = (4.0, 1.5)          # sigma (texels at 4x = one stock texel), amount
AURA_TINT = (190 / 255.0, 1.0, 240 / 255.0)   # previews only: the emitters' colour bytes be ff f0, read as R,G,B


def write_png(path, w, h, px, channels=3):
    """8-bit RGB (channels 3) or grey (1, written as RGB) PNG from a flat bytes-like or list of ints."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        row = px[y * w * channels:(y + 1) * w * channels]
        if channels == 1:
            row = bytes(v for v in row for _ in range(3))
        raw += bytes(row)

    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(bytes(raw), 6)) + chunk(b'IEND', b''))


def to8(img):
    return bytes(0 if v <= 0 else 255 if v >= 255 else int(v + 0.5) for v in img)


def bicubic_taps(s, b, c):
    """Per output phase of an integer x`s` upscale: (first source offset, 4 normalised weights)."""
    def k(x):
        x = abs(x)
        if x < 1:
            return ((12 - 9 * b - 6 * c) * x ** 3 + (-18 + 12 * b + 6 * c) * x ** 2 + (6 - 2 * b)) / 6
        if x < 2:
            return ((-b - 6 * c) * x ** 3 + (6 * b + 30 * c) * x ** 2 + (-12 * b - 48 * c) * x + (8 * b + 24 * c)) / 6
        return 0.0
    taps = []
    for o in range(s):
        u = (o + 0.5) / s - 0.5
        base = math.floor(u)
        ws = [k(u - base - j) for j in (-1, 0, 1, 2)]
        taps.append((base - 1, [x / sum(ws) for x in ws]))
    return taps


def upscale_int(img, w, h, s, b=0.0, c=0.5):
    """Separable integer upscale, Catmull-Rom by default (b=0, c=0.5), clamp to edge."""
    taps = bicubic_taps(s, b, c)

    def line(src, n):
        out = [0.0] * (n * s)
        for i in range(n):
            for o, (base, ws) in enumerate(taps):
                acc = 0.0
                for j in range(4):
                    q = min(n - 1, max(0, i + base + j))
                    acc += ws[j] * src[q]
                out[i * s + o] = acc
        return out
    rows = [line(img[y * w:(y + 1) * w], w) for y in range(h)]
    W, H = w * s, h * s
    out = [0.0] * (W * H)
    for x in range(W):
        col = line([rows[y][x] for y in range(h)], h)
        for y in range(H):
            out[y * W + x] = col[y]
    return out


def gauss_blur(img, w, h, sigma):
    """Three box passes per axis (close to a Gaussian of `sigma`), clamp to edge."""
    r = max(1, int(round((math.sqrt(4 * sigma * sigma + 1) - 1) / 2)))
    inv = 1.0 / (2 * r + 1)

    def box(src):
        n = len(src)
        out = [0.0] * n
        acc = sum(src[min(n - 1, max(0, q))] for q in range(-r, r + 1))
        for i in range(n):
            out[i] = acc * inv
            acc += src[min(n - 1, i + r + 1)] - src[max(0, i - r)]
        return out
    rows = []
    for y in range(h):
        row = img[y * w:(y + 1) * w]
        for _ in range(3):
            row = box(row)
        rows.append(row)
    out = [0.0] * (w * h)
    for x in range(w):
        col = [rows[y][x] for y in range(h)]
        for _ in range(3):
            col = box(col)
        for y in range(h):
            out[y * w + x] = col[y]
    return out


def bilateral(img, w, h, ss, sr, rad):
    sw = [((dx, dy), math.exp(-(dx * dx + dy * dy) / (2 * ss * ss)))
          for dy in range(-rad, rad + 1) for dx in range(-rad, rad + 1)]
    rw = [math.exp(-(d * d) / (2 * sr * sr)) for d in range(256)]
    out = [0.0] * (w * h)
    for y in range(h):
        for x in range(w):
            c = img[y * w + x]
            acc = tw = 0.0
            for (dx, dy), s in sw:
                v = img[min(h - 1, max(0, y + dy)) * w + min(w - 1, max(0, x + dx))]
                wt = s * rw[min(255, int(abs(v - c)))]
                acc += wt * v
                tw += wt
            out[y * w + x] = acc / tw
    return out


def grey_curve(alpha, grey):
    """Mean stock grey per alpha level 0..255, gaps interpolated, made non-decreasing."""
    acc, n = [0.0] * 256, [0] * 256
    for a, g in zip(alpha, grey):
        acc[a] += g
        n[a] += 1
    known = [(a, acc[a] / n[a]) for a in range(256) if n[a] >= 4]
    lut = []
    for a in range(256):
        lo = max((k for k in known if k[0] <= a), default=known[0])
        hi = min((k for k in known if k[0] >= a), default=(255, 255.0))
        lut.append(lo[1] if hi[0] == lo[0] else lo[1] + (hi[1] - lo[1]) * (a - lo[0]) / (hi[0] - lo[0]))
    for a in range(1, 256):
        lut[a] = max(lut[a], lut[a - 1])
    return lut


def sample(img, w, h, ch, W, H):
    """Display-resolution view of an interleaved image: bilinear when magnifying (the GPU's view of a
    texture without larger mips), area average when minifying by an integer factor (mips)."""
    out = [0.0] * (W * H * ch)
    if W <= w:
        f = w // W
        for y in range(H):
            for x in range(W):
                for c in range(ch):
                    s = 0
                    for yy in range(y * f, y * f + f):
                        base = (yy * w + x * f) * ch + c
                        s += sum(img[base + i * ch] for i in range(f))
                    out[(y * W + x) * ch + c] = s / (f * f)
        return out
    for y in range(H):
        v = min(h - 1.0, max(0.0, (y + 0.5) * h / H - 0.5))
        y0 = int(v)
        y1, fy = min(h - 1, y0 + 1), v - y0
        for x in range(W):
            u = min(w - 1.0, max(0.0, (x + 0.5) * w / W - 0.5))
            x0 = int(u)
            x1, fx = min(w - 1, x0 + 1), u - x0
            for c in range(ch):
                a = img[(y0 * w + x0) * ch + c] * (1 - fx) + img[(y0 * w + x1) * ch + c] * fx
                b = img[(y1 * w + x0) * ch + c] * (1 - fx) + img[(y1 * w + x1) * ch + c] * fx
                out[(y * W + x) * ch + c] = a * (1 - fy) + b * fy
    return out


def aura_preview(path, panels, W, H, bgs):
    """Grid: one row per background, one column per (grey, alpha) panel, additive in AURA_TINT."""
    cols, rows = len(panels), len(bgs)
    gw, gh = W * cols + 8 * (cols - 1), H * rows + 8 * (rows - 1)
    px = bytearray(gw * gh * 3)
    for ri, bg in enumerate(bgs):
        for ci, (grey, alpha) in enumerate(panels):
            ox, oy = ci * (W + 8), ri * (H + 8)
            for y in range(H):
                for x in range(W):
                    i = y * W + x
                    k = alpha[i] / 255.0 * grey[i] / 255.0
                    o = ((oy + y) * gw + ox + x) * 3
                    for c in range(3):
                        v = bg[c] + 255.0 * AURA_TINT[c] * k
                        px[o + c] = 255 if v >= 255 else int(v + 0.5)
    write_png(path, gw, gh, px)


def cmd_aura(args):
    """Builds the enhanced Renbu aura texture(s), checks them against stock and writes previews."""
    recs = {r['key']: r for r in load_manifest()}
    wd = os.path.join(OUT, 'work', 'effect', 'aura')
    dst_dir = os.path.join(OUT, 'out', 'renbu_aura')
    vdir = os.path.join(OUT, 'verify', 'renbu_aura')
    for d in (wd, dst_dir, vdir):
        os.makedirs(d, exist_ok=True)
    s = AURA_SCALE
    for key in AURA_KEYS:
        r = recs[key]
        w, h = r['w'], r['h']
        W, H = w * s, h * s
        st_rgb, st_a = os.path.join(wd, key + '_stock.png'), os.path.join(wd, key + '_stock_alpha.png')
        dw6tex_batch([['decode', ensure_cache(r), r['data'], tf(r['fmt']), w, h, '--rgb', st_rgb, '--alpha', st_a]],
                     'aura_decode')
        _, _, c, rgb = read_png(st_rgb)
        _, _, ca, al = read_png(st_a)
        alpha = [al[i * ca] for i in range(w * h)]
        grey = [(rgb[i * c] + rgb[i * c + 1] + rgb[i * c + 2]) / 3.0 for i in range(w * h)]
        lut = grey_curve(alpha, grey)
        a = bilateral([float(v) for v in alpha], w, h, *AURA_BILATERAL)
        a = upscale_int(a, w, h, s)
        sigma, amount = AURA_UNSHARP
        blurred = gauss_blur(a, W, H, sigma)
        a8 = to8([v + amount * (v - b) for v, b in zip(a, blurred)])
        g8 = bytes(int(lut[v] + 0.5) for v in a8)
        up, up_a = os.path.join(wd, key + '.png'), os.path.join(wd, key + '_alpha.png')
        write_png(up, W, H, g8, 1)
        write_png(up_a, W, H, a8, 1)
        dds = os.path.join(dst_dir, key + '.dds')
        out = dw6tex_batch([['convert', '--rgb', up, '--alpha', up_a, '--size', '%dx%d' % (W, H),
                             '--filter', 'lanczos3', '--alpha-mode', 'spec', '--mips', 0, '--fmt', tf(r['fmt']),
                             '--dds', dds]], 'aura_encode')
        print('\n'.join(out[-2:]))
        bad = run_checks([r], dst_dir, 'aura_check')
        print(open(os.path.join(OUT, 'jobs', 'aura_check.csv')).read().strip())
        if bad:
            os.remove(dds)
            raise SystemExit('aura: %s rejected by the check, not delivered' % key)
        # Previews from the encoded DDS (what the game samples), not from the PNGs.
        dec_rgb, dec_a = os.path.join(wd, key + '_dds.png'), os.path.join(wd, key + '_dds_alpha.png')
        dw6tex_batch([['decode', dds, 128, tf(r['fmt']), W, H, '--rgb', dec_rgb, '--alpha', dec_a]], 'aura_decode')
        _, _, c2, drgb = read_png(dec_rgb)
        _, _, c3, da = read_png(dec_a)
        dgrey = [drgb[i * c2] for i in range(W * H)]
        dalpha = [da[i * c3] for i in range(W * H)]
        bgs = [(14, 14, 20), (92, 88, 84)]
        for name, D in (('2x', 2), ('4x', 4)):      # 2x ~ a close-up at 4K, 4x = texel for texel
            vw, vh = w * D, h * D
            panels = [(sample(grey, w, h, 1, vw, vh), sample(alpha, w, h, 1, vw, vh)),
                      (sample(dgrey, W, H, 1, vw, vh), sample(dalpha, W, H, 1, vw, vh))]
            if D == 4:   # crop the middle of frame 0 so the file stays viewable
                cx, cy, cw, ch_ = vw // 8, vh // 6, vw // 4, vh // 2
                panels = [([p[(cy + y) * vw + cx + x] for y in range(ch_) for x in range(cw)],
                           [q[(cy + y) * vw + cx + x] for y in range(ch_) for x in range(cw)]) for p, q in panels]
                vw, vh = cw, ch_
            aura_preview(os.path.join(vdir, '%s_stock_vs_enhanced_%s.png' % (key, name)), panels, vw, vh, bgs)
        print('aura: %s -> %s (%dx%d DXT5, full mips); previews in %s' % (
            key, os.path.relpath(dds, ROOT), W, H, os.path.relpath(vdir, ROOT)))


def png_size(path):
    with open(path, 'rb') as f:
        head = f.read(24)
    return struct.unpack('>II', head[16:24])

# ------------------------------------------------------------------------------------------- verify


def psnr(a, b, chans):
    se = n = 0
    for i in range(0, len(a), 4):
        for c in chans:
            d = a[i + c] - b[i + c]
            se += d * d
            n += 1
    return 99.0 if se == 0 else 10 * math.log10(255 * 255 * n / se)


def cmd_verify(args):
    global OUT          # check 8 points write_banks at a scratch folder
    import g1t_dump
    import g1t_write
    import pngio
    recs = load_manifest()
    tmp = os.path.join(OUT, 'verify')
    os.makedirs(tmp, exist_ok=True)
    ok = True

    # 1. G1T container round trip, byte-exact, on a few banks of each kind
    banks = ['action/weapon/model/W093_Bachou0.g1t', 'action/unit/model/P10_Chouun_A.g1t', 'ui/ascii.lzp',
             'ui/stsel_e.lzp', 'ui/minimap/mm00.lzp', 'action/item/item.bin2']
    for path in banks:
        full = os.path.join(STOCK, path)
        container, buf = load_container(full)
        bs = find_banks(buf)
        same = all(rebuild_bank(buf, b) == bytes(buf[b['base']:b['base'] + b['size']]) for b in bs)
        lz = ''
        if container == 'lzp2' and len(buf) < 200000:
            lz = ', LZP2 recompress->decompress %s' % ('identical' if unwrap(lzp2.compress(buf, block_size=len(buf))) == buf else 'DIFFERS')
        print('container %-40s %d bank(s), %d textures: rebuild %s%s' % (
            path, len(bs), sum(len(b['records']) for b in bs), 'byte-exact' if same else 'DIFFERS', lz))
        ok &= same

    # 2. DXT re-encode of stock textures (decode -> dw6tex encode -> decode), CRC parity with zlib
    sample, want = [], [('dxt1', 'stage_obj'), ('dxt1', 'ui_menu'), ('dxt1', 'stage_ground'), ('dxt3', None),
                        ('dxt5', 'officer'), ('dxt5', 'stage_obj'), ('dxt5', 'ui_menu'), ('dxt5', 'weapon'),
                        ('rgba8', 'ui_menu')]
    for fmt, cat in want:
        cands = [r for r in recs if r['source'] == 'stock' and r['fmt'] == fmt and (cat is None or r['cat'] == cat)
                 and r['w'] * r['h'] <= 512 * 512]
        if cands:
            cands.sort(key=lambda r: -r['w'] * r['h'])
            sample.append(cands[0])
    jobs = [['roundtrip', ensure_cache(r), r['data'], tf(r['fmt']), r['w'], r['h'], r['mips']] for r in sample]
    out = [ln for ln in dw6tex_batch(jobs, 'verify') if ln.startswith('roundtrip')]
    for r, ln in zip(sample, out):
        crc = ln.split()[4]
        parity = crc == r['key'][:8]
        ok &= parity
        print('%-12s %-38s %s  crc parity %s' % (r['cat'], '%s[%d]' % (r['path'], r['index']), ln[10:], parity))

    # 3. dw6tex encoder vs the repo's Python encoder (tools/weapon/g1t_write.py) on the same pixels:
    #    a 64x64 crop of a stock DXT5 texture, PSNR of each re-encode against the stock decode
    r = next(x for x in sample if x['fmt'] == 'dxt5')
    buf = open(ensure_cache(r), 'rb').read()
    full = g1t_dump.decode('dxt5', r['w'], r['h'], buf[r['data']:r['data'] + r['level0']])
    crop = pngio.crop(r['w'], r['h'], full, 0, 0, 64, 64)
    src_png = os.path.join(tmp, 'crop64.png')
    pngio.write_png(src_png, 64, 64, crop)
    raw = os.path.join(tmp, 'crop64.bin')
    dw6tex_batch([['convert', '--rgb', src_png, '--alpha-from-rgb', '--alpha-mode', 'spec', '--fmt', 'dxt5',
                   '--raw', raw]], 'verify_enc')
    ours = g1t_dump.decode('dxt5', 64, 64, open(raw, 'rb').read())
    py = g1t_dump.decode('dxt5', 64, 64, g1t_write.encode_dxt5(64, 64, [tuple(crop[k:k + 4]) for k in range(0, len(crop), 4)]))
    print('encoder comparison on %s[%d] 64x64: dw6tex rgb %.2f dB alpha %.2f dB | g1t_write.py rgb %.2f dB alpha %.2f dB'
          % (r['path'], r['index'], psnr(crop, ours, (0, 1, 2)), psnr(crop, ours, (3,)),
             psnr(crop, py, (0, 1, 2)), psnr(crop, py, (3,))))

    # 4. identity through the real export/import path (wrap pad -> crop, no upscale) for one punch-through
    #    DXT1 and one DXT5: decode with --pad, rebuild at the stock size from the padded PNG, compare.
    for r in [x for x in sample if x['fmt'] in ('dxt1', 'dxt5')][:3]:
        pad = 8
        rgb, al = os.path.join(tmp, r['key'] + '_rgb.png'), os.path.join(tmp, r['key'] + '_a.png')
        rawp = os.path.join(tmp, r['key'] + '.bin')
        bleed = ['--bleed'] if coverage_alpha(r) else []               # as export does
        res = dw6tex_batch([['decode', ensure_cache(r), r['data'], tf(r['fmt']), r['w'], r['h'], '--pad', pad] + bleed
                            + ['--rgb', rgb, '--alpha', al]], 'verify_id1')
        kind = res[0].split()[1]
        mode = alpha_mode(r, dict(alpha=kind))
        dw6tex_batch([['convert', '--rgb', rgb, '--alpha', al, '--crop', '%d,%d,%d,%d' % (pad, pad, r['w'], r['h']),
                       '--alpha-mode', mode, '--fmt', r['fmt'], '--mips', 1, '--raw', rawp]], 'verify_id2')
        buf = open(ensure_cache(r), 'rb').read()
        a = g1t_dump.decode(r['fmt'], r['w'], r['h'], buf[r['data']:r['data'] + r['level0']])
        b = g1t_dump.decode(r['fmt'], r['w'], r['h'], open(rawp, 'rb').read())
        mism = sum((a[i] < 128) != (b[i] < 128) for i in range(3, len(a), 4))
        print('identity path %-28s alpha %-6s mode %-6s rgb %.2f dB, alpha %.2f dB, 1-bit mask mismatches %d'
              % (r['key'], kind, mode, psnr(a, b, (0, 1, 2)), psnr(a, b, (3,)), mism))

    # 5. stand-in upscale (Lanczos x4 instead of Real-ESRGAN) -> 2x DDS, header check
    r = next(x for x in sample if x['cat'] == 'weapon')
    rgb, al = os.path.join(tmp, 'w_rgb.png'), os.path.join(tmp, 'w_a.png')
    up = os.path.join(tmp, 'w_up.png')
    dds = os.path.join(tmp, r['key'] + '.dds')
    dw6tex_batch([['decode', ensure_cache(r), r['data'], r['fmt'], r['w'], r['h'], '--bleed', '--rgb', rgb, '--alpha', al],
                  ['convert', '--rgb', rgb, '--size', '%dx%d' % (4 * r['w'], 4 * r['h']), '--png', up],
                  ['convert', '--rgb', up, '--alpha', al, '--size', '%dx%d' % (2 * r['w'], 2 * r['h']),
                   '--alpha-mode', 'spec', '--mips', r['mips'] + 1, '--fmt', r['fmt'], '--dds', dds]], 'verify_dds')
    d = open(dds, 'rb').read()
    hh, ww, mips = struct.unpack_from('<III', d, 12)[0], struct.unpack_from('<I', d, 16)[0], struct.unpack_from('<I', d, 28)[0]
    expect = 128 + chain_size(r['fmt'], ww, hh, mips)
    good = d[:4] == b'DDS ' and d[84:88] == r['fmt'].upper().encode() and len(d) == expect
    ok &= good
    print('stand-in x4 -> 2x DDS %s: %dx%d %d mips %s, %d bytes %s' % (os.path.basename(dds), ww, hh, mips,
                                                                   d[84:88].decode(), len(d), 'OK' if good else 'BAD'))
    # 6. DXT1 1-bit alpha: does any stock DXT1 use it? (decode stats only, every unique DXT1 level 0)
    d1 = [r for r in pick(recs, [], 0) if r['fmt'] == 'dxt1']
    res = [ln for ln in dw6tex_batch([['decode', ensure_cache(r), r['data'], 'dxt1', r['w'], r['h']] for r in d1],
                                     'verify_dxt1') if ln.startswith('alpha ')]
    kinds = collections.Counter(ln.split()[1] for ln in res)
    print('stock/port DXT1 alpha survey: %d textures, %s' % (len(res), dict(kinds)))

    # 7. synthetic punch-through: a UI DXT5 with transparent texels encoded as DXT1 1-bit, at 1x and at 2x
    #    with mips; the decoded 1-bit mask must equal the thresholded alpha (written by convert --png)
    rgb, al = os.path.join(tmp, 'p_rgb.png'), os.path.join(tmp, 'p_a.png')
    src = None
    for c in [r for r in pick(recs, ['ui_menu', 'ui_font'], 0) if r['fmt'] == 'dxt5' and 64 <= r['w'] <= 256
              and r['h'] <= 256][:120]:           # first texture with 5-95 % transparent texels
        dw6tex_batch([['decode', ensure_cache(c), c['data'], 'dxt5', c['w'], c['h'], '--rgba', rgb]], 'verify_p0')
        _, _, px = pngio.read_png(rgb)
        frac = sum(px[i] < 128 for i in range(3, len(px), 4)) * 4 / len(px)
        if 0.05 < frac < 0.95:
            src = c
            break
    if src is None:
        print('punch-through: no suitable UI texture found')
        ok = False
    else:
        dw6tex_batch([['decode', ensure_cache(src), src['data'], 'dxt5', src['w'], src['h'], '--bleed', '--rgb', rgb,
                       '--alpha', al]], 'verify_p0')
    for s in ((1, 2) if src else ()):
        w, h = s * src['w'], s * src['h']
        png, raw = os.path.join(tmp, 'p%d.png' % s), os.path.join(tmp, 'p%d.bin' % s)
        dw6tex_batch([['convert', '--rgb', rgb, '--alpha', al, '--size', '%dx%d' % (w, h), '--alpha-mode', 'punch',
                       '--fmt', 'dxt1', '--mips', 0, '--png', png, '--raw', raw]], 'verify_p%d' % s)
        _, _, ref = pngio.read_png(png)
        dec = g1t_dump.decode('dxt1', w, h, open(raw, 'rb').read()[:level_size('dxt1', w, h)])
        bad = sum((ref[i] >= 128) != (dec[i] >= 128) for i in range(3, len(ref), 4))
        transparent = sum(ref[i] < 128 for i in range(3, len(ref), 4))
        opq = [i for i in range(0, len(ref), 4) if ref[i + 3] >= 128]
        se = sum((ref[i + c] - dec[i + c]) ** 2 for i in opq for c in range(3))
        db = 99.0 if se == 0 else 10 * math.log10(255 * 255 * 3 * len(opq) / se)
        good = bad == 0 and 0 < transparent < w * h
        ok &= good
        print('punch-through %dx from %s[%d]: %dx%d, %d of %d texels transparent, mask mismatches %d, rgb of '
              'opaque texels %.2f dB %s' % (s, src['path'], src['index'], w, h, transparent, w * h, bad, db,
                                            'OK' if good else 'BAD'))

    # 8. G1T delivery (write_banks) at scale 1 for one weapon texture: rebuilt bank parses, same size, the
    #    texture decodes to the re-encode; output removed afterwards
    r = next(x for x in sample if x['cat'] == 'weapon')
    rgb = os.path.join(tmp, 'g_rgb.png')
    raw = os.path.join(tmp, 'g.bin')
    dw6tex_batch([['decode', ensure_cache(r), r['data'], r['fmt'], r['w'], r['h'], '--rgba', rgb],
                  ['convert', '--rgb', rgb, '--alpha-from-rgb', '--alpha-mode', 'spec', '--mips', r['mips'],
                   '--fmt', r['fmt'], '--raw', raw]], 'verify_g1t')
    saved, OUT = OUT, tmp
    try:
        write_banks(recs, {r['key']: (raw, 1, r['mips'])})
    finally:
        OUT = saved
    outs = [x for x in recs if x['key'] == r['key'] and (x['source'] == 'stock' or x['new'])]
    for x in outs:
        p = os.path.join(tmp, 'out', 'g1t', x['mod'])
        nb = find_banks(load_container(p)[1]) if os.path.exists(p) else []
        orig = find_banks(load_container(x['file'])[1])
        good = len(nb) == len(orig) and nb[0]['size'] == orig[0]['size'] and \
            load_container(p)[1][nb[0]['records'][x['index']]['data']:][:r['total']] == open(raw, 'rb').read()
        ok &= good
        print('g1t delivery %s: %d bank(s), size %d (stock %d), texture data = re-encode: %s' % (
            x['mod'], len(nb), nb[0]['size'] if nb else 0, orig[0]['size'], 'OK' if good else 'BAD'))
    shutil.rmtree(os.path.join(tmp, 'out'), ignore_errors=True)
    print('verify:', 'all checks passed' if ok else 'FAILURES above')


def main():
    args = sys.argv[1:]
    cmd = args.pop(0) if args else ''
    fn = {'inventory': cmd_inventory, 'export': cmd_export, 'gpu-script': cmd_gpu_script, 'import': cmd_import,
          'ps2art': cmd_ps2art, 'verify': cmd_verify, 'standin': cmd_standin, 'effects': cmd_effects,
          'check': cmd_check, 'aura': cmd_aura}.get(cmd)
    if not fn:
        print(__doc__)
        return
    fn(args)


if __name__ == '__main__':
    main()
