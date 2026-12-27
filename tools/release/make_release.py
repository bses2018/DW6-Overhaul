"""Builds the public release: a self-contained "DW6 Overhaul" folder and DW6-Overhaul-<version>.zip that a player
unzips and runs, with no Python of their own (installer_pipeline.md section 8.6).

    python -I tools/release/make_release.py --out DIR [options]

    --out DIR             where "DW6 Overhaul\\", the zip and its .sha256 go (required)
    --python-embed X      the CPython embeddable package (amd64): a .zip or a URL. Default: the python.org
                          download of EMBED_VERSION, checked against EMBED_SHA256. Downloads are kept in
                          DIR\\_downloads.
    --embed-sha256 HEX    the expected sha256 of another --python-embed (default: EMBED_SHA256 for the pinned file)
    --build-dir DIR       the CMake build folder with the DLL and the add-on. Default: this
                          checkout's build\\, else the main worktree's.
    --launcher FILE       DW6Launcher.exe (README.md, "Building"). Default: <build folder>\\launcher\\Release\\.
    --ffmpeg X            the ffmpeg build to bundle as bin\\ffmpeg.exe: a .zip (BtbN FFmpeg-Builds layout, with
                          bin\\ffmpeg.exe and LICENSE.txt), a URL, or an ffmpeg.exe (then give --ffmpeg-license).
                          Default: the pinned FFMPEG_URL, checked against FFMPEG_SHA256, kept in DIR\\_downloads.
    --ffmpeg-sha256 HEX   the expected sha256 of another --ffmpeg zip
    --ffmpeg-license F    the licence file of an --ffmpeg .exe
    --allow-gpl           accept an ffmpeg configured with --enable-gpl (the release then ships GPL code; the
                          default is an LGPL build). --enable-nonfree is always refused: not redistributable.
    --no-ffmpeg           leave ffmpeg out (the PS2 voices, music and movies then need one on the player's PATH)
    --allow-dirty         build although tracked files have uncommitted changes (git archive takes HEAD)
    --imgui DIR           the source of Dear ImGui that the launcher was built with, put into the package as launcher\\imgui\\.
                          Default: the _deps\\imgui-src of the launcher's build folder, else the one of the DLL's.
    --game-text DIR       unpacked game files (extracted/pc): content_scan.py then also looks for texts of the game in the
                          package. Default: extracted\\pc of this checkout or the main worktree, if there is one.
    --no-test             skip the self-test of the zip
    --test-game DIR       also run the manager's check and plan against this game folder (read-only; the
                          folder listing is compared before and after). --test-ps2 / --test-x360 add disc images.

What goes in (everything else stays out; the tracked tree comes from `git archive HEAD`, so nothing untracked or
ignored leaks in):

    DW6 Overhaul\\
      DW6 Overhaul.exe           the launcher (GPL-2.0-or-later; its source is in launcher\\)
      dw6manager.cmd             the command line (python.exe; with no arguments: the help)
      python\\                    the embeddable CPython, unmodified
      launcher\\                  the launcher's source (with Dear ImGui's) and licence, and launcher\\data, which it reads
      bin\\                       dinput8.dll, renodx-dynastywarriors6.addon32, ffmpeg.exe
      tools\\ docs\\ src\\game\\ps2maps_glyphs.inc README.md LICENSE THIRD_PARTY_NOTICES.md   (git HEAD)
      licenses\\                  Python's licence; the launcher's GPL v2 and launcher-SOURCE.txt; ffmpeg's LGPL v3 + GPL v3
                                 texts and ffmpeg-SOURCE.txt (which build, its configuration, where its source is)
      SHA256SUMS.txt             every file of the package

    dw6tex.exe (the texture tool) is no download: the launcher has it built in, for its page HD pack. Real-ESRGAN, which that page
    needs too, is downloaded from its makers when the player asks for it (tools/manager/mgr_hd.py). Every binary
    of ours (not ffmpeg) gets a version resource, stamped on the copy by tools/release/versioninfo.py.

The self-test unpacks the zip into a folder with a space in its name and runs, with an environment cleared of
PYTHON* variables and a PATH of only the Windows folders: the interpreter (sys.path inside the package), the import of every script build_all runs and of every manager module, every module any tool imports
(found with ast), build_all --plan, the bundled ffmpeg (runs, has the encoders the converters use, and is the one
the manager finds), and the launcher (every page drawn without a window, with folders of the test in place of the
player's). The launcher keeps its settings next to itself (manager-settings.json) and the manager its work in the game
folder, so the test reads and writes nothing of the player's.

The version comes from tools/manager/version.py. Standard library only.
"""
import argparse
import ast
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, os.path.join(TOOLS, 'manager'))
from version import VERSION  # noqa: E402
sys.path.insert(0, os.path.join(TOOLS, 'release'))   # python -I leaves the script's folder off sys.path
import content_scan  # noqa: E402
import versioninfo  # noqa: E402

EMBED_VERSION = '3.12.10'
EMBED_URL = 'https://www.python.org/ftp/python/%s/python-%s-embed-amd64.zip' % (EMBED_VERSION, EMBED_VERSION)
# sha256 of python-3.12.10-embed-amd64.zip. The same value is in python.org's SBOM for that file
# (python-3.12.10-embed-amd64.zip.spdx.json, package SPDXRef-PACKAGE-cpython) and in its sigstore bundle
# (messageDigest); the release page's MD5 is fe8ef205f2e9c3ba44d0cf9954e1abd3.
EMBED_SHA256 = '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3'

# ffmpeg, bundled as bin\ffmpeg.exe: a static LGPL win64 build from BtbN FFmpeg-Builds, pinned. The autobuild
# releases are pruned after a while: keep the downloaded zip (DIR\_downloads) and pass it with --ffmpeg.
FFMPEG_URL = ('https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-12-20-12-53/'
              'ffmpeg-n9.1-55-g7b14643730-win64-lgpl-9.1.zip')
