"""Offline test of the checks before a release (tools/release/content_scan.py, check_settings.py, the lists of make_release.py).

  python -I tests/release_test.py

Uses made-up files in a temporary folder; needs no game.
"""
import os
import re
import sys
import tempfile

sys.dont_write_bytecode = True
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tools', 'release'))
import check_settings  # noqa: E402
import content_scan as S  # noqa: E402
import make_release as R  # noqa: E402

FAILED = []


def check(what, ok):
    if not ok:
        FAILED.append(what)
        print('FAIL ' + what)


def put(root, rel, data):
    path = os.path.join(root, *rel.split('/'))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def main():
    line = b'One made up sentence that the test calls a text of the game, long enough to be found.'
    with tempfile.TemporaryDirectory() as t:
        clean, game = os.path.join(t, 'clean'), os.path.join(t, 'game')
        put(clean, 'README.md', b'Nothing here. Write to x@users.noreply.local. See C:\\Games\\DW6.\n')
        put(clean, 'bin/dinput8.dll', b'MZ\0\xff')
        put(clean, 'python/x.pyd', b'MZ\0\xff')
        put(clean, 'tools/fonts/A.ttf', b'\0\1\0\0\xff')
        put(clean, 'THIRD_PARTY_NOTICES.md', b'by somebody@example.net')
        filler = b'\0'.join(b' '.join(b'%c%c%c' % (97 + i % 26, 97 + i // 26 % 26, 97 + k) for k in range(12)) for i in range(400))
        put(game, 'ui/snsel_e.mes', b'\2\0\0\0' + line + b'\0' + filler)
        errors, notes = S.scan(clean, [game])
        check('a clean package: %s' % errors, not errors and not notes)
        for rel, data, word in (
                ('docs/TODO.md', b'x', 'private'), ('save.dat', b'x', 'private'), ('tools/a.bin', b'GT1G0600', 'texture'),
                ('tools/b.g1m', b'\x01\0\xff', 'not a text'), ('docs/pic.txt', b'\x89PNG\r\n', 'picture'),
                ('docs/c.md', b'mail somebody@example.net', 'e-mail'), ('bin/other.exe', b'MZ\0\xff', 'not a text'),
                ('docs/d.md', b'He says: "one MADE up sentence\nthat the test calls a text of it"', 'text of the game')):
            bad = os.path.join(t, 'bad')
            put(bad, rel, data)
            errors, _ = S.scan(bad, [game])
            check('%s must be found: %s' % (rel, errors), any(word in e for e in errors))
            os.remove(os.path.join(bad, *rel.split('/')))
        put(clean, 'docs/e.md', b'the work is in A:\\work\\x')
        check('a folder of a PC is a note', S.scan(clean)[1] and not S.scan(clean)[0])
        check('no texts in the folder of the game', any('--game-text' in e for e in S.scan(clean, [clean])[0]))
    for rel in ('docs/TODO.md', 'docs/release_notes_draft.md', 'docs/release_checklist.md'):
        check(rel + ' stays private', rel in R.PRIVATE)
    check('dw6tex.exe is no download', all('dw6tex' not in b[0] for b in R.BINARIES))
    check('settings and features.md', check_settings.main() == 0)
    # The launcher tells the golden cards by the size of station_e, as the installer does.
    with open(os.path.join(REPO, 'tools', 'manager', 'mgr_sheets.py'), encoding='utf-8') as f:
        sizes = re.search(r'^STATION_SIZES = (.*)', f.read(), re.M)[1].split(', ')
    with open(os.path.join(REPO, 'launcher', 'src', 'app.cpp'), encoding='utf-8') as f:
        there = re.findall(r'head\[2\] == (\d+)', f.read())
    check('the launcher knows every size of station_e: %s, %s' % (sizes[2:], there), sorted(sizes[2:]) == sorted(there))
    print('release_test: %s' % ('%d failed' % len(FAILED) if FAILED else 'all passed'))
    return 1 if FAILED else 0


if __name__ == '__main__':
    sys.exit(main())
