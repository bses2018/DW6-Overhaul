"""One extra look for every officer who has it, from the player's own games: the files of mods/outfits.

  python -I tools/outfits/make_looks.py <look> <extracted/pc> <out mods folder> [--wo3u DIR] [--dw8 DIR]
                                        [--strikeforce DISC] [--officers 0,10]
  python -I tools/outfits/make_looks.py guest menghuo <DW6 body .g1m> <out mods folder> [--wo3u DIR]

<look>: dw3, dw4, dw5, dw7, dw8 or evolved (the transformed officers of Strikeforce).  Every officer comes from the first
game of SOURCES[look] that was given and has the look.  Warriors Orochi 3 Ultimate has all of them but dw8; Dynasty
Warriors 8 has dw3, dw4 and dw5 only with the costume pack of that game.
Writes outfits/<officer, 2 digits>/<outfit 3-8>/body.g1m and texture.g1t, for evolved also aura.txt, and the large picture of
Diao Chan's in textures/ if she gets the repainted costume (diaochan_evolved.py).  A look that is there already is kept, so a run that was cut off goes on where it stopped.
DW6_JOBS caps the worker processes.

guest: all looks of an added officer that Warriors Orochi 3 Ultimate has, in guests/<name>/outfits/<look>.  Without that
game nothing is written.

A line "@@ <done>/<all> <name>" follows every officer, "NOTE: ..." says what the player does not get and why.
How the looks are made: docs/re/import_wo3u_outfits.md, import_dw8_outfits.md, sections 17 and 18, and
import_multiraid2.md, section 3.
"""
import argparse
import contextlib
import io
import os
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.join(HERE, '..', d) for d in ('strikeforce', 'dw8', 'ps3', 'wo3u')]
import aura_colours  # noqa: E402
import dw8  # noqa: E402
import strikeforce  # noqa: E402
import wo3u  # noqa: E402

SLOTS = {'dw3': 3, 'dw4': 4, 'dw5': 5, 'dw7': 6, 'dw8': 7, 'evolved': 8}
SOURCES = {'dw3': ('wo3u', 'dw8'), 'dw4': ('wo3u', 'dw8'), 'dw5': ('wo3u', 'dw8'), 'dw7': ('wo3u', 'dw8'), 'dw8': ('dw8',),
           'evolved': ('wo3u', 'strikeforce')}
TITLES = {'wo3u': 'Warriors Orochi 3 Ultimate', 'dw8': 'Dynasty Warriors 8', 'strikeforce': 'Strikeforce'}
OFFICERS = 41
NAMES = [aura_colours.COLOURS[n][0] for n in range(OFFICERS)]
DIAO_CHAN = NAMES.index('Diao Chan')            # her evolved look is one of our own, see diaochan_evolved.py
# the games hold costumes of officers who were not in those games; these have none
NOT_THERE = {'dw3': {21, 22, 26, 27, 33, 40}}
OTHER_DW7 = {0: 705}                            # Xiahou Dun: his last two are the look without the eyepatch (import_dw8_outfits.md, 2.2)
NOTHING_MOVES = {10, 12, 29, 39}                # Strikeforce has no cloth or strings on Zhao Yun, Zhang Fei, Sun Quan, Xiao Qiao
MOST_JOBS = 8
# added officers: name -> (number in the game, number in Warriors Orochi 3 Ultimate).  Jiang Wei and Da Qiao: newchars/kit.py
GUESTS = {'menghuo': (41, wo3u.MENG_HUO)}


def costume(look, officer):
    """what dw8_outfit.py or sf_moving.py is asked for"""
    if look == 'evolved':
        return 1263 + 10 * strikeforce.OFFICERS.index(NAMES[officer])
    if look == 'dw7':
        return 'base:%d' % OTHER_DW7.get(officer, dw8.BASE_FIRST[officer + 1] - 2)
    if look == 'dw8':
        return 'base:%d' % dw8.BASE_FIRST[officer]
    return 'dlc:%d' % (dw8.FIRST_COSTUME + dw8.SLOTS * officer + SLOTS[look])


