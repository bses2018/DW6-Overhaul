"""The HD textures made on the player's own graphics card: page "HD pack" of the launcher (tools/manager/mgr_hd.py runs this).

    python -I tools/upscale/hd_pack.py make  --groups stages,officers,... --out DIR     every texture that has no replacement yet
    python -I tools/upscale/hd_pack.py bench                                            twelve textures: how fast is this card?

Everything is worked on below DW6_ROOT, a folder that can be deleted afterwards. The textures come from the game in DW6_GAME and
from what is installed in DW6_MODS (only read). What is there already (<DW6_MODS>/textures/<key>.dds, <DIR>/<key>.dds) is not made
again, so a run that was stopped goes on where it was, and a second run only makes what a new officer or map brought.

A category is done in slices, and the pictures of a slice are deleted before the next: all of them together would take 15 GB more.
A finished texture comes into --out by renaming, so none is ever half-written. Lines for the caller:

    [hd] total <megapixels>                          what this run has to do
    [hd] at <megapixels> <category, in plain words>  so much of it is done
    [hd] made <n> of <m>, <k> stay as they are       the last line: k could not be made well (see run_checks in upscale.py)
    [hd] bench <seconds on the card> <seconds on the processor>

DW6TEX and DW6_ESRGAN say where the two programs are (upscale.py). Exit codes: 0 done, 1 something went wrong (the last line says
what), 4 the graphics card could not be used. Standard library only.
"""
import argparse
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import upscale as U  # noqa: E402

# what the player chooses from: (name in plain words, categories)
GROUPS = {
    'stages': ('Battlefields', ('stage_ground', 'stage_obj', 'stage_env', 'briefing', 'ui_minimap')),
    'officers': ('Officers, soldiers and weapons', ('officer', 'generic', 'crowd', 'mount_siege', 'weapon', 'item')),
    'menus': ('Menus, portraits and effects', ('ui_menu', 'ui_font', 'ui_portrait', 'ui_banner', 'effect')),
    'added': ('Added officers and outfits', ('added',)),
}
SLICE = 16.0            # megapixels of a slice: about 1 GB of pictures at four times the size
MODELS = 'realesrgan-x4plus', 'realesrgan-x4plus-anime'
LOST = re.compile(r'vk\w+ failed|failed -\d+|invalid gpu')          # Real-ESRGAN says so, writes black pictures and ends with 0
NO_CARD = 'the graphics card could not be used: it needs Vulkan, and the newest driver'


class NoCard(Exception):
    pass


def say(text):
    print('[hd] ' + text, flush=True)


def megapixels(r):
    pad = 2 * U.CATS[r['cat']]['pad']
    return (r['w'] + pad) * (r['h'] + pad) / 1e6


def quietly(f, args):
    """The commands of upscale.py talk to a developer; only what went wrong matters here."""
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        f(args)
    return text.getvalue()


def through_card(src, dst, model, tile=0, seen=None):
    """All pictures of a folder through Real-ESRGAN. True when every one came out; NoCard when it did not even begin."""
    names = [f for f in os.listdir(src) if f.endswith('.png')] if os.path.isdir(src) else []
    if not names:
        return True
    shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(dst)
    p = subprocess.Popen([U.ESRGAN, '-i', src, '-o', dst, '-n', model, '-s', '4', '-t', str(tile), '-f', 'png'], cwd=os.path.dirname(U.ESRGAN),
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, encoding='utf-8', errors='replace')
    if seen:
        def watch():
            while p.poll() is None:
                time.sleep(1)
                with contextlib.suppress(OSError):
                    seen(len(os.listdir(dst)) / len(names))
        threading.Thread(target=watch, daemon=True).start()
    bad = [ln.strip() for ln in p.stderr if LOST.search(ln)]
    code, there = p.wait(), len(os.listdir(dst))
    if bad or code:
        print('Real-ESRGAN: exit %d, %s' % (code, bad[0] if bad else 'no message'), flush=True)
    if not there or (code and there < len(names)):
        raise NoCard()
    return not bad and there == len(names)


def slices(recs):
    out, size = [[]], 0.0
    for r in recs:
        if out[-1] and size + megapixels(r) > SLICE:
            out.append([])
            size = 0.0
        out[-1].append(r)
        size += megapixels(r)
    return [s for s in out if s]


def make_slice(cat, recs, out, seen):
    """-> how many of them were made"""
    work, made = os.path.join(U.OUT, 'work', cat), os.path.join(U.OUT, 'out', 'textures')
    info, left = U.CATS[cat], {r['key'] for r in recs}
    for tile in (0, 256):           # a second try in small tiles, for a card with little memory
        U.ONLY = left
        shutil.rmtree(work, ignore_errors=True)
        quietly(U.cmd_export, ['--cat', cat])
        whole = through_card(os.path.join(work, 'in'), os.path.join(work, 'up'), info['model'], tile, seen)
        if info['alpha'] == 'model':
            whole = through_card(os.path.join(work, 'in_alpha'), os.path.join(work, 'up_alpha'), MODELS[1], tile) and whole
        quietly(U.cmd_import, ['--cat', cat])               # deletes what does not look like its original
        for f in os.listdir(made):
            if f.endswith('.dds'):
                os.replace(os.path.join(made, f), os.path.join(out, f))
                left.discard(f[:-4])
        keep_aliases(os.path.join(made, 'aliases.txt'), os.path.join(out, 'made', 'aliases.txt'))       # each time: it may be stopped
        if not left:
            break
    shutil.rmtree(work, ignore_errors=True)
    if len(left) == len(recs) and len(recs) > 3:            # not one: that is no fault of the pictures
        raise RuntimeError('not one of %d pictures came out well (%s)' % (len(recs), cat))
    if left:
        print('stay as they are: ' + ' '.join(sorted(left)), flush=True)
    return len(recs) - len(left)


