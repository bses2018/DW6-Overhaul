"""Texture packs for the DW6 Overhaul manager: the layout, the pack manifest, reading and checking.

A pack is normally ONE zip (the author's pack, for Nexus Mods); make_pack.py --part-mb can still split it into
PARTS for hosts with a file-size cap. Each part is a .zip (read with zipfile), a .7z (read with an external 7z.exe, which the
standard library lacks) or an unpacked folder. Every part has the same layout:

    dw6pack.json                     the part's manifest (below)
    README.txt                       how to install it, with the manager or by hand
    mods/textures/<key>.dds          files exactly where they go under <game>\\mods\\ (untagged files)
    mods/textures/aliases.txt
    mods/renbu_aura/...
    ps2_only/mods/ui/..., .../ps2/...  hi-res PS2 art (tagged "ps2"), and PS2-only textures
    ps2_only/mods/movie/movie254.wmv   an upscaled movie (tagged "ps2")

Because mods/ mirrors the game folder, extracting it into the game folder by hand also works, and installs
only what works without the PS2 content: the "ps2" files sit apart under ps2_only/ (some replace menu banks
that only the PS2 content uses). The manager checks every file, keeps a backup of what it replaces, adds the
ps2_only files when the PS2 content is installed, and can uninstall.

dw6pack.json:
    {"format": 1,
     "pack": "dw6-overhaul-hires",            id shared by all parts of one pack
     "title": "DW6 Overhaul hi-res textures",
     "version": "2026.12.21",
     "part": "officer", "part_index": 1, "parts": 7,
     "files": [{"path": "textures/0a1b2c3d_dxt5_512x512.dds",   relative to mods\\, forward slashes
                "size": 1398256, "sha256": "...",
                "ps2": false}, ...]}                            true: made from the PS2 disc's data

An add-on is a pack of its own with the same id and only the files that are new or larger. Both can lie in one folder, or go in one
after the other in any order: the larger version of a picture stays (Manager._copy).

"ps2": true files are installed only when the player has given a valid PS2 disc and installs the PS2 content
(the PS2 lock). Paths must stay under the known folders (ALLOWED), with no "..", drive or absolute parts.
tools/manager/make_pack.py writes packs in this format. Standard library only.
"""
import hashlib
import json
import os
import shutil
import subprocess
import zipfile

MANIFEST = 'dw6pack.json'
FORMAT = 1
PS2_ROOT = 'ps2_only/mods/'   # inside a part: the files tagged "ps2" (installed only with the PS2 content)
ALLOWED = ('textures/', 'renbu_aura/', 'ui/', 'ps2/ui/', 'ps2/stage/briefing/', 'movie/')
ARCHIVES = ('.zip', '.7z')


class PackError(Exception):
    pass


def safe_rel(p):
    """The path if it is a safe relative path under one of the ALLOWED folders, else None."""
    if not isinstance(p, str) or not p or '\\' in p or p.startswith('/') or ':' in p:
        return None
    parts = p.split('/')
    if any(x in ('', '.', '..') for x in parts):
        return None
    return p if p.startswith(ALLOWED) else None


def find_7z():
    for c in (shutil.which('7z'), shutil.which('7za'), r'C:\Program Files\7-Zip\7z.exe', r'C:\Program Files (x86)\7-Zip\7z.exe'):
        if c and os.path.isfile(c):
            return c
    return None


def check_manifest(m, where):
    if not isinstance(m, dict) or m.get('format') != FORMAT:
        raise PackError('%s: not a DW6 Overhaul pack manifest (format %r)' % (where, m.get('format') if isinstance(m, dict) else None))
    files = m.get('files')
    if not isinstance(files, list) or not files:
        raise PackError('%s: the manifest lists no files' % where)
    seen = set()
    for f in files:
        rel = safe_rel(f.get('path'))
        if not rel:
            raise PackError('%s: path not allowed in a pack: %r' % (where, f.get('path')))
        if rel in seen:
            raise PackError('%s: %s listed twice' % (where, rel))
        seen.add(rel)
        if not isinstance(f.get('size'), int) or not isinstance(f.get('sha256'), str) or len(f['sha256']) != 64:
            raise PackError('%s: %s has no size/sha256' % (where, rel))
    return m


