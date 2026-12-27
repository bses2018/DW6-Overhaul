"""The rules of the personal stages: the table of docs/re/challenges.md -> src/game/challenge_table.inc.

  python -I tools/challenge_table.py                 write the .inc
  python -I tools/challenge_table.py --check         only say whether the .inc fits the table
  python -I tools/challenge_table.py --officers 27   who fights in that stage, and in which place

  --data <folder>   a checkout with extracted/ and "DW6 PC" (default: this one). The names of the officers to defeat are
                    looked up in the scenario files of the game there: a wrong name or stage stops the tool.

Edit the table, run this, build the DLL.
"""
import argparse
import csv
import os
import re
import struct
import sys

sys.dont_write_bytecode = True
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tools', 'scenario'))
import scnfmt

TABLE = os.path.join(REPO, 'docs', 're', 'challenges.md')
OUT = os.path.join(REPO, 'src', 'game', 'challenge_table.inc')
COLUMNS = ['Officer', 'Reward', 'Stage', 'Difficulty', 'K.O.s', 'Minutes', 'Targets', 'Life %', 'Defeat yourself']
HORSES = ['Red Hare', 'Hex Mark', 'Shadow Runner', 'Ebon', 'Dapple', 'Auburn', 'Frost', 'Demonic Red Hare', 'Matsukaze']
DIFFICULTIES = ['Easy', 'Normal', 'Hard', 'Master', 'Chaos']
RIVALS, PLACES = 6, 36
# The added officers (docs/content_contract.md). The game's unit names from 41 on are other people.
ADDED = {41: 'Meng Huo', 42: 'Orochi', 43: 'Jiang Wei', 44: 'Da Qiao', 45: 'Orochi X', 46: 'Da Ji', 47: 'Kiyomori',
         48: 'Sun Wukong', 49: 'Tadakatsu', 50: 'Keiji'}
# Stages whose script brings officers back ("again"): the event after which nobody else comes back, and what the player
# has to know about it.
RETURNS_END = {2: (23, 'First all five must fall once, to anybody, before you go near Cao Cao')}


class Wrong(Exception):
    pass


def unit_names(data):
    path = os.path.join(data, 'extracted', 'port', 'ps2_pc_unit_map.csv')
    with open(path, encoding='utf-8') as f:
        return {int(r['pc_id']): r['pc_name'] for r in csv.DictReader(f) if r['pc_id'].isdigit()}


def scenario(data, stage):
    ps2 = os.path.join(data, 'DW6 PC', 'mods', 'ps2', 'scenario', '%02dsn_e.bin' % stage)
    path = ps2 if stage > 50 else os.path.join(data, 'extracted', 'pc', 'scenario', '%02dsn_e.bin' % stage)
    with open(path, 'rb') as f:
        return f.read()