def prepare():
    """The game's archive unpacked, and the list of all textures."""
    tools = os.path.dirname(HERE)
    lists = os.path.join(U.ROOT, 'extracted', 'lists')
    os.makedirs(lists, exist_ok=True)
    made = os.path.join(U.OUT, 'out', 'textures')
    shutil.rmtree(made, ignore_errors=True)
    os.makedirs(made)
    done = os.path.join(U.STOCK, '.complete')
    if not os.path.exists(done):
        archive = [sys.executable, '-I', '-B', '-X', 'utf8', os.path.join(tools, 'linkdata', 'linkdata.py')]
        for args in (['list', '--pc', os.environ['DW6_GAME'], '--csv', U.PC_CSV], ['extract', '--pc', os.environ['DW6_GAME'], '-o', U.STOCK]):
            subprocess.run(archive + args, check=True, stdout=subprocess.DEVNULL)
        open(done, 'w').close()
    quietly(U.cmd_inventory, [])
    return U.load_manifest()


def make(groups, out):
    os.makedirs(out, exist_ok=True)
    recs = prepare()
    cats = [c for g in groups for c in GROUPS[g][1]]
    if 'effect' in cats:
        quietly(U.cmd_effects, [])
    have = {f.lower() for d in (out, os.path.join(U.PORT, 'textures')) if os.path.isdir(d) for f in os.listdir(d)}
    work = [(c, GROUPS[g][0], [r for r in U.pick(recs, [c], 0) if U.policy(r) != 'skip' and r['key'].lower() + '.dds' not in have])
            for g in groups for c in GROUPS[g][1]]
    count, total = sum(len(w) for _c, _n, w in work), sum(megapixels(r) for _c, _n, w in work for r in w)
    say('total %.2f' % total)
    done, made = 0.0, 0
    for cat, name, todo in work:
        for part in slices(todo):
            size = sum(map(megapixels, part))
            say('at %.2f %s' % (done, name))
            made += make_slice(cat, part, out, lambda x, done=done, size=size: say('at %.2f %s' % (done + 0.6 * x * size, name)))
            done += size
    with open(os.path.join(U.OUT, 'keys.txt'), 'w', encoding='ascii') as f:        # every texture there is: what was made for others is of no use
        f.writelines(sorted({r['key'].lower() + '\n' for r in recs}))
    say('made %d of %d, %d stay as they are' % (made, count, count - made))
    return 0


def keep_aliases(new, path):
    """A list of its own, so that the one of a texture pack stays as it is: the overhaul reads every aliases.txt below mods/textures."""
    lines = {}
    if not os.path.exists(new):
        return
    for p in (os.path.join(U.PORT, 'textures', 'made', 'aliases.txt'), path, new):
        if os.path.exists(p):
            with open(p, encoding='ascii') as f:
                lines.update(ln.rstrip('\n').split('\t') for ln in f if '\t' in ln)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='ascii', newline='\n') as f:
        f.writelines('%s\t%s\n' % x for x in sorted(lines.items()))


def bench():
    """The same twelve textures on every PC, there and back, so that the times can be compared (GROUPS in mgr_hd.py)."""
    recs = prepare()
    # enough of them that starting the program does not count for much
    picked = [r['key'] for r in U.pick(recs, ['stage_obj'], 0) if (r['w'], r['h'], r['source']) == (512, 512, 'stock') and U.policy(r) == 'model']
    U.ONLY = set(picked[:12])
    work = os.path.join(U.OUT, 'work', 'stage_obj')
    shutil.rmtree(work, ignore_errors=True)
    a = time.perf_counter()
    quietly(U.cmd_export, ['--cat', 'stage_obj'])
    b = time.perf_counter()
    if not through_card(os.path.join(work, 'in'), os.path.join(work, 'up'), MODELS[0]):
        raise NoCard()
    c = time.perf_counter()
    quietly(U.cmd_import, ['--cat', 'stage_obj'])
    d = time.perf_counter()
    shutil.rmtree(work, ignore_errors=True)
    say('bench %.2f %.2f' % (c - b, b - a + d - c))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('make', 'bench'))
    ap.add_argument('--groups', default=','.join(GROUPS))
    ap.add_argument('--out')
    a = ap.parse_args()
    groups = [g for g in GROUPS if g in a.groups.split(',')]
    try:
        return bench() if a.command == 'bench' else make(groups, os.path.abspath(a.out or os.path.join(U.OUT, 'done')))
    except NoCard:
        print(NO_CARD)
        return 4
    except (OSError, RuntimeError, SystemExit, subprocess.CalledProcessError) as ex:
        print('%s: %s' % (type(ex).__name__, ex))
        return 1


if __name__ == '__main__':
    sys.exit(main())
