"""A new character for Dynasty Warriors 6 from the player's own games: writes the files of a guest folder.

  python -I tools/newchars/kit.py make <character> <Warriors Orochi Z> <Warriors Orochi 3 Ultimate>
                                       <Dynasty Warriors 8> <extracted/pc> <out mods folder>
  python -I tools/newchars/kit.py pictures <character> <Warriors Orochi 3 Ultimate> <extracted/pc> <mods folder or -> <out mods folder>
  python -I tools/newchars/kit.py moves <character> <Warriors Orochi Z> <extracted/pc> <out file> [<mods folder>, for Meng Huo's set]
  python -I tools/newchars/kit.py fight <character> <Dynasty Warriors 8> <extracted/pc> <mods folder with his kit> <out mods folder>
  python -I tools/newchars/kit.py set <set> <Dynasty Warriors 8> <extracted/pc> <mods folder> <out mods folder>
  python -I tools/newchars/kit.py outfits <character> <Dynasty Warriors 8> <extracted/pc> <out mods folder> [<Warriors Orochi 3>]
  python -I tools/newchars/kit.py bullets <character> <Warriors Orochi 3 Ultimate> <extracted/pc> <out file> [numbers]
  python -I tools/newchars/kit.py hands <character> <moves.bin> <extracted/pc> <out file>

bullets: the own waves alone; those with these numbers, e.g. "20 28", get the second choice of the picture.
hands: the joints of the attacks with own waves, frame by frame, for tests/attack_bullets_test.cpp.
<character> = jiangwei, daqiao, daqiao_staff, wukong, daji, kiyomori, tadakatsu or keiji; <set> = daqiao_staff,
lubu_halberd, guanping_greatsword, weiyan_voulge, xiahoudun_podao, dianwei_axe,
luxun_twinswords, sunce_tonfa, huangzhong_bow, xiahouyuan_bowrod, menghuo_gauntlets or dongzhuo_bomb.
wukong, daji, kiyomori, tadakatsu, keiji: body, moves and weapons from Warriors Orochi 3 Ultimate alone, so `make` gets - for the other two games, and `moves` the
folder of that one.  Outfits 1 and 2 are two colours; the two other bodies are the outfits dw7 and dw8.
set: another way to fight, for an officer of the game or an added one, in movesets/<officer>/<set>/ (docs/content_contract.md,
docs/re/moveset_sets.md).  <mods folder> is the installed one: the 2x version of his menu pack is taken from textures/ there,
and the pack of an added officer from guests/.
daqiao_staff: Da Qiao with the staff and the moves of Dynasty Warriors 8.  Use it as a set; make, moves and fight write it for
the folder guests/daqiao as well.  She needs no
other game, so for `make` write - for both Warriors Orochi, and for `moves` the folder of Dynasty Warriors 8.
fight: only the files in which such a character differs from the installed kit of the same officer.  Body, outfits, voices and
skills stay.  The weapon cards are drawn into his pack chara<officer>.lzp, which must be in the mods folder; its 2x version is
taken from textures/ there, if there is one.
In guests/<character>/:
  body.g1m, costume_a.g1t, costume_b.g1t       outfits 1 and 2: the DW7 look in its two colours, on the skeleton of the host officer.  It is
                                               the look of Strikeforce 2, so the one that the transformation in battle starts from
  moves.bin, preview.bin2                      complete set: the host's motion file with the character's own moves
  bullets.bin                                  the character's own waves and shots (docs/re/guest_bullets.md)
  weapon.g1m/.g1t, weapon_b, weapon_c, weapon_d
  weapon.bin                                   daqiao_staff, wukong, daji, kiyomori, tadakatsu, keiji: another weapon than in the DLL's table: src/game/slot42_weapons.h
  skill.bin                                    the host's 49 skill numbers
  outfits/<look>/body.g1m, texture.g1t         outfits 3-7: dw3, dw4, dw5, dw6, dw8, as in tools/dw8/dw8_outfit.py; looks
                                               of packs that are not there are left out
Same names as tools/wo3u/orochi_kit.py.

`pictures` writes what the added officers share: guests/<character>/chara<officer>.lzp, ui/station_e, charasel_e and name_e.lzp,
ui/skill_tree.bin and the 2x textures.  <mods folder> is the installed one, so that the pictures of the officers there stay;
install the result of one officer before the next one is made ("-": stock files).  tools/newchars/art.py
What this writes is game data and must never be committed.  docs/re/new_characters.md
"""
import importlib
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('wo3u', 'woz', 'dw8', 'moveset', 'anim', 'ps3', 'strikeforce')]
import art  # noqa: E402
import aura_colours  # noqa: E402
import bullets  # noqa: E402
import cards  # noqa: E402
import check_bullets  # noqa: E402
import cloth_seams  # noqa: E402
import dw6tables  # noqa: E402
import dw8  # noqa: E402
import dw8_body  # noqa: E402
import dw8_moves  # noqa: E402
import dw8_outfit as writer  # noqa: E402
import g1a  # noqa: E402
import fullset  # noqa: E402
import g1m_skel  # noqa: E402
import menghuo_skills  # noqa: E402
import move_sounds  # noqa: E402
import moveset  # noqa: E402
import moveset_ps3  # noqa: E402
import orochi_body  # noqa: E402
import renbu_audit  # noqa: E402
import retarget  # noqa: E402
import shared_moves  # noqa: E402
import weapon  # noqa: E402
import wo3u  # noqa: E402

