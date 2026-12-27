"""Install (or remove) the PS2-only maps 24-28 and their scenarios under DW6 PC\\mods\\ps2\\.

    python -I install_new_maps.py            plan only: what would be copied, sizes, missing files
    python -I install_new_maps.py --install  copy (refuses while DW6_WIN.exe runs)
    add --gimmicks to also install common\\gimmickpac-NN.bin for every new map, or --gimmicks=26 (a comma
    list of PC map numbers) for only those maps. Left out by default: only S26-Act.bin (Tong Gate, flood
    0x43 + floodgate 0x40, ps2_maps.md 16-17) and S27-Act.bin (Ru Xu Kou's ships and rockslide, 72xx
    show / hide 0x48, ps2_maps.md 21; built with stage_layout.py 26 and stage_logic.py build 26) have
    entries; the other maps' Act files are empty, so their live records would reference nothing. Without
    the file the DLL fills the records with 0xFF ("no gimmicks"), so action 570 does nothing. Tong Gate
    needs --gimmicks=26, Ru Xu Kou --gimmicks=27 (both: --gimmicks=26,27).
    python -I install_new_maps.py --remove   delete exactly the files this tool installs

Paths follow the naming table in docs/re/map_extension.md (src/game/ps2maps.cpp kFam): the PC
archive path with the PC map number under mods\\ps2\\. The engine side is active only with
[Content] ps2_maps=2 (and ps2_content=3 for the scenarios); a map whose required files are not
all present stays hidden. Sources: extracted/port/stage_maps/ps2_KK (PS2 map k = PC map k + 1)
and extracted/port/scenario/ps2_NN_as_pcMM.bin (ps2_to_pc.py --new-maps).
"""
import sys as _sys
_sys.dont_write_bytecode = True
import os
import shutil
import subprocess
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
GAME = os.environ.get('DW6_GAME') or os.path.join(ROOT, 'DW6 PC')
DEST = os.path.join(os.environ.get('DW6_MODS') or os.path.join(GAME, 'mods'), 'ps2')
MAPS = os.path.join(ROOT, 'extracted', 'port', 'stage_maps')
SCN = os.path.join(ROOT, 'extracted', 'port', 'scenario')

# (virtual path pattern under mods\ps2, required) - keep in step with ps2maps.cpp kFam.
FAMILIES = [
    ('ui/minimap/mm%02d.lzp', True),
    ('area/area%02d.bin', True),
    ('algo/alg%02d.bin', True),
    ('stage/obj/S%02d-ModelH.bin', True),
    ('stage/obj/S%02d-ModelM.bin', True),
    ('stage/obj/S%02d-ModelL.bin', True),
    ('stage/obj/S%02d-ModelC.bin', True),
    ('stage/obj/S%02d-ModelR.bin', True),
    ('stage/obj/S%02d-Model.g1t', True),
    # stageNN.g1t / stageNNlow.g1t: ground_paint.py's painted pair (indexed by the new SDF); without them
    # ps2maps.cpp serves the donor's own entries, which only match an SDF built against the donor's blend maps.
    ('stage/ground/stage%02d.g1t', False),
    ('stage/ground/stage%02dlow.g1t', False),
    # mountains on the horizon (tools/stage/horizon.py): both files or none
    ('stage/ground/stage%02dfar.sdf', False),
    ('stage/ground/stage%02dfar.g1t', False),
    ('stage/obj/S%02d-Opl2.bin', True),
    ('stage/obj/S%02d-Opl2w.bin', False),
    ('stage/obj/S%02d-Coll.bin', True),
    ('stage/ground/stage%02d.sdf', True),
    ('stage/cell/stage%02d-NoEnter.celbin', True),
    ('stage/cell/stage%02d-SoukaArea.celbin', True),
    ('stage/cell/S%02d-BurnedCell.bin', True),
    ('stage/cell/S%02d-SlopeCell.bin', True),
    ('stage/cell/S%02d-step.bin', True),
    # Tong Gate's flooded state (ps2_maps.md §16; stage_cells.py / stage_water.py). Not in kFam yet: read only once
    # the DLL has X-FLOODCELL / X-FLOODINIT / X-FLOODRISE; installed, they change nothing before that.
    ('stage/cell/S%02d_2-BurnedCell.bin', False),
    ('stage/cell/S%02d_2-SlopeCell.bin', False),
    ('stage/cell/S%02d-step2.bin', False),
    ('stage/obj/S%02d-FloodRise.bin', False),
    ('stage/action/S%02d-Act.bin', True),
    ('action/location/WinCamera%02d.bin', True),
    # briefing set (ps2maps.cpp kBrief, all five or none; built by tools/stage/briefing.py)
    ('stage/briefing/S%02d-BriefingBase.bin', False),
    ('stage/briefing/S%02d-BriefingGround.bin', False),
    ('stage/briefing/S%02d-BriefingBase.g1t', False),
    ('stage/briefing/S%02d-BriefingGround.g1t', False),
    ('stage/briefing/S%02d-HeightMap.bin', False),
]
NEW_SCENARIOS = {50: 51, 52: 53, 53: 54, 56: 57, 57: 58, 58: 59}  # PS2 id -> PC id (on new maps)


