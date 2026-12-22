"""Shared readers for DW6 motion containers and the PS2/PC moveset tables.

Standard library only. See docs/re/moveset_tables.md.

Container (PC .bin/.bin2 and the PS2 entries 157-269):
    u32 count; u32 size[count]; header padded to ((count + 4) & ~3) * 4 bytes;
    sections back to back.
sec0 = action table (512 x 0x40), sec1 = attack table (192 x 0x40, slots 0x140+),
sec2 = body animation bank, sec3/sec4 = weapon-object animation banks A/B
(each bank is itself a container with 512 entries; size 0 = no animation).
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(HERE, '..', '..'))
PC_DIR = os.path.join(ROOT, 'extracted', 'pc', 'action', 'unit', 'motion')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ps2'))

REC = 0x40
N_ACT = 512
N_ATK = 192
ATK_BASE = 0x140
SENT = 0x1FF

# PS2 LINKDATA entry numbers (docs/formats/ps2_anim.md section 4)
PS2_SET_A = 157      # NPC copy, entry = 157 + set
PS2_SET_B = 222      # player copy, entry = 222 + set (set < 48)
PS2_SLOT6061 = 270   # 270 + k (k < 42, else 311): slots 60/61 (+ weapon A/B)
PS2_SLOT6263 = 312   # 312 + k (k < 42, else 353): slots 62/63 (+ weapon A/B)

NAMES = {20: 'Zhang He', 22: 'Cao Pi', 23: 'Taishi Ci', 27: 'Ling Tong', 30: 'Ma Chao', 40: 'Yue Ying'}
TARGETS = (20, 22, 23, 27, 30, 40)
# PtnData clone families (groups 4-11 share a row) plus PC duplicates: a PC table of one
# member is (nearly) a copy of the others', so leave-one-out drops the whole group.
# 35 (Dong Zhuo) has no PtnData family row but its PC tables match 17/25/32 (pairwise
# record identity 474-488/512 sec0), so it is grouped with them.
FAMILIES = [{7, 40}, {15, 38}, {17, 25, 32, 35}, {18, 26, 31}, {19, 21, 24, 27, 33},
            {20, 23, 28, 30}, {22, 29, 36}, {34, 37}]
# Characters whose PC tables are a conversion of their own PS2 tables (sets 41-46 are
# re-authored on PC and 39 is a stub; the six targets are PC clones of other movesets).
TRAIN_POOL = [k for k in list(range(39)) + [47] if k not in TARGETS]
# Weapon families whose weapon object always plays a bank animation (FUN_004e2330 & co.)
FLEX_FAMILIES = {2, 15, 38}


def family_of(k):
    for f in FAMILIES:
        if k in f:
            return set(f)
    return {k}


def split(data):
    """Return (sections, header_size, end_offset)."""
    n = struct.unpack_from('<I', data, 0)[0]
    sizes = struct.unpack_from('<%dI' % n, data, 4)
    off = hdr = ((n + 4) & ~3) * 4
    out = []
    for s in sizes:
        out.append(data[off:off + s])
        off += s
    return out, hdr, off


def sections(data):
    return split(data)[0]


def recs(sec):
    return [bytes(sec[i:i + REC]) for i in range(0, len(sec), REC)]


def u16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def empty(r):
    """A cleared action record: no flags and animation slot 0x1FF."""
    return not any(r[0:8]) and u32(r, 8) == SENT


def bank_slots(sec):
    if len(sec) < 16:
        return set()
    return {i for i, x in enumerate(sections(sec)) if len(x)}


def pc_path(k, ext='.bin'):
    for f in sorted(os.listdir(PC_DIR)):
        if f[:2] == '%02d' % k and f.endswith(ext) and f[2:3].isalpha():
            return os.path.join(PC_DIR, f)
    raise FileNotFoundError(k)


def pc_sections(k):
    return sections(open(pc_path(k), 'rb').read())


_ps2_cache = {}


def ps2_sections(entry):
    if entry not in _ps2_cache:
        import ps2fmt
        _ps2_cache[entry] = sections(ps2fmt.load(entry))
    return _ps2_cache[entry]


def cues(r):
    """sec0 +0x24: four (u16 id, u16 frame) timed cues; id or frame 0xFF = unused."""
    return [struct.unpack_from('<HH', r, 0x24 + 4 * i) for i in range(4)]


def live(cs):
    return [(i, f) for i, f in cs if i != 0xFF and f != 0xFF]


def pack_cues(r, cs):
    b = bytearray(r)
    cs = list(cs)[:4] + [(0xFF, 0xFF)] * (4 - len(cs))
    for i, (cid, fr) in enumerate(cs):
        struct.pack_into('<HH', b, 0x24 + 4 * i, cid, fr)
    return bytes(b)


class PS2Char:
    """PS2 tables and banks of motion set k (sets A and B)."""

    def __init__(self, k):
        self.k = k
        self.A = ps2_sections(PS2_SET_A + k)
        self.B = ps2_sections(PS2_SET_B + k) if k < 48 else self.A
        self.A0, self.B0 = recs(self.A[0]), recs(self.B[0])
        self.A1, self.B1 = recs(self.A[1]), recs(self.B[1])
        # merge rule: B (player copy), fall back to A where B is cleared
        self.M0 = [b if not empty(b) else a for a, b in zip(self.A0, self.B0)]
        self.from_A = [empty(b) and not empty(a) for a, b in zip(self.A0, self.B0)]
        self.wbank = {}
        for bi in (3, 4):
            self.wbank[bi] = bank_slots(self.A[bi]) | bank_slots(self.B[bi])
        self.body = bank_slots(self.A[2]) | bank_slots(self.B[2])
        # 6-section files: slots 60-63 (+ weapon-object animations for 60-63)
        self.extra = {}
        if k < 42:
            for base, slots in ((PS2_SLOT6061, (60, 61)), (PS2_SLOT6263, (62, 63))):
                s = ps2_sections(base + k)
                for j, slot in enumerate(slots):
                    self.extra[(2, slot)] = len(s[j]) > 0
                    self.extra[(3, slot)] = len(s) > 2 + j and len(s[2 + j]) > 0
                    self.extra[(4, slot)] = len(s) > 4 + j and len(s[4 + j]) > 0
                if any(len(x) >= 16 and x[:4] != b'Q\0\0\0' for x in s):
                    self.extra['non_anim_%d' % base] = True
        for (bi, slot), v in list(self.extra.items()):
            if isinstance(bi, int) and bi in (3, 4) and v:
                self.wbank[bi].add(slot)
            if bi == 2 and v:
                self.body.add(slot)

    def anim_frames(self, slot):
        for S in (self.B, self.A):
            sub = sections(S[2]) if len(S[2]) >= 16 else []
            if slot < len(sub) and len(sub[slot]) >= 12:
                return u32(sub[slot], 8)
        return None
