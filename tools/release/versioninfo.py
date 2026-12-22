"""Writes a version resource (what Explorer shows under Properties > Details: product name, description, version)
into a Windows binary, replacing the one it has.

    python -I tools/release/versioninfo.py FILE --description TEXT [--version 1.0.1] [--comments TEXT]

make_release.py stamps every binary it ships with this, on the staged copy, so a plain `cmake --build` stays as
it was. Unlabelled, unsigned binaries are what the machine-learning engines on VirusTotal score highest
(distribution.md, "Antivirus"); a filled-in version resource is the cheap part of looking like a normal program.
RenoDX generates the add-on's own resource with only OriginalFilename and FileVersion, so the add-on gets its
resource here too, without touching the RenoDX submodule.

Standard library only (ctypes: BeginUpdateResourceW / UpdateResourceW / EndUpdateResourceW, then
GetFileVersionInfoW to read the result back).
"""
import argparse
import ctypes
import os
import struct
import sys
from ctypes import wintypes

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'manager'))
from version import VERSION  # noqa: E402

RT_VERSION = 16
LANG = 0x0409            # en-US
CODEPAGE = 1200          # UTF-16
COMPANY = 'DW6 Overhaul'
PRODUCT = 'DW6 Overhaul'
COPYRIGHT = 'Copyright (c) 2026 DW6 Overhaul. MIT License.'


def _pad(b):
    return b + b'\0' * (-len(b) % 4)


def _node(key, value=b'', value_len=0, text=True, children=()):
    """One VS_VERSIONINFO-style block: wLength, wValueLength, wType, key, value, children (each 32-bit aligned).
    wValueLength counts WCHARs for text values and bytes for binary ones."""
    body = _pad(struct.pack('<HHH', 0, value_len, 1 if text else 0) + (key + '\0').encode('utf-16le'))
    body += value
    for c in children:
        body = _pad(body) + c
    return struct.pack('<H', len(body)) + body[2:]


def _string(key, val):
    return _node(key, (val + '\0').encode('utf-16le'), len(val) + 1)


def build(path, description, version, comments=None):
    parts = [int(x) for x in version.split('.')] + [0, 0, 0]
    ms, ls = (parts[0] << 16) | parts[1], (parts[2] << 16) | parts[3]
    name = os.path.basename(path)
    is_exe = name.lower().endswith('.exe')
    fixed = struct.pack('<13I', 0xFEEF04BD, 0x00010000, ms, ls, ms, ls, 0x3F, 0, 0x00040004,
                        1 if is_exe else 2, 0, 0, 0)
    strings = [('CompanyName', COMPANY), ('FileDescription', description), ('FileVersion', version),
               ('InternalName', os.path.splitext(name)[0]), ('LegalCopyright', COPYRIGHT),
               ('OriginalFilename', name), ('ProductName', PRODUCT), ('ProductVersion', version)]
    if comments:
        strings.append(('Comments', comments))
    table = _node('%04X%04X' % (LANG, CODEPAGE), children=[_string(k, v) for k, v in strings])
    sfi = _node('StringFileInfo', children=[table])
    var = _node('Translation', struct.pack('<HH', LANG, CODEPAGE), 4, text=False)
    vfi = _node('VarFileInfo', children=[var])
    return _node('VS_VERSION_INFO', fixed, len(fixed), text=False, children=[sfi, vfi])


def _languages(path):
    """Languages of the RT_VERSION #1 resources the file has now (to replace them all, not add a second one)."""
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.LoadLibraryExW.restype = wintypes.HMODULE
    k32.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    h = k32.LoadLibraryExW(path, None, 0x2 | 0x20)    # LOAD_LIBRARY_AS_DATAFILE | AS_IMAGE_RESOURCE: no code runs
    if not h:
        raise OSError('LoadLibraryEx %s: error %d' % (path, ctypes.get_last_error()))
    langs = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD,
                              ctypes.c_void_p)

    def cb(_h, _t, _n, lang, _p):
        langs.append(lang)
        return True
    k32.EnumResourceLanguagesW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, PROC, ctypes.c_void_p]
    k32.EnumResourceLanguagesW(h, RT_VERSION, 1, PROC(cb), None)   # fails (no resource) -> no languages
    k32.FreeLibrary.argtypes = [wintypes.HMODULE]
    k32.FreeLibrary(h)
    return langs


def stamp(path, description, version=VERSION, comments=None):
    path = os.path.abspath(path)
    data = build(path, description, version, comments)
    old = _languages(path)
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.BeginUpdateResourceW.restype = wintypes.HANDLE
    k32.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    k32.UpdateResourceW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD,
                                    ctypes.c_void_p, wintypes.DWORD]
    k32.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    h = k32.BeginUpdateResourceW(path, False)
    if not h:
        raise OSError('BeginUpdateResource %s: error %d' % (path, ctypes.get_last_error()))
    ok = True
    for lang in old:
        if lang != LANG:
            ok = ok and k32.UpdateResourceW(h, RT_VERSION, 1, lang, None, 0)     # delete
    buf = ctypes.create_string_buffer(data, len(data))
    ok = ok and k32.UpdateResourceW(h, RT_VERSION, 1, LANG, buf, len(data))
    if not ok:
        err = ctypes.get_last_error()
        k32.EndUpdateResourceW(h, True)
        raise OSError('UpdateResource %s: error %d' % (path, err))
    if not k32.EndUpdateResourceW(h, False):
        raise OSError('EndUpdateResource %s: error %d' % (path, ctypes.get_last_error()))
    got = read(path)
    want = {'ProductName': PRODUCT, 'FileDescription': description, 'FileVersion': version}
    if any(got.get(k) != v for k, v in want.items()):
        raise OSError('%s: the version resource reads back as %r' % (path, got))
    return got


def read(path):
    """The en-US strings of a file's version resource, read the way Explorer reads them."""
    ver = ctypes.WinDLL('version')
    ver.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p]
    ver.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    ver.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p),
                                   ctypes.POINTER(wintypes.UINT)]
    n = ver.GetFileVersionInfoSizeW(path, None)
    if not n:
        return {}
    buf = ctypes.create_string_buffer(n)
    if not ver.GetFileVersionInfoW(path, 0, n, buf):
        return {}
    out = {}
    for k in ('CompanyName', 'FileDescription', 'FileVersion', 'InternalName', 'LegalCopyright', 'OriginalFilename',
              'ProductName', 'ProductVersion', 'Comments'):
        p, ln = ctypes.c_void_p(), wintypes.UINT()
        if ver.VerQueryValueW(buf, '\\StringFileInfo\\%04X%04X\\%s' % (LANG, CODEPAGE, k), ctypes.byref(p),
                              ctypes.byref(ln)) and ln.value:
            out[k] = ctypes.wstring_at(p.value, ln.value).rstrip('\0')
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('file')
    ap.add_argument('--description', help='FileDescription (omit to only print the current resource)')
    ap.add_argument('--version', default=VERSION)
    ap.add_argument('--comments')
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    got = stamp(a.file, a.description, a.version, a.comments) if a.description else read(a.file)
    for k, v in got.items():
        print('%-16s %s' % (k, v))


if __name__ == '__main__':
    main()
