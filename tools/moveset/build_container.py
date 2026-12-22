"""Assemble / disassemble a DW6 PC motion container (action/unit/motion/NNName.bin, .bin2).

Layout, as FUN_0050af60 reads it (docs/re/movesets.md section 3, docs/re/moveset_tables.md):

    u32 count = 5; u32 size[5]; zero pad to ((count + 4) & ~3) * 4 = 0x20 bytes
    sec0  action table   0x8000 (512 x 0x40)
    sec1  attack table   0x3000 (192 x 0x40)
    sec2  body animation bank          \\  each bank: u32 count = 512; u32 size[512];
    sec3  weapon-object animation bank A >  zero pad to 0x810 bytes; then the G1A of
    sec4  weapon-object animation bank B /  every slot back to back (size 0 = none)

Every shipped file is exactly this, with no gaps, zero padding only, and every G1A a
multiple of 16 bytes (checked by `roundtrip`).

usage:
  python -I build_container.py build <sec01.bin | sec0.bin,sec1.bin> <bank dir> <out.bin>
        <bank dir>/sec2/slotNNN.g1a (NNN = 000..511), same for sec3 and sec4, or the
        animation port's layout <prefix>_sec2/, <prefix>_sec3/, <prefix>_sec4/ (pass <prefix>).
        A missing or empty slotNNN.g1a means "no animation in this slot"; a missing bank
        directory means an empty bank (reported). A .g1a with another name is an error; non-.g1a files (index.json) are ignored. Prints the
        slot count per bank and warns if a sec0 +0x14/+0x18 names an empty weapon slot.
  python -I build_container.py split <in.bin> <out dir>
        writes <out dir>/sec01.bin and <out dir>/sec{2,3,4}/slotNNN.g1a (non-empty slots only)
  python -I build_container.py roundtrip [motion dir]
        splits and rebuilds every NN*.bin / NN*.bin2 and compares byte for byte
"""
import os
import re
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from dw6tables import PC_DIR, split  # noqa: E402

SEC0_SIZE = 0x8000
SEC1_SIZE = 0x3000
BANK_SLOTS = 512
BANKS = ('sec2', 'sec3', 'sec4')


def pack_container(parts):
    """count, sizes, zero pad to ((count + 4) & ~3) * 4, then the parts back to back."""
    n = len(parts)
    hdr = ((n + 4) & ~3) * 4
    head = struct.pack('<I%dI' % n, n, *[len(p) for p in parts])
    return head + b'\0' * (hdr - len(head)) + b''.join(parts)


def pack_bank(slots):
    """slots: list of 512 byte strings (b'' = empty)."""
    if len(slots) != BANK_SLOTS:
        raise ValueError('a bank has %d slots' % BANK_SLOTS)
    out = []
    for i, g in enumerate(slots):
        if len(g) % 16:
            # every shipped G1A is 16-byte aligned; keep the next entry aligned too
            sys.stderr.write('warning: slot %d is %d bytes, zero-padded to 16\n' % (i, len(g)))
            g = g + b'\0' * (-len(g) % 16)
        out.append(g)
    return pack_container(out)


NAME_RE = re.compile(r'^slot(\d{3})\.g1a$')


def read_bank_dir(d):
    """512 slots from d/slotNNN.g1a; d = None means an empty bank."""
    slots = [b''] * BANK_SLOTS
    if d is None:
        return slots
    for f in os.listdir(d):
        if not f.lower().endswith('.g1a'):
            continue            # e.g. the animation port's index.json
        m = NAME_RE.match(f)
        if not m or int(m.group(1)) >= BANK_SLOTS:
            raise ValueError('%s: unexpected file %r (want slot000.g1a .. slot511.g1a)' % (d, f))
        slots[int(m.group(1))] = open(os.path.join(d, f), 'rb').read()
    return slots


def find_bank_dirs(spec):
    """<dir>/sec2|sec3|sec4, or siblings <prefix>_sec2|_sec3|_sec4 (the animation port's layout)."""
    out = {}
    for b in BANKS:
        for cand in (os.path.join(spec, b), spec.rstrip('/\\') + '_' + b):
            if os.path.isdir(cand):
                out[b] = cand
                break
        else:
            out[b] = None
    if not any(out.values()):
        raise ValueError('no bank directory found for %r (tried <dir>/sec2 and <dir>_sec2)' % spec)
    return out