def officers(data, stage, names):
    """(place, name, side, what the event script can do with this officer) of a scenario; side 0 is the player's."""
    d = scenario(data, stage)
    at, size = struct.unpack_from('<2I', d, 4 + 8)
    events, length = struct.unpack_from('<2I', d, 4 + 8 * 5)
    words = struct.unpack_from('<%dI' % (length // 4), d, events)
    acts = {op: {b for a, b in zip(words, words[1:]) if a == op} for op in (250, 410)}   # change sides, withdraw
    out = []
    for place in range(2, min(PLACES, size // 0x80)):
        w = struct.unpack_from('<14i', d, at + place * 0x80)
        if w[12] >= 0:
            out.append((place, names.get(w[12], 'unit %d' % w[12]), w[1],
                        (', arrives later' if w[6] else '') + (', can withdraw' if place in acts[410] else '')
                        + (', can change sides' if place in acts[250] else '')))
    return out


def returns(data, stage, place):
    """The event of the script that brings the officer back (actions 200, 210)."""
    found = [e.id for e in scnfmt.parse_events(scnfmt.split(scenario(data, stage))[5])
             if any(a[0] in (200, 210) and a[1] == place for a in e.actA + e.actB)]
    if len(found) != 1 or stage not in RETURNS_END:
        raise Wrong('the script of stage %d does not bring this officer back in one known way' % stage)
    return found[0]


def rows(text):
    head = '| ' + ' | '.join(COLUMNS)
    lines = text.splitlines()
    start = [i for i, l in enumerate(lines) if l.startswith(head)]
    if len(start) != 1:
        raise Wrong('the table must begin with the line "%s ..."' % head)
    for n in range(start[0] + 2, len(lines)):
        if not lines[n].startswith('|'):
            return
        cells = [c.strip() for c in lines[n].strip().strip('|').split('|')]
        if len(cells) < len(COLUMNS):
            raise Wrong('line %d: %d columns are missing' % (n + 1, len(COLUMNS) - len(cells)))
        yield n + 1, dict(zip(COLUMNS, cells))


def number(cell, low, high, what):
    if cell in ('', '-'):
        return 0
    text = cell.replace(',', '')
    if not text.isdigit() or not low <= int(text) <= high:
        raise Wrong('%s: "%s" is not a number from %d to %d' % (what, cell, low, high))
    return int(text)


def rule(row, names, data):
    ids = {n: i for i, n in names.items() if i <= 40} | {n: i for i, n in ADDED.items()}
    if row['Officer'] not in ids:
        raise Wrong('no officer "%s"' % row['Officer'])
    reward = row['Reward']
    if reward == 'weapon':
        horse = 0
    elif reward.startswith('horse: ') and reward[7:] in HORSES:
        horse = HORSES.index(reward[7:]) + 1
    else:
        raise Wrong('the reward is "weapon" or "horse: " and one of %s' % ', '.join(HORSES))
    m = re.fullmatch(r'(\d+) ([^"\\]+)', row['Stage'])
    stage, stage_name = (int(m[1]), m[2]) if m else (-1, '')
    if not (0 <= stage <= 44 or 51 <= stage <= 63):
        raise Wrong('the stage is a number, 0-44 or 51-63, and a name, not "%s"' % row['Stage'])
    if row['Difficulty'] not in DIFFICULTIES:
        raise Wrong('the difficulty is one of %s' % ', '.join(DIFFICULTIES))
    if row['Targets'] not in ('all', '-', ''):
        raise Wrong('Targets is "all" or "-"')
    rivals = []
    for part in [p.strip() for p in row['Defeat yourself'].split(',') if p.strip() not in ('', '-')]:
        m = re.fullmatch(r'(.+?)(?: in (\d+)|( again))?', part)
        found = [p for p, name, side, _ in officers(data, stage, names) if name == m[1] and side != 0]
        if len(found) != 1:
            raise Wrong('%s is %s in stage %d' % (m[1], 'an enemy more than once' if found else 'no enemy', stage))
        rivals.append((m[1], found[0], number(m[2] or '-', 1, 89, 'minutes for ' + m[1]),
                       returns(data, stage, found[0]) if m[3] else 0))
    if len(rivals) > RIVALS:
        raise Wrong('at most %d officers to defeat' % RIVALS)
    end, hint = RETURNS_END[stage] if any(r[3] for r in rivals) else (0, None)
    line = '{%d, %d, %d, %d, %d, %d, %s, %d, {%s}, %d, %s, "%s", "%s"},' % (
        horse, ids[row['Officer']], stage, DIFFICULTIES.index(row['Difficulty']),
        number(row['K.O.s'], 1, 9999, 'K.O.s'), number(row['Minutes'], 1, 89, 'Minutes'),
        'true' if row['Targets'] == 'all' else 'false', number(row['Life %'], 1, 100, 'Life'),
        ', '.join('{"%s", %d, %d, %d}' % r for r in rivals), end, '"%s"' % hint if hint else 'nullptr', row['Officer'], stage_name)
    return (ids[row['Officer']], horse, stage), line


def make(data):
    names = unit_names(data)
    out, seen = [], set()
    with open(TABLE, encoding='utf-8') as f:
        text = f.read()
    for n, row in rows(text):
        try:
            key, line = rule(row, names, data)
            if key in seen:
                raise Wrong('a second line for the same officer, reward and stage')
        except Wrong as e:
            raise Wrong('%s, line %d: %s' % (os.path.basename(TABLE), n, e)) from None
        seen.add(key)
        out.append(line)
    return '// Made by tools/challenge_table.py from the table of docs/re/challenges.md: edit that one.\n' + '\n'.join(out) + '\n'


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--check', action='store_true')
    a.add_argument('--officers', type=int)
    a.add_argument('--data', default=REPO)
    a = a.parse_args()
    try:
        if a.officers is not None:
            for place, name, side, more in officers(a.data, a.officers, unit_names(a.data)):
                print('%2d  %-18s %s%s' % (place, name, 'own side' if side == 0 else 'enemy', more))
            return 0
        text = make(a.data)
    except (Wrong, OSError) as e:
        print(e)
        return 1
    if a.check:
        with open(OUT, encoding='utf-8') as f:
            same = f.read() == text
        print('challenge_table.inc: %s' % ('fits the table' if same else 'OLD, run tools/challenge_table.py'))
        return 0 if same else 1
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    print('%d rules written' % (text.count('\n') - 1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
