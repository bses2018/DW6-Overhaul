"""The colour files for the auras of the evolved outfits (docs/re/evolved_glow.md section 3).

  python -I tools/strikeforce/aura_colours.py <out folder> [officer number ...]

Writes <out folder>/<officer>/8/aura.txt for all officers with an evolved look, or for those named. The folder has the
shape of mods/outfits. The colours are our own choice: the hue of each officer's burst effect in Strikeforce as far as it
fits the outfit. The lightning stays what it was before there were files: white, and ice blue for Zhao Yun.
"""
import os
import sys

# officer: (name, colour at the outline, colour of the flames or None: made from the first one)
COLOURS = {
    0: ('Xiahou Dun', 'A0A0FF', '5038FF'),
    1: ('Dian Wei', 'FFC080', 'FF6030'),
    2: ('Sima Yi', 'D8A8FF', '8A30FF'),
    3: ('Zhang Liao', 'A0C0FF', '5838FF'),
    4: ('Cao Cao', '80E8FF', '3050FF'),
    5: ('Zhou Yu', 'FF9860', 'FF1010'),
    6: ('Lu Xun', 'FFE080', 'FF5828'),
    7: ('Sun Shang Xiang', 'FFC0C8', 'FF7038'),
    8: ('Gan Ning', 'FFC080', 'FF5030'),
    9: ('Sun Jian', 'FFD060', 'FF2810'),
    10: ('Zhao Yun', '9FD8FF', None),
    11: ('Guan Yu', 'FFB060', 'FF2018'),
    12: ('Zhang Fei', 'FFF080', 'FFA040'),
    13: ('Zhuge Liang', 'E0FFF4', '70E8C0'),
    14: ('Liu Bei', 'D8FFA0', '70E020'),
    15: ('Diao Chan', 'FFC0FF', 'D860FF'),
    16: ('Lu Bu', 'FF9048', 'F00808'),
    17: ('Xu Zhu', '80E8FF', '2070FF'),
    18: ('Xiahou Yuan', '80C8FF', '2060FF'),
    19: ('Xu Huang', '80D8FF', '1070FF'),
    20: ('Zhang He', 'D0B8FF', '7858FF'),
    21: ('Cao Ren', '90C8FF', '1050FF'),
    22: ('Cao Pi', '7FD0FF', None),
    23: ('Taishi Ci', 'FFC070', 'FF5018'),
    24: ('Lu Meng', 'FFB070', 'E03010'),
    25: ('Huang Gai', 'FFC080', 'FF7030'),
    26: ('Zhou Tai', '80B0FF', '7010F0'),
    27: ('Ling Tong', 'FFF0B0', 'FF8830'),
    28: ('Sun Ce', 'FFA060', 'FF3828'),
    29: ('Sun Quan', 'FFE0A0', 'FF6020'),
    30: ('Ma Chao', 'D0FFB0', '40E890'),
    31: ('Huang Zhong', 'FFE080', 'FF8018'),
    32: ('Wei Yan', 'A8FFC0', '18E870'),
    33: ('Guan Ping', 'FFC868', 'FF3818'),
    34: ('Pang Tong', 'FFD870', 'FF9010'),
    35: ('Dong Zhuo', 'FFA0FF', '8048FF'),
    36: ('Yuan Shao', 'FFF0A0', 'FFB030'),
    37: ('Zhang Jiao', 'FFF080', 'FFB028'),
    38: ('Zhen Ji', 'D0A8FF', '7038FF'),
    39: ('Xiao Qiao', 'FFB0FF', 'F048F0'),
    40: ('Yue Ying', 'D8FFA0', '60F0A0'),
    # added officers, by their numbers in the DLL (docs/content_contract.md): it reads this file for them too
    41: ('Meng Huo', 'FFB070', 'FF3010'),
    43: ('Jiang Wei', 'C8FFD8', '30E890'),
    44: ('Da Qiao', 'FFC8D0', 'FF5878'),
}
# The lightning, colour and strength in percent. Do not change: the author likes it as it is.
LIGHTNING = {10: ('9FD8FF', 70)}
WHITE = 'FFFFFF', 100


def text(officer):
    name, colour, flame = COLOURS[officer]
    lightning, strength = LIGHTNING.get(officer, WHITE)
    lines = ['# Aura of the evolved outfit: %s' % name, 'color = ' + colour]
    if flame:
        lines.append('flame = ' + flame)
    if lightning != colour:
        lines.append('lightning = ' + lightning)
    if strength != 100:
        lines.append('lightning_strength = %d' % strength)
    return '\n'.join(lines) + '\n'


def main(a):
    if not a or not all(x.isdigit() and int(x) in COLOURS for x in a[1:]):
        print(__doc__)
        return 2
    for officer in [int(x) for x in a[1:]] or sorted(COLOURS):
        folder = os.path.join(a[0], '%02d' % officer, '8')
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, 'aura.txt'), 'w', encoding='ascii', newline='\n') as f:
            f.write(text(officer))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
