"""Write tools/manifest.tsv, the expected-output list build_all.py verifies against, from an installed mods folder.

    python -I tools/build_manifest.py [--mods "<game>\\mods"] [--extracted <extracted dir>] [--hash-heavy] [--out FILE]

One row per file: path under mods\\ (forward slashes), size, sha256, class, producing step (build_all.py ids).
mods\\textures (9.3 GB) and mods\\movie (7.9 GB) are only stat'ed unless --hash-heavy: their files come from
Real-ESRGAN or ffmpeg (classes gpu / encoder) or are straight disc copies (copy), which build_all checks by
size, so their sha256 column is '-' (the 360 copies would hash the same, but cost 7 GB of reads).
Known-stale installed files (build_all.STALE) take their expected bytes from the build output under
--extracted instead; backup files (build_all.IGNORE) are left out.
With a guest character installed (mods\\guests), files the present manifest does not know are left out (most are his)
and the shared ones (build_all.MOD_SHARED) keep their row: turn him off to renew them. Standard library only.
"""
import argparse
import fnmatch
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_all as B  # noqa: E402

HEAVY = ('textures/', 'movie/')


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    game = os.environ.get('DW6_GAME') or os.path.join(B.REPO, 'DW6 PC')
    ap.add_argument('--mods', default=os.path.join(game, 'mods'))
    ap.add_argument('--extracted', default=os.path.join(os.environ.get('DW6_ROOT') or B.REPO, 'extracted'))
    ap.add_argument('--hash-heavy', action='store_true', help='also sha256 textures/ and movie/ (17 GB of reads)')
    ap.add_argument('--out', default=B.MANIFEST)
    a = ap.parse_args(argv)
    table = B.installed_by()
    rows, unknown, stale, guest = [], [], [], []
    old = B.read_manifest(B.MANIFEST) if os.path.isdir(os.path.join(a.mods, 'guests')) else None
    for dp, dn, fn in os.walk(a.mods):
        dn.sort()
        for f in sorted(fn):
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, a.mods).replace('\\', '/')
            if any(fnmatch.fnmatch(rel, g) for g in B.IGNORE):
                continue
            if old is not None:
                if rel in B.MOD_SHARED and rel in old:
                    m = old[rel]
                    rows.append((rel, m['size'], m['sha256'], m['class'], m['step']))
                    guest.append(rel)
                    continue
                if rel not in old:
                    guest.append(rel)
                    continue
            src = p
            if rel in B.STALE:
                src = os.path.join(a.extracted, *B.STALE[rel].split('/')[1:])
                stale.append(rel)
            heavy = rel.startswith(HEAVY) and not a.hash_heavy
            digest = '-' if heavy else B.sha256(src)
            step = B.step_of(rel, table)
            if step == '?':
                unknown.append(rel)
            rows.append((rel, os.path.getsize(src), digest, B.file_class(rel), step))
    with open(a.out, 'w', encoding='utf-8', newline='\n') as o:
        o.write('# path under mods\\\tsize\tsha256 (- = not hashed)\tclass\tstep  (tools/build_manifest.py; classes: '
                'see tools/build_all.py)\n')
        for r in sorted(rows):
            o.write('%s\t%d\t%s\t%s\t%s\n' % r)
    by = {}
    for r in rows:
        by[(r[3], r[4])] = by.get((r[3], r[4]), 0) + 1
    print('%s: %d files, %.1f MB' % (a.out, len(rows), sum(r[1] for r in rows) / 2 ** 20))
    for (c, s), n in sorted(by.items(), key=lambda x: (x[0][1], x[0][0])):
        print('  %-18s %-10s %5d' % (s, c, n))
    if stale:
        print('expected bytes taken from the build output (installed copy stale): %s' % ', '.join(stale))
    if guest:
        print('guest characters installed: %d files left out or kept as they were in the manifest: %s' % (
            len(guest), ', '.join(guest)))
    if unknown:
        print('NOT PRODUCED BY ANY STEP (%d): %s' % (len(unknown), ', '.join(unknown[:20])))
    return 1 if unknown else 0


if __name__ == '__main__':
    sys.exit(main())
