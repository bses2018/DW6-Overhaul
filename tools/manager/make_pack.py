"""Write a hi-res texture pack (the format in mgr_pack.py) from an installed mods folder: for the author.

    python -I tools/manager/make_pack.py --mods "<game>\\mods" --out <folder> [--inventory <upscale inventory.csv>]
           [--include textures,renbu_aura,ps2art,movie254] [--part-mb N] [--version V] [--title T]
           [--store] [--list]

Groups:
    textures    mods\\textures\\*.dds + aliases.txt (aliases.txt goes into every part)
    renbu_aura  mods\\renbu_aura\\*
    ps2art      the hi-res PS2 art (build_all CLASS_RULES 'gpu' files outside textures\\ and movie\\):
                btl25-29_e.lzp, camp_e.lzp, stsel_e.lzp, ui\\chara\\*, ui\\narration\\chara*, the five
                *-BriefingGround.g1t
    movie254    the Real-ESRGAN Tong Gate flood movie
One zip by default (<pack>-<version>.zip; PS2-tagged files under ps2_only/mods/, the rest under mods/).
With --part-mb N: the textures are split by their upscale category (inventory.csv 'cat'), and a category larger
than N MB is split again; renbu_aura, ps2art and movie254 get parts of their own. Each part is a zip
(deflate unless --store) named <pack>-<version>-<NN>-<part>.zip, with dw6pack.json at the root.

The PS2 tag: a texture is "ps2": true when the upscale inventory has it only from a 'port' bank (made from the
PS2 disc), or when the texture is not in the inventory at all (unknown origin, locked to be safe). Every file
of ps2art and movie254 is tagged. The manager installs tagged files only for a player with a valid PS2 disc.
--list prints the parts without writing anything. Standard library only.
"""
import argparse
import csv
import fnmatch
import hashlib
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import build_all as B   # noqa: E402
import mgr_pack as P    # noqa: E402

GROUPS = ('textures', 'renbu_aura', 'ps2art', 'movie254')


README = '''%(title)s, version %(version)s

Easiest: start "DW6 Overhaul.exe", open the page HD pack and choose this zip. It checks every file and can take them
out again.%(ps2_auto)s%(note)s

By hand: extract the mods folder of this zip into the game folder (the folder with DW6_WIN.exe), so the files
land in <game>\\mods\\. The overhaul (dinput8.dll) must be installed; texture loading is on by default.
%(ps2_hand)s'''
PS2_AUTO = ' It adds the files in ps2_only\\ when you have installed the PS2 content.'
PS2_HAND = '''Only if you have the PS2 content installed: also copy ps2_only\\mods into the game folder. Without the PS2
content, leave ps2_only out (those files replace menus that only the PS2 content uses).
'''


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def inventory(path):
    """{key: (category, made only from PS2 'port' banks)}"""
    src, cat = {}, {}
    if path and os.path.exists(path):
        with open(path, encoding='utf-8', newline='') as f:
            for r in csv.DictReader(f):
                src.setdefault(r['key'], set()).add(r['source'])
                cat.setdefault(r['key'], r['cat'])
    return {k: (cat[k], 'stock' not in s) for k, s in src.items()}


def collect(mods, groups, inv):
    """[(group/part name, rel, ps2)]"""
    out = []
    for dp, dn, fn in os.walk(mods):
        dn.sort()
        for f in sorted(fn):
            rel = os.path.relpath(os.path.join(dp, f), mods).replace('\\', '/')
            if any(fnmatch.fnmatch(rel, g) for g in B.IGNORE) or not P.safe_rel(rel):
                continue
            if rel.startswith('textures/') and 'textures' in groups:
                if rel == 'textures/aliases.txt':
                    continue                      # added to every part below
                key = os.path.splitext(f)[0]
                cat, ps2 = inv.get(key, ('other', True))
                out.append(('tex-' + cat, rel, ps2))
            elif rel.startswith('renbu_aura/') and 'renbu_aura' in groups:
                out.append(('renbu_aura', rel, False))
            elif rel == 'movie/movie254.wmv' and 'movie254' in groups:
                out.append(('movie254', rel, True))
            elif 'ps2art' in groups and not rel.startswith(('textures/', 'movie/')) and B.file_class(rel) == 'gpu':
                out.append(('ps2art', rel, True))
    return out