FFMPEG_SHA256 = '73d47bd4e22331c0512db0c772e449aec9c623d70dbc94fe8fc4981cabe5204c'   # GitHub's asset digest
# what the converters call (tools/audio/voice_port.py + se_port.py, tools/bgm/*.py, tools/ps2/convert_movies.py,
# movie_match.py): checked in the build before it is bundled
FFMPEG_NEEDS = {'encoders': ['libvorbis', 'wmv2', 'wmav2', 'rawvideo', 'pcm_s16le', 'pcm_f32le'],
                'decoders': ['mpeg2video', 'vorbis', 'pcm_s16le', 'wmv3', 'wmapro'],
                'filters': ['aresample', 'volume', 'scale', 'pad', 'pan', 'ebur128'],
                'muxers': ['null', 'ogg', 'asf', 's16le', 'f32le', 'rawvideo'],
                'configuration': ['--enable-libvorbis', '--enable-libsoxr']}

PKG = 'DW6 Overhaul'
# Lets a rebuild delete its own old folder, and nothing else. It sits NEXT TO the package folder (DIR\.dw6-release-
# staging names it), so the folder that is zipped and shipped holds no stray file.
STAGING_MARK = '.dw6-release-staging'
GIT_PATHS = ['tools', 'docs', 'launcher', 'README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md',
             'src/game/ps2maps_glyphs.inc']   # build_all's maps.minimap compares its output with this file
# the author's test log, the draft of the notes and his checklist: not in the release zip or the public repo (distribution.md 6.4)
PRIVATE = ['docs/TODO.md', 'docs/release_notes_draft.md', 'docs/release_checklist.md']
# what the launcher is built with: the GPL asks for the source of the whole program
IMGUI_FILES = ['LICENSE.txt', 'imconfig.h', 'imgui.cpp', 'imgui.h', 'imgui_draw.cpp', 'imgui_internal.h', 'imgui_tables.cpp',
               'imgui_widgets.cpp', 'imstb_rectpack.h', 'imstb_textedit.h', 'imstb_truetype.h', 'backends/imgui_impl_win32.cpp',
               'backends/imgui_impl_win32.h', 'backends/imgui_impl_dx11.cpp', 'backends/imgui_impl_dx11.h']
# name in bin\, path in the build folder, sources (for the "older than its sources" warning), version-resource description
BINARIES = [('dinput8.dll', 'x86/src/Release/dinput8.dll', ['src', 'include', 'CMakeLists.txt'],
             'DW6 Overhaul game mod (Dynasty Warriors 6 loads it as dinput8.dll)'),
            ('renodx-dynastywarriors6.addon32', 'dist/renodx-dynastywarriors6.addon32',
             ['src/hdr', 'include', 'tools/build_hdr_addon.ps1'], 'DW6 Overhaul HDR add-on for ReShade')]
BIN_COMMENTS = {'renodx-dynastywarriors6.addon32': 'Built on RenoDX (MIT License, Carlos Lopez Jr.)'}
STALE_SLACK = 15 * 60        # a binary built just before the commit of its sources is not stale
LAUNCHER = 'DW6 Overhaul.exe'
CMD_CLI = '''@echo off
rem The DW6 Overhaul manager on the command line: check, plan, install, uninstall, status.
rem   dw6manager check --game "C:\\Games\\Dynasty Warriors 6"
rem With no arguments it prints the help. The window for all this is "DW6 Overhaul.exe".
if "%~1"=="" (
  "%~dp0python\\python.exe" "%~dp0tools\\manager\\dw6manager.py" --help
  echo.
  pause
  exit /b 0
)
"%~dp0python\\python.exe" "%~dp0tools\\manager\\dw6manager.py" %*
'''
TEXT_EXT = {'.py', '.md', '.txt', '.tsv', '.csv', '.json', '.cmd', '.bat', '.ps1', '.cpp', '.h', '.hpp', '.inc',
            '.ini', '.cfg', '.toml', '.yml', '.yaml', '.sh', '.tcl', '.terms', '._pth', '.pth', ''}


def log(s=''):
    print(s, flush=True)


def die(s):
    raise SystemExit('make_release: ' + s)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def git(*args, binary=False):
    r = subprocess.run(['git', '-C', REPO, '-c', 'core.autocrlf=false'] + list(args), capture_output=True)
    if r.returncode:
        die('git %s failed: %s' % (' '.join(args), r.stderr.decode('utf-8', 'replace').strip()))
    return r.stdout if binary else r.stdout.decode('utf-8', 'replace').strip()


def clean_env(extra=None):
    """An environment with no PYTHON* variables and a PATH of only the Windows folders: no other Python."""
    e = {k: v for k, v in os.environ.items() if not k.upper().startswith(('PYTHON', 'TCL_', 'TK_', 'CONDA'))}
    win = os.environ.get('SystemRoot', r'C:\Windows')
    e['PATH'] = os.pathsep.join([os.path.join(win, 'System32'), win, os.path.join(win, 'System32', 'Wbem')])
    e.update(extra or {})
    return e


def py_info(exe):
    """(version, pointer bits, sys.version) of an interpreter, run in a clean environment."""
    r = subprocess.run([exe, '-I', '-c', 'import sys, struct; print("%d.%d.%d" % sys.version_info[:3], '
                        'struct.calcsize("P") * 8, sys.version)'], capture_output=True, text=True,
                       env=clean_env())
    if r.returncode:
        die('%s does not run: %s' % (exe, r.stderr.strip()))
    v, bits, full = r.stdout.strip().split(' ', 2)
    return v, int(bits), full


# ------------------------------------------------------------------------------------------------ inputs
def get_embed(a, cache):
    src = a.python_embed or EMBED_URL
    if re.match(r'https?://', src):
        os.makedirs(cache, exist_ok=True)
        path = os.path.join(cache, src.rstrip('/').split('/')[-1])
        if not os.path.isfile(path):
            log('download %s' % src)
            tmp = path + '.part'
            with urllib.request.urlopen(src, timeout=120) as r, open(tmp, 'wb') as f:
                shutil.copyfileobj(r, f)
            os.replace(tmp, path)
    else:
        path = os.path.abspath(src)
        if not os.path.isfile(path):
            die('no such file: %s' % path)
    want = (a.embed_sha256 or (EMBED_SHA256 if os.path.basename(path) == os.path.basename(EMBED_URL) else '')).lower()
    if not want:
        die('%s is not the pinned embeddable package; give its sha256 with --embed-sha256' % path)
    got = sha256(path)
    if got != want:
        die('%s: sha256 %s, expected %s' % (path, got, want))
    log('embeddable Python: %s (sha256 %s, as expected)' % (path, got))
    return path