CHARACTERS = ('jiangwei', 'daqiao', 'daqiao_staff', 'lubu_halberd', 'guanping_greatsword', 'weiyan_voulge', 'xiahoudun_podao', 'dianwei_axe', 'luxun_twinswords', 'sunce_tonfa',
              'huangzhong_bow', 'xiahouyuan_bowrod', 'menghuo_gauntlets', 'dongzhuo_bomb', 'sunshangxiang_wheels', 'taishici_rods', 'lingtong_nunchaku', 'zhenji_flute',
              'zhoutai_curvedsword', 'wukong', 'daji', 'kiyomori', 'tadakatsu', 'keiji')
SETS = ('daqiao_staff', 'lubu_halberd', 'guanping_greatsword', 'weiyan_voulge', 'xiahoudun_podao', 'dianwei_axe', 'luxun_twinswords', 'sunce_tonfa',
        'huangzhong_bow', 'xiahouyuan_bowrod', 'menghuo_gauntlets', 'dongzhuo_bomb', 'sunshangxiang_wheels', 'taishici_rods', 'lingtong_nunchaku', 'zhenji_flute',
        'zhoutai_curvedsword')                    # moveset sets: docs/re/moveset_sets.md
ENDS = '', '_b', '_c', '_d'                      # of the weapon files: Standard, Strength, Skill, mythic
PAIRS = '2', '_b2', '_c2', '_d2'                 # and of those in the right hand, where it holds another weapon
METAL = 0.5                                     # dw8_outfit: how much the shiny parts of a page are lightened


def read(*parts):
    with open(os.path.join(*parts), 'rb') as f:
        return f.read()


def staff_like(who):
    """moves and weapon from Dynasty Warriors 8"""
    return hasattr(who, 'WEAPON')


def mystic(who):
    """body, moves and weapon from Warriors Orochi 3 Ultimate alone"""
    return hasattr(who, 'BODIES')


def bodies(who, folder, pc):
    """-> {file: bytes}: outfits 1 and 2 are two colours of one body, the others have bodies of their own"""
    stock, files = read(pc, 'action', 'unit', 'model', who.HOST_BODY), {}
    skeleton = g1m_skel.parse(stock)[0]
    orochi_body.LOOSE = True
    for key, (entry, textures) in who.BODIES.items():
        source, made = orochi_body.Body(wo3u.read_entry(folder, '000', entry)), []
        for texture in textures:
            page = orochi_body.colour_page(wo3u.read_entry(folder, '000', texture))
            made.append((writer.build(orochi_body.pieces(source, skeleton, page), stock), orochi_body.texture(page[2])))
            writer.check(*made[-1], stock)
        if any(m[0] != made[0][0] for m in made):
            raise ValueError('the colours of body %d have other see-through parts' % entry)
        if key:
            files['outfits/%s/body.g1m' % key], files['outfits/%s/texture.g1t' % key] = made[0]
        else:
            files['body.g1m'], files['costume_a.g1t'], files['costume_b.g1t'] = *made[0], made[-1][1]
    return files