def split(items, mods, limit):
    """{part name: [(rel, ps2)]} with each part under limit bytes (a single larger file gets a part to itself)."""
    groups = {}
    for g, rel, ps2 in items:
        groups.setdefault(g, []).append((rel, ps2))
    parts = {}
    for g in sorted(groups):
        cur, size, n = [], 0, 1
        for rel, ps2 in groups[g]:
            s = os.path.getsize(os.path.join(mods, *rel.split('/')))
            if cur and size + s > limit:
                parts['%s-%d' % (g, n)] = cur
                cur, size, n = [], 0, n + 1
            cur.append((rel, ps2))
            size += s
        parts[g if n == 1 else '%s-%d' % (g, n)] = cur
    return parts


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--mods', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--inventory', help='extracted/upscale/inventory.csv (texture categories and the PS2 tag)')
    ap.add_argument('--include', default='textures,renbu_aura,ps2art,movie254')
    ap.add_argument('--part-mb', type=int, default=0, help='split into parts of at most this size (0: one zip, the default)')
    ap.add_argument('--pack', default='dw6-overhaul-hires')
    ap.add_argument('--title', default='DW6 Overhaul hi-res textures')
    ap.add_argument('--version', default='1')
    ap.add_argument('--note', default='', help='one more paragraph for the README of the zip')
    ap.add_argument('--store', action='store_true', help='no compression (faster; DDS shrinks about 10-30%% with deflate)')
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args(argv)
    groups = [g for g in a.include.split(',') if g]
    bad = set(groups) - set(GROUPS)
    if bad:
        raise SystemExit('unknown group(s): %s' % ', '.join(sorted(bad)))
    inv = inventory(a.inventory)
    if 'textures' in groups and not inv:
        print('note: no inventory: every texture is tagged ps2 and lands in one "tex-other" category')
    items = collect(a.mods, groups, inv)
    if a.part_mb:
        parts = split(items, a.mods, a.part_mb * 2 ** 20)
    else:
        parts = {'all': [(rel, ps2) for _g, rel, ps2 in items]}
    aliases = os.path.join(a.mods, 'textures', 'aliases.txt')
    names = sorted(parts)
    for i, name in enumerate(names, 1):
        files = parts[name]
        if 'textures' in groups and os.path.exists(aliases) and (name.startswith('tex-') or name == 'all'):
            files = [('textures/aliases.txt', False)] + files
        size = sum(os.path.getsize(os.path.join(a.mods, *r.split('/'))) for r, _ in files)
        print('%2d %-24s %5d files %8.1f MB  ps2-tagged %d' % (i, name, len(files), size / 2 ** 20,
                                                              sum(1 for _, p in files if p)))
        if a.list:
            continue
        os.makedirs(a.out, exist_ok=True)
        man = {'format': P.FORMAT, 'pack': a.pack, 'title': a.title, 'version': a.version, 'part': name,
               'part_index': i, 'parts': len(names), 'files': []}
        for rel, ps2 in files:
            p = os.path.join(a.mods, *rel.split('/'))
            man['files'].append({'path': rel, 'size': os.path.getsize(p), 'sha256': sha256(p), 'ps2': bool(ps2)})
        zp = os.path.join(a.out, '%s-%s.zip' % (a.pack, a.version) if name == 'all'
                          else '%s-%s-%02d-%s.zip' % (a.pack, a.version, i, name))
        comp = zipfile.ZIP_STORED if a.store else zipfile.ZIP_DEFLATED
        with zipfile.ZipFile(zp + '.part', 'w', compression=comp, allowZip64=True) as z:
            z.writestr(P.MANIFEST, json.dumps(man, indent=1))
            z.writestr('README.txt', README % {'title': a.title, 'version': a.version, 'note': '\n\n' + a.note if a.note else '',
                                              'ps2_auto': PS2_AUTO if any(t for _r, t in files) else '',
                                              'ps2_hand': PS2_HAND if any(t for _r, t in files) else ''})
            for rel, ps2 in files:
                z.write(os.path.join(a.mods, *rel.split('/')), (P.PS2_ROOT if ps2 else 'mods/') + rel)
        os.replace(zp + '.part', zp)
    return 0


if __name__ == '__main__':
    sys.exit(main())
