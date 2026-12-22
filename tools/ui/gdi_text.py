"""Anti-aliased text coverage masks from Windows GDI (ctypes, stdlib only).

    mask(text, face, height, weight=700, italic=False, ss=4) -> (w, h, bytes, x0, base)  coverage 0-255

x0 = pen start relative to the left edge of the trimmed box, base = baseline row in the trimmed box.

Renders white-on-black at ss x the requested height into a 32-bit DIB with ANTIALIASED_QUALITY, then box-
downsamples by ss.  The box is the text extent plus a margin, so overhanging script glyphs are not clipped.

The fonts shipped in tools/fonts (Courgette, Varela Round: SIL Open Font License, see the OFL-*.txt files there)
are loaded for this process only (AddFontResourceExW, FR_PRIVATE) when this module is imported, so they need not
be installed. GDI silently draws another font for a face it does not have: for a shipped face that is an error,
for the others (Windows fonts) a warning on stderr.
"""
import ctypes
import os
import struct
import sys
from ctypes import wintypes

gdi32 = ctypes.WinDLL('gdi32')
user32 = ctypes.WinDLL('user32')


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [('biSize', wintypes.DWORD), ('biWidth', wintypes.LONG), ('biHeight', wintypes.LONG),
                ('biPlanes', wintypes.WORD), ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD),
                ('biSizeImage', wintypes.DWORD), ('biXPelsPerMeter', wintypes.LONG),
                ('biYPelsPerMeter', wintypes.LONG), ('biClrUsed', wintypes.DWORD), ('biClrImportant', wintypes.DWORD)]


class TEXTMETRICW(ctypes.Structure):
    _fields_ = [('tmHeight', wintypes.LONG), ('tmAscent', wintypes.LONG), ('tmDescent', wintypes.LONG),
                ('_rest', ctypes.c_byte * 48)]


class SIZE(ctypes.Structure):
    _fields_ = [('cx', wintypes.LONG), ('cy', wintypes.LONG)]


gdi32.CreateFontW.restype = wintypes.HANDLE
gdi32.CreateFontW.argtypes = [ctypes.c_int] * 5 + [wintypes.DWORD] * 8 + [wintypes.LPCWSTR]
gdi32.CreateCompatibleDC.restype = wintypes.HANDLE
gdi32.CreateCompatibleDC.argtypes = [wintypes.HANDLE]
gdi32.CreateDIBSection.restype = wintypes.HANDLE
gdi32.CreateDIBSection.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
                                   wintypes.HANDLE, wintypes.DWORD]
gdi32.SelectObject.restype = wintypes.HANDLE
gdi32.SelectObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
gdi32.DeleteDC.argtypes = [wintypes.HANDLE]
gdi32.SetTextColor.argtypes = [wintypes.HANDLE, wintypes.DWORD]
gdi32.SetBkMode.argtypes = [wintypes.HANDLE, ctypes.c_int]
gdi32.TextOutW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_int, wintypes.LPCWSTR, ctypes.c_int]
gdi32.GetTextExtentPoint32W.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(SIZE)]
gdi32.GdiFlush.argtypes = []
gdi32.GetTextMetricsW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
gdi32.GetTextFaceW.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPWSTR]
gdi32.AddFontResourceExW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p]

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'fonts')   # tools/fonts
FR_PRIVATE = 0x10


SHIPPED_FACES = set()     # family names (lower case) of the font files loaded from tools/fonts
_warned = set()


def family_name(path):
    """The family name (name id 1, Windows platform) of a TrueType/OpenType file, or None."""
    try:
        d = open(path, 'rb').read()
        for i in range(struct.unpack_from('>H', d, 4)[0]):
            tag, _, off, _ = struct.unpack_from('>4sIII', d, 12 + 16 * i)
            if tag == b'name':
                _, cnt, so = struct.unpack_from('>HHH', d, off)
                for k in range(cnt):
                    pid, _, _, nid, ln, o = struct.unpack_from('>6H', d, off + 6 + 12 * k)
                    if pid == 3 and nid == 1:
                        return d[off + so + o:off + so + o + ln].decode('utf-16-be')
    except (OSError, struct.error, UnicodeDecodeError):
        pass
    return None