def find_build_dir(a):
    if a.build_dir:
        return os.path.abspath(a.build_dir)
    cands = [os.path.join(REPO, 'build')]
    common = git('rev-parse', '--path-format=absolute', '--git-common-dir')
    cands.append(os.path.join(os.path.dirname(os.path.normpath(common)), 'build'))
    for d in cands:
        if os.path.isfile(os.path.join(d, *BINARIES[0][1].split('/'))):
            return d
    die('no build folder with %s (looked in %s); build the DLL first (README.md, "Building")'
        % (BINARIES[0][1], ', '.join(cands)))


def find_launcher(a, build_dir):
    p = os.path.abspath(a.launcher or os.path.join(build_dir, 'launcher', 'Release', 'DW6Launcher.exe'))
    if not os.path.isfile(p):
        die('no launcher at %s; build it first (README.md, "Building") or give --launcher' % p)
    return p


def main_worktree():
    return os.path.dirname(os.path.normpath(git('rev-parse', '--path-format=absolute', '--git-common-dir')))


def find_imgui(a, build_dir, launcher):
    """the source folder of Dear ImGui, of the version that launcher/CMakeLists.txt names"""
    tag = re.search(r'GIT_TAG v(\S+)', open(os.path.join(REPO, 'launcher', 'CMakeLists.txt'), encoding='utf-8').read())[1]
    cands = [os.path.abspath(a.imgui)] if a.imgui else [
        os.path.join(os.path.dirname(os.path.dirname(launcher)), '_deps', 'imgui-src'),
        os.path.join(build_dir, 'x86', '_deps', 'imgui-src'), os.path.join(main_worktree(), 'build', 'x86', '_deps', 'imgui-src')]
    for d in cands:
        if all(os.path.isfile(os.path.join(d, f)) for f in IMGUI_FILES):
            have = re.search(r'#define IMGUI_VERSION\s+"([^"]+)"', open(os.path.join(d, 'imgui.h'), encoding='utf-8').read())[1]
            if have == tag:
                return d
            die('%s is Dear ImGui %s, the launcher takes %s' % (d, have, tag))
    die('no source of Dear ImGui %s (looked in %s); give it with --imgui' % (tag, ', '.join(cands)))


# ------------------------------------------------------------------------------------------------ assembly
def fresh_dir(d):
    mark = os.path.join(os.path.dirname(d), STAGING_MARK)
    if os.path.exists(d):
        ours = (os.path.isfile(mark) and open(mark, encoding='utf-8').read().strip() == os.path.basename(d)) or \
            os.path.exists(os.path.join(d, STAGING_MARK))      # a folder made by an older make_release
        if os.listdir(d) and not ours:
            die('%s exists and was not made by make_release; move it away first' % d)

        def unlock(fn, p, _exc):
            os.chmod(p, stat.S_IWRITE)
            fn(p)
        shutil.rmtree(d, onerror=unlock)
    os.makedirs(d)
    with open(mark, 'w', encoding='utf-8', newline='\n') as f:
        f.write(os.path.basename(d) + '\n')


def copy_git_tree(dst):
    data = git('archive', '--format=tar', 'HEAD', '--', *GIT_PATHS,
               *[':(exclude)' + p for p in PRIVATE], binary=True)
    n = 0
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        for m in t.getmembers():
            if m.isfile():
                n += 1
        t.extractall(dst, filter='data')
    return n


def build_python(pkg, embed):
    """The embeddable package as it is. sys.path is exactly what its ._pth lists (isolated: no PYTHON* variables, no
    registry, no user site-packages); "import site" stays commented out: it would add the player's own site-packages."""
    py = os.path.join(pkg, 'python')
    with zipfile.ZipFile(embed) as z:
        for n in z.namelist():
            if n.startswith(('/', '\\')) or '..' in n.replace('\\', '/').split('/'):
                die('unsafe name in %s: %s' % (embed, n))
        z.extractall(py)
    pth = [f for f in os.listdir(py) if f.endswith('._pth')]
    if len(pth) != 1:
        die('expected one ._pth file in the embeddable package, found %s' % pth)
    if any(x.strip() == 'import site' for x in open(os.path.join(py, pth[0]), encoding='utf-8')):
        die('%s enables site; the release keeps it off' % pth[0])
    return py


def write_licenses(pkg, py):
    d = os.path.join(pkg, 'licenses')
    os.makedirs(d)
    shutil.copy2(os.path.join(py, 'LICENSE.txt'), os.path.join(d, 'Python-LICENSE.txt'))
    shutil.copy2(os.path.join(pkg, 'launcher', 'LICENSE'), os.path.join(d, 'launcher-GPL-2.0.txt'))
    cmake = open(os.path.join(pkg, 'launcher', 'CMakeLists.txt'), encoding='utf-8').read()
    imgui = re.search(r'GIT_REPOSITORY (\S+?)(?:\.git)?\s+GIT_TAG (\S+)', cmake)
    if not imgui:
        die('launcher/CMakeLists.txt does not name the version of Dear ImGui')
    text = ['%s, the launcher' % LAUNCHER,
            '',
            'Licence: the GNU General Public License, version 2 or later (launcher-GPL-2.0.txt). It is a program of its own: it',
            'starts the converters in tools\\ and the game as separate programs. Everything else of ours is under the MIT licence.',
            'Origin and changes: launcher\\README.md.',
            '',
            'Corresponding source:',
            '  The folder launcher\\ of this download is the complete source of this file, with the scripts to build it',
            '  (launcher\\README.md). It is also at https://github.com/bses2018/DW6-Overhaul, release %s.' % VERSION,
            '  It takes the font tools\\fonts\\VarelaRound-Regular.ttf, also in this download.',
            '  Dear ImGui (MIT, THIRD_PARTY_NOTICES.md), the files it is built with: launcher\\imgui\\, unchanged from %s/tree/%s' % imgui.groups(),
            '  This copy has a version resource written by tools\\release\\versioninfo.py; nothing else was changed after building.',
            '']
    with open(os.path.join(d, 'launcher-SOURCE.txt'), 'w', encoding='utf-8', newline='\r\n') as f:
        f.write('\n'.join(text))


