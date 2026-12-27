"""Offline test of the launcher's catalogue against the installer, and of what the menu files are put together by.

  python -I tests/installer_test.py

Made-up data only: no game is needed.
"""
import contextlib
import io
import json
import os
import re
import struct
import sys
import zlib
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', 'tools')
sys.path[:0] = [TOOLS] + [os.path.join(TOOLS, d) for d in ('manager', 'outfits', 'wo3u', 'bgm', 'upscale')]
import build_all  # noqa: E402
import hd_pack  # noqa: E402
import make_looks  # noqa: E402
import mgr_adopt  # noqa: E402
import mgr_components as C  # noqa: E402
import mgr_hd  # noqa: E402
import mgr_install as I  # noqa: E402
import mgr_mods as M  # noqa: E402
import mgr_sheets as S  # noqa: E402
import wo3u  # noqa: E402

# what the manager calls the games -> the catalogue. Files of the player's own that are no game of the catalogue: None
GAME = {'pc': None, 'bin': None, 'addon': None, 'ffmpeg': None, 'ps2mov': 'ps2', 'wo3u_bgm': 'wo3u'}
# a need that one of several games fills
ANY = {'jp_any': ('jp', 'jp_ps2'), 'evolved_any': ('wo3u', 'strikeforce'), **{'dw%d_any' % n: ('wo3u', 'dw8') for n in (3, 4, 5, 7)}}
bad = []


def check(ok, text):
    if not ok:
        bad.append(text)
        print('FAIL', text)


def games(needs):
    return {GAME.get(n, n) for n in needs} - {None}


def catalogue():
    with open(os.path.join(TOOLS, 'manager', 'catalogue.json'), encoding='utf-8') as f:
        cat = json.load(f)
    known, tabs = {g['id'] for g in cat['games']}, {t['id'] for t in cat['tabs']}
    check(cat['tabs'][-1]['id'] == 'hd', 'the page HD pack comes after the tabs of Content')
    entries = {e['id']: e for e in cat['entries']}
    check(len(entries) == len(cat['entries']), 'an id is there twice')
    parts = {e['part']: e for e in entries.values() if e.get('part')}
    for part in [*C.BY_ID, *M.BY_ID]:
        check(part in parts, '%s is not in the catalogue' % part)
    for e in entries.values():
        name = e['id']
        check(e['tab'] in tabs and e['game'] in known, '%s: tab or game' % name)
        check(e['about'].endswith(('.', '!')) and len(e['about']) > 15, '%s has no description' % name)
        check(all(n in entries for n in e.get('needs_entries', ())), '%s needs an entry that is not there' % name)
        check({x['game'] for x in e.get('extras', ())} | set(e.get('needs', ())) <= known, '%s names an unknown game' % name)
        if e['how'] == 'none':
            check('part' not in e, '%s has no converter but a part' % name)
            continue
        if e['how'] == 'hd':
            check(e['part'] == mgr_hd.PART and e['tab'] == 'hd', '%s: the page HD pack' % name)
            continue
        part, needs = e['part'], set(e.get('needs', ()))
        after = {entries[n].get('part') for n in e.get('needs_entries', ())}
        if e['how'] == 'component':
            c = C.BY_ID[part]
            some = [ANY[n] for n in c.needs if n in ANY]
            check([sorted(x) for x in some] == ([sorted(e['needs_any'])] if 'needs_any' in e else []), '%s: games' % name)
            needed = games(n for n in c.needs if n not in ANY)
            if 'jp_any' not in c.needs:
                check(needs == needed, '%s: the catalogue needs %s, the installer %s' % (name, needs, needed))
            direct = {r for r in c.requires if r != 'core'}
            deep = {r for d in after for r in [d, *C.BY_ID[d].requires]}
            check(direct <= deep and after <= direct, '%s: needs_entries %s, the installer %s' % (name, after, direct))
        else:
            m = M.BY_ID[part]
            check(needs == games(m.needs), '%s: the catalogue needs %s, the installer %s' % (name, needs, games(m.needs)))
            check({x['game'] for x in e.get('extras', ())} == games(m.better), '%s: extras' % name)
            check(after == ({m.on} if m.on else {'ps2_content'} if m.ps2 else set()), '%s: needs_entries' % name)
            check((e.get('officer'), e.get('set')) == (m.choice or (None, None)), '%s: moveset' % name)
            check(e.get('switch', {}).get('key') == m.switch, '%s: switch' % name)
            check({o['key'] for o in e.get('options', ())} == {k for k, _t, _d in m.options}, '%s: options' % name)
            check(not m.mark or m.choice or e.get('files') == [m.mark], '%s: files' % name)
            check(not m.size_of or e.get('check') == '%s=%d' % m.size_of, '%s: how the launcher tells it is there' % name)
            check(all(os.path.isfile(os.path.join(TOOLS, *f.split('/'))) for f in m.entry), '%s: a converter is missing' % name)


def steps():
    have = {s.comp for s in build_all.steps()}
    for c in C.COMPONENTS:
        check(set(c.build) <= have, '%s builds something build_all does not know' % c.id)
    for m in M.MODS:
        check(m.build in have, '%s builds something build_all does not know' % m.id)
    check(M.MODS[-1].id == 'horse_cards', 'the king horses must be the last to draw into station_e')
    officers = [m.officer for m in M.MODS if m.officer]
    check(len(set(officers)) == len(officers), 'two officers have the same number')


class Given:
    """What mgr_install.Inputs knows of the player's games; games: {id: info of its check}, one that is not here was not given"""

    def __init__(self, games):
        self.checks = {g: SimpleNamespace(ok=True, info=games[g]) if g in games else None for g in ('wo3u', 'dw8', 'strikeforce')}

    def looks(self):
        return {k[:-4] for k, v in I.Inputs.have_looks(self).items() if v}