def bead_clips(who, folder):
    """{number: clip} of a weapon that moves by itself, second part from 200 on"""
    return {retarget.SECOND * part + k: g1a.parse(d, strict=False) for part, n in enumerate((who.MOVES, who.MOVES_2))
            for k, d in wo3u.clips(wo3u.sections(wo3u.read_entry(folder, '000', n))[4]).items()}


def weapons(who, folder):
    """-> {file: bytes} of the four weapons from Warriors Orochi 3 Ultimate"""
    files = {}
    for entry, end in zip(who.WEAPONS, ENDS):
        blob = wo3u.read_entry(folder, '000', entry)
        if hasattr(who, 'BEADS'):                       # behind them lies the model of a single bead with the same page
            model, page = weapon.parts(blob)[:2]
            made = weapon.beads(model, retarget.Rig(model).sample(bead_clips(who, folder)[0], 0))
        else:
            model, page = weapon.split(blob)
            made = weapon.staff(model) if hasattr(who, 'STAFF') else weapon.convert(model, who.GRIP)
        files['weapon%s.g1m' % end], files['weapon%s.g1t' % end] = made, weapon.convert_texture(page)
    return files


def weapon_turns(who):
    """a weapon in each hand, one model for both -> {piece: rotation in the hand}.  MODEL_TURN: the model was turned around y, so that
    it lies along x as those of the game do.  TURN_LEFT: the source has a second model for the left hand, the first one turned
    round its length"""
    half = math.radians(getattr(who, 'MODEL_TURN', 0)) / 2
    back = 0.0, -math.sin(half), 0.0, math.cos(half)
    left = retarget.qmul(back, (1.0, 0.0, 0.0, 0.0)) if getattr(who, 'TURN_LEFT', False) else back
    return {p: q for p, q in ((retarget.PIECE_R, back), (retarget.PIECE_L, left)) if q != (0.0, 0.0, 0.0, 1.0)}


def host_files(who, pc, mods=None):
    """-> (motion file, its .bin2, body) of the officer whose skeleton and stock moves the new ones use.  HOST_FOLDER: an added one
    who is no officer of the game (Meng Huo); his files are in the mods folder"""
    if hasattr(who, 'HOST_FOLDER'):
        return tuple(read(mods, 'guests', who.HOST_FOLDER, n) for n in ('moves.bin', 'preview.bin2', 'body.g1m'))
    unit = os.path.join(pc, 'action', 'unit')
    stock = shared_moves.whole(os.path.join(unit, 'motion'), read(unit, 'motion', who.HOST + '.bin'), int(who.HOST[:2]))
    return stock, read(unit, 'motion', who.HOST + '.bin2'), read(unit, 'model', who.HOST_BODY)


def wear(who, host):
    """gauntlets: where they sit on the hands, and the fists in them.  WORN is for the right hand; the left one is its mirror picture"""
    x, y, z = who.WORN.place
    half = math.radians(getattr(who, 'MODEL_TURN', 0)) / 2
    turned = retarget.qmul(who.WORN.turn, (0.0, -math.sin(half), 0.0, math.cos(half)))
    host.worn = {retarget.PIECE_R: (retarget.RIGHT, turned, (x, y, z)), retarget.PIECE_L: (retarget.LEFT, turned, (x, y, -z))}
    host.close(who.WORN.fingers, who.WORN.thumb)


def glove(who, game, entry, left):
    """a gauntlet as the clip of its own joints has it: a fist"""
    clip = dw8_moves.Clip(dw8_moves.clips(dw8_moves.parts(game, dw8_moves.entry(who.WEAPON))[dw8_moves.CLIPS])[who.WORN.clips[left]])
    return weapon.from_dw8(game, entry, getattr(who, 'MODEL_TURN', 0), weapon.dw8_pose(game, entry, clip), who.WORN.size)


def two_sticks(host, game, entry):
    """the weapon on a chain as he holds it in the stance"""
    p = host.free_end(host.idle)
    return weapon.chained(game, entry, p[retarget.BEAD + 1], p[retarget.BEAD + 2])


def records(who, unit):
    """RECORDS: the stock officer whose attack records the new attacks take (moveset.Builder)"""
    if not hasattr(who, 'RECORDS'):
        return None
    return shared_moves.whole(os.path.join(unit, 'motion'), read(unit, 'motion', who.RECORDS + '.bin'), int(who.RECORDS[:2]))


