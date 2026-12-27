"""Files that several added officers share, put together from what each of them needs (used by mgr_mods.py).

Every officer is drawn alone, into the clean menu sheets (ui/station_e, charasel_e and name_e.lzp).  Here the pages of all of them
become one: what an officer changed is told from the clean page in pieces of 16 bytes, one DXT5 block, so any choice of
officers can be put together without drawing anything again.  A page that only added officers have stands on an empty one, and a page
number nobody uses is an empty 4 x 4 texture, as tools/newchars/art.py and tools/ui/horse_cards.py do it.

A changed page has a new checksum, and that is the name of its hi-res version in textures/ (<crc>_<format>_<w>x<h>.dds), so
these are put together the same way.  When the clean page has a larger version than the officer was drawn in, the officer's part is
enlarged.

ui/skill_tree.bin has one row for every officer.  It never gets shorter than it was: the game locks an officer without a row.
Standard library only.
"""
import os
import re
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
for _d in ('g1t', 'ui', 'ps3', 'linkdata'):
    _p = os.path.join(os.path.dirname(HERE), _d)
    if _p not in sys.path:
        sys.path.insert(1, _p)

SHEETS = 'ui/station_e.lzp', 'ui/charasel_e.lzp', 'ui/name_e.lzp'
TREE = 'ui/skill_tree.bin'
STEP = 16                               # bytes that belong together: one DXT5 block, or two DXT1 blocks, or four pixels
HOLDER = 4                              # width and height of a page that only keeps the number of the next one right
TREE_ROW, TREE_OFFICERS, TREE_ROWS = 49 * 8, 41, 50
# officer without files yet -> the officer whose tree is shown (kGuestTable in src/game/slot42_guests.h)
STAND_IN = {41: 17, 42: 16, 43: 10, 44: 39}
STAND_IN_ELSE = 16
STATION = 'ui/station_e.lzp'
# the unpacked sizes of station_e that src/game/ps2content.cpp takes for the pictures of the PS2 battles
STATION_SIZES = 20210636, 29123596, 31220764, 22307932, 41706572, 32793740, 43803740, 34890908
HORSES = 45                             # page of station_e with the king horses; the mythic weapons behind it are nothing without it
DDS_NAME = re.compile(r'textures/([0-9a-f]{8})_(\w+?)_(\d+)x(\d+)\.dds$')


class Page:
    def __init__(self, i, kind, name, w, h, data):
        self.i, self.kind, self.name, self.w, self.h, self.data = i, kind, name, w, h, bytes(data)
        self.crc = '%08x' % zlib.crc32(self.data)

    def file(self):
        return 'textures/%s_%s_%dx%d.dds' % (self.crc, self.name, self.w, self.h)

    def holder(self):
        return self.w == HOLDER and self.h == HOLDER


def unpack(path):
    import g1t_dump
    with open(path, 'rb') as f:
        return g1t_dump.unwrap(f.read())


def pages(bank):
    import g1t_dump
    return [Page(*t) for t in g1t_dump.textures(bank)]


def dds_scale(path, page):
    """How many times larger than the page the picture file is; 0 when it is no plain larger version of it."""
    with open(path, 'rb') as f:
        head = f.read(128)
    if len(head) < 128 or head[:4] != b'DDS ':
        return 0
    h, w = struct.unpack_from('<2I', head, 12)
    k = w // page.w
    whole = 128 + len(page.data) * k * k
    return k if k and (w, h) == (page.w * k, page.h * k) and os.path.getsize(path) == whole else 0


def changed(base, data):
    """The places [(from, to)] where data differs from base, in whole steps."""
    out = []
    big = 4096
    for at in range(0, len(data), big):
        if base[at:at + big] == data[at:at + big]:
            continue
        for k in range(at, min(at + big, len(data)), STEP):
            if base[k:k + STEP] != data[k:k + STEP]:
                if out and out[-1][1] == k:
                    out[-1][1] = k + STEP
                else:
                    out.append([k, k + STEP])
    return out


