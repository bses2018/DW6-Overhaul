"""Offline check of src/game/ps2maps.cpp against DW6_WIN.exe (docs/re/map_extension.md section 6).

    (objdump output with raw bytes, Intel syntax)
    objdump -d -M intel --start-address=0x401000 "DW6 PC/DW6_WIN.exe" > text.asm
    python -I tools/re/verify_ps2maps.py text.asm

Checks, for every kSites entry: bytes equal the exe, the patched range starts and
ends on an instruction boundary, no branch or call targets the inside of the
range, and no flag reader follows a kSet site before the next flag writer. For every Disp: the operand
value. Then scans .text for any other operand, and .rdata/.data for any aligned
pointer, into a relocated table. Prints the mismatch count (must be 0).
"""
import re, sys, struct, bisect
import os
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))  # the checkout (tools/, src/)
sys.path.insert(0, ROOT + "/tools/re")
from stages_pe import PE
pe = PE()
src = open(ROOT + "/src/game/ps2maps.cpp", encoding="utf-8").read()
asm = open(sys.argv[1], errors="replace").read().split("\n")
ins = []  # (va, len, text)
for l in asm:
    m = re.match(r"\s+([0-9a-f]+):[\t ]((?:[0-9a-f]{2} )+)\s*\t?(.*)", l)  # GNU (tab) or LLVM (space) objdump
    if m:
        ins.append([int(m.group(1), 16), len(m.group(2).split()), m.group(3).strip()])
    else:
        m2 = re.match(r"\s+([0-9a-f]+):[\t ]((?:[0-9a-f]{2} )+)\s*$", l)
        if m2 and ins:  # continuation line of a long instruction
            ins[-1][1] += len(m2.group(2).split())
starts = [i[0] for i in ins]
startset = set(starts)
targets = {}
for va, n, t in ins:
    m = re.match(r"(j\w+|call|loop\w*)\s+0x([0-9a-f]+)$", t)
    if m:
        targets.setdefault(int(m.group(2), 16), []).append(va)
def unesc(s):
    return bytes(int(h, 16) for h in re.findall(r"\\x([0-9A-Fa-f]{2})", s))
bad = 0
sites = re.findall(r'\{"([A-Z0-9-]+)", 0x([0-9A-F]+), (\d+), "((?:\\x[0-9A-F]{2})+)", (k\w+),', src)
for name, va, ln, orig, mode in sites:
    va = int(va, 16); ln = int(ln); ob = unesc(orig)
    got = pe.read(va, ln)
    issues = []
    if len(ob) != ln: issues.append("len %d != bytes %d" % (ln, len(ob)))
    if got != ob: issues.append("BYTES exe=%s" % got.hex())
    if va not in startset: issues.append("start not on boundary")
    if va + ln not in startset: issues.append("end not on boundary")
    inside = [t for t in targets if va < t < va + ln]
    if inside: issues.append("branch target inside: %s" % [hex(t) for t in inside])
    k = bisect.bisect_left(starts, va + ln)
    nxt = ins[k][2] if k < len(ins) else "?"
    # Walk forward to the first instruction that writes flags (or leaves the
    # block); a flag reader before it would see the pre-site flags.
    flagsafe = True
    for j in range(k, min(k + 40, len(ins))):
        t = ins[j][2]
        if re.match(r"(j(?!mp)\w+|set\w+|adc|sbb|cmov\w+|pushf|rc[lr])\b", t):
            flagsafe = False; nxt = t; break
        if re.match(r"(add|sub|and|or|xor|cmp|test|inc|dec|neg|sh[lr]|sar|imul|call|ret|jmp)\b", t):
            nxt = t; break
    if mode == "kSet" and not flagsafe: issues.append("flags consumed before rewritten: " + nxt)
    bad += bool(issues)
    print("%-12s %08X %2d %-5s %s | next: %s" % (name, va, ln, mode, "OK" if not issues else "; ".join(issues), nxt))
disps = re.findall(r"\{0x([0-9A-F]{6}), 0x([0-9A-F]{6})\}", src)
for va, exp in disps:
    va = int(va, 16); exp = int(exp, 16)
    v = pe.u32(va)
    ok = v == exp
    bad += not ok
    print("disp %08X expect %08X %s" % (va, exp, "OK" if ok else "MISMATCH %08X" % v))
# Every reference into the relocated tables must be in the list.
tables = {"WATER": (0x74EB44, 23), "FAR": (0x74EB5C, 23), "EB74": (0x74EB74, 23), "EB8C": (0x74EB8C, 23),
          "EBA8": (0x74EBA8, 92), "715660": (0x715660, 92), "MINIMAP": (0x753B70, 23 * 28),
          "GATE": (0x715DD8, 23 * 36), "GAREA": (0x720050, 23 * 28),
          "MMRECT": (0x713910, 272 * 16), "MMPOS": (0x7655E8, 272 * 8)}
# Writers that stay on the exe's table: the static initializer that fills the minimap positions (its result is
# copied into the relocated table at every minimap load, ps2maps.cpp MinimapLoad).
ignore = {"MMPOS": (0x6D9870, 0x6DB6F6)}
listed = {int(v, 16) for v, _ in disps}
text = [s for s in pe.secs if s[0] == ".text"][0]
_, tva, tvs, traw, trs = text
d = pe.d[traw:traw + trs]
extra = 0
for name, (lo, n) in tables.items():
    for off in range(len(d) - 3):
        v = struct.unpack_from("<I", d, off)[0]
        if lo <= v < lo + n:
            a = tva + off
            if a not in listed and a != 0x45307B:  # 0x45307B: bytes 47 44 71 00 of mov [edi+0x44],0x71 (not an operand)
                # only count operands that sit inside a decoded instruction
                k = bisect.bisect_right(starts, a) - 1
                if k >= 0 and ins[k][0] < a < ins[k][0] + ins[k][1]:
                    if name in ignore and ignore[name][0] <= ins[k][0] < ignore[name][1]:
                        continue
                    extra += 1
                    print("UNLISTED ref to %s: %08X in %08X %s" % (name, a, ins[k][0], ins[k][2]))
# Aligned pointers into the tables from the data sections (jump tables, vtables, pointer tables).
for sec in pe.secs:
    if sec[0] not in (".rdata", ".data"): continue
    _, sva, svs, sraw, srs = sec
    sd = pe.d[sraw:sraw + srs]
    for off in range(0, len(sd) - 3, 4):
        v = struct.unpack_from("<I", sd, off)[0]
        for name, (lo, n) in tables.items():
            if lo <= v < lo + n:
                # UTF-16 text such as "r" + "c" reads as 0x00720063; skip values
                # whose neighbours are UTF-16 code units too.
                nb = [struct.unpack_from("<I", sd, o)[0] for o in (off - 4, off + 4) if 0 <= o <= len(sd) - 4]
                if nb and all((w & 0xFF00FF00) == 0 for w in nb + [v]):
                    continue
                extra += 1
                print("DATA pointer to %s at %08X (%s)" % (name, sva + off, sec[0]))
print("sites %d, disps %d, mismatches %d, unlisted table refs %d" % (len(sites), len(disps), bad, extra))