def load_shipped_fonts(folder=FONT_DIR):
    """Add the font files in folder (default tools/fonts) for this process. Returns the files that loaded."""
    done = []
    names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    for n in names:
        if n.lower().endswith(('.ttf', '.otf')):
            p = os.path.join(folder, n)
            if gdi32.AddFontResourceExW(p, FR_PRIVATE, None):
                done.append(n)
                fam = family_name(p)
                if fam:
                    SHIPPED_FACES.add(fam.lower())
    return done


SHIPPED = load_shipped_fonts()


def selected_face(hdc):
    buf = ctypes.create_unicode_buffer(64)
    gdi32.GetTextFaceW(hdc, 64, buf)
    return buf.value


def check_face(hdc, face):
    """GDI substitutes a missing face without a word: raise for a face shipped in tools/fonts, warn (once per
    face) for the others."""
    got = selected_face(hdc)
    if got.lower() == face.lower():
        return
    if face.lower() in SHIPPED_FACES:
        raise RuntimeError('font %r from %s did not load (GDI gave %r)' % (face, FONT_DIR, got))
    if face.lower() not in _warned:
        _warned.add(face.lower())
        print('warning: font %r is not installed; GDI draws %r instead, so the output will differ from the '
              'tested build' % (face, got), file=sys.stderr)


def mask(text, face, height, weight=700, italic=False, ss=4, tracking=0):
    hdc = gdi32.CreateCompatibleDC(None)
    font = gdi32.CreateFontW(-height * ss, 0, 0, 0, weight, int(italic), 0, 0, 0, 0, 0, 4, 0, face)
    old_font = gdi32.SelectObject(hdc, font)
    check_face(hdc, face)
    tm = TEXTMETRICW()
    gdi32.GetTextMetricsW(hdc, ctypes.byref(tm))
    sz = SIZE()
    gdi32.GetTextExtentPoint32W(hdc, text, len(text), ctypes.byref(sz))
    pad = height * ss
    W = sz.cx + 2 * pad + tracking * ss * len(text)
    W = (W + ss - 1) // ss * ss
    H = (sz.cy + 2 * pad + ss - 1) // ss * ss
    bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), W, -H, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    dib = gdi32.CreateDIBSection(hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    old_bmp = gdi32.SelectObject(hdc, dib)
    gdi32.SetTextColor(hdc, 0xFFFFFF)
    gdi32.SetBkMode(hdc, 1)
    if tracking:
        x = pad
        for ch in text:
            gdi32.TextOutW(hdc, x, pad, ch, 1)
            gdi32.GetTextExtentPoint32W(hdc, ch, 1, ctypes.byref(sz))
            x += sz.cx + tracking * ss
    else:
        gdi32.TextOutW(hdc, pad, pad, text, len(text))
    gdi32.GdiFlush()
    buf = ctypes.string_at(bits, W * H * 4)
    gdi32.SelectObject(hdc, old_bmp)
    gdi32.SelectObject(hdc, old_font)
    gdi32.DeleteObject(dib)
    gdi32.DeleteObject(font)
    gdi32.DeleteDC(hdc)
    w, h = W // ss, H // ss
    out = bytearray(w * h)
    n = ss * ss
    for y in range(h):
        for x in range(w):
            s = 0
            for dy in range(ss):
                row = ((y * ss + dy) * W + x * ss) * 4
                for dx in range(ss):
                    s += buf[row + dx * 4 + 1]
            out[y * w + x] = s // n
    nw, nh, m, x0, y0 = trim(w, h, out)
    return nw, nh, m, pad / ss - x0, (pad + tm.tmAscent) / ss - y0


def trim(w, h, m):
    xs = [x for y in range(h) for x in range(w) if m[y * w + x]]
    ys = [y for y in range(h) for x in range(w) if m[y * w + x]]
    if not xs:
        return 0, 0, b'', 0, 0
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    nw, nh = x1 - x0 + 1, y1 - y0 + 1
    return nw, nh, bytes(m[(y0 + y) * w + x0 + x] for y in range(nh) for x in range(nw)), x0, y0
