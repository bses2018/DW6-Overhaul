"""The manager for programs: one JSON object per line on standard output (docs/launcher.md, "The command line").

    python -I -B -X utf8 tools/manager/dw6manager.py games  [--settings FILE] [--near DIR ...] [--quick]
    python -I -B -X utf8 tools/manager/dw6manager.py status --json --game DIR
    python -I -B -X utf8 tools/manager/dw6manager.py check  --json --settings FILE
    python -I -B -X utf8 tools/manager/dw6manager.py hd     --json --settings FILE --groups a,b | --bench ...      see mgr_hd.py
    python -I -B -X utf8 tools/manager/dw6manager.py install | remove | adopt | putback --json ...      see mgr_jobs.py

The paths of the games come from the settings file; --game and the other options go before it. Every line has "event". The first is {"event": "hello", "protocol": 1, "version": ...}, the last {"event": "end", "ok": ...};
without an "end" line the command died. Errors are {"event": "error", "text": ...}. Text for the player is in "title" and
"notes". Standard library only.
"""
import argparse
import json
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mgr_adopt             # noqa: E402
import mgr_components as C   # noqa: E402
import mgr_games as G        # noqa: E402
import mgr_hd                # noqa: E402
import mgr_install as M      # noqa: E402
import mgr_jobs              # noqa: E402
import mgr_mods              # noqa: E402
from version import VERSION  # noqa: E402

PROTOCOL = 1
CATALOGUE = os.path.join(HERE, 'catalogue.json')
# name in the settings file, for the games whose field has another name there
FIELD = {'pc': 'game'}


_out = threading.Lock()


def say(event, **values):
    with _out:
        print(json.dumps({'event': event, **values}, ensure_ascii=False), flush=True)


def settings(path):
    try:
        with open(path, encoding='utf-8-sig') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def games(a):
    """One "game" line for every game of the catalogue, checked as it comes."""
    with open(CATALOGUE, encoding='utf-8') as f:
        ids = [g['id'] for g in json.load(f)['games']]
    saved = settings(a.settings or M.SETTINGS)
    paths = {g: str(saved.get(FIELD.get(g, g)) or '') for g in ids}
    source = {g: 'saved' for g in ids if paths[g]}
    lost = {g for g in ids if paths[g] and not os.path.exists(paths[g])}
    if not a.quick:
        near = list(a.near or [])
        near += [os.path.dirname(os.path.abspath(p)) for g, p in paths.items() if p and g not in lost]
        near += [M.REPO, os.path.dirname(M.REPO)]
        for _ in range(2):      # again when the PC game was found: the discs often lie next to it
            new = G.find({g for g in ids if not paths[g] or g in lost and source[g] == 'saved'}, near)
            for g, p in new.items():
                paths[g], source[g] = p, 'found'
            if 'pc' not in new:
                break
            near.append(os.path.dirname(new['pc']))
    for g in ids:
        if not paths[g]:
            say('game', id=g, path='', source='', ok=False, title='', notes=[])
            continue
        c = G.check(g, paths[g])
        say('game', id=g, path=paths[g], source=source[g], ok=c.ok, notes=c.details + c.warnings,
            title='no longer there' if g in lost and source[g] == 'saved' else c.title)
    return 0


def paths_of(a):
    """{name of the option: path}: the command line first, then the settings file, which calls the PC game "game"."""
    saved = settings(a.settings)
    return {k: getattr(a, k) or str(saved.get(k) or '') for k in PATHS}