def ffmpeg_info(exe):
    """{'version', 'configuration', 'encoders', 'decoders', 'filters', 'muxers'} of an ffmpeg.exe, run in a clean
    environment (a shared build whose DLLs are missing fails here)."""
    def run(*args):
        r = subprocess.run([exe, '-hide_banner'] + list(args), capture_output=True, text=True, env=clean_env(),
                           encoding='utf-8', errors='replace', timeout=120)
        if r.returncode:
            die('%s %s failed (%d): %s' % (exe, ' '.join(args), r.returncode, (r.stderr or r.stdout).strip()[-400:]))
        return r.stdout
    v = run('-version').splitlines()
    info = {'version': v[0].replace('ffmpeg version ', '').split(' Copyright')[0].strip(),
            'configuration': next((x.split(':', 1)[1].strip() for x in v if x.startswith('configuration:')), '')}
    for kind in ('encoders', 'decoders', 'filters', 'muxers'):
        names = set()
        for line in run('-' + kind).splitlines():
            parts = line.split()        # " V....D wmv2   Windows Media Video 8", " T. afade  A->A ..."
            if len(parts) >= 2:
                names.update(parts[1].split(','))
        info[kind] = names
    return info


def check_ffmpeg_build(info, allow_gpl):
    """Refuse a build the release may not or cannot ship. Returns the licence it is under."""
    conf = info['configuration'].split()
    if '--enable-nonfree' in conf:
        die('this ffmpeg is configured with --enable-nonfree: it may not be redistributed at all')
    gpl = '--enable-gpl' in conf
    if gpl and not allow_gpl:
        die('this ffmpeg is a GPL build (--enable-gpl); the release bundles an LGPL one (a *-lgpl build), or '
            'give --allow-gpl')
    miss = ['%s %s' % (k[:-1], n) for k in ('encoders', 'decoders', 'filters', 'muxers')
            for n in FFMPEG_NEEDS[k] if n not in info[k]] + [c for c in FFMPEG_NEEDS['configuration'] if c not in conf]
    if miss:
        die('this ffmpeg lacks what the converters use: %s' % ', '.join(miss))
    v3 = '--enable-version3' in conf
    return ('GPL v%d' if gpl else 'LGPL v%d') % (3 if v3 else 2)


def get_ffmpeg(a, cache):
    """(ffmpeg.exe path, licence file, source description dict) from --ffmpeg or the pinned download."""
    src = a.ffmpeg or FFMPEG_URL
    url = src if re.match(r'https?://', src) else None
    if url:
        os.makedirs(cache, exist_ok=True)
        path = os.path.join(cache, url.rstrip('/').split('/')[-1])
        if not os.path.isfile(path):
            log('download %s' % url)
            tmp = path + '.part'
            with urllib.request.urlopen(url, timeout=600) as r, open(tmp, 'wb') as f:
                shutil.copyfileobj(r, f)
            os.replace(tmp, path)
    else:
        path = os.path.abspath(src)
        if not os.path.isfile(path):
            die('no such file: %s' % path)
    desc = {'file': os.path.basename(path), 'sha256': sha256(path)}
    if path.lower().endswith('.exe'):
        if not a.ffmpeg_license or not os.path.isfile(a.ffmpeg_license):
            die('--ffmpeg %s is an .exe: give its licence file with --ffmpeg-license' % path)
        return path, os.path.abspath(a.ffmpeg_license), desc
    want = (a.ffmpeg_sha256 or (FFMPEG_SHA256 if os.path.basename(path) == os.path.basename(FFMPEG_URL) else '')).lower()
    if not want:
        die('%s is not the pinned ffmpeg zip; give its sha256 with --ffmpeg-sha256' % path)
    if desc['sha256'] != want:
        die('%s: sha256 %s, expected %s' % (path, desc['sha256'], want))
    desc['url'] = url or (FFMPEG_URL if want == FFMPEG_SHA256 else None)
    out = os.path.join(cache, '_ffmpeg_unpacked')
    if os.path.exists(out):
        shutil.rmtree(out)
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        exe = [n for n in names if n.replace('\\', '/').lower().endswith('/bin/ffmpeg.exe')]
        lic = [n for n in names if n.replace('\\', '/').count('/') == 1 and
               n.replace('\\', '/').split('/')[-1].upper() in ('LICENSE.TXT', 'LICENSE', 'COPYING.LGPLV3', 'COPYING.LGPLV2.1')]
        dlls = [n for n in names if n.lower().endswith('.dll')]
        if len(exe) != 1 or not lic:
            die('%s: expected one */bin/ffmpeg.exe and a LICENSE.txt at its top (BtbN layout)' % path)
        if dlls:
            die('%s is a shared build (%d DLLs); bundle a static one' % (path, len(dlls)))
        for n in exe + lic[:1]:
            if n.startswith(('/', '\\')) or '..' in n.replace('\\', '/').split('/'):
                die('unsafe name in %s: %s' % (path, n))
            z.extract(n, out)
    log('ffmpeg: %s (sha256 %s%s)' % (path, desc['sha256'], ', as pinned' if want == FFMPEG_SHA256 else ''))
    return os.path.join(out, *exe[0].split('/')), os.path.join(out, *lic[0].split('/')), desc