class Part:
    """One part of a pack: kind 'zip', '7z' or 'dir'."""

    def __init__(self, path):
        self.path = path
        self.kind = 'dir' if os.path.isdir(path) else os.path.splitext(path)[1].lower().lstrip('.')
        self._zip = None
        self._dir = path if self.kind == 'dir' else None
        if self.kind == 'zip':
            try:
                self._zip = zipfile.ZipFile(path)
                raw = self._zip.read(MANIFEST)
            except (zipfile.BadZipFile, KeyError, OSError) as ex:
                raise PackError('%s: not a pack archive (%s)' % (path, ex))
        elif self.kind == '7z':
            seven = find_7z()
            if not seven:
                raise PackError('%s: .7z parts need 7-Zip (7z.exe) installed; or unpack the part and choose '
                                'the folder' % path)
            r = subprocess.run([seven, 'e', '-so', path, MANIFEST], capture_output=True)
            if r.returncode or not r.stdout:
                raise PackError('%s: no %s inside (7z exit %d)' % (path, MANIFEST, r.returncode))
            raw = r.stdout
        elif self.kind == 'dir':
            p = os.path.join(path, MANIFEST)
            if not os.path.isfile(p):
                raise PackError('%s: no %s in this folder' % (path, MANIFEST))
            raw = open(p, 'rb').read()
        else:
            raise PackError('%s: a pack part must be .zip, .7z or a folder' % path)
        try:
            m = json.loads(raw.decode('utf-8'))
        except (UnicodeDecodeError, ValueError) as ex:
            raise PackError('%s: %s is not valid JSON (%s)' % (path, MANIFEST, ex))
        self.manifest = check_manifest(m, path)
        self.files = self.manifest['files']
        self._ps2 = {f['path']: bool(f.get('ps2')) for f in self.files}

    def arc(self, rel):
        """Where a file sits inside the part: PS2-tagged files under ps2_only/mods/ (so unpacking a part straight
        into the game folder installs only what works without the PS2 content), the rest under mods/."""
        return (PS2_ROOT if self._ps2.get(rel) else 'mods/') + rel

    @property
    def label(self):
        m = self.manifest
        return '%s %s part %s (%s)' % (m.get('title') or m.get('pack'), m.get('version', ''),
                                       m.get('part', '?'), os.path.basename(self.path))

    def prepare(self, tmp_root, log=print):
        """7z parts are unpacked into tmp_root first (zipfile reads .zip directly)."""
        if self.kind != '7z' or self._dir:
            return
        d = os.path.join(tmp_root, 'pack7z', os.path.splitext(os.path.basename(self.path))[0])
        os.makedirs(d, exist_ok=True)
        log('unpacking %s with 7-Zip into %s' % (self.path, d))
        r = subprocess.run([find_7z(), 'x', '-y', '-o' + d, self.path], stdout=subprocess.DEVNULL)
        if r.returncode:
            raise PackError('%s: 7z failed (%d)' % (self.path, r.returncode))
        self._dir = d

    def open(self, rel):
        if self._zip is not None:
            try:
                return self._zip.open(self.arc(rel))
            except KeyError:
                raise PackError('%s: %s listed but not in the archive' % (self.path, self.arc(rel)))
        if not self._dir:
            raise PackError('%s: call prepare() first' % self.path)
        p = os.path.join(self._dir, *self.arc(rel).split('/'))
        if not os.path.isfile(p):
            raise PackError('%s: %s listed but missing' % (self.path, self.arc(rel)))
        return open(p, 'rb')

    def cleanup(self):
        if self._zip is not None:
            self._zip.close()
        if self.kind == '7z' and self._dir and os.path.basename(os.path.dirname(self._dir)) == 'pack7z':
            shutil.rmtree(self._dir, ignore_errors=True)    # our own unpack folder only (no junctions in it)
            self._dir = None


def open_pack(path):
    """[Part] for a pack path: one archive, an unpacked part folder, or a folder of parts."""
    if not path or not os.path.exists(path):
        raise PackError('pack not found: %s' % path)
    if os.path.isfile(path) or os.path.isfile(os.path.join(path, MANIFEST)):
        parts = [Part(path)]
    else:
        cands = sorted(os.path.join(path, n) for n in os.listdir(path)
                       if n.lower().endswith(ARCHIVES) or os.path.isfile(os.path.join(path, n, MANIFEST)))
        if not cands:
            raise PackError('%s: no pack parts (.zip, .7z or folders with %s) here' % (path, MANIFEST))
        parts = [Part(p) for p in cands]
    ids = {p.manifest.get('pack') for p in parts}
    if len(ids) > 1:
        raise PackError('%s: parts of different packs mixed: %s' % (path, ', '.join(sorted(map(str, ids)))))
    return parts


def summary(parts):
    n = sum(len(p.files) for p in parts)
    ps2 = sum(1 for p in parts for f in p.files if f.get('ps2'))
    size = sum(f['size'] for p in parts for f in p.files)
    return {'parts': len(parts), 'files': n, 'ps2_files': ps2, 'bytes': size,
            'title': parts[0].manifest.get('title') or parts[0].manifest.get('pack'),
            'version': parts[0].manifest.get('version', '')}


def copy_checked(src, dst_tmp, size, digest):
    """Stream src into dst_tmp, checking size and sha256. Raises PackError on a mismatch."""
    h = hashlib.sha256()
    n = 0
    with open(dst_tmp, 'wb') as o:
        for b in iter(lambda: src.read(1 << 20), b''):
            h.update(b)
            n += len(b)
            o.write(b)
    if n != size or h.hexdigest() != digest:
        os.remove(dst_tmp)
        raise PackError(('%d bytes, expected %d' % (n, size) if n != size else 'checksum mismatch') +
                        ': damaged download? Download that part again')
