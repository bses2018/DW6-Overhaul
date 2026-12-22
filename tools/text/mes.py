"""Reader / writer for DW6 .mes string tables (PC ui/*.mes, PS2 STR entries 1459-1461).

Format (docs/formats/mes.md):
    u32 count
    u32 offset[count]        byte offset of string i from the start of the file
    char strings[]           NUL-terminated, Latin-1, stored back to back in index order
No padding, no alignment, no shared offsets: offset[0] = 4 + 4*count, offset[i+1] = end of string i + 1,
and the file ends at the last NUL.  The game parser (DW6_WIN.exe 0x572DE0) rebases the offsets in place
(offset += base) and keeps {base, count, table}; every fetch is `i < count ? table[i] : ""` (0x71E1FB).

Text form (`dump` / `pack`), UTF-8:
    === <index>            one header line per entry, in order, indexes 0..n-1
    <body>                 the string; a line feed in the string is a real line break
The body runs to the next header; exactly one trailing line feed is stripped.  Escapes inside a body:
    \\e = ESC (0x1B; the game uses ESC 'C' digit = colour, ESC 'R' = reset)
    \\r = CR, \\\\ = backslash, \\xNN = any other byte below 0x20 (none in the stock files).

    python -I mes.py info  FILE...           count / size / canonical check
    python -I mes.py test  [FILE...]          round-trip (bytes -> strings -> bytes, and -> text -> bytes);
                                              default: the 4 PC files and PS2 1459-1461
    python -I mes.py dump  FILE OUT.txt
    python -I mes.py pack  IN.txt OUT.mes
"""
import sys as _sys
_sys.dont_write_bytecode = True
import os
import re
import struct
import sys

ROOT = os.environ.get('DW6_ROOT') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
STOCK = [os.path.join(ROOT, 'extracted', 'pc', 'ui', n)
         for n in ('loading_e.mes', 'stsel_e.mes', 'snsel_e.mes', 'narration_e.mes')]
STOCK += [os.path.join(ROOT, 'extracted', 'ps2', '%04d.bin' % i) for i in (1459, 1460, 1461)]


class MesError(ValueError):
    pass


def parse(data, strict=True):
    """bytes -> [bytes].  strict: also require the canonical layout `build` writes."""
    if len(data) < 4:
        raise MesError('short file')
    n = struct.unpack_from('<I', data, 0)[0]
    if 4 + 4 * n > len(data):
        raise MesError('count %d does not fit in %d bytes' % (n, len(data)))
    offs = struct.unpack_from('<%dI' % n, data, 4)
    out, pos = [], 4 + 4 * n
    for i, o in enumerate(offs):
        e = data.find(b'\0', o)
        if o >= len(data) or e < 0:
            raise MesError('string %d at %#x is not NUL-terminated' % (i, o))
        if strict and o != pos:
            raise MesError('string %d at %#x, expected %#x (non-canonical layout)' % (i, o, pos))
        out.append(data[o:e])
        pos = e + 1
    if strict and pos != len(data):
        raise MesError('%d trailing bytes after the last string' % (len(data) - pos))
    return out


def build(strings):
    """[bytes|str] -> bytes in the canonical layout."""
    bs = [s.encode('latin1') if isinstance(s, str) else bytes(s) for s in strings]
    for i, s in enumerate(bs):
        if b'\0' in s:
            raise MesError('string %d contains NUL' % i)
    pos = 4 + 4 * len(bs)
    offs = []
    for s in bs:
        offs.append(pos)
        pos += len(s) + 1
    return struct.pack('<I%dI' % len(bs), len(bs), *offs) + b''.join(s + b'\0' for s in bs)


def load(path, strict=True):
    with open(path, 'rb') as f:
        return parse(f.read(), strict)


def save(path, strings):
    d = build(strings)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(d)
    return d


# ---------------------------------------------------------------- text form
def escape(b):
    out = []
    for c in b.decode('latin1'):
        o = ord(c)
        if c == '\\':
            out.append('\\\\')
        elif o == 0x1B:
            out.append('\\e')
        elif c == '\r':
            out.append('\\r')
        elif o < 0x20 and c != '\n':
            out.append('\\x%02X' % o)
        else:
            out.append(c)
    return ''.join(out)


_ESC = re.compile(r'\\(\\|e|r|x[0-9A-Fa-f]{2})')


def unescape(s):
    def rep(m):
        t = m.group(1)
        return {'\\': '\\', 'e': '\x1b', 'r': '\r'}.get(t) or chr(int(t[1:], 16))
    if re.search(r'\\(?!\\|e|r|x[0-9A-Fa-f]{2})', s.replace('\\\\', '')):
        raise MesError('bad escape in %r' % s[:60])
    return _ESC.sub(rep, s).encode('latin1')


_HDR = re.compile(r'^=== (\d+)$')


def to_text(strings):
    parts = []
    for i, s in enumerate(strings):
        body = escape(s)
        if any(_HDR.match(line) for line in body.split('\n')):
            raise MesError('string %d has a line that looks like a header' % i)
        parts.append('=== %d\n%s\n' % (i, body))
    return ''.join(parts)


def from_text(text):
    lines = text.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out, cur = [], None
    for line in lines:
        m = _HDR.match(line)
        if m:
            if cur is not None:
                out.append(cur)
            if int(m.group(1)) != len(out):
                raise MesError('header %s out of order (expected %d)' % (m.group(1), len(out)))
            cur = []
        elif cur is None:
            raise MesError('text before the first header')
        else:
            cur.append(line)
    if cur is not None:
        out.append(cur)
    return [unescape('\n'.join(b)) for b in out]


def read_text(path):
    with open(path, 'r', encoding='utf-8', newline='\n') as f:
        return from_text(f.read())


def write_text(path, strings):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(to_text(strings))


# ---------------------------------------------------------------- CLI
def roundtrip(path):
    d = open(path, 'rb').read()
    s = parse(d)
    ok1 = build(s) == d
    ok2 = build(from_text(to_text(s))) == d
    return len(s), len(d), ok1, ok2


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    cmd, args = argv[0], argv[1:]
    if cmd == 'test':
        bad = 0
        for p in args or STOCK:
            n, size, a, b = roundtrip(p)
            bad += not (a and b)
            print('%-5s %-5s n=%-4d %7d bytes  %s' % ('OK' if a else 'FAIL', 'OK' if b else 'FAIL', n, size,
                                                     os.path.relpath(p, ROOT)))
        print('all byte-identical' if not bad else '%d FAILED' % bad)
        return 1 if bad else 0
    if cmd == 'info':
        for p in args:
            d = open(p, 'rb').read()
            try:
                s = parse(d)
                state = 'canonical'
            except MesError as e:
                s = parse(d, strict=False)
                state = 'non-canonical: %s' % e
            print('%s: %d strings, %d bytes, longest %d, %d empty, %s' % (
                p, len(s), len(d), max(map(len, s)) if s else 0, sum(1 for x in s if not x), state))
        return 0
    if cmd == 'dump' and len(args) == 2:
        write_text(args[1], load(args[0], strict=False))
        return 0
    if cmd == 'pack' and len(args) == 2:
        save(args[1], read_text(args[0]))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
