"""Orochi for officer slot 42 or Orochi X for slot 45: one command that writes his guest folder from the player's own files.

  python -I tools/wo3u/orochi_kit.py [--who orochi|orochix] [--no-pictures] [--own-effects] [--voice <ffmpeg.exe>] <Warriors Orochi 3 Ultimate folder> <extracted/pc> <mods folder or -> <out mods folder>

<mods folder>: the installed one, for the interface sheets with Meng Huo's cells and the 2x textures ("-": stock sheets).

  guests/orochi/body.g1m, costume_a.g1t, costume_b.g1t   his body on Lu Bu's skeleton; b is WO3U's own white and gold colour
  guests/orochi/moves.bin, preview.bin2                  a complete set: Lu Bu's with Orochi's attacks and stance (orochi_moves.py)
  guests/orochi/bullets.bin                              his rings, balls and areas (orochi_bullets.py), named by moves.bin;
                                                         with --own-effects they show his own effects, which need the
                                                         effect files in effect/ of the mods folder
  guests/orochi/weapon.g1m/.g1t, weapon_b, weapon_c      his three scythes, one piece each (one hit box fits all)
  guests/orochi/weapon_d                                 the fourth one, for the mythic weapon (docs/re/mythic_weapons.md)
  guests/orochi/voice.bin                                with --voice: his shouts (guest_voice.py). Without it he is silent
  guests/orochi/skill.bin, ui/skill_tree.bin             Lu Bu's tree, in the file as row 42 (row 41 is Meng Huo's; the
                                                         rows of the other added officers stay)
  guests/orochi/chara42.lzp, ui/*_e.lzp, textures/*      pictures (orochi_art.py)

For Orochi X the folder is guests/orochix, the tables are those of orochix.py, his hair and tail move, and
--own-effects is always on.  His effects need tools/woz/orochi_effects.py orochix, his voice tools/newchars/guest_voices.py
orochix.

His rows of the weapon tables are printed; src/game holds them.  See docs/re/import_orochi.md, "His own slot".
Never commit what this tool writes: it is game data.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'dw8'), os.path.join(HERE, '..', 'ps3'),
                os.path.join(HERE, '..', 'moveset'), os.path.join(HERE, '..', 'audio')]
import check_bullets  # noqa: E402
import dw8_outfit as writer  # noqa: E402
import g1m_skel  # noqa: E402
import guest_voice  # noqa: E402
import menghuo_skills  # noqa: E402
import moveset_ps3  # noqa: E402
import orochi_art  # noqa: E402
import orochi_body  # noqa: E402
import orochi_bullets  # noqa: E402
import orochi_chain  # noqa: E402
import orochi_moves  # noqa: E402
import orochi_weapon  # noqa: E402
import wo3u  # noqa: E402

LU_BU, NODES, ROW = 16, menghuo_skills.NODES, menghuo_skills.ROW
SECOND = 8589                                              # LINKFILE_000: the second of his ten colours (8588-8597)
WEAPONS = {'weapon': 10587, 'weapon_b': 10588, 'weapon_c': 10589, 'weapon_d': 10590}
SIZES = {orochi_body.BODY: 906200, orochi_body.TEXTURE: 873892, SECOND: 873892, orochi_chain.MOVES: 1778800, 10587: 142656}


def read(*parts):
    with open(os.path.join(*parts), 'rb') as f:
        return f.read()


def body_files(folder, stock, second=SECOND):
    source = orochi_body.Body(wo3u.read_entry(folder, '000', orochi_body.BODY))
    skeleton, bodies, pages = g1m_skel.parse(stock)[0], [], []
    for entry in (orochi_body.TEXTURE, second):
        page = orochi_body.colour_page(wo3u.read_entry(folder, '000', entry))
        bodies.append(writer.build(orochi_body.pieces(source, skeleton, page), stock))
        pages.append(orochi_body.texture(page[2]))
        writer.check(bodies[-1], pages[-1], stock)
    if bodies[0] != bodies[1]:
        raise ValueError('the second colour has other see-through parts')
    return {'body.g1m': bodies[0], 'costume_a.g1t': pages[0], 'costume_b.g1t': pages[1]}


def skill_files(pc, mods, officer=orochi_art.OFFICER):
    """his 49 skill numbers, and the tree file with his row"""
    skills = menghuo_skills.skill_rows(read(pc, 'common/skill.bin'))
    path = os.path.join(mods, 'ui', 'skill_tree.bin') if mods else ''
    tree = read(path) if os.path.exists(path) else read(pc, 'ui/skill_tree.bin')
    if len(skills) != 41 or len(skills[LU_BU]) != NODES:
        raise ValueError('unexpected skill files')
    return skills[LU_BU], menghuo_skills.with_row(tree, officer, tree[LU_BU * ROW:(LU_BU + 1) * ROW])


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    pictures = '--no-pictures' not in a
    own_effects = '--own-effects' in a
    a = [x for x in a if x not in ('--no-pictures', '--own-effects')]
    who, second, weapons, sizes, officer = 'orochi', SECOND, WEAPONS, SIZES, orochi_art.OFFICER
    if '--who' in a[:-1]:
        i = a.index('--who')
        who = a[i + 1]
        del a[i:i + 2]
    if who == 'orochix':
        import orochix
        orochix.use()
        own_effects, second, sizes, officer = True, orochi_body.TEXTURE + 1, orochix.SIZES, orochix.OFFICER
        weapons = dict(zip(WEAPONS, orochix.WEAPONS))
    elif who != 'orochi':
        a = []
    ffmpeg = ''
    if '--voice' in a[:-1]:
        i = a.index('--voice')
        ffmpeg = a[i + 1]
        del a[i:i + 2]
    if len(a) != 4:
        print(__doc__)
        return 2
    folder, pc, mods, out = a[0], a[1], '' if a[2] == '-' else a[2], a[3]
    table = wo3u.index(folder, '000')
    if any(table[i][1] != size for i, size in sizes.items()):
        print('this version of Warriors Orochi 3 Ultimate has other entry numbers')
        return 1
    skeleton, motion = read(pc, 'action/unit/model/P16_Ryofu.g1m'), read(pc, 'action/unit/motion/16Ryofu.bin')
    files = body_files(folder, skeleton, second)
    files['moves.bin'], info, _ = orochi_chain.build(folder, motion, skeleton, True, True, orochi_moves)
    files['moves.bin'] = orochi_bullets.arm(files['moves.bin'])
    files['bullets.bin'] = orochi_bullets.bullets(folder, pc, real=own_effects)
    dead = check_bullets.check(files['moves.bin'], check_bullets.stock_quirks(os.path.join(pc, 'action/unit/motion')))[0]
    if dead:
        raise ValueError('bullets that the game never makes: %s' % dead)
    files['preview.bin2'] = moveset_ps3.build_preview_bin2(files['moves.bin'], read(pc, 'action/unit/motion/16Ryofu.bin2'))
    for name, entry in weapons.items():
        model, texture = orochi_weapon.split(wo3u.read_entry(folder, '000', entry))
        files[name + '.g1m'], files[name + '.g1t'] = orochi_weapon.convert_model(model), orochi_weapon.convert_texture(texture)
    if ffmpeg:
        files['voice.bin'] = guest_voice.build(who, folder, pc, ffmpeg)
    files['skill.bin'], tree = skill_files(pc, mods, officer)
    files = {'guests/%s/' % who + k: v for k, v in files.items()}
    files['ui/skill_tree.bin'] = tree
    if pictures:
        textures = os.path.join(mods, 'textures') if mods else ''
        if who == 'orochi':
            files.update(orochi_art.draw_all(folder, pc, mods, textures))
        else:
            sys.path.insert(0, os.path.join(HERE, '..', 'newchars'))
            import art
            files.update(art.draw_all(who, folder, pc, mods, textures))
    for name, blob in sorted(files.items()):
        path = os.path.join(out, *name.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(blob)
        print('%9d  %s' % (len(blob), name))
    print('WeaponModelData row of each scythe: ' + struct.pack('<6f8x', *orochi_weapon.BOX).hex())
    print('hits changed for one piece: ' + ', '.join('%X' % s for s, _ in info['one piece']))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