def bundle_ffmpeg(pkg, exe, lic, desc, allow_gpl):
    info = ffmpeg_info(exe)
    licence = check_ffmpeg_build(info, allow_gpl)
    shutil.copy2(exe, os.path.join(pkg, 'bin', 'ffmpeg.exe'))
    d = os.path.join(pkg, 'licenses')
    shutil.copy2(lic, os.path.join(d, 'ffmpeg-LICENSE.txt'))
    shutil.copy2(os.path.join(HERE, 'licenses', 'GPL-3.0.txt'), os.path.join(d, 'GPL-3.0.txt'))
    m = re.search(r'-g([0-9a-f]{7,40})', info['version'])
    commit = m.group(1) if m else None
    text = ['ffmpeg, bundled as bin\\ffmpeg.exe',
            '',
            'What it is: FFmpeg %s, a static win64 build by BtbN FFmpeg-Builds (https://github.com/BtbN/FFmpeg-Builds),'
            % info['version'],
            'unmodified. Licence: %s (ffmpeg-LICENSE.txt; the GNU GPL v3 it builds on is GPL-3.0.txt).' % licence,
            'Downloaded as: %s' % desc['file'],
            '  sha256 %s' % desc['sha256']]
    if desc.get('url'):
        text.append('  from %s' % desc['url'])
    text += ['',
             'Corresponding source:',
             '  FFmpeg: https://git.ffmpeg.org/ffmpeg.git%s' % (
                 (', commit %s (https://git.ffmpeg.org/gitweb/ffmpeg.git/commit/%s)' % (commit, commit)) if commit else ''),
             '  The build scripts, with the source repository and version of every library linked in:',
             '  https://github.com/BtbN/FFmpeg-Builds (the scripts.d/ folder, as of the build date in the version string)',
             '  A copy of the FFmpeg source of this commit is kept with the DW6 Overhaul releases on GitHub; ask on',
             '  the release page if a link above stops working.',
             '',
             'What the overhaul uses it for (it is only run as a separate program; nothing is linked against it):',
             '  PS2 voices: resample the decoded PS2 clips (soxr) and encode them to Ogg Vorbis (libvorbis).',
             '  Japanese battle shouts: resample the decoded clips of the Japanese PS2 disc (soxr).',
             '  PS2 battle music: encode the three decoded PS2 themes to Ogg Vorbis (libvorbis).',
             '  Warriors Orochi 3 music: measure the loudness, fold 5.1 down to stereo and encode it to Ogg Vorbis (libvorbis).',
             '  PS2 movies: decode the PS2 MPEG-2 video and encode it to WMV2 + WMA2 for the PC movie player.',
             '',
             'configuration: %s' % info['configuration'], '']
    with open(os.path.join(d, 'ffmpeg-SOURCE.txt'), 'w', encoding='utf-8', newline='\r\n') as f:
        f.write('\n'.join(text))
    return {'version': info['version'], 'licence': licence, 'sha256': sha256(os.path.join(pkg, 'bin', 'ffmpeg.exe')),
            'bytes': os.path.getsize(os.path.join(pkg, 'bin', 'ffmpeg.exe')), 'download': desc['file'],
            'download_sha256': desc['sha256'], 'url': desc.get('url'), 'commit': commit}


def copy_binaries(pkg, build_dir, launcher):
    """Copies the binaries into bin\\ (the launcher to the top) and stamps the copies' version resource. Returns
    (name, destination, bytes, sha256, built, stale) per binary, of the stamped copy."""
    d = os.path.join(pkg, 'bin')
    os.makedirs(d)
    out = []
    rows = [(name, os.path.join(build_dir, *rel.split('/')), sources, desc, d)
            for name, rel, sources, desc in BINARIES]
    rows.append((LAUNCHER, launcher, ['launcher'], 'DW6 Overhaul launcher', pkg))
    for name, s, sources, desc, folder in rows:
        if not os.path.isfile(s):
            die('missing %s (build it: README.md, "Building")' % s)
        dst = os.path.join(folder, name)
        shutil.copy2(s, dst)
        try:
            versioninfo.stamp(dst, desc, VERSION, BIN_COMMENTS.get(name))
        except OSError as e:
            die('version resource: %s' % e)
        built = os.path.getmtime(s)
        src_t = git('log', '-1', '--format=%ct', 'HEAD', '--', *sources)
        stale = bool(src_t) and built < int(src_t) - STALE_SLACK
        out.append((name, dst, os.path.getsize(dst), sha256(dst),
                    time.strftime('%Y-%m-%d %H:%M', time.localtime(built)), stale))
    return out


def privacy_scan(pkg):
    """Names of this machine's user or folders in the package (the player gets the zip). Returns (errors,
    notes): the user name, the home folder or the git identity anywhere, or a checkout path in a text file, is
    an error; a checkout path inside a binary (the linker's PDB path) is a note."""
    personal, folders = set(), set()
    home = os.path.expanduser('~')
    user = os.environ.get('USERNAME', '')
    for v in (home, user and ('\\Users\\' + user)):
        if v and len(v) >= 4:
            personal.update((v, v.replace('\\', '/'), v.replace('\\', '\\\\')))
    for k in ('user.name', 'user.email'):
        r = subprocess.run(['git', '-C', REPO, 'config', k], capture_output=True, text=True)
        if r.returncode == 0 and len(r.stdout.strip()) >= 3:
            personal.add(r.stdout.strip())
    common = os.path.dirname(os.path.normpath(git('rev-parse', '--path-format=absolute', '--git-common-dir')))
    for v in (REPO, common):
        folders.update((v, v.replace('\\', '/'), v.replace('\\', '\\\\')))

    def rx(pats):
        alts = sorted(pats, key=len, reverse=True)
        return (re.compile('|'.join(re.escape(x) for x in alts).encode(), re.I),
                re.compile(b'|'.join(re.escape(x.encode('utf-16-le')) for x in alts), re.I))
    rp, rf = rx(personal), rx(folders)
    word = re.compile(re.escape(user).encode(), re.I) if len(user) >= 3 else None
    errors, notes = [], []
    for root, _dirs, files in os.walk(pkg):
        for f in files:
            p = os.path.join(root, f)
            rel = os.path.relpath(p, pkg)
            b = open(p, 'rb').read()
            text = os.path.splitext(f)[1].lower() in TEXT_EXT
            for r in rp:
                errors += ['%s @%d: %r' % (rel, m.start(), m.group()) for m in list(r.finditer(b))[:3]]
            if word:
                for m in list(word.finditer(b))[:50]:
                    if not (b[m.start() - 1:m.start()].isalnum() or b[m.end():m.end() + 1].isalnum()):
                        errors.append('%s @%d: the user name' % (rel, m.start()))
                        break
            for r in rf:
                for m in list(r.finditer(b))[:3]:
                    (errors if text else notes).append('%s @%d: %r' % (rel, m.start(), m.group()))
    return errors, notes


def write_sums(pkg):
    rows = []
    for root, dirs, files in os.walk(pkg):
        dirs.sort()
        for f in sorted(files):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, pkg).replace('\\', '/')
            if rel not in (STAGING_MARK, 'SHA256SUMS.txt'):
                rows.append('%s *%s' % (sha256(p), rel))
    with open(os.path.join(pkg, 'SHA256SUMS.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(rows) + '\n')
    return len(rows)


def make_zip(pkg, zpath, when):
    dt = time.gmtime(when)[:6]
    names = []
    for root, dirs, files in os.walk(pkg):
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), pkg).replace('\\', '/')
            if rel != STAGING_MARK:
                names.append(rel)
    tmp = zpath + '.part'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in sorted(names):
            zi = zipfile.ZipInfo(PKG + '/' + rel, dt)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            with open(os.path.join(pkg, *rel.split('/')), 'rb') as f:
                z.writestr(zi, f.read(), compresslevel=9)
    os.replace(tmp, zpath)
    return len(names)