def moves(who, folder, pc, mods=None):
    """folder: of Dynasty Warriors 8 if the moves are from there, else of Warriors Orochi Z -> (motion file, builder)"""
    unit = os.path.join(pc, 'action', 'unit')
    stock, _, body = host_files(who, pc, mods)
    bank = dw6tables.sections(dw6tables.sections(stock)[2])
    clips = {s: g1a.parse(bytes(b)) for s, b in enumerate(bank) if len(b)}
    chain = [s for s in range(0x140, 0x14B) if s in clips]
    host = retarget.Host(body, clips, chain, two_pieces=who.TWO)
    host.unwind = getattr(who.SPEC, 'unwind', False)
    if hasattr(who, 'WORN'):
        wear(who, host)
    if mystic(who):
        host.floating = getattr(who, 'FLOATING', False)
        source = retarget.Source.wo3u(folder, who.MOVES, who.SKELETON, who.MOVES_2, host.floating)
        source.turned = getattr(who, 'TURNED', ())
        if hasattr(who, 'STAFF'):
            host.staff = source.staff = who.STAFF
            source.grow = who.GROW
        if hasattr(who, 'BEADS'):
            rig = retarget.Rig(weapon.parts(wo3u.read_entry(folder, '000', who.WEAPONS[0]))[0])
            source.beads = rig, bead_clips(who, folder), who.BEADS
            host.beads = source.string(0, 0)
    elif staff_like(who):
        source = retarget.Source.dw8(game := dw8.Game(folder), who.WEAPON, who.COSTUME, who.SPEED, who.OWN_SPEED)
        source.turns = weapon_turns(who)
        if hasattr(who, 'CHAIN_CLIPS'):                 # two sticks on a chain, with clips of their own
            source.beads = retarget.Rig(dw8.parts(dw8.Game(folder).entry(who.WEAPONS[0]))[0]), who.CHAIN_CLIPS
            host.beads, host.chained = source.string(0, 0), True
            host.idle.update(host.beads)
        if hasattr(who, 'SCABBARD'):                    # the sword is drawn and put back, in the frames of the source
            source.drawn = {retarget.SECOND * k + c: rows for k in (0, 1) for c, rows in dw8_moves.drawn(
                dw8_moves.parts(game, dw8_moves.entry(who.WEAPON + k * dw8_moves.WEAPONS))).items()}
            host.scabbard = who.SCABBARD
        if hasattr(who, 'FIXED'):                       # as in the stance.  The arrow of the source flies away by itself
            stance = retarget.convert(host, source, source.pose(0, 0))
            source.fixed = {p: stance[p] for p in who.FIXED}
    else:
        source = retarget.Source.woz(folder, who.MOVES, who.SKELETON)
    b = moveset.Builder(host, source, who.SPEC, stock,
                        lambda b: fullset.FullSet(b, who.FULL), records(who, unit))
    data = b.build()
    dead = check_bullets.check(data, check_bullets.stock_quirks(os.path.join(unit, 'motion')))[0]
    if dead:
        raise ValueError('waves that would never be made (action, channel, row, reason): %s' % dead)
    b.rows = bullets.named(data, who.BULLETS)
    if hasattr(who, 'NOTES'):
        data, gone = move_sounds.noted(data, who.NOTES, (who.SPEC.wave_cue,))
        for x in gone:
            print('makes room for a sound of the set: ' + x)
    return data, b


def look(game, who, names, stock, motion):
    """-> (body, [colour pages]); all names must be colours of the same body.  Hair and loose cloth move."""
    model, page = game.costume(names[0])
    source, metal = dw8_body.Body(model), who.METAL.get(names[0], METAL)
    skeleton = g1m_skel.parse(stock)[0]
    pieces = writer.parts(source, skeleton, writer.colour_page(page), motion, 'all')
    cloth_seams.check(names[0], source, pieces, skeleton)
    body = writer.build(pieces, stock, writer.SETTINGS.get(names[0]))
    pages = [writer.texture(game.costume(n)[1], metal, source) for n in names]
    for p in pages:
        writer.check(body, p, stock)
    return body, pages