def outfits():
    """One game or the other: the manager, build_all and the converter must agree about it"""
    every = {'dw3', 'dw4', 'dw5', 'dw7', 'evolved'}
    check(Given({'wo3u': {'looks': [*every, 'dw6']}}).looks() == every, 'Warriors Orochi 3 alone gives all looks but dw8')
    check(Given({'wo3u': {'looks': []}, 'strikeforce': {}}).looks() == {'evolved'}, 'a copy without the costumes, and Strikeforce')
    check(Given({'dw8': {'packs': ['DW4']}}).looks() == {'dw4', 'dw7'}, 'Dynasty Warriors 8 with one costume pack')
    check(not Given({}).looks(), 'no game, no look')
    check(build_all.LOOKS == make_looks.SOURCES and list(build_all.LOOKS) == list(make_looks.SLOTS), 'the games of the looks')
    for look, sources in build_all.LOOKS.items():
        step = next(s for s in build_all.steps() if s.id == 'look.' + look)
        check('|'.join(sources) in step.needs, '%s: needs' % step.id)
        check([a[0] for a in step.cmds[0][1] if isinstance(a, tuple)] == ['--' + g for g in sources], '%s: options' % step.id)
        if len(sources) > 1:
            check(ANY[look + '_any'] == sources, '%s: the installer has other games' % look)
        check(build_all.step_of('outfits/07/%d/body.g1m' % make_looks.SLOTS[look]) == step.id, '%s: its files' % look)
    check(build_all.step_of(build_all.DIAO_CHAN) == 'look.evolved', "Diao Chan's large picture belongs to the evolved outfits")
    # every costume has a body and a page of its own
    seen = [(arc, i) for look in wo3u.LOOKS for n in range(wo3u.CAST) if n != wo3u.CAI_WENJI
            for arc, *both in [wo3u.look(look, n)] for i in both]
    check(len(set(seen)) == len(seen), 'two costumes of Warriors Orochi 3 share an entry')
    check(wo3u.look('evolved', 43) == ('003', 22710, 24885) and wo3u.look('dw7', 44) == ('000', 7926, 8376) and
          wo3u.look('dw5', 0) == ('000', 7798, 8205) and wo3u.look('dw7', 0) == ('000', 7795, 8202), 'numbers of Warriors Orochi 3')
    games = {'wo3u': 'A', 'strikeforce': 'B'}
    whole, wo3u.looks = wo3u.looks, lambda folder, look, numbers: [n for n in numbers if n != 3]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            both = make_looks.games_of('evolved', games, [3, 10, make_looks.DIAO_CHAN])
            disc = make_looks.games_of('evolved', {'strikeforce': 'B'}, [3, make_looks.DIAO_CHAN])
    finally:
        wo3u.looks = whole
    check(both == {3: [('strikeforce', 'B')], 10: [('wo3u', 'A'), ('strikeforce', 'B')], 15: [('wo3u', 'A')]}, 'first and second source')
    check(disc == {3: [('strikeforce', 'B')], 15: []}, 'without Warriors Orochi 3 Diao Chan has no evolved outfit')


def added():
    """officers.json: one more officer is a row there, and an entry in the catalogue."""
    table, contract = build_all.added_officers(), open(os.path.join(HERE, '..', 'docs', 'content_contract.md'), encoding='utf-8').read()
    known = {f for text in table['fields'] for f in text.split(', ')} | {'title', 'desc', 'module', 'officer', 'set', 'pictures'}
    for x in table['officers'] + table['sets']:
        check(set(x) <= known, '%s: unknown fields %s' % (x['id'], set(x) - known))
        check(x['desc'].endswith('.') and x['title'], '%s: description' % x['id'])
    for x in table['officers']:
        m, here = M.BY_ID[x['id']], [s.id for s in build_all.steps() if s.comp == 'mod_' + x['id']]
        check(here == [x['id'] + '.' + p for p in ('kit', 'art', 'voice', 'effects')[:4 if x.get('effects') else 3]], '%s: steps' % x['id'])
        check(all(s in here for s in m.table_steps), '%s: table steps' % x['id'])
        if x['number'] > 44:
            check(re.search(r'\| %d \| %d \| %s \| %s \|' % (x['number'], x['number'] + 1, x['id'], x['title']), contract),
                  '%s is not officer %d of the contract' % (x['id'], x['number']))
    for x in table['sets']:
        check(not x.get('on') or M.MODS.index(M.BY_ID[x['on']]) < M.MODS.index(M.BY_ID[x['id']]), '%s comes before the officer it is for' % x['id'])
    check(not {s.comp for s in build_all.steps()} - set(build_all.COMPONENTS), 'a component that build_all does not take: %s' % ({s.comp for s in build_all.steps()} - set(build_all.COMPONENTS)))
    check(M.dependents(['daqiao']) == ['set_daqiao_staff'], 'a set goes with its officer')


def row(n):
    return bytes([n]) * (len(S.tree_rows(bytes(392 * 50))[0]))


def skill_tree():
    def tree(rows):
        return b''.join(row(r) for r in rows)
    stock = list(range(41))
    one = S.compose_tree({41: tree(stock + [91])}, None)
    check(len(one) == 392 * 50 and S.tree_rows(one)[41] == row(91), 'Meng Huo alone: 50 rows, his own row')
    check(all(S.tree_rows(one)[:41][i] == row(i) for i in stock), 'the rows of the game stay')
    check(all(any(r) for r in S.tree_rows(one)[41:]), 'no row is empty')
    two = S.compose_tree({43: tree(stock + [0, 0, 93])}, one)
    check(S.tree_rows(two)[41] == row(91) and S.tree_rows(two)[43] == row(93), 'a second officer keeps the first')
    long = one + row(77) * 3
    check(S.compose_tree({41: tree(stock + [95])}, long)[-392:] == row(77), 'a longer file never gets shorter')
    check(len(S.compose_tree({}, long)) == len(long), 'nor when nobody is left')