# ------------------------------------------------------------------------------------------------ self-test
HARNESS = r'''
import ast, importlib.util, json, os, runpy, sys, traceback
mode, root = sys.argv[1], sys.argv[2]
out = {}
if mode == 'scripts':                        # run each script's top level (not its __main__ block)
    for path in sys.argv[3:]:
        saved = list(sys.path), dict(sys.modules)
        sys.argv = [path]
        try:
            runpy.run_path(path, run_name='__dw6_import_check__')
            out[path] = 'ok'
        except ImportError as ex:
            out[path] = 'IMPORT ' + repr(ex)
        except SystemExit as ex:
            out[path] = 'ok (exit %s at import)' % (ex.code,)
        except BaseException as ex:
            out[path] = 'ran ' + type(ex).__name__ + ': ' + str(ex)[:200]
        sys.path[:] = saved[0]
        for k in set(sys.modules) - set(saved[1]):
            del sys.modules[k]
elif mode == 'modules':                     # every module any tool imports, found or not
    local, names = set(), {}
    for r, ds, fs in os.walk(root):
        local.update(ds)
        for f in fs:
            if f.endswith('.py'):
                local.add(f[:-3])
    for r, ds, fs in os.walk(root):
        for f in fs:
            if not f.endswith('.py'):
                continue
            p = os.path.join(r, f)
            try:
                tree = ast.parse(open(p, 'rb').read(), p)
            except SyntaxError as ex:
                out['SYNTAX ' + p] = str(ex)
                continue
            for n in ast.walk(tree):
                mods = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                    [n.module] if isinstance(n, ast.ImportFrom) and n.module and not n.level else []
                for m in mods:
                    top = m.split('.')[0]
                    if top not in local:
                        names.setdefault(top, set()).add(os.path.relpath(p, root))
    for top, users in sorted(names.items()):
        if importlib.util.find_spec(top) is None:
            out[top] = sorted(users)
print(json.dumps(out))
'''


