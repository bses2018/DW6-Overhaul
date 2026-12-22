"""Reader/writer for DW6 scenario files (PC scenario/NNsn_e.bin, PS2 LINKDATA 65-127).

Standard library only.  See docs/re/scenario_port.md for the format.

    load_pc(n) / load_ps2(n)   -> bytes
    split(data)                -> [bytes] x 11 sections
    join(sections)             -> bytes (4-byte aligned, PC layout)
    parse_events(sec5)         -> [Event]
    build_events(events)       -> bytes (sec 5)
    parse_strtab(sec)          -> [bytes]   (sec 6 / sec 8)
    build_strtab([bytes])      -> bytes
    parse_objectives(sec10)    -> dict (raw words + strings)

Event script (sec 5), from FUN_00546990 (relocation), FUN_0053ce60 (conditions) and
FUN_00540000 (actions) in DW6_WIN.exe:

    u32 n, u32 off[n]                       offsets relative to sec 5 start
    event: u32 id, u32 priority (7000 ...), u32 condA, u32 condB,
           u32 nActA, u32 actA, u32 nActB, u32 actB    (condA/condB/actA/actB = offsets)
    condition: u32 op, u32 negate, args...  (99998 = AND, 99999 = OR:
               [op, neg, nchildren, ndwords, children...])
    action:    u32 op, args...
"""
import os
import struct

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PC_DIR = os.path.join(ROOT, 'extracted', 'pc', 'scenario')
PS2_DIR = os.path.join(ROOT, 'extracted', 'ps2')
NSEC = 11

# condition opcode -> total size in dwords (FUN_0053ce60); 99998/99999 are variable
COND_SIZE = {0: 4, 10: 6, 20: 5, 30: 4, 40: 2, 50: 4, 60: 3, 70: 4, 80: 4, 90: 5, 100: 6,
             110: 8, 120: 4, 130: 7, 140: 6, 150: 8, 160: 7, 170: 6, 180: 4, 190: 4,
             270: 4, 290: 4, 300: 5, 310: 4, 320: 5, 330: 2, 10000: 4, 10001: 6}
GROUP_AND, GROUP_OR = 99998, 99999
# PS2-only condition opcodes, sizes inferred from the group dword counts (unique solution).
PS2_COND_SIZE = {340: 6, 350: 4, 360: 8, 370: 7, 380: 5}

# action opcode -> total size in dwords (FUN_00540000)
ACT_SIZE = {0: 2, 10: 3, 20: 6, 30: 3, 40: 3, 50: 2, 60: 2, 70: 2, 90: 2, 100: 2, 110: 2,
            120: 3, 130: 3, 140: 3, 150: 2, 160: 2, 170: 2, 190: 2, 200: 2, 210: 4, 220: 12,
            230: 4, 240: 2, 250: 3, 260: 4, 270: 3, 280: 3, 290: 3, 300: 5, 310: 4, 320: 9,
            330: 3, 340: 4, 350: 3, 380: 2, 390: 4, 400: 3, 410: 2, 420: 2, 430: 5, 440: 3,
            450: 3, 460: 3, 470: 3, 480: 3, 490: 3, 500: 3, 510: 3, 520: 3, 530: 2, 540: 2,
            550: 2, 560: 3, 570: 2, 580: 1, 590: 3, 600: 3,
            10000: 8, 10001: 5, 10002: 4, 10003: 4, 10004: 5}

# PS2-only action opcodes (not in the PC dispatcher).  Sizes inferred from the PS2 data:
# every occurrence in the 63 PS2 scenarios admits exactly one size that makes the action
# list end at the next pointer.
PS2_ACT_SIZE = {620: 3, 630: 3, 640: 2, 650: 4, 660: 12, 670: 4, 680: 5, 690: 4, 700: 3,
                710: 3, 720: 3, 730: 2, 740: 2}


def load_pc(n):
    return open(os.path.join(PC_DIR, '%02dsn_e.bin' % n), 'rb').read()


def load_ps2(n):
    return open(os.path.join(PS2_DIR, '%04d.bin' % (65 + n)), 'rb').read()


def split(d):
    n = struct.unpack_from('<I', d, 0)[0]
    if n != NSEC:
        raise ValueError('expected %d sections, got %d' % (NSEC, n))
    out = []
    for i in range(n):
        o, z = struct.unpack_from('<II', d, 4 + 8 * i)
        if o + z > len(d):
            raise ValueError('section %d out of range' % i)
        out.append(d[o:o + z])
    return out


def section_table(d):
    n = struct.unpack_from('<I', d, 0)[0]
    return [struct.unpack_from('<II', d, 4 + 8 * i) for i in range(n)]


def join(secs):
    """Rebuild the container: u32 n, {off,size}[n], sections 4-byte aligned, zero padding."""
    hdr = 4 + 8 * len(secs)
    out = bytearray(hdr)
    struct.pack_into('<I', out, 0, len(secs))
    for i, s in enumerate(secs):
        while len(out) % 4:
            out.append(0)
        struct.pack_into('<II', out, 4 + 8 * i, len(out), len(s))
        out += s
    while len(out) % 4:
        out.append(0)
    return bytes(out)