def horses_and_weapons():
    """station_e: the pictures of the mythic weapons (46 and on) only with the horses (45) before them"""
    import stsel_art as T
    import tempfile
    size = 8, 8
    holder, page = T.tex_record(8, 4, 4, bytes(16)), lambda *at: T.tex_record(8, *size, b''.join(bytes([9 * (i in at)]) * 16 for i in range(4)))
    stock = [page()] * 41
    with tempfile.TemporaryDirectory() as d:
        def bank(name, more):
            os.makedirs(os.path.join(d, name))
            path = os.path.join(d, name, 'station_e.lzp')
            with open(path, 'wb') as f:
                f.write(T.append_textures(b'GT1G0500' + struct.pack('<5I', 0x1C, 0x1C, 0, 0, 0), stock + more))
            return path

        def made(*versions):
            return S.pages(S.compose_bank(clean, versions)[0])
        clean = bank('clean', [])
        officer = bank('officer', [page(1)] * 4 + [holder, page(1)])
        other = bank('other', [holder] * 5 + [page(2)])
        horses = bank('horses', [holder] * 4 + [page(3), page(0)])
        check([len(made(v)) for v in (officer, other, horses)] == [45, 41, 47], 'station_e: number of pages')
        both = made(officer, other, horses)
        check(len(both) == 47 and [both[46].data[16 * i] for i in range(4)] == [9, 9, 9, 0], 'the pictures of all are on the sheet')
        check(both[44].data[16] == 9 and both[45].data[48] == 9, 'and the pages before it')
    check(not M.Mods.intact(None, M.SHARED, {}), 'the first time there is no earlier sheet to keep pictures of')


def pause_grounds():
    """the grounds of the pause maps: Real-ESRGAN where it may run, else the enlarged ones; a failure costs nothing else"""
    import contextlib
    import io
    import tempfile
    from types import SimpleNamespace
    s = {x.id: x for x in build_all.steps()}
    order = list(s)
    check(s['maps.brief_art'].status == 'gpu' and 'maps.brief_art' not in s['maps.briefing'].deps, 'without a graphics card the pause maps are made too')
    check('maps.brief_art' in s['textures'].deps and order.index('maps.brief_art') < order.index('maps.briefing'), 'the local textures include them')
    was = os.environ.get('DW6_ESRGAN')
    with tempfile.TemporaryDirectory() as d:
        art = os.path.join(d, 'extracted', 'upscale', 'ps2art', 'brief')
        os.makedirs(os.path.join(art, 'in'))
        for k in build_all.NEW_K:
            open(os.path.join(art, 'in', 'g%02d.png' % k), 'w').close()
        for says, made in (('', True), ('echo vkQueueSubmit failed -4 1>&2', False), ('exit 1', False)):
            os.environ['DW6_ESRGAN'] = os.path.join(d, 'stand-in.cmd')
            with open(os.environ['DW6_ESRGAN'], 'w') as f:
                f.write('@copy /y "%%~2\\*.png" "%%~4" >nul\n@%s\n' % (says or 'exit 0'))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                build_all.brief_gpu(SimpleNamespace(work=d))
            check(os.path.isdir(os.path.join(art, 'up')) == made and ('NOTE' in out.getvalue()) != made, 'pause maps, stand-in "%s": %s' % (says, out.getvalue()))
    os.environ.pop('DW6_ESRGAN')
    if was:
        os.environ['DW6_ESRGAN'] = was