def run_test(zpath, out_dir, a):
    tdir = os.path.join(out_dir, '_test unpacked')
    if os.path.exists(tdir):
        shutil.rmtree(tdir)
    os.makedirs(tdir)
    with zipfile.ZipFile(zpath) as z:
        z.extractall(tdir)
    root = os.path.join(tdir, PKG)
    py = os.path.join(root, 'python', 'python.exe')
    scratch = os.path.join(out_dir, '_test scratch')
    if os.path.exists(scratch):
        shutil.rmtree(scratch)
    for d in ('work', 'staging', 'root', 'mods'):
        os.makedirs(os.path.join(scratch, d))
    env = clean_env({'DW6_ROOT': os.path.join(scratch, 'root'), 'DW6_MODS': os.path.join(scratch, 'mods')})
    harness = os.path.join(out_dir, '_test_harness.py')
    with open(harness, 'w', encoding='utf-8', newline='\n') as f:
        f.write(HARNESS)
    fails = []

    def run(label, argv, cwd=root, timeout=300, show=True):
        try:
            r = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8',
                               errors='replace', timeout=timeout)
        except subprocess.TimeoutExpired as ex:     # e.g. a window that did not close
            r = subprocess.CompletedProcess(argv, -1, ex.stdout or '', 'timed out after %d s' % timeout)
            r.stdout = r.stdout.decode('utf-8', 'replace') if isinstance(r.stdout, bytes) else r.stdout
        txt = (r.stdout + r.stderr).strip()
        if show:
            log('  [%s] %s%s' % ('ok' if r.returncode == 0 else 'FAIL %d' % r.returncode, label,
                                 ('\n      ' + txt.replace('\n', '\n      ')) if txt and show != 'quiet' else ''))
        if r.returncode:
            fails.append(label)
        return r

    log('self-test in %s (clean environment, PATH = Windows folders only)' % tdir)
    r = run('interpreter', [py, '-c', 'import sys, os; print(sys.version); print(os.pathsep.join(sys.path))'],
            show='quiet')
    paths = r.stdout.strip().splitlines()[-1].split(os.pathsep) if r.returncode == 0 else []
    outside = [p for p in paths if not os.path.normcase(os.path.abspath(p)).startswith(os.path.normcase(root))]
    log('      sys.path: %s' % '; '.join(os.path.relpath(p, root) for p in paths))
    if outside:
        fails.append('sys.path outside the package: %s' % outside)
        log('  [FAIL] sys.path outside the package: %s' % outside)
    run('dw6manager --version', [py, os.path.join(root, 'tools', 'manager', 'dw6manager.py'), '--version'], timeout=60)
    if os.path.exists(os.path.join(root, STAGING_MARK)):
        fails.append('%s in the package' % STAGING_MARK)
        log('  [FAIL] %s is in the package' % STAGING_MARK)
    ffexe = os.path.join(root, 'bin', 'ffmpeg.exe')
    if os.path.isfile(ffexe):
        r = run('bin\\ffmpeg.exe -version (clean environment)', [ffexe, '-hide_banner', '-version'], show='quiet')
        if r.returncode == 0:
            log('      ' + r.stdout.splitlines()[0])
            try:
                check_ffmpeg_build(ffmpeg_info(ffexe), True)
                log('  [ok] bin\\ffmpeg.exe has the encoders, decoders, filters and muxers the converters use')
            except SystemExit as ex:
                fails.append('bundled ffmpeg')
                log('  [FAIL] bundled ffmpeg: %s' % ex)
        r = run('the manager finds bin\\ffmpeg.exe', [py, '-c', 'import sys; sys.path.insert(0, sys.argv[1]); '
                'import mgr_inputs as I; c = I.check_ffmpeg(); print(c.title); '
                'import os; sys.exit(0 if c.ok and os.path.normcase(c.title) == os.path.normcase(sys.argv[2]) else 1)',
                os.path.join(root, 'tools', 'manager'), ffexe], show='quiet')
        log('      ' + r.stdout.strip())
    else:
        log('  note: no bin\\ffmpeg.exe in the package (--no-ffmpeg)')

    # every script build_all runs, and the manager modules: their top level under the packaged interpreter
    r = subprocess.run([py, '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import build_all as B; '
                        'print("\\n".join(sorted({c[0] for s in B.steps() for c in s.cmds if c[0] != "@func"})))',
                        os.path.join(root, 'tools')], env=env, capture_output=True, text=True)
    if r.returncode:
        fails.append('build_all steps')
        log('  [FAIL] list build_all steps: %s' % r.stderr.strip())
        scripts = []
    else:
        scripts = [os.path.join(root, 'tools', *s.split('/')) for s in r.stdout.split()]
    scripts += [os.path.join(root, 'tools', 'manager', f) for f in sorted(os.listdir(os.path.join(root, 'tools', 'manager')))
                if f.endswith('.py')]
    scripts.append(os.path.join(root, 'tools', 'build_all.py'))
    r = subprocess.run([py, harness, 'scripts', root] + scripts, env=env, capture_output=True, text=True,
                       cwd=os.path.join(scratch, 'root'), timeout=600)
    try:
        res = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        res = {}
        fails.append('script import check')
        log('  [FAIL] script import check: %s' % (r.stdout + r.stderr)[-2000:])
    bad = {k: v for k, v in res.items() if v.startswith('IMPORT')}
    other = {k: v for k, v in res.items() if v.startswith('ran ')}
    log('  [%s] top level of %d scripts (build_all steps + manager)%s' % (
        'FAIL' if bad else 'ok', len(res), ''.join('\n      %s: %s' % (os.path.relpath(k, root), v)
                                                   for k, v in sorted(bad.items()))))
    for k, v in sorted(other.items()):
        log('      note %s: %s' % (os.path.relpath(k, root), v))
    if bad:
        fails.append('script imports')
    r = subprocess.run([py, harness, 'modules', os.path.join(root, 'tools')], env=env, capture_output=True,
                       text=True, timeout=600)
    try:
        miss = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        miss = {'?': [(r.stdout + r.stderr)[-2000:]]}
    # Ghidra scripts run inside Ghidra (Jython), not on this Python
    real = {k: v for k, v in miss.items() if not all(u.replace('\\', '/').startswith('ghidra/') for u in v)}
    log('  [%s] modules imported anywhere in tools\\: %s' % (
        'FAIL' if real else 'ok', 'all found' if not miss else '; '.join(
            '%s missing (%s)' % (k, ', '.join(v[:3])) for k, v in sorted(miss.items()))))
    if real:
        fails.append('missing modules: %s' % ', '.join(real))
    run('build_all --plan (default components, no inputs)',
        [py, os.path.join(root, 'tools', 'build_all.py'), '--plan', '--work', os.path.join(scratch, 'work')],
        show='quiet')
    # every page of the launcher, drawn without a window: it finds its data, the packaged Python and the manager
    shots = os.path.join(scratch, 'pictures')
    folders = [os.path.join(scratch, x) for x in ('game', 'data', 'saves', 'backups')]
    for d in folders:
        os.makedirs(d)
    # a stand-in for the game with the overhaul in it: the launcher is past its first start then
    shutil.copy2(os.path.join(root, 'bin', 'dinput8.dll'), folders[0])
    open(os.path.join(folders[0], 'DW6_WIN.exe'), 'wb').close()
    cmd = [os.path.join(root, LAUNCHER), '--screenshot', shots, '--size', '1280x720']
    for flag, d in zip(('--game', '--data', '--saves', '--backups'), folders):
        cmd += [flag, d]
    run('launcher: every page without a window', cmd, timeout=180, show='quiet')
    with open(os.path.join(root, 'README.md'), 'rb') as f:
        crc = '%08x' % zlib.crc32(f.read(100))
    if run('launcher: its texture tool', [os.path.join(root, LAUNCHER), '--texture-tool', 'crc', 'README.md', '0', '100']).stdout.strip() != crc:
        fails.append('texture tool')
    seen = os.listdir(shots) if os.path.isdir(shots) else []
    if len(seen) < 16:  # play, games, six tabs of content, HD pack, three of saves, three of help, install
        fails.append('launcher pages')
        log('  [FAIL] the launcher drew %d pages' % len(seen))
    else:
        log('      %d pages in %s' % (len(seen), shots))

    if a.test_game:
        log('manager check / plan against %s (read-only)' % a.test_game)
        before = listing(a.test_game)
        base = [py, os.path.join(root, 'tools', 'manager', 'dw6manager.py')]
        opts = ['--game', a.test_game, '--work', os.path.join(scratch, 'work'), '--staging', os.path.join(scratch, 'staging')]
        for flag, v in (('--ps2-iso', a.test_ps2), ('--x360-iso', a.test_x360)):
            if v:
                opts += [flag, v]
        r = run('dw6manager check', base + ['check'] + opts, show='quiet')
        log('      ' + r.stdout.strip().replace('\n', '\n      '))
        r = run('dw6manager plan', base + ['plan'] + opts, show='quiet')
        lines = r.stdout.strip().splitlines()
        steps = [x for x in lines if x.startswith('[')]
        log('      %d build steps planned; first and last lines:\n      %s\n      ...\n      %s' % (
            len(steps), '\n      '.join(lines[:14]), '\n      '.join(lines[-3:])))
        after = listing(a.test_game)
        changed = sorted({k for k in set(before) | set(after) if before.get(k) != after.get(k)})
        # the running game's own log: a change there is not the manager's (a changed save still fails)
        ignored = [k for k in changed if k.lower() in GAME_WRITES]
        changed = [k for k in changed if k.lower() not in GAME_WRITES]
        if changed:
            fails.append('the game folder changed')
            log('  [FAIL] the game folder changed: %s' % changed[:10])
        else:
            log('  [ok] the game folder is unchanged (%d entries: names, sizes, mtimes)%s' % (
                len(before), (' apart from %s, which the running game writes' % ', '.join(ignored)) if ignored else ''))
    return fails


GAME_WRITES = {'dw6overhaul.log', 'dw6overhaul_music.ini'}  # the DLL's log and choices of music, written while the game runs


def listing(d):
    out = {}
    for root, dirs, files in os.walk(d):
        for n in dirs + files:
            p = os.path.join(root, n)
            s = os.stat(p)
            out[os.path.relpath(p, d)] = (s.st_size if n in files else -1, s.st_mtime_ns)
    return out