def wo3u_looks(who, folder, pc):
    """-> {look: (body, page)} of tools/wo3u/wo3u_outfit.py; dw7 has a third part, the page of its second colour"""
    import wo3u_outfit
    stock, out = read(pc, 'action', 'unit', 'model', who.HOST_BODY), {}
    for key in wo3u.LOOKS:
        if wo3u.looks(folder, key, [who.WO3U]):
            try:
                out[key] = wo3u_outfit.officer(folder, key, who.WO3U, stock)[:2]
                if key == 'dw7':
                    body, page, _report = wo3u_outfit.officer(folder, key, who.WO3U, stock, 1)
                    if body == out[key][0]:             # else the page is not one for this body
                        out[key] = *out[key], page
            except Exception as e:                  # then the look comes from Dynasty Warriors 8, as before
                print('the look %s of Warriors Orochi 3 Ultimate could not be made: %s' % (key, e))
    return out


def outfits(who, game, pc, wo3u_folder=None):
    """-> ({file: bytes}, [what is not as usual]).  Looks that Warriors Orochi 3 Ultimate has come from there, the others from
    Dynasty Warriors 8 with its costume packs"""
    unit = os.path.join(pc, 'action', 'unit')
    stock, motion = read(unit, 'model', who.HOST_BODY), os.path.join(unit, 'motion', who.HOST + '.bin')
    files, notes, looks = {}, [], dict(who.LOOKS)
    others = wo3u_looks(who, wo3u_folder, pc) if wo3u_folder else {}

    def there(names):
        try:
            game.costume(names[0])
        except (OSError, KeyError, ValueError) as e:
            return notes.append('%s cannot be read: %s' % (names[0], e))
        return True
    if 'dw7' in others:
        files['body.g1m'], *pages = others.pop('dw7')
    else:
        files['body.g1m'], pages = look(game, who, [n for n in who.FIRST if n == who.FIRST[0] or there([n])], stock, motion)
    # one page: the game needs both files, and extra_outfits.cpp then offers no second outfit
    files['costume_a.g1t'], files['costume_b.g1t'] = pages[0], pages[-1]
    for key in others:
        looks.pop(key, None)
        files['outfits/%s/body.g1m' % key], files['outfits/%s/texture.g1t' % key] = others[key]
    for key, names in looks.items():
        if there(names):
            files['outfits/%s/body.g1m' % key], (files['outfits/%s/texture.g1t' % key],) = look(game, who, names[:1], stock, motion)
        else:
            notes.append('without outfits/' + key)
    return files, notes


def fight(who, game, pc, mods=None):
    """moves, waves and weapons of a character whose fighting is from Dynasty Warriors 8 -> ({file: bytes}, builder)"""
    files = {}
    files['moves.bin'], builder = moves(who, game.folder, pc, mods)
    files['preview.bin2'] = moveset_ps3.build_preview_bin2(files['moves.bin'], host_files(who, pc, mods)[1])
    if who.BULLETS:                                 # a table without a row is no file
        files['bullets.bin'] = bullets.bullets(who.BULLETS, None, pc)
    for entry, end in zip(who.WEAPONS, ENDS):
        files['weapon%s.g1m' % end], files['weapon%s.g1t' % end] = (
            glove(who, game, entry, True) if hasattr(who, 'WORN') else two_sticks(builder.host, game, entry) if hasattr(who, 'CHAIN_CLIPS')
            else weapon.from_dw8(game, entry, getattr(who, 'MODEL_TURN', 0)))
    for entry, end in zip(getattr(who, 'SECOND', ()), PAIRS):       # another weapon in the right hand
        files['weapon%s.g1m' % end], files['weapon%s.g1t' % end] = (
            glove(who, game, entry, False) if hasattr(who, 'WORN') else weapon.from_dw8(game, entry))
    lines = dw8.lines(dw8.parts(dw8.parts(game.entry(1))[0])[5])
    files['weapon.bin'] = weapon.weapon_file(who.BOX, cards.names(lines, who.NAMES), who.WEAPON_FLAGS,
                                             getattr(who, 'WEAPON_STYLE', 1), getattr(who, 'SECOND_BOX', None))
    return files, builder