def plan(gimmicks=False):
    """gimmicks: False, True (every map) or a set of PC map numbers."""
    items, missing = [], []
    for k in range(23, 28):
        nn = k + 1
        src_dir = os.path.join(MAPS, 'ps2_%02d' % k)
        for pat, req in FAMILIES:
            rel = pat % nn
            src = os.path.join(src_dir, os.path.basename(rel))
            if os.path.exists(src):
                items.append((src, rel))
            elif req:
                missing.append(rel)
        src = os.path.join(src_dir, 'gimmickpac-%02d.bin' % nn)
        if (gimmicks is True or gimmicks and nn in gimmicks) and os.path.exists(src):
            items.append((src, 'common/gimmickpac-%02d.bin' % nn))
    for p, s in NEW_SCENARIOS.items():
        src = os.path.join(SCN, 'ps2_%02d_as_pc%02d.bin' % (p, s))
        rel = 'scenario/%02dsn_e.bin' % s
        (items.append((src, rel)) if os.path.exists(src) else missing.append(rel))
    return items, missing


def game_running():
    out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq DW6_WIN.exe'], capture_output=True, text=True).stdout
    return 'DW6_WIN.exe' in out


def gimmick_arg(argv):
    g = False
    for a in argv:
        if a == '--gimmicks':
            g = True
        elif a.startswith('--gimmicks='):
            want = {int(x) for x in a.split('=', 1)[1].split(',') if x.strip()}
            bad = sorted(want - set(range(24, 29)))
            if bad:
                raise SystemExit('--gimmicks: not a new map (24-28): %s' % bad)
            g = want if g is not True else True
    return g


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ''
    items, missing = plan(True if mode == '--remove' else gimmick_arg(sys.argv[1:]))
    total = sum(os.path.getsize(s) for s, _ in items)
    print('%d files, %.1f MB; required but missing: %s' % (len(items), total / 2 ** 20, missing or 'none'))
    if mode not in ('--install', '--remove'):
        for s, r in items:
            print('  %-44s <- %s' % (r, os.path.relpath(s, ROOT)))
        return 0
    if game_running():
        print('DW6_WIN.exe is running - nothing done')
        return 1
    if mode == '--remove':
        n = 0
        for _, r in items:
            d = os.path.join(DEST, r)
            if os.path.exists(d):
                os.remove(d)
                n += 1
        print('removed %d files' % n)
        return 0
    if missing:
        print('refusing: required files missing')
        return 1
    for s, r in items:
        d = os.path.join(DEST, r)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
    bad = [r for s, r in items if open(s, 'rb').read() != open(os.path.join(DEST, r), 'rb').read()]
    print('installed %d files, verify: %s' % (len(items), 'OK' if not bad else 'MISMATCH %s' % bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