def status(a, paths):
    """What the manager's own record says about the game folder: who installed what, and what a newer version makes differently."""
    st = M.State(paths['game'])
    here = os.path.exists(st.path)
    copies = mgr_adopt.kept(paths['game']) or {}
    say('record', there=here, updated=st.d.get('updated', ''), foreign=mgr_adopt.by_hand(paths['game']), own=bool(st.d.get('own')),
        copies=len(copies.get('files', ())), copies_when=copies.get('when', ''), copies_bytes=copies.get('bytes', 0))
    if here:
        m = M.Manager(mgr_jobs.options(paths, a), log=lambda s: None)
        mods, old = mgr_mods.Mods(m), mgr_jobs.outdated(m)
        size = {}
        for ent in st.d['files'].values():
            n, s = size.get(ent['component'], (0, 0))
            size[ent['component']] = n + 1, s + ent.get('size', 0)
        for c in C.COMPONENTS:
            if c.id in st.d['components'] or c.id in size:
                n, s = size.get(c.id, (0, 0))
                say('part', id=c.id, files=n, bytes=s, installed=st.d['components'].get(c.id, {}).get('installed', ''),
                    whole=c.id in st.d['components'], old=c.id in old)
        for i in mods.on():
            files = [e for e in mods.st.d['mod_files'].values() if e['mod'] == i]
            say('part', id=i, files=len(files), bytes=sum(e['size'] for e in files), installed=str(mods.st.d['mods'].get(i, '')),
                whole=mods.st.d.get('mods_busy') is None, old=i in old)
        for i in (st.d.get('own') or {}).get('mods', ()):
            n, s = size.get(mgr_adopt.OWN + i, (0, 0))
            say('part', id=i, files=n, bytes=s, installed=st.d.get('taken_over', ''), whole=True, old=True)
    return 0


def check(a, paths):
    """Every part: can it be installed with the given games? And how much room is there."""
    comps = [c.id for c in C.COMPONENTS if c.id != 'textures_gpu']         # a page and a command of its own
    m = M.Manager(mgr_jobs.options(paths, a, components=comps), log=lambda s: None)
    _sel, bad, inp = m.selection()
    for cid in comps:
        say('component', id=cid, ok=cid not in bad, why=bad.get(cid, ''))
    if inp.pc.ok:
        mods, coming = mgr_mods.Mods(m), [c for c in comps if c not in bad]
        for mod in mgr_mods.MODS:
            why = None if mod.id in mods.on() else mods.why_not(mod, inp.checks, coming)
            coming += [] if why else [mod.id]
            say('component', id=mod.id, ok=not why, why=why or '')
        import shutil
        say('room', free=shutil.disk_usage(paths['game']).free)
    return 0


JOBS = {'install': mgr_jobs.install, 'remove': mgr_jobs.remove, 'adopt': mgr_jobs.adopt, 'putback': mgr_jobs.putback, 'hd': mgr_hd.job}
PATHS = ('game', 'ps2', 'x360', 'jp', 'jp_ps2', 'pack', 'empires') + M.OTHER_GAMES


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('games', 'status', 'check', *JOBS))
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--settings')
    ap.add_argument('--near', action='append')
    ap.add_argument('--quick', action='store_true')     # only the remembered paths
    for name in ('ffmpeg', 'bin-dir', 'parts', 'groups') + PATHS:
        ap.add_argument('--' + name.replace('_', '-'))
    for name in ('--update', '--all', '--control', '--look', '--drop', '--bench'):
        ap.add_argument(name, action='store_true')
    say('hello', protocol=PROTOCOL, version=VERSION)
    code = 1
    try:
        a = ap.parse_args(argv)
        if a.command == 'games':
            code = games(a)
        else:
            paths = paths_of(a)
            if not paths['game']:
                raise ValueError('the game folder is not chosen')
            code = JOBS[a.command](a, paths, say) if a.command in JOBS else {'status': status, 'check': check}[a.command](a, paths)
    except SystemExit:
        say('error', text='the command line was not understood')
    except Exception as ex:     # noqa: BLE001 - the program that reads this has to hear about it
        import traceback
        for line in traceback.format_exc().splitlines():
            say('log', text=line)
        say('error', text=str(ex) if isinstance(ex, (ValueError, RuntimeError)) else '%s: %s' % (type(ex).__name__, ex))
    say('end', ok=code == 0, cancelled=code == 3, code=code)
    return code
