"""What must not be in a release: files of the games, their texts, private notes, e-mail addresses.

  python -I tools/release/content_scan.py <package folder> [--game-text <folder of unpacked game files>] ...

make_release.py runs this on every package; the user name, home folder and checkout path are its own privacy_scan. With
--game-text it also reads the English texts of the unpacked game (extracted/pc) and looks for WORDS words in a row of them in
every text file. Exit code 1 when something was found. Nothing is written, no text of a game is printed. Standard library only.
"""
import argparse
import os
import re
import sys

PRIVATE_NAMES = {'todo.md', 'agent_brief.md', '.env', 'save.dat', 'save_ps2.dat', 'save_guests.dat', 'save_guests2.dat',
                 'save_outfits.dat', 'dw6overhaul.ini', 'dw6overhaul_music.ini', 'dw6overhaul.log', 'manager-settings.json', 'credentials.json'}
# the first bytes of the games' own files (and of pictures, sound and movies, which can only come from one)
GAME_MAGIC = [(b'_A1G', 'animation'), (b'_M1G', 'model'), (b'GT1G', 'texture'), (b'XF1G', 'effect'), (b'KSEF', 'PS2 effect'),
              (b'_L1G', 'music'), (b'G1TG', 'texture'), (b'G1M_', 'model'), (b'G1A_', 'animation'), (b'TIM2', 'PS2 texture'),
              (b'CLT2', 'PS2 palette'), (b'OggS', 'sound'), (b'RIFF', 'sound'), (b'DDS ', 'texture'), (b'\x89PNG', 'picture'),
              (b'\xff\xd8\xff', 'picture'), (b'\x30\x26\xb2\x75', 'movie'), (b'\x00\x00\x01\xba', 'movie'), (b'VAGp', 'sound')]
# the only places for files that are not text
BINARY_OK = re.compile(r'^(python/.*|bin/(dinput8\.dll|renodx-dynastywarriors6\.addon32|ffmpeg\.exe)|DW6 Overhaul\.exe|'
                       r'tools/fonts/[^/]+\.ttf)$')
# licence texts name their authors
MAIL_OK = re.compile(r'^(python/.*|licenses/.*|THIRD_PARTY_NOTICES\.md|(.*/)?(OFL-.*|LICENSE.*)|launcher/imgui/.*)$')
MAIL = re.compile(rb'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}')
MAIL_FINE = re.compile(rb'@(users\.noreply\.\w+|example\.(com|org))$|^noreply@', re.I)
FOLDER = re.compile(rb'(?<![A-Za-z0-9])[ABD-Z]:(?:\\\\|\\|/)(?!/)[A-Za-z0-9_][^\s"\'`,;)|]*')
WORDS = 8
WORD = re.compile(rb"[A-Za-z][A-Za-z']*")


def files(root):
    for folder, dirs, names in os.walk(root):
        dirs.sort()
        for n in sorted(names):
            p = os.path.join(folder, n)
            yield p, os.path.relpath(p, root).replace('\\', '/')


def runs(blob):
    """the rows of WORDS words in a text; a line break is a space"""
    words = [w.lower() for w in WORD.findall(blob)]
    return (b' '.join(words[i:i + WORDS]) for i in range(len(words) - WORDS + 1))


def game_texts(folders):
    """every row of WORDS words in the English texts of the unpacked game"""
    out = set()
    for folder in folders:
        for path, rel in files(folder):
            if not re.search(r'(_e\.(mes|bin)|sn_e\.bin)$', rel, re.I):
                continue
            with open(path, 'rb') as f:
                blob = f.read()
            for sentence in re.findall(rb'[\x20-\x7e\n\r]{40,}', blob):
                out.update(runs(sentence))
    return out


def scan(package, game_text=()):
    """(errors, notes) for the package folder"""
    errors, notes = [], []
    texts = game_texts(game_text)
    if game_text and len(texts) < 1000:
        errors.append('--game-text: no texts of the game found in %s' % ', '.join(game_text))
    for path, rel in files(package):
        with open(path, 'rb') as f:
            blob = f.read()
        if os.path.basename(rel).lower() in PRIVATE_NAMES:
            errors.append('%s: a private file' % rel)
        for magic, what in GAME_MAGIC:
            if blob.startswith(magic) and not BINARY_OK.match(rel):
                errors.append('%s: a %s file' % (rel, what))
        try:
            blob.decode('utf-8')
            text = b'\0' not in blob
        except UnicodeDecodeError:
            text = False
        if not text:
            if not BINARY_OK.match(rel):
                errors.append('%s: not a text file' % rel)
            continue
        if not MAIL_OK.match(rel):
            for m in MAIL.finditer(blob):
                if not MAIL_FINE.search(m.group()):
                    errors.append('%s, line %d: an e-mail address' % (rel, blob.count(b'\n', 0, m.start()) + 1))
        if not rel.startswith(('python/', 'licenses/')):
            found = {m.group() for m in FOLDER.finditer(blob)}
            if found:
                notes.append('%s: folders of a PC: %s' % (rel, ', '.join(sorted(x.decode('utf-8', 'replace') for x in found)[:4])))
        if texts:
            hits = sum(1 for r in set(runs(blob)) if r in texts)
            if hits:
                at = next(i for i, line in enumerate(blob.split(b'\n'), 1) if any(r in texts for r in runs(line))) \
                    if any(r in texts for line in blob.split(b'\n') for r in runs(line)) else 0
                errors.append('%s: text of the game, %d rows of %d words%s' % (rel, hits, WORDS, ', first in line %d' % at if at else ''))
    return errors, notes


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('package')
    ap.add_argument('--game-text', action='append', default=[])
    a = ap.parse_args(argv)
    errors, notes = scan(a.package, a.game_text)
    for line in notes:
        print('note: ' + line)
    for line in errors:
        print('FOUND: ' + line)
    print('content scan: %s' % ('%d found' % len(errors) if errors else 'nothing of the games, no private file, no e-mail address'))
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
