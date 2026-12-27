"""The mythic (fourth) weapons of the 41 officers of the game: a look of their own, made from the player's own files.

  python -I tools/weapon/mythic_looks.py [--only <keys>] [--wo3u <game folder>] [--preview <folder>] <extracted/pc> <mods folder> <out mods folder>

Writes mods/mythic/<officer key>/weapon_d.g1m and .g1t, and weapon_d2 where the second hand holds another piece; without the
folder of an officer the DLL shows the Standard weapon.  src/game/mythic_weapons.cpp loads them, docs/re/mythic_weapons.md 5.7.

The model is the officer's Strength weapon, the best that the game has, in other metals: LOOKS.  Files in the mods folder count
before those of the game, so the weapons of the PS2 are taken where the player has them.  With --wo3u an officer in BETTER gets
the fourth weapon of Warriors Orochi 3 Ultimate, one of the same kind and grip.  It is scaled to the length of the DW6 weapon:
the hit box stays that of the Strength weapon.  Any trouble with that game leads back to the first way.
"""
import colorsys
import glob
import os
import struct
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('g1t', 'newchars', 'wo3u', 'ps3', 'ui', 'linkdata', 'dw8', 'anim')]
import g1t_dump  # noqa: E402
import g1t_write  # noqa: E402

KEYS = ('xiahoudun dianwei simayi zhangliao caocao zhouyu luxun sunshangxiang ganning sunjian zhaoyun guanyu zhangfei zhugeliang '
        'liubei diaochan lubu xuzhu xiahouyuan xuhuang zhanghe caoren caopi taishici lumeng huanggai zhoutai lingtong sunce '
        'sunquan machao huangzhong weiyan guanping pangtong dongzhuo yuanshao zhangjiao zhenji xiaoqiao yueying').split()
ARROW, NOTHING = 162, 255
TABLE = 'action/weapon/model/WeaponData.bin'

# (steel, trimmings, colour): what grey metal becomes, what gold, brass and wood become, and the hue of ribbons, stones and
# lacquer in degrees (None: as it is).  A fourth value: how much colour still counts as steel, for blades with rust or a warm tone.
GOLD, DARK, PALE, KEEP = 'gold', 'dark', 'pale', None
LOOKS = {
    'xiahoudun': (DARK, GOLD, 0), 'sunjian': (GOLD, GOLD, 0), 'zhouyu': (GOLD, DARK, 44),
    'xuzhu': (GOLD, DARK, 0, .5), 'dongzhuo': (GOLD, DARK, 0, .46), 'yuanshao': (GOLD, DARK, 0, .4), 'pangtong': (GOLD, DARK, 0, .5),
}
USUAL = GOLD, DARK, 0
RAMPS = {GOLD: ((0, (20, 9, 2)), (70, (116, 66, 14)), (140, (214, 152, 44)), (200, (255, 218, 112)), (255, (255, 248, 214))),
         DARK: ((0, (3, 3, 6)), (90, (24, 23, 32)), (170, (66, 63, 80)), (255, (176, 172, 196))),
         PALE: ((0, (24, 24, 30)), (90, (112, 114, 126)), (170, (214, 216, 226)), (255, (255, 255, 255)))}
BETTER = {'zhaoyun', 'guanyu', 'lumeng', 'zhoutai', 'caocao'}     # the same kind of weapon there; looked at one by one
FOURTH = 10154                                  # entry of LINKFILE_000: + 4 x officer, in the order of this game