def words(b):
    return list(struct.unpack('<%di' % (len(b) // 4), b[:len(b) // 4 * 4]))


# ---------------------------------------------------------------- events
class Cond:
    __slots__ = ('op', 'w', 'kids')

    def __init__(self, op, w, kids=None):
        self.op, self.w, self.kids = op, w, kids  # w = full dword list for leaves / group header

    def size(self):
        if self.kids is None:
            return len(self.w)
        return 4 + sum(k.size() for k in self.kids)


class Event:
    __slots__ = ('id', 'prio', 'condA', 'condB', 'actA', 'actB')


def parse_cond(w, i, sizes=COND_SIZE):
    op = w[i]
    if op in (GROUP_AND, GROUP_OR):
        nkids, ndw = w[i + 2], w[i + 3]
        j, end, kids = i + 4, i + 4 + ndw, []
        while j < end:
            c, j = parse_cond(w, j, sizes)
            kids.append(c)
        if j != end or len(kids) != nkids:
            raise ValueError('group at %d: %d kids/%d dwords, parsed %d/%d' % (i, nkids, ndw, len(kids), j - i - 4))
        return Cond(op, w[i:i + 4], kids), end
    if op not in sizes:
        raise ValueError('unknown condition op %d at dword %d' % (op, i))
    n = sizes[op]
    return Cond(op, w[i:i + n]), i + n


def parse_actions(w, i, count, sizes=ACT_SIZE):
    out = []
    for _ in range(count):
        op = w[i]
        if op not in sizes:
            raise ValueError('unknown action op %d at dword %d' % (op, i))
        n = sizes[op]
        out.append(list(w[i:i + n]))
        i += n
    return out, i


def parse_events(sec, ps2=False):
    sizes = {**ACT_SIZE, **PS2_ACT_SIZE} if ps2 else ACT_SIZE
    csizes = {**COND_SIZE, **PS2_COND_SIZE} if ps2 else COND_SIZE
    w = words(sec)
    n = w[0]
    offs = w[1:1 + n]
    evs = []
    for k, o in enumerate(offs):
        end = offs[k + 1] if k + 1 < n else len(sec)
        b = o // 4
        e = Event()
        e.id, e.prio, ca, cb, na, aa, nb, ab = w[b:b + 8]
        pos = b + 8
        if ca != pos * 4:
            raise ValueError('event %d: condA at %d, expected %d' % (k, ca, pos * 4))
        e.condA, pos = parse_cond(w, pos, csizes)
        if cb != pos * 4:
            raise ValueError('event %d: condB at %d, expected %d' % (k, cb, pos * 4))
        e.condB, pos = parse_cond(w, pos, csizes)
        if aa != pos * 4:
            raise ValueError('event %d: actA at %d, expected %d' % (k, aa, pos * 4))
        e.actA, pos = parse_actions(w, pos, na, sizes)
        if ab != pos * 4:
            raise ValueError('event %d: actB at %d, expected %d' % (k, ab, pos * 4))
        e.actB, pos = parse_actions(w, pos, nb, sizes)
        if pos * 4 != end:
            raise ValueError('event %d: parsed to %d, record ends at %d' % (k, pos * 4, end))
        evs.append(e)
    return evs


def cond_words(c):
    if c.kids is None:
        return list(c.w)
    body = []
    for k in c.kids:
        body += cond_words(k)
    return [c.op, c.w[1], len(c.kids), len(body)] + body


def build_events(evs):
    n = len(evs)
    out = [n] + [0] * n
    for k, e in enumerate(evs):
        base = len(out)
        out[1 + k] = base * 4
        ca = cond_words(e.condA)
        cb = cond_words(e.condB)
        aa = [x for a in e.actA for x in a]
        ab = [x for a in e.actB for x in a]
        p = base + 8
        hdr = [e.id, e.prio, p * 4, (p + len(ca)) * 4, len(e.actA), (p + len(ca) + len(cb)) * 4,
               len(e.actB), (p + len(ca) + len(cb) + len(aa)) * 4]
        out += hdr + ca + cb + aa + ab
    return struct.pack('<%di' % len(out), *out)


def walk_conds(c):
    """Yield leaf conditions."""
    if c.kids is None:
        yield c
    else:
        for k in c.kids:
            yield from walk_conds(k)


# ---------------------------------------------------------------- strings
def parse_strtab(sec):
    n = struct.unpack_from('<I', sec, 0)[0]
    offs = struct.unpack_from('<%dI' % n, sec, 4)
    return [sec[o:sec.index(b'\0', o)] for o in offs]


def build_strtab(strs):
    n = len(strs)
    out = bytearray(4 + 4 * n)
    struct.pack_into('<I', out, 0, n)
    for i, s in enumerate(strs):
        struct.pack_into('<I', out, 4 + 4 * i, len(out))
        out += s + b'\0'
    return bytes(out)