def moveset_files(who, game, pc, mods, textures=None):
    """the folder of a moveset set -> ({file: bytes}, builder).  textures: the folder with the 2x versions, else that of mods"""
    files, builder = fight(who, game, pc, mods)
    pairs = [(end,) if hasattr(who, 'WORN') else (end, other) for end, other in zip(ENDS, PAIRS)]       # two gloves are alike: one is drawn
    drawn = cards.drawings([tuple(files['weapon%s%s' % (e, x)] for e in pair for x in ('.g1m', '.g1t') if 'weapon%s%s' % (e, x) in files)
                            for pair in pairs], getattr(who, 'CARD_VIEW', ()))
    empty, textures, stock = (cards.bare if getattr(who, 'SHORT_WEAPON', False) or hasattr(who, 'CHAIN_CLIPS') else cards.grounds)(pc), textures or os.path.join(mods, 'textures'), who.HOST_OFFICER
    if hasattr(who, 'FOLDER'):
        old = read(mods, 'guests', who.FOLDER, 'chara%d.lzp' % (who.NUMBER if hasattr(who, 'NUMBER') else art.WHO[who.FOLDER].officer))
    else:
        old = read(pc, 'ui/chara', 'chara%02d.lzp' % stock)
        files.update(cards.camp(stock, drawn, empty, pc))
    made = cards.pack(old, drawn[:3], empty, textures)
    files['cards.lzp'] = made.pop('chara')
    files['card_d.dds'] = cards.mythic(drawn[3], empty)
    own = hasattr(who, 'SOUNDS')                    # sounds=1: the DLL names a sounds.bin that is missing
    if own:
        try:
            files['sounds.bin'] = move_sounds.sounds(game, who.SOUNDS)
        except (IndexError, OSError, ValueError, struct.error) as e:     # another version of the game: everything else still works
            print('NOTE: the sounds of the attacks could not be made: %s' % e)
    files['set.ini'] = ('[Set]\r\nname=%s\r\ngame=dw8\r\nabout=%s\r\nversion=1\r\n%s' % (
        who.TITLE, who.ABOUT, 'sounds=1\r\n' if own else '')).encode('utf-8')
    return {'movesets/%s/%s/%s' % (who.OFFICER, who.SET, k): v for k, v in {**files, **made}.items()}, builder


def under(name, files):
    out = {'guests/%s/%s' % (name, k): v for k, v in files.items()}
    if 'outfits/evolved/body.g1m' in files:         # the DLL looks for the aura colours by the officer's number
        officer = art.WHO[name].officer
        out['outfits/%02d/8/aura.txt' % officer] = aura_colours.text(officer).encode('ascii')
    return out


def make(who, name, woz_folder, wo3u_folder, dw8_folder, pc):
    if mystic(who):
        table = wo3u.index(wo3u_folder, '000')
        if any(table[i][1] != size for i, size in who.SIZES.items()):
            raise ValueError('this version of Warriors Orochi 3 Ultimate has other entry numbers')
        files, notes, woz_folder = bodies(who, wo3u_folder, pc), [], wo3u_folder
    else:
        files, notes = outfits(who, dw8.Game(dw8_folder), pc, wo3u_folder)
    if staff_like(who):
        more, builder = fight(who, dw8.Game(dw8_folder), pc)
        files.update(more)
        files['skill.bin'] = menghuo_skills.skill_rows(read(pc, 'common', 'skill.bin'))[who.HOST_OFFICER]
        return under(who.FOLDER, files), builder, notes
    files['moves.bin'], builder = moves(who, woz_folder, pc)
    files['preview.bin2'] = moveset_ps3.build_preview_bin2(files['moves.bin'], read(pc, 'action/unit/motion', who.HOST + '.bin2'))
    files['bullets.bin'] = bullets.bullets(who.BULLETS, wo3u_folder, pc)
    files.update(weapons(who, wo3u_folder))
    if hasattr(who, 'WEAPON_NAMES'):
        files['weapon.bin'] = weapon.weapon_file(who.BOX, who.WEAPON_NAMES, who.WEAPON_FLAGS)
    files['skill.bin'] = menghuo_skills.skill_rows(read(pc, 'common', 'skill.bin'))[who.HOST_OFFICER]
    return under(name, files), builder, notes


def pictures(who, name, wo3u_folder, pc, mods):
    files = art.draw_all(name, wo3u_folder, pc, mods, os.path.join(mods, 'textures') if mods else '')
    path = os.path.join(mods, 'ui', 'skill_tree.bin') if mods else ''
    tree = read(path) if os.path.exists(path) else read(pc, 'ui', 'skill_tree.bin')
    row = who.HOST_OFFICER * menghuo_skills.ROW
    files['ui/skill_tree.bin'] = menghuo_skills.with_row(tree, art.WHO[name].officer, tree[row:row + menghuo_skills.ROW])
    return files