# ------------------------------------------------------------------------------------------------ main
def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', required=True)
    ap.add_argument('--python-embed')
    ap.add_argument('--embed-sha256')
    ap.add_argument('--launcher')
    ap.add_argument('--build-dir')
    ap.add_argument('--ffmpeg')
    ap.add_argument('--ffmpeg-sha256')
    ap.add_argument('--ffmpeg-license')
    ap.add_argument('--allow-gpl', action='store_true')
    ap.add_argument('--no-ffmpeg', action='store_true')
    ap.add_argument('--allow-dirty', action='store_true')
    ap.add_argument('--imgui')
    ap.add_argument('--game-text')
    ap.add_argument('--no-test', action='store_true')
    ap.add_argument('--test-game')
    ap.add_argument('--test-ps2')
    ap.add_argument('--test-x360')
    a = ap.parse_args(argv)
    out = os.path.abspath(a.out)
    if os.path.normcase(out).startswith(os.path.normcase(REPO) + os.sep):
        die('--out must be outside the checkout')

    head = git('rev-parse', 'HEAD')
    when = int(git('log', '-1', '--format=%ct', 'HEAD'))
    dirty = git('status', '--porcelain', '--untracked-files=no')
    if dirty:
        msg = 'tracked files have uncommitted changes; the package takes HEAD (%s):\n%s' % (head[:10], dirty)
        if not a.allow_dirty:
            die(msg + '\ncommit them, or give --allow-dirty')
        log('WARNING: ' + msg)
    log('DW6 Overhaul %s from %s' % (VERSION, head[:10]))

    for script, args in (('tools/release/check_settings.py', []), ('launcher/make_settings.py', ['--check'])):
        r = subprocess.run([sys.executable, '-I', os.path.join(REPO, *script.split('/'))] + args, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        if r.returncode:
            die('%s:\n%s' % (script, (r.stdout + r.stderr).strip()))
    log('settings: features.md and the launcher agree with the code')

    embed = get_embed(a, os.path.join(out, '_downloads'))
    ff = None if a.no_ffmpeg else get_ffmpeg(a, os.path.join(out, '_downloads'))
    build_dir = find_build_dir(a)
    launcher = find_launcher(a, build_dir)
    imgui = find_imgui(a, build_dir, launcher)
    texts = a.game_text or next((p for p in (os.path.join(d, 'extracted', 'pc') for d in (REPO, main_worktree())) if os.path.isdir(p)), None)

    pkg = os.path.join(out, PKG)
    fresh_dir(pkg)
    n = copy_git_tree(pkg)
    log('git HEAD: %d files (%s)' % (n, ', '.join(GIT_PATHS)))
    tmp_py = os.path.join(out, '_embed_probe')
    if os.path.exists(tmp_py):
        shutil.rmtree(tmp_py)
    with zipfile.ZipFile(embed) as z:
        z.extractall(tmp_py)
    ev, ebits, efull = py_info(os.path.join(tmp_py, 'python.exe'))
    shutil.rmtree(tmp_py)
    if ebits != 64:
        die('the embeddable package is %d-bit; the release ships the 64-bit one' % ebits)
    py = build_python(pkg, embed)
    log('Python %s (%s), unmodified' % (ev, efull.split('[')[0].strip()))
    write_licenses(pkg, py)
    for f in IMGUI_FILES:
        dst = os.path.join(pkg, 'launcher', 'imgui', *f.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(imgui, *f.split('/')), dst)
    log('launcher\\imgui: %d files of Dear ImGui from %s' % (len(IMGUI_FILES), imgui))

    bins = copy_binaries(pkg, build_dir, launcher)
    for name, dst, size, h, built, stale in bins:
        where = {os.path.join(pkg, 'bin'): 'bin\\', pkg: ''}[os.path.dirname(dst)]
        log('%s%-32s %9d  %s  built %s, version resource %s%s'
            % (where, name, size, h[:16], built, VERSION,
               '  WARNING: older than the last commit of its sources' if stale else ''))
    ffrec = None
    if ff:
        ffrec = bundle_ffmpeg(pkg, *ff, a.allow_gpl)
        log('bin\\%-32s %9d  %s  ffmpeg %s, %s; licenses\\ffmpeg-LICENSE.txt, GPL-3.0.txt, ffmpeg-SOURCE.txt'
            % ('ffmpeg.exe', ffrec['bytes'], ffrec['sha256'][:16], ffrec['version'], ffrec['licence']))
    else:
        log('ffmpeg: not bundled (--no-ffmpeg)')
    with open(os.path.join(pkg, 'dw6manager.cmd'), 'w', encoding='ascii', newline='\r\n') as f:
        f.write(CMD_CLI)
    errors, notes = content_scan.scan(pkg, [texts] if texts else [])
    if errors:
        die('the package holds what must not be in it:\n  ' + '\n  '.join(errors[:40]))
    log('content scan: no file of a game, no private file, no e-mail address%s' % (
        ', no text of the game' if texts else '; WITHOUT the check for texts of the game (--game-text)'))
    for x in notes:
        log('  note: ' + x)
    errors, notes = privacy_scan(pkg)
    if errors:
        die('the package names this machine\'s user or folders:\n  ' + '\n  '.join(errors[:40]))
    log('privacy scan: no user name, home folder or git identity in any file, no checkout path in a text file')
    for x in notes:
        log('  note (binary): ' + x)
    nsum = write_sums(pkg)
    zname = 'DW6-Overhaul-%s.zip' % VERSION
    zpath = os.path.join(out, zname)
    nz = make_zip(pkg, zpath, when)
    zsha = sha256(zpath)
    with open(zpath + '.sha256', 'w', encoding='ascii', newline='\n') as f:
        f.write('%s *%s\n' % (zsha, zname))
    with open(os.path.join(out, 'release.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'version': VERSION, 'commit': head, 'zip': zname, 'sha256': zsha, 'bytes': os.path.getsize(zpath),
                   'files': nz, 'python': ev, 'embed_sha256': sha256(embed),
                   'binaries': {b[0]: {'sha256': b[3], 'bytes': b[2], 'built': b[4]} for b in bins},
                   'ffmpeg': ffrec}, f, indent=1)
    log('package: %s (%d files, SHA256SUMS.txt lists %d)' % (pkg, nz, nsum))
    log('zip: %s  %d bytes (%.1f MB)\nsha256: %s' % (zpath, os.path.getsize(zpath), os.path.getsize(zpath) / 1e6, zsha))
    if a.no_test:
        return 0
    fails = run_test(zpath, out, a)
    log('self-test: %s' % ('passed' if not fails else 'FAILED: ' + '; '.join(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