def bodies(pc):
    """{officer: his stock body}"""
    folder = os.path.join(pc, 'action', 'unit', 'model')
    return {int(f[1:3]): os.path.join(folder, f) for f in sorted(os.listdir(folder))
            if f.endswith('.g1m') and f[0] in 'PN' and f[1:3].isdigit() and int(f[1:3]) < OFFICERS}


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def aura(officer):
    return aura_colours.text(officer).encode('ascii')


def from_wo3u(folder, look, character, stock):
    """-> {file: bytes}"""
    import wo3u_outfit
    with open(stock, 'rb') as f:
        body, page, report = wo3u_outfit.officer(folder, look, character, f.read())
    for k, v in report.items():
        print('%s: %s' % (k, v))
    return {'body.g1m': body, 'texture.g1t': page}


def convert(look, name, game, officer, stock, out):
    """game `name` in folder `game`; the two files go to the folder `out`"""
    if name == 'wo3u':
        for file, data in from_wo3u(game, look, officer, stock).items():
            write(os.path.join(out, file), data)
        return 0
    if look == 'evolved':
        import sf_moving
        import sf_outfit
        return (sf_outfit if officer in NOTHING_MOVES else sf_moving).main(['make', game, str(costume(look, officer)), stock, out])
    import dw8_outfit
    return dw8_outfit.main(['make', game, costume(look, officer), stock, out, '--moving', 'all', '--points', '118', '--metal', 'auto',
                            *(('--head', str(dw8_outfit.HEAD_UP[officer])) if officer in dw8_outfit.HEAD_UP else ())])


def diao_chan(game, pc, out):
    import diaochan_evolved
    return diaochan_evolved.main([game, pc, out])


def make(job):
    """-> (officer, why it did not work or '', what the converter said); games: [(name, folder)], the first that works is taken"""
    look, games, officer, stock, pc, out = job
    folder = os.path.join(out, 'outfits', '%02d' % officer, str(SLOTS[look]))
    said, part, why = io.StringIO(), folder + '.part', []
    for name, game in games:
        try:
            shutil.rmtree(part, ignore_errors=True)
            with contextlib.redirect_stdout(said):
                print('from ' + TITLES[name])
                if look == 'evolved' and officer == DIAO_CHAN:
                    if diao_chan(game, pc, part):
                        raise ValueError('the converter gave up')
                    if os.path.isdir(os.path.join(part, 'textures')):       # only the repainted costume has a large picture
                        shutil.copytree(os.path.join(part, 'textures'), os.path.join(out, 'textures'), dirs_exist_ok=True)
                    done = os.path.join(part, 'outfits', '%02d' % officer, str(SLOTS[look]))
                else:
                    if convert(look, name, game, officer, stock, part):
                        raise ValueError('the converter gave up')
                    if look == 'evolved':
                        write(os.path.join(part, 'aura.txt'), aura(officer))
                    done = part
            os.replace(done, folder)
            shutil.rmtree(part, ignore_errors=True)
            return officer, '', said.getvalue()
        except (Exception, SystemExit) as e:      # one costume that does not work must not cost the others
            why.append('%s: %s: %s' % (TITLES[name], type(e).__name__, e))
    return officer, '; '.join(why), said.getvalue()


def ready(folder):
    return all(os.path.isfile(os.path.join(folder, f)) for f in ('body.g1m', 'texture.g1t'))


def games_of(look, games, wanted):
    """{officer: [(name, folder)]}, the games that have his look, in the order they are tried"""
    out = {n: [] for n in wanted}
    for name in SOURCES[look]:
        folder = games.get(name)
        if not folder:
            continue
        if name == 'wo3u':
            have = set(wo3u.looks(folder, look, wanted))
        elif name == 'strikeforce':
            have = set(wanted) - {DIAO_CHAN}
        elif look in ('dw3', 'dw4', 'dw5'):
            game = dw8.Game(folder)
            have = {n for n in wanted if os.path.isfile(game.loose(int(costume(look, n)[4:])))}
        else:
            have = set(wanted)
        lost = [n for n in wanted if n not in have]
        if lost and not (name == 'strikeforce' and lost == [DIAO_CHAN]):
            print('%s: no %s look for %s' % (TITLES[name], look.upper() if look != 'evolved' else look,
                                             'any officer' if lost == wanted else ', '.join(NAMES[n] for n in lost)))
        for n in wanted:
            if n in have:
                out[n].append((name, folder))
    return out


