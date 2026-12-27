"""DW6 Overhaul manager: everything that installs and removes. The window for it is the launcher (launcher/, docs/launcher.md).

    python -I tools/manager/dw6manager.py <command> [options]

    check      check the inputs and list the components (what can be installed, what is missing)
    plan       the build steps the chosen components run (tools/build_all.py --plan); changes nothing
    install    build into the staging folder, then copy into the game (backup + uninstall record)
    uninstall  remove all, or --components ..., of what the manager installed, and restore the originals; a full
               uninstall also deletes the work and staging folders (--keep-work keeps them)
    mods       the added officers and other mods on top of the installed overhaul: --mods chooses which are on, e.g. Meng Huo;
               without it the list is shown. The components are not touched
    portraits  the pictures of the installed added officers (loading screen, after a battle, beside messages, select screen) in high
               resolution for a 4K screen. Runs Real-ESRGAN on your own graphics card, a few seconds each. "hd" does it too, and
               so do "mods" and "install" once "hd" has downloaded Real-ESRGAN
    hd         HD textures made on your own graphics card with Real-ESRGAN, from your own game: every texture that has none yet.
               --groups stages,officers,menus,added chooses (default: all). Downloads Real-ESRGAN first (45 MB, from its makers).
               Can be stopped with Ctrl+C: what is finished stays, and the next run goes on from there
    status     what the manager has installed in this game folder
    games      the launcher's question: which of the player's games are there? Reads the remembered paths from
               --settings, looks for the others (Steam, installed programs, next to the game) and checks all. JSON lines
    --version  the overhaul's version

Options:
    --game DIR          the PC game folder (DW6_WIN.exe)                    (required)
    --ps2-iso PATH      the PS2 disc (SLUS-21774), image or extracted folder; unlocks the PS2 components (also --ps2)
    --x360-iso PATH     the Xbox 360 disc, image or extracted folder (default.xex, movie\\); HD movies (also --x360)
    --jp DIR            the Japanese PC release folder (Japanese voices)
    --jp-ps2 PATH       the Japanese PS2 disc (Shin Sangoku Musou 5 Special, either disc), image or folder with its
                        LINKVOI.IDX/.BIN (and LINKSE.IDX/.BIN for the battle shouts): Japanese voices without
                        --jp (every line converted from the disc), or with --jp the PS2-only lines in Japanese
    --pack PATH         a texture pack: an archive, a folder of part archives, or an unpacked part
    --empires-iso PATH  the PS3 disc of Dynasty Warriors 6: Empires (European disc BLES-00540), decrypted image or
                        folder: for the mods (also --empires)
    --dw8 DIR           the folder of Dynasty Warriors 8: Xtreme Legends Complete Edition (Steam): outfits, movesets, Jiang Wei, Da Qiao
    --wo3u DIR          the folder of Warriors Orochi 3 Ultimate Definitive Edition (Steam): Orochi, Orochi X, Sun Wukong, and pictures of Jiang Wei
                        and Da Qiao
    --woz DIR           the folder of Musou Orochi Z: Jiang Wei's moves, Da Qiao's fans, attack effects and a few Japanese lines
    --wo2 PATH          the Xbox 360 disc of Warriors Orochi 2: English voices of its officers
    --strikeforce PATH  the PS3 disc of Dynasty Warriors: Strikeforce: the evolved outfits
    --mods a,b          mods, install: the mods that are on afterwards ("mods" without --mods lists them: added
                        officers, moveset sets, effects, horses), or none. Switching one on again needs no other game. Default: they stay as they are
    --mod-options a,b   mods, install: the options that are on afterwards (menghuo_unlock_in_battle),
                        or none. Default: they stay as they are
    --ffmpeg EXE        another ffmpeg.exe (default: the release's bin\\ffmpeg.exe; in a checkout PATH,
                        external\\ffmpeg\\bin, msys64)
    --components a,b    the components to install / uninstall (default for install: every default component
                        whose inputs are given); see "check" for the ids
    --work DIR          build work folder   (default <game>\\dw6overhaul_install\\work; 10+ GB with the PS2 parts)
    --staging DIR       built mods folder   (default <game>\\dw6overhaul_install\\staging\\mods)
    --keep-work         uninstall: keep the work and staging folders (for a later re-install)
    --bin-dir DIR       folder with dinput8.dll and the add-on (default: the release's bin\\, else build\\)
    --partial           copy what was built even when some build steps failed
    --force-replace     let CPU builds replace existing hi-res ('gpu'-class) files
    --skip-build        install what is already in the staging folder, without running the build
    --again             install: make every chosen component again, also those that are installed already
    --json              check, status, install, remove: for the launcher, one JSON object per line instead of text
                        (mgr_json.py, mgr_jobs.py)
    --settings FILE     with --json, and games: the launcher's settings file, for the paths of the games
    --near DIR          games: look in this folder too; may be given more than once

Standard library only.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mgr_components as C   # noqa: E402
import mgr_hd                # noqa: E402
import mgr_install as M      # noqa: E402
import mgr_mods              # noqa: E402
from version import VERSION  # noqa: E402

COMMANDS = ('check', 'plan', 'install', 'uninstall', 'mods', 'portraits', 'hd', 'status')
JSON_ONLY = ('games',)      # commands without a text form; mgr_json.py answers them


def options(a):
    comps = [x for x in a.components.split(',') if x] if a.components else None
    if comps:
        bad = [x for x in comps if x not in C.BY_ID]
        if bad:
            raise SystemExit('unknown component(s): %s (known: %s)' % (', '.join(bad), ', '.join(C.BY_ID)))
    mods, keys = chosen(a.mods, mgr_mods.BY_ID, 'mod'), chosen(a.mod_options, mgr_mods.OPTIONS, 'mod option')
    return M.Options(empires=a.empires_iso, mods=mods,
                     mod_options=None if keys is None else {k: k in keys for k in mgr_mods.OPTIONS}, game=a.game, ps2=a.ps2_iso, x360=a.x360_iso, jp=a.jp, pack=a.pack, ffmpeg=a.ffmpeg,
                     work=a.work, staging=a.staging, bin_dir=a.bin_dir, components=comps, partial=a.partial,
                     force_replace=a.force_replace, skip_build=a.skip_build, keep_work=a.keep_work, jp_ps2=a.jp_ps2, again=a.again,
                     **{g: getattr(a, g) for g in M.OTHER_GAMES})


def chosen(text, known, what):
    """A comma list from the command line; None when it was not given, [] for "none"."""
    if text is None:
        return None
    ids = [x for x in text.split(',') if x and x != 'none']
    bad = [x for x in ids if x not in known]
    if bad:
        raise SystemExit('unknown %s: %s (known: %s)' % (what, ', '.join(bad), ', '.join(known)))
    return ids


def mod_table(m, inp):
    if not inp.pc.ok:
        return []
    mods, out = mgr_mods.Mods(m), []
    for mod in mgr_mods.MODS:
        on = mod.id in mods.on()
        why = None if on else mods.why_not(mod, inp.checks)
        out.append('  [%s] %-14s %-48s %s' % ('x' if on else ' ', mod.id, mod.title, '(%s)' % why if why else ''))
        for key, title, _desc in mod.options:
            out.append('        [%s] %-26s %s' % ('x' if mods.option(key) else ' ', key, title))
    return out


def component_table(sel, bad, have):
    out = []
    for c in C.COMPONENTS:
        miss = C.missing_needs(c, have)
        if c.id == 'textures_gpu':          # the command "hd"
            continue
        mark = 'x' if c.id in sel and c.id not in bad else ' '
        why = bad.get(c.id) or (('needs ' + ', '.join(C.NEED_TEXT.get(n, n) for n in miss)) if miss else '')
        out.append('  [%s] %-14s %-48s %s' % (mark, c.id, c.title, ('(' + why + ')') if why else ''))
    return out


def main(argv=None):
    if sys.stdout is not None:          # None under pythonw.exe
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['--version']:
        print('DW6 Overhaul %s' % VERSION)
        return 0
    if argv and (argv[0] in JSON_ONLY or '--json' in argv):
        import mgr_json
        return mgr_json.main(argv)
    argv = argv or ['--help']
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=COMMANDS)
    ap.add_argument('--game', required=True)
    ap.add_argument('--ps2-iso', '--ps2', dest='ps2_iso')
    ap.add_argument('--x360-iso', '--x360', dest='x360_iso')
    ap.add_argument('--jp')
    ap.add_argument('--jp-ps2', dest='jp_ps2')
    ap.add_argument('--pack')
    ap.add_argument('--empires-iso', '--empires', dest='empires_iso')
    for g in M.OTHER_GAMES:
        ap.add_argument('--' + g)
    ap.add_argument('--again', action='store_true')
    ap.add_argument('--mods')
    ap.add_argument('--mod-options')
    ap.add_argument('--ffmpeg')
    ap.add_argument('--components')
    ap.add_argument('--groups')
    ap.add_argument('--work')
    ap.add_argument('--staging')
    ap.add_argument('--bin-dir')
    ap.add_argument('--partial', action='store_true')
    ap.add_argument('--force-replace', action='store_true')
    ap.add_argument('--skip-build', action='store_true')
    ap.add_argument('--keep-work', action='store_true')
    a = ap.parse_args(argv)
    o = options(a)
    m = M.Manager(o, log=lambda s: print(s, flush=True))
    if a.command == 'status':
        for line in m.status():
            print(line)
        return 0
    if a.command == 'uninstall':
        return m.uninstall(o.components)
    if a.command == 'hd':
        return mgr_hd.make(m, mgr_hd.chosen(a.groups))
    if a.command == 'portraits':
        return mgr_mods.Mods(m).sharpen()
    if a.command == 'mods':
        if o.mods is not None or o.mod_options:
            return m.apply_mods()
        inp = m.inputs()
        for line in (inp.pc.lines() if not inp.pc.ok else []) + (inp.empires.lines() if inp.empires else []):
            print(line)
        print('mods (x = on):')
        for line in mod_table(m, inp):
            print(line)
        return 0 if inp.pc.ok else 1
    sel, bad, inp = m.selection()
    if a.command == 'check':
        print('DW6 Overhaul %s' % VERSION)
        for line in inp.lines():
            print(line)
        print('components (x = would be installed):')
        for line in component_table(sel, bad, inp.have()):
            print(line)
        print('mods (x = on; command "mods"):')
        for line in mod_table(m, inp):
            print(line)
        print('build_all components: %s' % (','.join(C.build_components([s for s in sel if s not in bad], inp.have())) or '-'))
        for n in getattr(m, 'jp_notes', []):
            print('note: ' + n)
        return 0 if inp.pc.ok and not bad else 1
    if a.command == 'plan':
        for line in component_table(sel, bad, inp.have()):
            print(line)
        ok = [s for s in sel if s not in bad]
        if not C.build_components(ok, inp.have()):
            print('nothing to build: the chosen components are copied only')
            return 0
        return m.run_build(ok, plan=True)
    return m.install()


if __name__ == '__main__':
    sys.exit(main())