def merge(base, versions):
    """base with the changes of every version. A place that two of them changed keeps the later one."""
    out = bytearray(base)
    for data in versions:
        for a, b in changed(base, data):
            out[a:b] = data[a:b]
    return bytes(out)


def enlarge(page_name, w, h, places, data, k):
    """The changed places (from, to in bytes) of a w x h page k times as large, DXT5 or rgba8. Yields (byte offset in the
    large page, bytes)."""
    import g1t_dump
    from menghuo_art import Image, encode
    if page_name == 'rgba8':
        rows = {}
        for a, b in places:
            for at in range(a, b, 4):
                rows.setdefault(at // 4 // w, []).append(at // 4 % w)
        cells = [(min(xs), y, max(xs) + 1 - min(xs), 1) for y, xs in rows.items()]
        for x, y, n, _ in cells:
            line = b''.join(data[(y * w + i) * 4:(y * w + i) * 4 + 4] * k for i in range(x, x + n))
            for j in range(k):
                yield ((y * k + j) * w * k + x * k) * 4, line
        return
    across = w // 4
    blocks = sorted(n // STEP for a, b in places for n in range(a, b, STEP))
    # rectangles: rows of blocks that lie under one another
    todo, boxes = {}, []
    for n in blocks:
        todo.setdefault(n // across, []).append(n % across)
    for y in sorted(todo):
        x0, x1 = min(todo[y]), max(todo[y]) + 1
        if boxes and boxes[-1][3] == y and boxes[-1][0] <= x1 and x0 <= boxes[-1][2]:
            boxes[-1][0], boxes[-1][2], boxes[-1][3] = min(x0, boxes[-1][0]), max(x1, boxes[-1][2]), y + 1
        else:
            boxes.append([x0, y, x1, y + 1])
    for x0, y0, x1, y1 in boxes:
        raw = b''.join(data[(y * across + x0) * STEP:(y * across + x1) * STEP] for y in range(y0, y1))
        cw, ch = (x1 - x0) * 4, (y1 - y0) * 4
        im = Image.from_rgba(cw, ch, bytes(g1t_dump.decode('dxt5', cw, ch, raw))).resize(cw * k, ch * k)
        new, line = encode((im.w, im.h, im.tuples())), im.w // 4 * STEP
        for j in range(im.h // 4):
            yield ((y0 * k + j) * across * k + x0 * k) * STEP, new[j * line:(j + 1) * line]


def compose_bank(clean, versions):
    """clean: path of the bank as it is without any added officer. versions: [path of the same bank with one of them, ...] in
    layer order. Returns (the bank unpacked, [(new page, clean page or None, [page of each version or None])] of what changed)."""
    from stsel_art import append_textures, tex_record
    import battle_banners as bb
    stock = unpack(clean)
    ours, theirs = pages(stock), [pages(unpack(p)) for p in versions]
    out, more, report = bytearray(stock), [], []
    count = max(len(p) for p in [ours] + theirs)
    if os.path.basename(clean) == os.path.basename(STATION) and not any(len(p) > HORSES and not p[HORSES].holder() for p in [ours] + theirs):
        count = min(count, HORSES)
    while count > len(ours) and not any(len(p) >= count and not p[count - 1].holder() for p in theirs):
        count -= 1
    for i in range(count):
        mine = ours[i] if i < len(ours) else None
        got = [p[i] if i < len(p) and not (mine is None and p[i].holder()) else None for p in theirs]
        there = [p for p in got if p]
        if mine is None and not there:
            more.append(tex_record(8, HOLDER, HOLDER, bytes(16)))
            continue
        like = mine or there[0]
        if any((p.kind, p.w, p.h) != (like.kind, like.w, like.h) for p in there):
            raise ValueError('page %d of %s has two shapes' % (i, os.path.basename(clean)))
        data = merge(mine.data if mine else bytes(len(like.data)), [p.data for p in there])
        new = Page(i, like.kind, like.name, like.w, like.h, data)
        if mine is None:
            more.append(tex_record(like.kind, like.w, like.h, data))
        elif new.crc != mine.crc:
            o = bb.tex_offset(stock, i)
            out[o:o + len(data)] = data
        else:
            continue
        report.append((new, mine, got))
    out = bytes(out)
    return (append_textures(out, more) if more else out), report


def compose_textures(report, clean_file, version_files):
    """The hi-res versions of the changed pages. clean_file(rel) -> path or None; version_files: per version, {rel: path}.
    Returns {rel: bytes}."""
    out = {}
    for new, mine, got in report:
        base_path = clean_file(mine.file()) if mine else None
        scale = dds_scale(base_path, mine) if base_path else 0
        paths = [files.get(p.file()) if p else None for p, files in zip(got, version_files)]
        sizes = [dds_scale(p, page) if p else 0 for p, page in zip(paths, got)]
        if not scale and mine:
            continue                    # the page has no hi-res version, so its changed one gets none
        scale = scale or max(sizes)
        if not scale:
            continue
        head_path = base_path or next(p for p, k in zip(paths, sizes) if k == scale)
        with open(head_path, 'rb') as f:
            whole = f.read()
        head, base = whole[:128], whole[128:] if base_path else bytes(len(whole) - 128)
        big = bytearray(base)
        for page, path, k in zip(got, paths, sizes):
            if not page:
                continue
            small = mine.data if mine else bytes(len(page.data))
            if k:
                with open(path, 'rb') as f:
                    data = f.read()[128:]
            else:
                k, data = 1, page.data
            if k == scale:
                for a, b in changed(base, data):
                    big[a:b] = data[a:b]
                continue
            # drawn in another size than the page has now; around the officer that version may be empty
            for at, part in enlarge(page.name, page.w * k, page.h * k, scaled(changed(small, page.data), page, k), data, scale // k):
                big[at:at + len(part)] = part
        out[new.file()] = head + bytes(big)
    return out


def keep_larger(new, ours, old, theirs):
    """The picture `ours` of the page `new`, as large as `theirs` of the page `old`: what is the same on both comes from theirs, the
    rest is enlarged.  None when theirs is not the larger one."""
    k = dds_scale(ours, new)
    big = dds_scale(theirs, old)
    if not k or big <= k or big % k or (new.name, new.w, new.h) != (old.name, old.w, old.h):
        return None
    with open(theirs, 'rb') as f:
        whole = bytearray(f.read())
    places = changed(old.data, new.data)
    if places:
        with open(ours, 'rb') as f:
            data = f.read()[128:]
        for at, part in enlarge(new.name, new.w * k, new.h * k, scaled(places, new, k), data, big // k):
            whole[128 + at:128 + at + len(part)] = part
    return bytes(whole)


def scaled(places, page, k):
    """The places of a page in its version k times as large. A step is four pixels wide in both formats."""
    across, out = page.w // 4, set()
    for a, b in places:
        for n in range(a // STEP, b // STEP):
            x, y = n % across, n // across
            for j in range(k):
                line = (y * k + j) * across * k + x * k
                out.update(range(line, line + k))
    return [[n * STEP, n * STEP + STEP] for n in sorted(out)]


def tree_rows(blob):
    if len(blob) % TREE_ROW or len(blob) < TREE_OFFICERS * TREE_ROW:
        raise ValueError('%s has %d bytes, which is no number of rows' % (TREE, len(blob)))
    return [blob[o:o + TREE_ROW] for o in range(0, len(blob), TREE_ROW)]


def compose_tree(files, now):
    """files: {officer number: bytes of the tree file that has the officer's row}; now: the file in the game, or None."""
    old = tree_rows(now) if now else []
    given = {n: tree_rows(blob) for n, blob in files.items()}
    stock = (next(iter(given.values())) if given else old)[:TREE_OFFICERS]
    rows = list(stock)
    for n in range(TREE_OFFICERS, max(TREE_ROWS, len(old), *(k + 1 for k in given), 0)):
        rows.append(given[n][n] if n in given else old[n] if n < len(old) else stock[STAND_IN.get(n, STAND_IN_ELSE)])
    out = b''.join(rows)
    if now and len(out) < len(now):
        raise ValueError('%s would get shorter' % TREE)
    return out