def with_cards(who, name, files, pc, mods):
    """the pack of the officer in `mods` with the weapons of `files` on its cards"""
    path = 'guests/%s/chara%d.lzp' % (name, art.WHO[name].officer)
    ranks = [(files['weapon%s.g1m' % end], files['weapon%s.g1t' % end]) for end in ENDS[:3]]
    made = cards.pack(read(mods, path), cards.drawings(ranks), cards.grounds(pc), os.path.join(mods, 'textures'))
    return {path: made.pop('chara'), **made}


def write(out, files):
    for name, blob in sorted(files.items()):
        path = os.path.join(out, *name.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(blob)
        print('%9d  %s' % (len(blob), name))


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    counts = {'moves': (5, 6), 'make': (7,), 'outfits': (5, 6), 'pictures': (6,), 'bullets': (5, 6), 'hands': (5,), 'fight': (6,), 'set': (6,)}
    if not a or len(a) not in counts.get(a[0], ()) or a[1] not in CHARACTERS \
            or a[0] == 'set' and a[1] not in SETS or a[0] == 'fight' and a[1] != 'daqiao_staff' or a[0] == 'pictures' and a[1] not in art.WHO:
        print(__doc__)
        return 2
    who = importlib.import_module(a[1])
    if a[0] in ('bullets', 'hands'):
        if a[0] == 'bullets':
            blob = bullets.bullets(who.BULLETS, a[2], a[3], {int(n) for n in a[5].split()} if len(a) == 6 else ())
        else:
            blob = bullets.hands(read(a[2]), read(a[3], 'action/unit/model', who.HOST_BODY), who.BULLETS)
        with open(a[4], 'wb') as f:
            f.write(blob)
        return 0
    if a[0] == 'fight':
        files, builder = fight(who, dw8.Game(a[2]), a[3])
        write(a[5], {**under(who.FOLDER, files), **with_cards(who, who.FOLDER, files, a[3], a[4])})
        return report(who, builder, [])
    if a[0] == 'set':
        files, builder = moveset_files(who, dw8.Game(a[2]), a[3], a[4])
        write(a[5], files)
        return report(who, builder, []) or audit(who, a[1], files['movesets/%s/%s/moves.bin' % (who.OFFICER, who.SET)], a[3], a[4])
    if a[0] == 'pictures':
        write(a[5], pictures(who, a[1], a[2], a[3], '' if a[4] == '-' else a[4]))
        return 0
    if a[0] == 'outfits':
        files, notes = outfits(who, dw8.Game(a[2]), a[3], a[5] if len(a) == 6 else None)
        write(a[4], under(getattr(who, 'FOLDER', a[1]), files))
        for x in notes:
            print('NOTE: ' + x)
        return 0
    if a[0] == 'moves':
        data, builder = moves(who, a[2], a[3], a[5] if len(a) == 6 else None)
        files, out, notes = {os.path.basename(a[4]): data}, os.path.dirname(os.path.abspath(a[4])), []
    else:
        files, builder, notes = make(who, a[1], *a[2:6])
        out = a[6]
    write(out, files)
    return report(who, builder, notes) or a[0] == 'moves' and a[1] in SETS and audit(who, a[1], data, a[3], a[5] if len(a) == 6 else None)


def audit(who, name, data, pc, mods):
    """the rule for every set: docs/re/moveset_sets.md, "The rule for the chain" -> 0; what is against it is only printed"""
    m = renbu_audit.of_table(pc, who, data, mods)
    print(renbu_audit.HEAD)
    renbu_audit.line(m, name)
    for x in renbu_audit.check(m, name):
        print('AGAINST THE RULE: ' + x)
    return 0


def report(who, builder, notes):
    print('helper joints within %.1f degrees of stock on average (worst joint)' % builder.host.error)
    print('stock clips moved: ' + ', '.join('%X -> %X' % x for x in sorted(builder.moved.items())))
    print('WeaponModelData row: ' + struct.pack('<6f8x', *who.BOX).hex())
    for x in notes:
        print('NOTE: ' + x)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