def step(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def ramp(name, grey):
    line = RAMPS[name]
    for (a, p), (b, q) in zip(line, line[1:]):
        if grey <= b:
            t = (grey - a) / (b - a)
            return tuple(u + (v - u) * t for u, v in zip(p, q))
    return line[-1][1]


def painted(p, look):
    steel, trim, hue = look[:3]
    most = look[3] if len(look) > 3 else .26
    r, g, b, a = p
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    grey = .3 * r + .59 * g + .11 * b
    metal = 1 - step(most - .08, most + .08, s) if v > .12 else 1.0       # how much of it is without a colour
    warm = step(12, 22, h * 360) * (1 - step(62, 74, h * 360))
    of_steel = ramp(steel, min(255, grey * 1.12)) if steel else (r, g, b)
    of_trim = ramp(trim, min(255, grey * 1.1)) if trim else (r, g, b)
    if hue is None:
        of_colour = r, g, b
    else:
        of_colour = tuple(255 * c for c in colorsys.hsv_to_rgb(hue / 360, min(1.0, s * 1.1), v))
    out = (metal * x + (1 - metal) * (warm * y + (1 - warm) * z) for x, y, z in zip(of_steel, of_trim, of_colour))
    return tuple(max(0, min(255, round(c))) for c in out) + (a,)


def recolour(g1t, look):
    _, _, kind, w, h, data = next(iter(g1t_dump.textures(g1t)))
    rgba = g1t_dump.decode(kind, w, h, data)
    known, pixels = {}, []
    for k in range(0, len(rgba), 4):
        p = tuple(rgba[k:k + 4])
        if p not in known:
            known[p] = painted(p, look)
        pixels.append(known[p])
    return g1t_write.build_g1t(g1t_write.mip_chain(w, h, pixels, 128))


class Files:
    def __init__(self, pc, mods):
        self.roots = [r for r in (mods, pc) if r]

    def path(self, pattern):
        for root in self.roots:
            found = sorted(glob.glob(os.path.join(glob.escape(root), *pattern.split('/'))))
            if found:
                return found[0]
        raise FileNotFoundError(pattern)

    def read(self, pattern):
        with open(self.path(pattern), 'rb') as f:
            return f.read()

    def weapon(self, number):
        """model and texture of a weapon model number; three numbers share a file from 54 on"""
        if 54 <= number < 180:
            number = (number - 54) // 3 * 3 + 54
        stem = 'action/weapon/model/W%03d_*' % number
        return self.read(stem + '.g1m'), self.read(stem + '.g1t')


def pieces(files, officer, rank=1):
    """the model numbers of an officer's hands, without an arrow and without a second one that is the same"""
    row = 16 * (3 * officer + rank)
    out = []
    for number in files.read(TABLE)[row:row + 2]:
        if number not in (NOTHING, ARROW) and number not in out:
            out.append(number)
    return out


def length(model):
    """how far a weapon reaches from the hand"""
    import weapon
    return max(v[0][0] for _, verts, _ in weapon.stiff(model) for v in verts)


def from_wo3u(files, key, game):
    """the fourth weapon of Warriors Orochi 3 Ultimate, as long as the Strength weapon here"""
    import weapon
    import wo3u
    officer = KEYS.index(key)
    model, page = weapon.parts(wo3u.read_entry(game, '000', FOURTH + 4 * officer))[:2]
    here = length(files.weapon(pieces(files, officer)[0])[0])
    there = length(weapon.convert(model))
    if not .6 < here / there < 1.6:
        raise ValueError('a weapon of another length')
    return [(weapon.convert(model, (0, (0, 0, 0), (0, 0, 0), here / there)), weapon.convert_texture(page))]


def build(files, key, game=None):
    """[(model, texture)] of the mythic weapon: one, or two where the hands hold different pieces"""
    if game and key in BETTER:
        try:
            return from_wo3u(files, key, game)
        except (OSError, ValueError, KeyError, IndexError, TypeError, struct.error) as e:
            print('%-14s not from Warriors Orochi 3: %s' % (key, e), flush=True)
    out = []
    for number in pieces(files, KEYS.index(key)):
        model, page = files.weapon(number)
        out.append((model, recolour(page, LOOKS.get(key, USUAL))))
    return out


def whole(data, magic):
    return data[:4] == magic and struct.unpack_from('<I', data, 8)[0] == len(data)


def write(folder, parts):
    if any(not whole(m, b'_M1G') or not whole(t, b'GT1G') for m, t in parts):
        raise ValueError('a file is not complete')
    os.makedirs(folder, exist_ok=True)
    for name, files in zip(('weapon_d', 'weapon_d2'), parts):
        for end, data in zip(('.g1m', '.g1t'), files):
            with open(os.path.join(folder, name + end + '.part'), 'wb') as f:
                f.write(data)
            os.replace(os.path.join(folder, name + end + '.part'), os.path.join(folder, name + end))


def main(a):
    options = {'--only': None, '--wo3u': None, '--preview': None}
    while a and a[0] in options:
        options[a[0]] = a[1]
        a = a[2:]
    if len(a) != 3:
        raise SystemExit(__doc__)
    files, out = Files(a[0], a[1]), os.path.join(a[2], 'mythic')
    only = options['--only'].split(',') if options['--only'] else KEYS
    bad = 0
    for key in only:
        if key not in KEYS:
            raise SystemExit('%s: no such officer' % key)
        try:
            parts = build(files, key, options['--wo3u'])
            write(os.path.join(out, key), parts)
        except (OSError, ValueError, KeyError, IndexError, struct.error) as e:
            print('%-14s FAILED: %s' % (key, e), flush=True)
            bad += 1
            continue
        print('%-14s %d piece%s' % (key, len(parts), 's' * (len(parts) > 1)), flush=True)
        if options['--preview']:
            preview(options['--preview'], files, key, parts)
    return bad


def preview(folder, files, key, parts):
    """Standard, Strength and mythic next to each other"""
    import cards
    import menghuo_art as art
    os.makedirs(folder, exist_ok=True)
    officer = KEYS.index(key)
    shown = [files.weapon(pieces(files, officer, rank)[0]) for rank in (0, 1)] + parts
    art.save_preview(os.path.join(folder, '%02d_%s.png' % (officer + 1, key)),
                     [cards.drawn(m, t).resize(304, 168) for m, t in shown])


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
