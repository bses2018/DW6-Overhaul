"""One part of an added officer, or a moveset set, for the installer (tools/build_all.py, components mod_<id>).

  python -I tools/newchars/officer.py <id in officers.json> <kit|art|voice|effects|set> <extracted/pc> <mods folder with the clean
      files> <2x textures> <out mods folder> --kit <out folder of the part kit> [--dw8 DIR] [--wo3u DIR] [--woz DIR] [--wo2 DISC] [--ffmpeg EXE]

kit      guests/<officer>/: body, outfits, moves, weapons; ui/skill_tree.bin with the officer's row
art      the menu pictures: guests/<officer>/chara<number>.lzp and the officer's cells in ui/station_e, charasel_e and name_e.lzp, drawn
         into the clean sheets.  tools/manager/mgr_sheets.py puts the sheets of all officers together
voice    guests/<officer>/voice.bin, voice_jp.bin; an officer without a voice still works
effects  the officer's own attack effects, in the clean effect bank.  tools/manager/mgr_effects.py puts those of all officers together
set      movesets/<officer>/<set>/: another way to fight (docs/re/moveset_sets.md)
art and set also draw the picture of the mythic weapon into ui/station_e.lzp (tools/ui/mythic_cards.py)

Who there is and what each one needs: officers.json.  Nothing here knows an officer by name.

What a missing game changes is decided here and said in lines "NOTE: ..." for the player.  An exit code other than 0 means that the
officer cannot be made.  "@@ <done>/<all> <what>" lines say how far a part is.
"""
import argparse
import importlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('wo3u', 'woz', 'ps3', 'dw8')]

with open(os.path.join(HERE, 'officers.json'), encoding='utf-8') as _f:
    _TABLE = json.load(_f)
OFFICERS = {x['id']: x for x in _TABLE['officers']}
SETS = {x['id']: x for x in _TABLE['sets']}
BROKEN = OSError, ValueError, KeyError, IndexError, RuntimeError, struct.error, SystemExit


def note(text):
    print('NOTE: ' + text, flush=True)


def step(done, count, what):
    print('@@ %d/%d %s' % (done, count, what), flush=True)


def jobs():
    try:
        return max(1, min(4, int(os.environ.get('DW6_JOBS') or 2)))
    except ValueError:
        return 2


def with_skill_tree(files, pc, officer, host):
    """`files` with the tree of the host officer as the row of this one"""
    import menghuo_skills as skills
    with open(os.path.join(pc, 'ui', 'skill_tree.bin'), 'rb') as f:
        tree = f.read()
    return {**files, 'ui/skill_tree.bin': skills.with_row(tree, officer, tree[host * skills.ROW:(host + 1) * skills.ROW])}


def character(o):
    """-> (the officer's converter table, True when it is the one for a player without Musou Orochi Z)"""
    other = OFFICERS[o.officer].get('without_woz') if not o.woz else None
    return importlib.import_module(other['table'] if other else o.officer), bool(other)


def make_kit(o):
    row = OFFICERS[o.officer]
    step(0, 1, 'body, moves and weapons')
    if row.get('kit'):
        return importlib.import_module(row['kit']).main(['--who', o.officer, '--own-effects', '--no-pictures', o.wo3u, o.pc, '-', o.out])
    import art
    import kit
    who, other = character(o)
    files, builder, notes = kit.make(who, o.officer, o.woz, o.wo3u, o.dw8, o.pc)
    kit.write(o.out, with_skill_tree(files, o.pc, art.WHO[o.officer].officer, who.HOST_OFFICER))
    kit.report(who, builder, [])
    for text in notes:
        note(text)
    if other:
        note(row['without_woz']['note'])
    return 0


def walls(o, name):
    """the file that keeps the painted walls behind the weapons for the next officer (tools/ui/keep.py)"""
    return os.path.join(os.path.dirname(os.path.abspath(o.pc)), name)


def mythic(o, place, bank, weapon):
    """the picture of the mythic weapon, in front of gold, into the sheet of this officer or set"""
    if not os.path.isfile(weapon + '.g1m'):
        return
    import subprocess
    code = subprocess.call([sys.executable, '-I', '-B', '-X', 'utf8', os.path.join(HERE, '..', 'ui', 'mythic_cards.py'), '--textures', o.textures,
                            '--only', str(place), '--weapon', weapon, '--bank', bank, '--wall', walls(o, 'mythic_wall.json'), o.pc, o.out, o.out])
    if code:
        raise SystemExit('the picture of the mythic weapon could not be drawn')


def make_art(o):
    draw_menu(o)
    mythic(o, OFFICERS[o.officer]['number'], os.path.join(o.out, 'ui', 'station_e.lzp'), os.path.join(o.kit, 'guests', o.officer, 'weapon_d'))
    return 0