def large_portraits():
    """which portraits of added officers still go through Real-ESRGAN: not the game's own, and none twice"""
    import tempfile
    import stsel_art as T
    w, h = 2048, 1024

    def page(*cells):                       # cells: (place, byte)
        data = bytearray(w * h)
        for n, value in cells:
            for r in range(128):
                at = (n // 3 * 128 + r) * w * 4 + n % 3 * 680 * 4
                data[at:at + 680 * 4] = bytes([value]) * (680 * 4)
        return bytes(data)

    def bank(*pages):
        return T.append_textures(b'GT1G0500' + struct.pack('<5I', 0x1C, 0x1C, 0, 0, 0), [T.tex_record(8, w, h, p) for p in pages])

    def dds(k):
        return b'DDS ' + struct.pack('<4I', 124, 0, h * k, w * k) + bytes(108) + bytes(w * h * k * k)
    with tempfile.TemporaryDirectory() as d:
        mods = object.__new__(M.Mods)
        mods._pages, mods.st = {}, SimpleNamespace(dir=d)
        mods.built = lambda _mid, *rel: os.path.join(d, *rel)
        mods.bank = lambda rel: os.path.join(d, 'clean')
        os.makedirs(os.path.join(d, 'files'))
        for name, data in (('clean', bank(page((0, 1)))), ('files/sheet', bank(page((0, 1), (2, 7)), page((0, 5), (4, 6))))):
            with open(os.path.join(d, *name.split('/')), 'wb') as f:
                f.write(data)
        for k in (2, 4):
            with open(os.path.join(d, 'files', str(k)), 'wb') as f:
                f.write(dds(k))
        a, b = (p.file() for p in S.pages(S.unpack(os.path.join(d, 'files', 'sheet'))))
        one = {'files': {M.PORTRAITS: [0, 'sheet'], a: [0, '4'], b: [0, '2']}}
        left = mods.portraits_left(one)
        check([x[:2] for x in left] == [(0, 2), (1, 0), (1, 4)], 'large portraits to make: %s' % left)
        one['files'][b], one['sharp'] = [0, '4'], [left[0][2], left[2][2]]
        check([x[:2] for x in mods.portraits_left(one)] == [(1, 0)], 'a portrait that is done stays')
        del one['files'][b]
        check(not mods.portraits_left(one), 'no hi-res textures, no large portraits')


def officer_pictures():
    """The pictures of the loading screen, after a battle and beside messages go through Real-ESRGAN once, for any choice of officers, and
    a texture pack that has them goes before what the converters draw. Stand-ins for the converters and for Real-ESRGAN."""
    import tempfile
    import stsel_art as T
    side, wide, tall = 1024, 1024, 2048     # a menu pack, and page 42 of station_e with a face of 256 x 128 for each officer

    def bank(*records):
        return T.append_textures(b'GT1G0500' + struct.pack('<5I', 0x1C, 0x1C, 0, 0, 0), records)

    def filled(w, h, value, cell=None):     # cell: the only one of the sheet that is not empty
        if cell is None:
            return bytes([value]) * (w * h)
        data, k = bytearray(w * h), w // wide
        for r in range(32 * k):
            at = (cell // 4 * 32 * k + r) * w * 4 + cell % 4 * 256 * k * 4
            data[at:at + 1024 * k] = bytes([value]) * (1024 * k)
        return bytes(data)

    def large(w, h, value, cell=None):
        return b'DDS ' + struct.pack('<4I', 124, 0, 2 * h, 2 * w) + bytes(108) + filled(2 * w, 2 * h, value, cell)

    def name(data, w, h):
        return 'textures/%08x_dxt5_%dx%d.dds' % (zlib.crc32(data), w, h)
    who = {'jiangwei': ('guests/jiangwei/chara43.lzp', 11, 0), 'daqiao': ('guests/daqiao/chara44.lzp', 12, 1)}
    packs = {i: name(filled(side, side, n), side, side) for i, (_f, n, _c) in who.items()}
    calls, broken = [], False
    with tempfile.TemporaryDirectory() as game:
        def write(path, data):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'wb') as f:
                f.write(data)

        def read(rel):
            path = os.path.join(game, 'mods', *rel.split('/'))
            return open(path, 'rb').read()[128:] if os.path.isfile(path) else b''

        def run(argv, _seen=None):
            if argv[3].endswith('officer_pictures.py'):
                src, out = argv[4:6]
                calls.append(sorted(argv[6:]))
                if broken:
                    return 1
                import officer_pictures as P
                for part in argv[6:]:
                    rel, _, n = part.partition(':')
                    for _n, file, w, h, data, boxes, there in P.wanted(os.path.join(src, *rel.split('/')), rel, lambda r: next(
                            (p for p in [os.path.join(src, *r.split('/'))] if os.path.isfile(p)), None), int(n)):
                        old = open(there, 'rb').read() if there else large(w, h, 0)
                        write(os.path.join(out, *file.split('/')), old[:128] + bytes(x and x + 100 for x in old[128:]) if there else large(w, h, 200))
                return 0
            mod = next(m for m in M.MODS if m.build == argv[argv.index('--components') + 1])
            out, (pack, n, cell) = argv[argv.index('--out') + 1], who[mod.id]
            files = {mod.mark: b'mark', pack: bank(T.tex_record(8, side, side, filled(side, side, n))),
                     S.STATION: bank(*[holder] * 42, T.tex_record(8, wide, tall, filled(wide, tall, n, cell))),
                     name(filled(wide, tall, n, cell), wide, tall): large(wide, tall, n, cell)}
            if mod.id != 'daqiao':          # her pack comes without a larger version, as Meng Huo's does
                files[packs[mod.id]] = large(side, side, n)
            for rel, data in files.items():
                write(os.path.join(out, *rel.split('/')), data)
            return 0
        holder = T.tex_record(8, 4, 4, bytes(16))
        for rel in S.SHEETS:
            write(os.path.join(game, 'mods', *rel.split('/')), bank(*[holder] * 41))
        nothing = lambda *a, **k: None  # noqa: E731
        mgr = SimpleNamespace(o=SimpleNamespace(game=game, ffmpeg=None, keep_work=False), log=nothing, tell=nothing, progress=nothing,
                              before_writing=nothing, cancelled=False, build_command=lambda: ['python'], run_command=run)
        src, two, was = {g: g for m in M.MODS for g in m.needs + m.better}, list(who), M.I.check_gpu
        both = [filled(wide, tall, who[i][1], who[i][2]) for i in two]
        sheet = {n: name(bytes(max(x) for x in zip(*both[:n])), wide, tall) for n in (1, 2)}

        def faces(n):
            data = read(sheet[n])
            return [data[c * 2048] for c in range(n)] if data else None
        M.I.check_gpu = lambda: SimpleNamespace(ok=True, title='')
        try:
            check(M.Mods(mgr).apply(two, src=src) == 0 and faces(2) == [11, 12] and read(packs['jiangwei'])[0] == 11 and not read(packs['daqiao']),
                  'officers without Real-ESRGAN')
            broken = True
            check(M.Mods(mgr).sharpen() == 1 and faces(2) == [11, 12] and len(calls) == 1, 'a failure changes nothing')
            broken = False
            calls.clear()
            check(M.Mods(mgr).sharpen() == 0 and calls == [['%s:0' % who[i][0], S.STATION + ':42'] for i in two], 'what goes through it: %s' % calls)
            check(faces(2) == [111, 112] and read(packs['jiangwei'])[0] == 111 and read(packs['daqiao'])[0] == 200, 'the pictures of both are the new ones')
            check(M.Mods(mgr).sharpen() == 0 and len(calls) == 2, 'nothing goes through it twice')
            check(M.Mods(mgr).apply(two[:1], src={}) == 0 and faces(1) == [111] and not read(packs['daqiao']) and M.Mods(mgr).sharpen() == 0 and
                  len(calls) == 2, 'one of them alone keeps the good pictures')
            check(M.Mods(mgr).apply(two, src={}) == 0 and faces(2) == [111, 112] and read(packs['daqiao'])[0] == 200, 'and both again')
            M.Mods(mgr).apply([], src={})
            check(not read(packs['daqiao']) and not read(packs['jiangwei']), 'off: the pictures are gone')
            M.Mods(mgr).drop(two)
            for i in two:                   # a texture pack brings them
                write(os.path.join(game, 'mods', *packs[i].split('/')), large(side, side, 77))
            calls.clear()
            check(M.Mods(mgr).apply(two, src=src) == 0 and [read(packs[i])[0] for i in two] == [77, 77], 'those of a texture pack stay')
            check(M.Mods(mgr).sharpen() == 0 and [read(packs[i])[0] for i in two] == [111, 200], 'until the player has better ones made')
            M.Mods(mgr).apply([], src={})
            check([read(packs[i])[0] for i in two] == [77, 77], 'and they are back when the officers go')
        finally:
            M.I.check_gpu = was


def strip_rim():
    """the thin rim of the half faces: found under 41 pictures whose colours shine through it, not where they happen to be alike"""
    sys.path.insert(0, os.path.join(TOOLS, 'ps3'))
    import menghuo_art as art
    w, h, rim = 128, 368, (190.0, 185.0, 180.0)

    def share(x, y):                        # 1 inside, a rim of two pixels with half and a tenth of the face, nothing outside
        d = min(x - 10, 117 - x, y - 2, 351 - y)
        return None if d < 0 else (0.1, 0.5)[d] if d < 2 else 1.0
    shares = [share(i % w, i // w) for i in range(w * h)]

    def under(face):
        return [(0.0,) * 4 if s is None else tuple(r * (1 - s) + s * c for r, c in zip(rim, face)) + (255.0,) for s in shares]

    class Sheet:
        def exact(self, x, y, *_):
            n = y // h * 4 + x // w
            return art.Image(w, h, under((n * 37 % 200, n * 71 % 210, n * 13 % 190)))
    face = 30.0, 60.0, 90.0
    got, want = art.strip(art.Image(712, 712, [(*face, 255.0)] * (712 * 712)), Sheet()).px, under(face)
    worst = max(abs(a - b) for p, q in zip(got, want) for a, b in zip(p, q))
    check(worst < 2, 'the rim of a half face is off by %.1f' % worst)


def orochi_music():
    """tools/bgm/wo3u_bgm.py: titles in the letters of the game, and a file that is not whole is noticed (the DLL has the same checks)"""
    import tempfile
    import wo3u_bgm as W
    check(W.plain(b'Ky\xdbsh\xdc \xd6 ', True) == 'Kyoshu O' and W.plain('ＤＬＣ064'.encode('cp932'), False) == 'DLC 064' and
          W.plain('曲'.encode('cp932'), False) == '' and len(W.plain(b'M' * 60, True)) == W.TITLE, 'titles')
    streams = [b'KOVS' + struct.pack('<7I', n, 0, 0, 0, 0, 0, 0) + bytes(n) for n in (40, 50, 60)]
    names = [(16, 1, 'One'), (17, 0, 'Two'), (225, 1, 'Three (2)')]
    whole = W.header(names, [len(s) for s in streams]) + b''.join(streams)
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'x.g1l')

        def read(data):
            with open(path, 'wb') as f:
                f.write(data)
            try:
                return [x[:3] for x in W.read_pack(path)]
            except ValueError:
                return None
        check(read(whole) == names, 'the music file: what was written is read')
        size = struct.unpack_from('<I', whole, 12)[0]
        for what, data in (('empty', b''), ('half', whole[:len(whole) // 2]), ('one byte short', whole[:-1]), ('header alone', whole[:size]),
                           *(('byte %#x' % k, whole[:k] + bytes([whole[k] ^ 0x81]) + whole[k + 1:]) for k in (0, 8, 12, 20, 24, 36, 40, 48, size, size + 4))):
            check(read(data) is None, 'the music file: %s is not noticed' % what)
    step = next(s for s in build_all.steps() if s.id == 'bgm.orochi3')
    check(step.install == [(build_all.P('bgm', 'orochi3.g1l'), 'bgm/orochi3.g1l')] and step.comp not in build_all.DEFAULT_COMPONENTS and
          {'pc', 'wo3u', 'ffmpeg'} == set(step.needs), 'the music of Warriors Orochi 3: its step')
    # from the tick in the launcher to the command that converts, with the game, without it, and with one that has no music file
    import mgr_install
    with tempfile.TemporaryDirectory() as game:
        o = mgr_install.Options(game=game, wo3u='the game', ffmpeg='the encoder', components=['core', 'wo3u_music'])
        for wo3u, music in ((True, True), (True, False), (False, False)):
            checks = {g: SimpleNamespace(ok=wo3u, info={'music': music}) if g == 'wo3u' else None for g in mgr_install.OTHER_GAMES}
            good = SimpleNamespace(ok=True, info={})
            given = SimpleNamespace(checks=checks, pc=good, ffmpeg=good, gpu=good, bin='x', addon=None, pack=None,
                                    **dict.fromkeys(('ps2', 'x360', 'jp', 'jp_ps2', 'empires')))
            have = I.Inputs.have_games(given)
            sel, bad = C.resolve(o.components, have)
            check(('wo3u_music' in bad) == (not music) and ('wo3u_music' in C.defaults(have)) == music, 'the music of Warriors Orochi 3: offered: %s' % bad)
            if music:
                m = mgr_install.Manager(o, log=lambda text: None)
                argv = m.build_argv(sel)
                check(argv[argv.index('--components') + 1] == 'bgm_orochi3' and argv[argv.index('--wo3u') + 1] == 'the game' and
                      argv[argv.index('--ffmpeg') + 1] == 'the encoder' and m.steps_of(sel) == ['bgm.orochi3'], 'its conversion: %s' % argv)
            else:
                check('Warriors Orochi 3' in bad.get('wo3u_music', ''), 'why not, in plain words')


def by_hand():
    """files put in by hand belong to the part that makes them"""
    for rel, part in (('horses/demonic/body.g1m', 'demonic_horse'), ('horses/matsukaze/texture.g1t', 'demonic_horse'),
                      *(('guests/%s/moves.bin' % m.id, m.id) for m in M.MODS if m.id in ('orochi', 'tadakatsu'))):
        check(mgr_adopt.owner(rel, {}, {}, {}) == mgr_adopt.OWN + part, 'taken over: %s' % rel)
    for rel, part in (('action/weapon/model/W147_SoldierRapier0.g1m', mgr_adopt.OWN + 'menghuo'), ('movie/movie254.mp4', 'movies_ps2'), ('bgm/orochi3.g1l', 'wo3u_music'),
                      ('movie/movie005.mp4', None), ('tests/orochi_chain/action/weapon/model/WeaponData.bin', 'core'), ('tests/other.bin', None)):
        check(mgr_adopt.owner(rel, {}, {}, {}) == part, 'taken over: %s' % rel)


def by_hand_pictures():
    """larger pictures no list knows: of the outfits and menus that are there, and of the menus as they were before"""
    import random
    import stsel_art as T
    import tempfile
    noise = random.Random(6)
    page, robe = noise.randbytes(32 * 32), noise.randbytes(32 * 32)
    big = noise.randbytes(64 * 64 * 64)
    other = noise.randbytes(len(big))
    head = b'DDS ' + struct.pack('<3I', 124, 0, 256) + struct.pack('<I', 256) + bytes(108)

    def bank(data):
        return T.append_textures(b'GT1G0500' + struct.pack('<5I', 0x1C, 0x1C, 0, 0, 0), [T.tex_record(8, 32, 32, data)])

    def name(data, crc=None):
        return 'textures/%s_dxt5_32x32.dds' % (crc or '%08x' % zlib.crc32(data))
    files = {'ui/station_e.lzp': bank(page), 'outfits/15/8/texture.g1t': bank(robe), name(page): head + big, name(robe): head + other,
             name(b'', 'aaaaaaaa'): head + big[:len(big) * 3 // 4] + other[:len(big) // 4], name(b'', 'bbbbbbbb'): head + other[::-1]}
    with tempfile.TemporaryDirectory() as d:
        for rel, data in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
            with open(os.path.join(d, rel), 'wb') as f:
                f.write(data)
        got = mgr_adopt.larger_pictures(d, {r: len(x) for r, x in files.items()}, [r for r in files if r.startswith('textures/')],
                                        {'mods/outfits/15/8/texture.g1t': 'look_evolved'})
    check(got == {name(page): mgr_adopt.SHARED, name(robe): 'look_evolved', name(b'', 'aaaaaaaa'): mgr_adopt.SHARED},
          'larger pictures of an install made by hand: %s' % got)


def grounds():
    """The finer grounds replace files of the PS2 content, which stay as the clean ones: on, off, and when a build fails"""
    import tempfile
    import types
    import mgr_install
    rows, both = build_all.read_manifest(), [M.BY_ID['ground_empires'], M.BY_ID['ground_jieting']]
    made = [f for m in both for f in m.makes]
    own = {'ps2/stage/ground/stage25far.g1t', 'ps2/stage/ground/stage25far.sdf'}     # He Bei's horizon: only Empires has one
    check(sorted(set(made) - own) == sorted(r for r in rows if r.startswith('ps2/stage/ground/')) and own < set(made), 'the grounds are the ground files of the PS2 content')
    for m in both:
        check(rows[m.size_of[0]]['size'] != m.size_of[1] and m.size_of[0] in m.makes, '%s: told from the PS2 painting by its size' % m.id)
        check(set(m.reads) < set(m.makes) and m.ps2 and m.optional and not m.mark, '%s: on the PS2 content, which is the fallback' % m.id)
    check(mgr_adopt.owner('ps2/stage/ground/stage24.g1t', rows, {}, {s.id: s.comp for s in build_all.steps()}) == 'ps2_content', 'taken over: the ground')
    check(not set(made) & mgr_adopt.table_files([]) and set(both[1].makes) <= mgr_adopt.table_files(['ground_jieting']),
          'an old PS2 painting is renewed, the ground of a mod is none')
    check(not set(both[0].reads_if) & mgr_adopt.table_files(['ground_empires']), 'the ground changes no cells and no objects')
    with tempfile.TemporaryDirectory() as game:
        def write(path, text):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w') as f:
                f.write(text)

        def ground():
            at = {f: os.path.join(game, 'mods', *f.split('/')) for f in made}
            return {f: open(p).read() if os.path.exists(p) else 'none' for f, p in at.items()}
        for f in sorted(set(made) - own) + list(both[0].reads_if):
            write(os.path.join(game, 'mods', *f.split('/')), 'PS2 ' + f)
        clean, broken, calls = ground(), set(), []

        def run(argv, _seen):                   # stands in for build_all: every map gets a ground named by its base
            mod = next(m for m in both if m.build == argv[argv.index('--components') + 1])
            out, base = argv[argv.index('--out') + 1], argv[argv.index('--mod-base') + 1]
            calls.append((mod.id, [a for a in argv if a.startswith('--') and a[2:].partition('-')[0] in ('empires', 'wo3u', 'ps2')]))
            check(sorted(os.listdir(os.path.join(base, 'ps2', 'stage', 'ground'))) == sorted(os.path.basename(f) for f in mod.reads), '%s: base' % mod.id)
            check(all(os.path.isfile(os.path.join(base, *f.split('/'))) for f in mod.reads_if), '%s: what stands on the ground' % mod.id)
            for f in mod.makes[:1 if mod.id in broken else None]:
                write(os.path.join(out, *f.split('/')), 'fine %s on %s' % (f, open(os.path.join(base, *mod.reads[0].split('/'))).read()))
            return 0
        nothing = lambda *a, **k: None  # noqa: E731
        mgr = types.SimpleNamespace(o=types.SimpleNamespace(game=game, ffmpeg=None, keep_work=False), log=nothing, tell=nothing, progress=nothing,
                                    before_writing=nothing, cancelled=False, build_command=lambda: [], run_command=run)
        src, two = {'empires': 'e', 'wo3u': 'w', 'ps2': 'p'}, [m.id for m in both]
        check(M.Mods(mgr).apply(two, src=src) == 0, 'grounds: installed')
        check(calls == [('ground_empires', ['--empires-iso']), ('ground_jieting', ['--wo3u', '--ps2-iso'])], 'grounds: the games they get: %s' % calls)
        check(all(t.startswith('fine ') and ' on PS2 ' in t for t in ground().values()), 'grounds: all files are the finer ones')
        check(M.Mods(mgr).apply(two[:1], src={}) == 0 and [t[:4] for t in ground().values()] == ['fine'] * 18 + ['PS2 '] * 3, 'grounds: one off, without a disc')
        check(M.Mods(mgr).apply(two, src={}) == 0 and len(calls) == 2, 'grounds: on again without converting')
        check(M.Mods(mgr).apply([], src={}) == 0 and ground() == clean and all(clean[f] == 'none' for f in own), 'grounds: off, the PS2 painting is back')
        M.Mods(mgr).drop(two)
        broken.add('ground_jieting')
        mods = M.Mods(mgr)
        check(mods.apply(two, src=src) == 0 and list(mods.failed) == ['ground_jieting'], 'grounds: one that fails is left out')
        check([t[:4] for t in ground().values()] == ['fine'] * 18 + ['PS2 '] * 3, 'grounds: and its map keeps the PS2 painting')
        mods = M.Mods(mgr)
        check(mods.suspend() == two[:1] and ground() == clean, 'grounds: the clean files while the components change')
        write(os.path.join(game, 'mods', *made[1].split('/')), 'PS2 new')
        check(mods.apply(two[:1], src=src) == 0 and ' on PS2 new' in ground()[made[0]], 'grounds: made again on a new PS2 painting')
        mods = M.Mods(mgr)
        mods.suspend()
        mods.forget()
        check(ground() == {**clean, made[1]: 'PS2 new'} and mgr_install.State(game).d.get('mods') is None, 'grounds: everything taken out')


def without_ps2():
    """The added officers and the moveset sets need no PlayStation 2 disc; Meng Huo and the Empires effects do."""
    import tempfile
    import types
    check([m.id for m in M.MODS if m.ps2] == ['six_effects', 'menghuo', 'ground_empires', 'ground_jieting'], 'who needs the PS2 content')
    source = open(os.path.join(TOOLS, '..', 'src', 'game', 'ps2content.cpp'), 'rb').read()
    check(M.NO_PS2_MARK in source, 'the mark of an overhaul that shows them without the PS2 content')
    given, orochi = types.SimpleNamespace(ok=True), M.BY_ID['orochi']
    checks = {g: given for g in ('wo3u', 'dw8', 'empires', 'ffmpeg')}
    with tempfile.TemporaryDirectory() as d:
        def dll(*marks):
            with open(os.path.join(d, 'dinput8.dll'), 'wb') as f:
                f.write(b' '.join((b'menghuo_unlock_in_battle ps2_content',) + marks))

        def mods():
            return M.Mods(types.SimpleNamespace(o=types.SimpleNamespace(game=d), log=lambda text: None))

        def ini(value):
            with open(os.path.join(d, 'dw6overhaul.ini'), 'w', encoding='utf-8') as f:
                f.write('[Content]\nps2_content=%s\n' % value)
        dll(M.NO_PS2_MARK)
        for value in (None, '0'):
            if value:
                ini(value)
            for x in ('orochi', 'orochix', 'daji', 'kiyomori', 'wukong', 'tadakatsu', 'keiji', 'daqiao'):
                check(mods().why_not(M.BY_ID[x], checks) is None, '%s without the PS2 content: %s' % (x, mods().why_not(M.BY_ID[x], checks)))
            check('Musou Orochi Z' in (mods().why_not(M.BY_ID['jiangwei'], checks) or ''), 'Jiang Wei needs Musou Orochi Z')
            for x in ('menghuo', 'six_effects'):
                check('PS2 content' in (mods().why_not(M.BY_ID[x], checks) or ''), '%s needs the PS2 content' % x)
        check('Orochi 3' in (mods().why_not(orochi, {}) or ''), 'his own game is still needed')
        dll()
        check('older version' in (mods().why_not(orochi, checks) or ''), 'an older overhaul would not show him')
        check(mods().why_not(orochi, checks, ['core']) is None, 'unless the new one comes with him')
        ini('3')
        check(mods().why_not(orochi, checks) is None, 'an older overhaul with the PS2 content shows him')
        # an uninstall of the PS2 content alone: who can stay
        ids = ['menghuo', 'orochi', 'daji', 'set_lubu_halberd', 'demonic_horse', 'horse_cards']
        check(mods().leave_with_ps2(ids) == ['menghuo', 'orochi', 'daji'], 'officers drawn into the sheets of the PS2 content go with it')
        m = mods()
        os.makedirs(m.built('daji'))
        m.write_variants('daji', {'x': {'files': {}, 'sheets': m.tables(M.BY_ID['daji'].sheets, {})}})
        check(m.leave_with_ps2(ids) == ['menghuo', 'orochi'], 'one with a build for the sheets of the PC game stays')


def voices():
    """The Japanese lines of the added officers: Warriors Orochi 3 Ultimate first, and the installer knows it."""
    sys.path.insert(0, os.path.join(TOOLS, 'newchars'))
    import guest_voices as V
    rows, table = {x['id']: x for x in build_all.added_officers()['officers']}, V.SPOKEN
    check(set(table) == {i for i, x in rows.items() if x['needs'] == ['wo3u']}, 'who speaks in Warriors Orochi 3 Ultimate: %s' % sorted(table))
    for name, who in table.items():
        lines, text = [*who.lines.values(), who.victory, who.defeat], rows[name]['desc']
        check(all(0 <= i < len(V.OCCASIONS) for i in who.lines), '%s: an occasion that is not there' % name)
        # the first rows are the general lines, 65 of 136 characters: written as the number of the line
        check(all(0 <= n < V.spoken_lines.PER or V.spoken_lines.PER * 136 <= n < V.spoken_lines.ROWS for n in lines), '%s: row' % name)
        check(len(set(lines)) == len(lines), '%s: a line is used twice' % name)
        check(len(who.lines) >= len(V.CHARACTERS[name].lines), '%s: fewer lines than from Musou Orochi Z' % name)
        check('Japanese voice comes from the same game' in text and 'wo3u' not in rows[name]['better'], '%s: description' % name)
        check(any(f.endswith('guest_voices.py') for f in M.BY_ID[name].entry), '%s: voices are not made again when their table changes' % name)
    check(len({c.number for c in table.values()}) == len(table), 'two officers with one voice')
    check(table['tadakatsu'].number == 81, 'Tadakatsu is 81 there, 65 is Yukimura')


def merge():
    clean = bytes(160)
    a, b = bytearray(clean), bytearray(clean)
    a[16:32] = b'a' * 16
    b[96:112] = b'b' * 16
    got = bytes(S.merge(clean, [bytes(a), bytes(b)]))
    check(got[16:32] == b'a' * 16 and got[96:112] == b'b' * 16 and not any(got[32:96]), 'two officers in one sheet')


def texts():
    """What the player reads is free of words of the workshop."""
    with open(os.path.join(TOOLS, 'manager', 'catalogue.json'), encoding='utf-8') as f:
        cat = json.load(f)
    for e in cat['entries']:
        check(not re.search(r'\b(component|converter|ini|DLL|mods?\\)\b', e['about']), '%s: wording: %s' % (e['id'], e['about']))


def two_packs():
    """The texture pack and an add-on with a larger version of one picture: in any order, or both from one folder"""
    import hashlib
    import tempfile
    import zipfile
    with tempfile.TemporaryDirectory() as d:
        packs = {'hires-1': {'a': b'a' * 10, 'b': b'b' * 10}, 'hires-2': {'b': b'B' * 40, 'c': b'c' * 10}}
        for name, files in packs.items():
            rows = [{'path': 'textures/%s.dds' % k, 'size': len(v), 'sha256': hashlib.sha256(v).hexdigest(), 'ps2': False} for k, v in files.items()]
            os.makedirs(os.path.join(d, 'both'), exist_ok=True)
            with zipfile.ZipFile(os.path.join(d, 'both', name + '.zip'), 'w') as z:
                z.writestr('dw6pack.json', json.dumps({'format': 1, 'pack': 'hires', 'files': rows}))
                for k, v in files.items():
                    z.writestr('mods/textures/%s.dds' % k, v)
        for order in (['hires-1.zip', 'hires-2.zip'], ['hires-2.zip', 'hires-1.zip'], ['']):
            with tempfile.TemporaryDirectory() as game:
                for one in order:
                    m = I.Manager(I.Options(game=game), log=lambda s: None)
                    inp = SimpleNamespace(pack_parts=I.P.open_pack(os.path.join(d, 'both', one)), have=lambda: {'ps2': False})
                    m.staged_files = lambda sel: []
                    m.copy_into_game(['textures_pack'], inp)
                got = {}
                for k in 'abc':
                    with open(os.path.join(game, 'mods', 'textures', k + '.dds'), 'rb') as f:
                        got[k] = f.read()
                check(got == {**packs['hires-1'], **packs['hires-2']}, 'two packs, %s: %s' % (order, got))


def hd():
    """HD textures made on the player's PC: what is finished goes in, also when it was stopped, and only its own files go out again"""
    import hashlib
    import pathlib
    import tempfile
    import zipfile
    with open(os.path.join(TOOLS, 'manager', 'catalogue.json'), encoding='utf-8') as f:
        groups = json.load(f)['hd']['groups']
    check([(g['id'], g['name']) for g in groups] == [(k, v[0]) for k, v in hd_pack.GROUPS.items()] and tuple(hd_pack.GROUPS) == mgr_hd.GROUPS, 'hd: groups')
    cats = [c for g in hd_pack.GROUPS.values() for c in g[1]]
    check(sorted(cats) == sorted(hd_pack.U.CATS), 'hd: every kind of texture is in one group')
    check([len(s) for s in hd_pack.slices([{'cat': 'officer', 'w': 2048, 'h': 2048}] * 7)] == [3, 3, 1], 'hd: slices')
    for by_hand in (False, True):
        with tempfile.TemporaryDirectory() as game:
            textures = os.path.join(game, 'mods', 'textures')
            os.makedirs(textures)
            for path in (os.path.join(game, 'DW6_WIN.exe'), os.path.join(game, 'dw6overhaul.ini'), os.path.join(textures, 'pack.dds')):
                open(path, 'wb').close()
            m, st = I.Manager(I.Options(game=game), log=lambda s: None), I.State(game)
            st.d['components'].update(core={}, laa={})

            def make(names, keys=None, stopped=False):
                done = os.path.join(game, 'done')
                os.makedirs(os.path.join(done, 'made'))
                for n in names:
                    pathlib.Path(done, n + '.dds').write_bytes(n.encode())
                pathlib.Path(done, 'made', 'aliases.txt').write_text(' '.join(names))
                if keys:
                    pathlib.Path(game, 'keys').write_text('\n'.join(keys))
                m.cancelled = stopped
                n = mgr_hd.put(m, st, done, os.path.join(game, 'keys') if keys else None, not by_hand)
                I.remove_tree(done)
                check(m.cancelled == stopped, 'hd: that it was stopped is not forgotten')
                return n

            def there():
                return sorted(f for f in os.listdir(textures) if f.endswith('.dds'))
            check(make(['a', 'b'], stopped=True) == 2 and there() == ['a.dds', 'b.dds', 'pack.dds'], 'hd: what is finished when it is stopped goes in')
            make(['c'], keys=['b', 'c'])
            check(there() == (['a.dds', 'b.dds', 'c.dds', 'pack.dds'] if by_hand else ['b.dds', 'c.dds', 'pack.dds']), 'hd: made for something that is gone: %s' % there())
            check(os.path.exists(st.path) != by_hand, 'hd: an install by hand gets no record')
            check(I.ini_get(os.path.join(game, 'dw6overhaul.ini'), 'Quality', 'texture_replace') == '1', 'hd: switched on')
            if not by_hand:
                m.cancelled = False
                m.uninstall([mgr_hd.PART])
                check(there() == ['pack.dds'] and not os.path.exists(os.path.join(textures, 'made')), 'hd: taken out')
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, 'x.zip')
        with zipfile.ZipFile(z, 'w') as f:
            for name in mgr_hd.ESRGAN_FILES:
                f.writestr(name, name)
        m, was = SimpleNamespace(log=lambda s: None, hd_step=lambda s: None, cancelled=False), I.REPO
        try:
            I.REPO = d
            url, home = pathlib.Path(z).as_uri(), os.path.join(d, 'bin', 'realesrgan')
            check('damaged' in (mgr_hd.fetch(m, url, '0' * 64) or '') and not os.path.exists(home), 'hd: another file than the tested one is refused')
            check('online' in (mgr_hd.fetch(m, url + 'x', '') or ''), 'hd: no download')
            check(mgr_hd.fetch(m, url, hashlib.sha256(pathlib.Path(z).read_bytes()).hexdigest()) is None and os.listdir(os.path.dirname(home)) == ['realesrgan']
                  and os.path.isfile(os.path.join(home, 'models', 'realesrgan-x4plus.bin')), 'hd: unpacked')
        finally:
            I.REPO = was


for test in (catalogue, steps, outfits, added, skill_tree, horses_and_weapons, pause_grounds, large_portraits, officer_pictures, strip_rim, orochi_music, by_hand, by_hand_pictures, without_ps2, grounds, voices, merge, texts, two_packs, hd):
    test()
print('installer_test: %s' % ('%d failed' % len(bad) if bad else 'all passed'))
sys.exit(1 if bad else 0)
