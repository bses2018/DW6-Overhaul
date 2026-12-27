"""Meng Huo's skill tree for officer slot 41, from menghuo_skill_tree.txt and the player's own PC files.

  python -I tools/ps3/menghuo_skills.py <extracted/pc> <out mods folder>

Two files describe a tree: skill.bin (one skill number per node, 41 officers) and ui/skill_tree.bin (49 nodes of
8 bytes per officer: neighbours and place on the screen). His row is written down in the text file; every skill in
it is one the PC game has. No disc is needed.

Writes ui/skill_tree.bin (42 rows) and guests/menghuo/skill.bin (his 49 bytes).
"""
import os
import struct
import sys

NODES, ROW = 49, 49 * 8
STAND_IN = {41: 17, 42: 16, 43: 10, 44: 39, **dict.fromkeys(range(45, 51), 16), 46: 39, 47: 1, 48: 5}
TEXT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'menghuo_skill_tree.txt')


def skill_rows(d):
    n = struct.unpack_from('<I', d)[0]
    return [d[o:o + s] for o, s in (struct.unpack_from('<2I', d, 4 + 8 * i) for i in range(n))]


def with_row(tree, officer, row):
    """The tree file with the row of an added officer. Longer files keep the rows of the others; rows that are missing in
    between are those of the officers that the added ones stand on (kGuestTable in src/game/slot42_guests.h)."""
    if len(tree) % ROW or len(tree) < 41 * ROW or len(row) != ROW:
        raise ValueError('unexpected skill files')
    rows = [tree[o:o + ROW] for o in range(0, len(tree), ROW)]
    while len(rows) <= officer:
        rows.append(rows[STAND_IN[len(rows)]])
    rows[officer] = row
    return b''.join(rows)


def read_tree(path):
    """(skill numbers, tree row) of the text file; its header describes the columns."""
    skill, tree, links = bytearray(), bytearray(), []
    with open(path, encoding='utf-8') as f:
        rows = [s.split() for s in (line.split('#')[0] for line in f) if s.strip()]
    for i, r in enumerate(rows):
        if len(r) != 6 or int(r[0]) != i:
            raise SystemExit(f'{path}: node {i} is missing or malformed')
        before, after = ([] if s == '-' else [int(v) for v in s.split(',')] for s in r[4:])
        if len(before) > 3 or len(after) > 3 or any(not 0 <= v < NODES for v in before + after):
            raise SystemExit(f'{path}: node {i} has impossible neighbours')
        links.append((before, after))
        skill.append(int(r[1]))
        for side in (before, after):
            tree += bytes(side + [0xFF] * (3 - len(side)))
        tree += bytes((int(r[2]), int(r[3])))
    if len(rows) != NODES:
        raise SystemExit(f'{path}: {len(rows)} nodes instead of {NODES}')
    for i, sides in enumerate(links):
        for side in (0, 1):
            if any(i not in links[v][1 - side] and i not in links[v][side] for v in sides[side]):
                raise SystemExit(f'{path}: a link of node {i} goes only one way')
    return bytes(skill), bytes(tree)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    pc_dir, out = sys.argv[1:]
    with open(os.path.join(pc_dir, 'ui/skill_tree.bin'), 'rb') as f:
        pc_tree = f.read()
    with open(os.path.join(pc_dir, 'common/skill.bin'), 'rb') as f:
        pc_skill = skill_rows(f.read())
    if len(pc_tree) != 41 * ROW or len(pc_skill) != 41:
        raise SystemExit('unexpected PC files')
    skill, tree = read_tree(TEXT)
    if not set(skill) <= set(b''.join(pc_skill)):
        raise SystemExit('a skill the PC game does not have')
    for rel, blob in (('ui/skill_tree.bin', pc_tree + tree), ('guests/menghuo/skill.bin', skill)):
        path = os.path.join(out, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(blob)
        print(f'{len(blob):>8,}  {rel}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