def check_refs(sec0, slots):
    """PC invariant: every sec0 +0x14/+0x18 names a non-empty slot of bank sec3/sec4."""
    bad = []
    for r in range(len(sec0) // 0x40):
        for off, b in ((0x14, 'sec3'), (0x18, 'sec4')):
            v = struct.unpack_from('<I', sec0, r * 0x40 + off)[0]
            if v != 0x1FF and (v >= BANK_SLOTS or not slots[b][v]):
                bad.append((r, b, v))
    return bad


def build(sec0, sec1, bank_dir, dirs=None, verbose=False):
    if len(sec0) != SEC0_SIZE or len(sec1) != SEC1_SIZE:
        raise ValueError('sec0 must be 0x8000 and sec1 0x3000 bytes')
    dirs = dirs or find_bank_dirs(bank_dir)
    slots = {b: read_bank_dir(dirs[b]) for b in BANKS}
    if verbose:
        for b in BANKS:
            print('%s: %s, %d slots' % (b, dirs[b] or '(none: empty bank)', sum(1 for g in slots[b] if g)))
        bad = check_refs(sec0, slots)
        if bad:
            print('WARNING: %d weapon-object refs name an empty slot, e.g. %s' %
                  (len(bad), ' '.join('%#x:%s[%d]' % x for x in bad[:8])))
    banks = [pack_bank(slots[b]) for b in BANKS]
    return pack_container([sec0, sec1] + banks)


def load_tables(spec):
    if ',' in spec:
        a, b = spec.split(',', 1)
        return open(a, 'rb').read(), open(b, 'rb').read()
    d = open(spec, 'rb').read()
    if len(d) != SEC0_SIZE + SEC1_SIZE:
        raise ValueError('%s: expected sec0+sec1 = 0xB000 bytes' % spec)
    return d[:SEC0_SIZE], d[SEC0_SIZE:]


def disassemble(data, out_dir):
    secs, hdr, end = split(data)
    if len(secs) != 5 or end != len(data):
        raise ValueError('not a 5-section motion container')
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, 'sec01.bin'), 'wb') as f:
        f.write(secs[0] + secs[1])
    for name, sec in zip(BANKS, secs[2:]):
        d = os.path.join(out_dir, name)
        os.makedirs(d, exist_ok=True)
        slots, _, bend = split(sec)
        if len(slots) != BANK_SLOTS or bend != len(sec):
            raise ValueError('%s is not a 512-slot bank' % name)
        for i, g in enumerate(slots):
            if g:
                with open(os.path.join(d, 'slot%03d.g1a' % i), 'wb') as f:
                    f.write(g)


def roundtrip(motion_dir):
    files = sorted(f for f in os.listdir(motion_dir)
                   if f[:2].isdigit() and (f.endswith('.bin') or f.endswith('.bin2')))
    ok = bad = 0
    tmp = tempfile.mkdtemp(prefix='dw6_motion_rt_')
    try:
        for f in files:
            data = open(os.path.join(motion_dir, f), 'rb').read()
            d = os.path.join(tmp, f)
            disassemble(data, d)
            s0, s1 = load_tables(os.path.join(d, 'sec01.bin'))
            again = build(s0, s1, d)
            if again == data:
                ok += 1
            else:
                bad += 1
                print('MISMATCH', f, len(data), len(again))
            shutil.rmtree(d)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('%d files byte-identical, %d differ' % (ok, bad))
    return bad == 0


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    cmd = argv[0]
    if cmd == 'build' and len(argv) == 4:
        s0, s1 = load_tables(argv[1])
        data = build(s0, s1, argv[2], verbose=True)
        if os.path.dirname(argv[3]):
            os.makedirs(os.path.dirname(argv[3]), exist_ok=True)   # a fresh work folder has no build/ yet
        with open(argv[3], 'wb') as f:
            f.write(data)
        print('wrote %s (%d bytes)' % (argv[3], len(data)))
    elif cmd == 'split' and len(argv) == 3:
        disassemble(open(argv[1], 'rb').read(), argv[2])
        print('split %s -> %s' % (argv[1], argv[2]))
    elif cmd == 'roundtrip':
        return 0 if roundtrip(argv[1] if len(argv) > 1 else PC_DIR) else 1
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
