"""DW6 Overhaul manager: pick your game files, tick components, install / uninstall.

    python -I tools/manager/dw6manager.py                    the window (tkinter)
    python -I tools/manager/dw6manager.py <command> [options] the same without a window:

    check      check the inputs and list the components (what can be installed, what is missing)
    plan       the build steps the chosen components run (tools/build_all.py --plan); changes nothing
    install    build into the staging folder, then copy into the game (backup + uninstall record)
    uninstall  remove all, or --components ..., of what the manager installed, and restore the originals; a full
               uninstall also deletes the work and staging folders (--keep-work keeps them)
    status     what the manager has installed in this game folder
    --version  the overhaul's version

Options:
    --game DIR          the PC game folder (DW6_WIN.exe)                    (required)
    --ps2-iso PATH      the PS2 disc (SLUS-21774), image or extracted folder; unlocks the PS2 components (also --ps2)
    --x360-iso PATH     the Xbox 360 disc, image or extracted folder (default.xex, movie\\); HD movies (also --x360)
    --jp DIR            the Japanese PC release folder (Japanese voices)
    --pack PATH         a texture pack: an archive, a folder of part archives, or an unpacked part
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

Standard library only.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mgr_components as C   # noqa: E402
import mgr_install as M      # noqa: E402
from version import VERSION  # noqa: E402

COMMANDS = ('check', 'plan', 'install', 'uninstall', 'status')


def options(a):
    comps = [x for x in a.components.split(',') if x] if a.components else None
    if comps:
        bad = [x for x in comps if x not in C.BY_ID]
        if bad:
            raise SystemExit('unknown component(s): %s (known: %s)' % (', '.join(bad), ', '.join(C.BY_ID)))
    return M.Options(game=a.game, ps2=a.ps2_iso, x360=a.x360_iso, jp=a.jp, pack=a.pack, ffmpeg=a.ffmpeg,
                     work=a.work, staging=a.staging, bin_dir=a.bin_dir, components=comps, partial=a.partial,
                     force_replace=a.force_replace, skip_build=a.skip_build, keep_work=a.keep_work)


def component_table(sel, bad, have):
    out = []
    for c in C.COMPONENTS:
        miss = C.missing_needs(c, have)
        mark = 'x' if c.id in sel and c.id not in bad else ' '
        why = bad.get(c.id) or (('needs ' + ', '.join(C.NEED_TEXT.get(n, n) for n in miss)) if miss else '')
        out.append('  [%s] %-14s %-48s %s' % (mark, c.id, c.title, ('(' + why + ')') if why else ''))
    return out


def error_log_path():
    """manager-error.log: in <game>\\dw6overhaul_install\\ of the game folder the window last used, else next to the
    manager (the release folder)."""
    try:
        import json
        with open(M.SETTINGS, encoding='utf-8') as f:
            game = json.load(f).get('game')
    except (OSError, ValueError, AttributeError):
        game = None
    if game and os.path.isfile(os.path.join(game, 'DW6_WIN.exe')):
        return os.path.join(game, M.STATE_DIR, 'manager-error.log')
    return os.path.join(M.REPO, 'manager-error.log')


def gui_failed(text):
    """Under pythonw.exe there is no console, so a window that cannot open would fail silently: keep the
    traceback in manager-error.log (error_log_path) and show it in a message box."""
    log = error_log_path()
    try:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, 'w', encoding='utf-8') as f:
            f.write(text)
    except OSError:
        log = None
    msg = 'The DW6 Overhaul manager could not open its window.\n\n%s\n%s' % (
        text.strip().splitlines()[-1], ('Details: ' + log) if log else '')
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, msg, 'DW6 Overhaul Manager', 0x10)
    except (ImportError, AttributeError, OSError):
        pass


def gui(argv):
    if sys.stdout is not None:
        import mgr_gui
        return mgr_gui.main(argv)
    try:
        import mgr_gui
        if mgr_gui.tk is None:
            raise ImportError('this Python has no tkinter (the release ships it in python\\Lib\\tkinter)')
        return mgr_gui.main(argv)
    except Exception:       # noqa: BLE001 - anything that stops the window from opening
        import traceback
        gui_failed(traceback.format_exc())
        return 1


def main(argv=None):
    if sys.stdout is not None:          # None under pythonw.exe (the window)
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['--version']:
        print('DW6 Overhaul %s' % VERSION)
        return 0
    if not argv or argv[0] not in COMMANDS + ('-h', '--help'):
        return gui(argv)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=COMMANDS)
    ap.add_argument('--game', required=True)
    ap.add_argument('--ps2-iso', '--ps2', dest='ps2_iso')
    ap.add_argument('--x360-iso', '--x360', dest='x360_iso')
    ap.add_argument('--jp')
    ap.add_argument('--pack')
    ap.add_argument('--ffmpeg')
    ap.add_argument('--components')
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
    sel, bad, inp = m.selection()
    if a.command == 'check':
        print('DW6 Overhaul %s' % VERSION)
        for line in inp.lines():
            print(line)
        print('components (x = would be installed):')
        for line in component_table(sel, bad, inp.have()):
            print(line)
        print('build_all components: %s' % (','.join(C.build_components([s for s in sel if s not in bad])) or '-'))
        return 0 if inp.pc.ok and not bad else 1
    if a.command == 'plan':
        for line in component_table(sel, bad, inp.have()):
            print(line)
        ok = [s for s in sel if s not in bad]
        if not C.build_components(ok):
            print('nothing to build: the chosen components are copied only')
            return 0
        return m.run_build(ok, plan=True)
    return m.install()


if __name__ == '__main__':
    sys.exit(main())