def draw_menu(o):
    row = OFFICERS[o.officer]
    step(0, 1, 'menu pictures')
    os.environ['DW6_WALLS'] = walls(o, 'card_walls.json')
    if row.get('art'):
        from kit import write
        write(o.out, importlib.import_module(row['art']).draw_all(o.wo3u, o.pc, o.base, o.textures, jobs()))
        return
    import art
    import kit
    kit.write(o.out, art.draw_all(o.officer, o.wo3u, o.pc, o.base, o.textures, jobs()))
    if row.get('without_woz') and not o.woz:    # the pictures of Warriors Orochi show the other weapon
        who, _other = character(o)
        folder = os.path.join(o.out, 'textures')
        before = set(os.listdir(folder)) if os.path.isdir(folder) else set()
        guest = os.path.join(o.kit, 'guests', o.officer)
        models = {n: open(os.path.join(guest, n), 'rb').read() for n in os.listdir(guest) if n.startswith('weapon') and n[-4:-1] == '.g1'}
        pack = 'guests/%s/chara%d.lzp' % (o.officer, art.WHO[o.officer].officer)
        old = own_pages(os.path.join(o.out, *pack.split('/')))
        kit.write(o.out, kit.with_cards(who, o.officer, models, o.pc, o.out))
        gone = old - own_pages(os.path.join(o.out, *pack.split('/')))
        for name in before:                     # the 2x version of the page before this change
            if name.split('_')[0] in gone:
                os.remove(os.path.join(folder, name))


def own_pages(path):
    import zlib
    import g1t_dump
    with open(path, 'rb') as f:
        return {'%08x' % zlib.crc32(bytes(t[5])) for t in g1t_dump.textures(g1t_dump.unwrap(f.read()))}


def make_voice(o):
    import guest_voices
    step(0, 1, 'voice')
    stock = os.path.join(o.pc, 'sound', 'voice', 'voiceidx.bin')
    if not os.path.isfile(stock):       # not the officer's fault: do not call it "no voice"
        raise SystemExit('missing: ' + stock)
    try:
        said = guest_voices.convert(o.officer, o.pc, o.ffmpeg, o.out, {'orochi2': o.wo2, 'woz': o.woz, 'wo3u': o.wo3u, 'dw8': o.dw8})
    except BROKEN as ex:
        said = {'none': 'the voice could not be converted (%s)' % ex}
    folder = os.path.join(o.out, 'guests', o.officer)
    os.makedirs(folder, exist_ok=True)
    for text in (t.replace('Warriors Orochi Z', 'Musou Orochi Z') for t in said.values()):
        print(text)
        if ' no ' in text or 'could not be used' in text:
            note(text)
    if not [n for n in guest_voices.LANGUAGES.values() if os.path.isfile(os.path.join(folder, n))]:
        import guest_voice
        if o.officer in guest_voice.CHARACTERS:
            try:
                blob = guest_voice.build(o.officer, o.wo3u, o.pc, o.ffmpeg)
                with open(os.path.join(folder, 'voice.bin'), 'wb') as f:
                    f.write(blob)
                note('%s has only battle shouts, from Warriors Orochi 3 Ultimate, and no spoken lines' % OFFICERS[o.officer]['title'])
                return 0
            except BROKEN as ex:
                print('shouts: %s' % ex)
        note('%s has no voice' % OFFICERS[o.officer]['title'])
    return 0


def make_effects(o):
    import orochi_effects
    true, plain = OFFICERS[o.officer]['effects']
    step(0, 1, 'attack effects')
    if o.woz:
        try:
            if not orochi_effects.main([true, o.woz, o.base, o.pc, o.out]):
                return 0
        except BROKEN as ex:
            print('effects of Musou Orochi Z: %s' % ex)
    note('The attacks of %s have effects made from those of Dynasty Warriors 6; the true ones come from Musou Orochi Z'
         % OFFICERS[o.officer]['title'])
    return orochi_effects.main([plain, '-', o.base, o.pc, o.out])


def make_set(o):
    import dw8
    import kit
    step(0, 1, 'moves and weapons')
    who = importlib.import_module(SETS[o.officer]['module'])
    files, builder = kit.moveset_files(who, dw8.Game(o.dw8), o.pc, o.base, o.textures)
    kit.write(o.out, files)
    sys.path.insert(1, os.path.join(HERE, '..', 'ui'))
    import mythic_cards
    x = SETS[o.officer]
    place = mythic_cards.SETS.get((x['officer'], x['set']))
    if place:
        bank = os.path.join(o.base, 'ui', 'station_e.lzp')
        mythic(o, place, bank if os.path.isfile(bank) else os.path.join(o.pc, 'ui', 'station_e.lzp'), os.path.join(o.out, 'movesets', x['officer'], x['set'], 'weapon_d'))
    else:
        print('no place for the picture of the mythic weapon: SETS in tools/ui/mythic_cards.py')
    return kit.report(who, builder, [])


def main(a):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('officer', choices=[*OFFICERS, *SETS])
    p.add_argument('part', choices=('kit', 'art', 'voice', 'effects', 'set'))
    for name in ('pc', 'base', 'textures', 'out'):
        p.add_argument(name)
    for name in ('--kit', '--dw8', '--wo3u', '--woz', '--wo2', '--ffmpeg'):
        p.add_argument(name)
    o = p.parse_args(a)
    if (o.part == 'set') != (o.officer in SETS) or o.part == 'effects' and not OFFICERS[o.officer].get('effects'):
        p.error('%s has no part %s' % (o.officer, o.part))
    code = {'kit': make_kit, 'art': make_art, 'voice': make_voice, 'effects': make_effects, 'set': make_set}[o.part](o)
    if not code:
        step(1, 1, 'done')
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