def run(look, pc, out, games, wanted):
    stock = bodies(pc)
    if len(stock) != OFFICERS:
        raise SystemExit('the stock bodies of the officers are not in %s' % pc)
    if not any(games.get(g) for g in SOURCES[look]):
        raise SystemExit('this look needs %s' % ' or '.join(TITLES[g] for g in SOURCES[look]))
    title = look.upper() if look != 'evolved' else look
    wanted = [n for n in wanted if n not in NOT_THERE.get(look, ())]
    source = games_of(look, games, wanted)
    lost = [n for n in wanted if not source[n]]
    if lost == [DIAO_CHAN] and look == 'evolved':
        print('NOTE: Diao Chan has an evolved outfit only with Warriors Orochi 3 Ultimate')
    elif lost:
        who = 'any officer' if lost == wanted else ', '.join(NAMES[n] for n in lost)
        print('NOTE: there is no %s costume for %s in your %s%s' % (
            title, who, ' and '.join(TITLES[g] for g in SOURCES[look] if games.get(g)),
            '. In Dynasty Warriors 8 it is in a costume pack that is not installed' if look in ('dw3', 'dw4', 'dw5') and games.get('dw8') else ''))
    wanted = [n for n in wanted if source[n]]
    jobs, done, bad = [], 0, []
    for n in wanted:
        folder = os.path.join(out, 'outfits', '%02d' % n, str(SLOTS[look]))
        if ready(folder):
            done += 1
        else:
            os.makedirs(os.path.dirname(folder), exist_ok=True)
            jobs.append((look, source[n], n, stock[n], pc, out))
    workers = min(int(os.environ.get('DW6_JOBS') or 0) or max(1, (os.cpu_count() or 2) - 1), MOST_JOBS, len(jobs) or 1)
    print('@@ %d/%d' % (done, len(wanted)), flush=True)
    with ProcessPoolExecutor(workers) as pool:
        for f in as_completed([pool.submit(make, j) for j in jobs]):
            n, why, said = f.result()
            done += 1
            print('---- %s\n%s' % (NAMES[n], said.rstrip()))
            if why:
                bad.append(n)
                print('NOTE: the %s look of %s could not be made (%s)' % (title, NAMES[n], why))
            print('@@ %d/%d %s' % (done, len(wanted), NAMES[n]), flush=True)
    return 0 if len(bad) < len(wanted) else 1


def guest(name, stock, out, folder, looks=tuple(SLOTS)):
    """-> {look: files}; the looks of an added officer from Warriors Orochi 3 Ultimate, as paths under mods"""
    number, character = GUESTS[name]
    files = {}
    for look in looks:
        if 'wo3u' not in SOURCES[look] or not wo3u.looks(folder, look, [character]):
            continue
        try:
            made = from_wo3u(folder, look, character, stock)
        except (Exception, SystemExit) as e:      # one look less must not cost the officer
            print('NOTE: the %s look of this officer could not be made (%s: %s)' % (look, type(e).__name__, e))
            continue
        for file, data in made.items():
            files['guests/%s/outfits/%s/%s' % (name, look, file)] = data
        if look == 'evolved':                     # the DLL reads the colours of an added officer there
            files['outfits/%02d/%d/aura.txt' % (number, SLOTS[look])] = aura(number)
    for path, data in files.items() if out else ():
        write(os.path.join(out, *path.split('/')), data)
    return files


def main(a):
    sys.stdout.reconfigure(encoding='utf-8')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('look', choices=[*SLOTS, 'guest'])
    p.add_argument('paths', nargs='+')
    for g in TITLES:
        p.add_argument('--' + g)
    p.add_argument('--officers')
    o = p.parse_args(a)
    if len(o.paths) != (3 if o.look == 'guest' else 2):
        p.error('paths')
    if o.look == 'guest':
        os.makedirs(o.paths[2], exist_ok=True)
        if not o.wo3u:
            print('NOTE: no more outfits for this officer: they are in Warriors Orochi 3 Ultimate')
        else:
            guest(o.paths[0], o.paths[1], o.paths[2], o.wo3u)
        return 0
    wanted = [int(n) for n in o.officers.split(',')] if o.officers else list(range(OFFICERS))
    return run(o.look, *o.paths, {g: getattr(o, g) for g in TITLES}, wanted)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
