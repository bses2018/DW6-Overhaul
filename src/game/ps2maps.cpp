// PS2 maps 23-27 as PC maps 24-28 (phase 2 of the PS2 content port).
//
// Wired from dllmain (before InstallPs2Content) with [Content] ps2_maps: 0 off,
// 1 verify sites, 2 on. Data: tools/stage/install_new_maps.py. Design, the full inventory of map-indexed
// sites, the file naming table and the test plan: docs/re/map_extension.md.
//
// Id rule (the same as ps2content.cpp): PC map 0x17 is the live "no map" value
// (FUN_00404180 stores it), so PS2 map k >= 23 becomes PC map k + 1.
//
// What a battle on map 24-28 needs from the exe:
//   1. Archive files. Every per-map file is entry base + map (1572 entries, no
//      gaps), and base + 24..28 is some other family's file (alg 0xFC + 24 is
//      the sun texture, WinCamera 0x605 + 24 is item.bin). So the map is never
//      used as an id. Each id computation goes through SiteHook, which, for a
//      new map, points entry base + kHost at the map's virtual file under
//      mods\ps2\ and returns kHost. For a vanilla map it restores that entry
//      and returns the map unchanged. Size reads that happen outside the read
//      call (FUN_00402700, the folded `[eax+ecx*4+disp]` reads) see the same
//      entry, and FUN_0049ff50's release/reload sees it for the whole battle.
//   2. Per-map exe tables. Moved to 29-entry copies here (rows 0-22 copied from
//      the exe, rows 24-28 new or a donor map's).
//   3. Tables kept on the stack or in loaded files, with no bound. A cave
//      substitutes a donor index (FUN_0058fc90, FUN_00549ef0) or points into a
//      DLL buffer (gimmickpac records, FUN_00541230 / FUN_00541350).
//   4. One switch with a bound (FUN_0049bfc0, env set): its call is redirected
//      to a thunk that returns the PS2 value.
//
// Stages (InstallPs2Maps argument): 0 off, 1 verify only, 2 everything.
// Every byte string below was read from DW6_WIN.exe; Install checks all of
// them and patches nothing if one differs. The verification script that checks
// them offline (bytes, instruction boundaries, branch targets) is described in
// docs/re/map_extension.md section 6.
//
// The C code that runs inside a cave (SiteHook, Resolve) is integer-only, and
// this file is compiled with /arch:IA32. HookEntry also saves xmm0-7, because
// the caves sit inside SSE code and the CRT or Windows may use xmm registers.
#include <windows.h>
#include <intrin.h>

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

#include "core/hooks.h"
#include "core/log.h"
#include "core/config.h"
#include "game/game.h"

namespace dw6::game {
namespace {

// ---------------------------------------------------------------------------
// Ids
// ---------------------------------------------------------------------------
constexpr int kVanillaMaps = 23;  // 0-22
constexpr int kMapNone = 0x17;    // live "no map" value, never a battle map
constexpr int kFirstNewMap = 24;  // PS2 map 23
constexpr int kNewMaps = 5;       // PC 24-28 = PS2 23-27
constexpr int kMapSlots = 29;     // relocated tables hold rows 0-28
constexpr int kHost = 22;         // entry base + 22 serves the new map's file.
                                  // Not 2 or 12: FUN_004825e0 loads extra files for those.

bool IsNewMap(int map) { return map >= kFirstNewMap && map < kFirstNewMap + kNewMaps; }

struct LinkEntry {
  uint32_t size, offset, zsize, chunk_table, loaded_size;
};
static_assert(sizeof(LinkEntry) == 0x14);
LinkEntry* Entry(uint32_t id) {
  return reinterpret_cast<LinkEntry*>(addr::LinkArchive + addr::LinkTableOffset) + id;
}

// ---------------------------------------------------------------------------
// New maps: donors and the values with no file behind them
// ---------------------------------------------------------------------------
struct NewMap {
  const char* name;  // PS2 battlefield
  int donor;         // PC map used where no PS2 value exists (terrain donor, ps2_maps.md 8.5)
  int mm_rect;       // stock 0x713910 rect {0,0,0,0,w,h,tw,th} of the same size, position 0,0 in 0x7655E8
                     // (static initializer 0x6D9870). Base glyph rects are appended past 271 in the
                     // relocated copies (T-MMRECT / T-MMPOS, kMmGlyphs).
  float mm_w, mm_h;  // cell grid (NoEnter header)
  uint32_t env;      // FUN_0049bfc0 result: PS2 u32 table at ELF file offset 0x28F4F0, which
                     // equals the PC switch on all 23 shared maps [high]
  float gate[9];     // 0x715DD8 row, PS2 table at ELF file offset 0x2AF2D0 (y negated, x/z
                     // unchanged, as on the 6 shared maps with gates) [high]
};
constexpr NewMap kNew[kNewMaps] = {
    // rect 135 = 320x256 in 512x256, 261 = 256x256 in 512x256 (mm25.lzp must use a
    // 512x256 texture like stock maps 0, 2, 15, 20), 270 = 256x320 in 256x512,
    // 15 = 320x320 in 512x512.
    {"PS2 23 (PC 24)", 9, 135, 320.0f, 256.0f, 8, {}},
    {"PS2 24 (PC 25)", 1, 261, 256.0f, 256.0f, 7, {19500.0f, 7550.0f, 19919.0f}},
    {"PS2 25 (PC 26)", 4, 135, 320.0f, 256.0f, 3, {16500.0f, 8100.0f, 40081.0f, 23500.0f, 8100.0f, 40081.0f}},
    {"PS2 26 (PC 27)", 10, 270, 256.0f, 320.0f, 5, {}},
    {"PS2 27 (PC 28)", 11, 15, 320.0f, 320.0f, 0, {}},
};

// ---------------------------------------------------------------------------
// File families: archive id = base + map. Virtual file: <game>\mods\ps2\ +
// the archive path with the PC map number (docs/re/map_extension.md 4).
// ---------------------------------------------------------------------------
enum Fam {
  F_MM, F_AREA, F_ALG, F_MODELH, F_MODELM, F_MODELL, F_MODELC, F_MODELR, F_MODELG1T, F_GROUND,
  F_LOW, F_OPL2, F_OPL2W, F_COLL, F_SDF, F_NOENTER, F_SOUKA, F_BURNED, F_SLOPECELL, F_STEP,
  F_ACT, F_WINCAM, F_FARSDF, F_FARG1T, F_COUNT
};
struct Family {
  uint16_t base;
  const char* path;  // printf pattern, %02d = PC map
  bool required;     // a new map is used only when every required file is present
  bool donor;        // optional: mods\ps2 file if present (ground_paint.py's painted pair), else the donor's own
};
const Family kFam[F_COUNT] = {
    {0x09B, "ui\\minimap\\mm%02d.lzp", true},
    {0x0B2, "area\\area%02d.bin", true},
    {0x0FC, "algo\\alg%02d.bin", true},
    {0x13F, "stage\\obj\\S%02d-ModelH.bin", true},
    {0x156, "stage\\obj\\S%02d-ModelM.bin", true},
    {0x16D, "stage\\obj\\S%02d-ModelL.bin", true},
    {0x184, "stage\\obj\\S%02d-ModelC.bin", true},
    {0x19B, "stage\\obj\\S%02d-ModelR.bin", true},
    {0x1B2, "stage\\obj\\S%02d-Model.g1t", true},
    // Ground layers and the baked low image: the SDF crops the donor's layer ids and blend maps
    // (ps2_maps.md 8), so the donor's own entries serve them. Saves 83 MB of virtual space.
    {0x23C, "stage\\ground\\stage%02d.g1t", false, true},
    {0x253, "stage\\ground\\stage%02dlow.g1t", false, true},
    {0x1C9, "stage\\obj\\S%02d-Opl2.bin", true},
    {0x1E0, "stage\\obj\\S%02d-Opl2w.bin", false},  // read only when the water flag is set (RegisterFiles)
    {0x1F7, "stage\\obj\\S%02d-Coll.bin", true},
    {0x20E, "stage\\ground\\stage%02d.sdf", true},
    {0x281, "stage\\cell\\stage%02d-NoEnter.celbin", true},
    {0x2AF, "stage\\cell\\stage%02d-SoukaArea.celbin", true},
    {0x2C6, "stage\\cell\\S%02d-BurnedCell.bin", true},
    {0x2DF, "stage\\cell\\S%02d-SlopeCell.bin", true},
    {0x2F8, "stage\\cell\\S%02d-step.bin", true},
    {0x36E, "stage\\action\\S%02d-Act.bin", true},
    {0x605, "action\\location\\WinCamera%02d.bin", true},
    {0x225, "stage\\ground\\stage%02dfar.sdf", false},  // mountains on the horizon: read only when the far flag is set
    {0x26A, "stage\\ground\\stage%02dfar.g1t", false},
};
constexpr const wchar_t* kGimmickPath = L"mods\\ps2\\common\\gimmickpac-%02d.bin";  // 1720 bytes
constexpr uint32_t kGimmickSize = 0x6B8;  // 40 records x 43 bytes, one gimmickpac sub-file
constexpr uint32_t kGimmickRecord = 0x2B;

// Briefing set (preparation screen OVERVIEW / BATTLEGROUND INFO; FUN_0048b890, docs/re/ps2_maps.md section 10).
// These families have 18 entries, so base + 22 is another family's file and the gates at 0x48B8B3 / 0x48CE51
// reject map > 17: a new map's set is served through entries base + kBriefHost instead (X-BRIEF). kBriefHost
// must be a stock map whose briefing has one ground G1M and no special case in the draw code (0x48BDCA..:
// maps 0, 2, 3, 7, 10, 12, 13, 14); [obj+0x4340] = kBriefHost also picks the briefing_light.bin row (the 18 rows
// are identical). Optional: without all five files a new map uses its donor's own set, as before.
struct BriefFam {
  uint16_t base;
  const char* path;  // printf pattern, %02d = PC map
};
constexpr BriefFam kBrief[] = {
    {0x314, "stage\\briefing\\S%02d-BriefingBase.bin"},
    {0x326, "stage\\briefing\\S%02d-BriefingGround.bin"},
    {0x338, "stage\\briefing\\S%02d-BriefingBase.g1t"},
    {0x34A, "stage\\briefing\\S%02d-BriefingGround.g1t"},
    {0x35C, "stage\\briefing\\S%02d-HeightMap.bin"},
};
constexpr int kBriefFams = sizeof(kBrief) / sizeof(kBrief[0]);
constexpr int kBriefHost = 1;  // Hu Lao Gate
int g_brief_file[kNewMaps][kBriefFams];  // RegisterVirtualFile ids, -1 = missing
bool g_brief_registered[kNewMaps];       // all five registered
bool g_brief_logged[kNewMaps];
LinkEntry g_brief_orig[kBriefFams];      // entries base + kBriefHost as the game (and loose_files) left them
bool g_brief_saved = false;
int g_brief_serving = -1;                // new map whose set the host entries point at, or -1. Guarded by g_host_lock.

// Tong Gate flood (ps2_maps.md 16.6). FUN_004825e0 loads the flooded cell set (_2-BurnedCell, _2-SlopeCell,
// step2) only for maps 2 and 12; map 12's three fixed entries serve map 26's files for its battle (X-FLOODCELL).
// X-FLOODINIT enables the stock flood in the gimmick manager; X-FLOODRISE / X-FLOODDRAIN give each water
// object its own rise from S26-FloodRise.bin (the river rises, the lake and the 7,080 terrace do not).
constexpr int kFloodMap = 26;
struct FloodFam {
  uint16_t entry;  // map 12's entry (push imm32 at 0x48270C / 0x482726 / 0x482740)
  const char* path;
};
constexpr FloodFam kFlood[] = {
    {0x2DE, "stage\\cell\\S%02d_2-BurnedCell.bin"},
    {0x2F7, "stage\\cell\\S%02d_2-SlopeCell.bin"},
    {0x310, "stage\\cell\\S%02d-step2.bin"},
};
constexpr int kFloodFams = sizeof(kFlood) / sizeof(kFlood[0]);
constexpr const wchar_t* kRisePath = L"mods\\ps2\\stage\\obj\\S%02d-FloodRise.bin";  // f32 per Opl2w object
constexpr uint32_t kRiseMax = 1024;
constexpr uint32_t kFloodRise = 0x43A00000;  // 320.0f = S26-FloodRise (ps2_maps.md 16.8), mgr+0x78 (map 12: [0x70F028])
int g_flood_file[kFloodFams] = {-1, -1, -1};
LinkEntry g_flood_orig[kFloodFams];
bool g_flood_saved = false;
bool g_flood_serving = false;  // guarded by g_host_lock
uint8_t g_flood_cell = 0;      // X-FLOODCELL result for the battle being loaded
uint32_t g_rise[kRiseMax];     // f32 bits
uint32_t g_rise_n = 0;
const uint32_t* g_rise_ptr = nullptr;  // g_rise while a flood battle runs, else null (read by the caves)
uintptr_t g_water_list = 0x75C448;      // [ ]+0xC = Opl2w object count (the loops' ebx start)
uintptr_t g_back_cell12 = 0x482706, g_back_cellskip = 0x482747, g_back_rise = 0x4C9B4C, g_back_drain = 0x4C9A33;
bool g_flood_logged = false;

int g_file[kNewMaps][F_COUNT];  // RegisterVirtualFile ids, -1 = missing
bool g_registered[kNewMaps];    // every required file registered
bool g_logged_fallback[kNewMaps];
uint8_t g_gimmick[kNewMaps][kGimmickSize];
bool g_installed = false;

// Host entry state per family. Guarded by g_host_lock.
struct Host {
  bool saved;
  LinkEntry orig;  // entry base + kHost as the game (and loose_files) left it
  int serving;     // new map whose file the entry points at, or -1
};
Host g_host[F_COUNT];
SRWLOCK g_host_lock = SRWLOCK_INIT;

bool MapFilesReady(int n) {
  if (!g_registered[n]) return false;
  for (int f = 0; f < F_COUNT; ++f)
    if (kFam[f].required && !VirtualFileRange(g_file[n][f], nullptr, nullptr)) return false;
  return true;
}
bool g_logged_unplaced[kNewMaps];

// Returns the index to add to the family base. Runs inside a cave.
int Resolve(int fam, int map) {
  if (map < 0 || map >= kMapSlots || map == kMapNone) return map;  // vanilla behaviour
  AcquireSRWLockExclusive(&g_host_lock);
  Host& h = g_host[fam];
  LinkEntry* e = Entry(kFam[fam].base + kHost);
  int out = map;
  bool served = false;
  if (IsNewMap(map) && kFam[fam].donor && g_file[map - kFirstNewMap][fam] < 0) {
    out = kNew[map - kFirstNewMap].donor;  // no painted file: the donor's own entry
  } else if (IsNewMap(map)) {
    const int n = map - kFirstNewMap;
    uint32_t off = 0, size = 0;
    if (MapFilesReady(n) && VirtualFileRange(g_file[n][fam], &off, &size)) {
      if (h.serving != map) {
        if (!h.saved) {
          h.orig = *e;
          h.saved = true;
        }
        e->size = size;
        e->offset = off;
        e->zsize = 0;
        e->chunk_table = 0;  // loaded_size kept, as loose_files and ps2content do
        h.serving = map;
      }
      out = kHost;
      served = true;
    } else {
      // Missing data: the whole battle runs on the donor's files (an optional
      // family with no file also lands here, on the donor's file).
      if (!g_registered[n] && !g_logged_fallback[n]) {
        g_logged_fallback[n] = true;
        LOG("ps2maps: map %d has missing files - loading donor map %d's files", map, kNew[n].donor);
      } else if (g_registered[n] && !g_logged_unplaced[n] && kFam[fam].required) {
        g_logged_unplaced[n] = true;  // registered, but the BIN had no address space left for it
        LOG("ps2maps: map %d: %s not placed (address space) - loading donor map %d's files", map,
            kFam[fam].path, kNew[n].donor);
      }
      out = kNew[n].donor;
    }
  }
  if (!served && h.serving >= 0) {  // a vanilla map (22 included) or a donor: original entry
    *e = h.orig;
    h.serving = -1;
  }
  ReleaseSRWLockExclusive(&g_host_lock);
  return out;
}

// X-BRIEF (FUN_0048b890, every briefing load): the map index the function continues with. Vanilla: unchanged,
// host entries restored. New map with its five briefing files placed: kBriefHost, its entries pointed at the
// files. New map without them: the donor (its own set). Runs inside a cave.
int BriefResolve(int map) {
  if (map < 0 || map >= kMapSlots || map == kMapNone) return map;
  AcquireSRWLockExclusive(&g_host_lock);
  if (g_brief_serving >= 0) {
    for (int f = 0; f < kBriefFams; ++f) *Entry(kBrief[f].base + kBriefHost) = g_brief_orig[f];
    g_brief_serving = -1;
  }
  int out = map;
  if (IsNewMap(map)) {
    const int n = map - kFirstNewMap;
    uint32_t off[kBriefFams] = {}, size[kBriefFams] = {};
    bool ready = g_brief_registered[n];
    for (int f = 0; ready && f < kBriefFams; ++f) ready = VirtualFileRange(g_brief_file[n][f], &off[f], &size[f]);
    if (ready) {
      for (int f = 0; f < kBriefFams; ++f) {
        LinkEntry* e = Entry(kBrief[f].base + kBriefHost);
        if (!g_brief_saved) g_brief_orig[f] = *e;
        e->size = size[f];
        e->offset = off[f];
        e->zsize = 0;
        e->chunk_table = 0;  // loaded_size kept, as Resolve does
      }
      g_brief_saved = true;
      g_brief_serving = map;
      out = kBriefHost;
    } else {
      out = kNew[n].donor;
      if (!g_brief_logged[n]) {
        g_brief_logged[n] = true;
        LOG("ps2maps: map %d: no briefing set placed - showing donor map %d's", map, out);
      }
    }
  }
  ReleaseSRWLockExclusive(&g_host_lock);
  return out;
}

// X-FLOODCELL (FUN_004825e0, after the base cell files): returns 1 when map 12's three flooded-cell entries
// now point at map 26's files, 0 otherwise (entries restored). Runs inside a cave.
uint32_t __cdecl FloodCellResolve(uint32_t map) {
  AcquireSRWLockExclusive(&g_host_lock);
  uint32_t off[kFloodFams] = {}, size[kFloodFams] = {};
  bool ready = map == static_cast<uint32_t>(kFloodMap) && MapFilesReady(kFloodMap - kFirstNewMap);
  for (int f = 0; ready && f < kFloodFams; ++f) ready = VirtualFileRange(g_flood_file[f], &off[f], &size[f]);
  if (ready) {
    for (int f = 0; f < kFloodFams; ++f) {
      LinkEntry* e = Entry(kFlood[f].entry);
      if (!g_flood_saved) g_flood_orig[f] = *e;
      e->size = size[f];
      e->offset = off[f];
      e->zsize = 0;
      e->chunk_table = 0;  // loaded_size kept, as Resolve does
    }
    g_flood_saved = true;
    g_flood_serving = true;
  } else if (g_flood_serving) {
    for (int f = 0; f < kFloodFams; ++f) *Entry(kFlood[f].entry) = g_flood_orig[f];
    g_flood_serving = false;
  }
  ReleaseSRWLockExclusive(&g_host_lock);
  if (map == static_cast<uint32_t>(kFloodMap) && !ready)
    LOG("ps2maps: map %d: flooded cell files not placed - no flood this battle", kFloodMap);
  return ready ? 1 : 0;
}

// X-FLOODINIT (gimmick manager init, ebp = map, ebx = manager). Runs inside a cave.
void FloodInit(uint32_t map, uint32_t mgr) {
  g_rise_ptr = nullptr;
  if (map != static_cast<uint32_t>(kFloodMap) || !mgr) return;
  const uint32_t cs = *reinterpret_cast<const uint32_t*>(0x75C440);
  const bool cells = g_flood_cell && cs && *reinterpret_cast<const uint32_t*>(cs + 0x0C) &&
                     *reinterpret_cast<const uint32_t*>(cs + 0x14) && *reinterpret_cast<const uint32_t*>(cs + 0x1C);
  const uint32_t wl = *reinterpret_cast<const uint32_t*>(g_water_list);
  const uint32_t n = wl ? *reinterpret_cast<const uint32_t*>(wl + 0x0C) : 0;
  // n == 0: the water list is built later; the caves bound the index by g_rise_n (out of range: no rise).
  const bool ok = cells && g_rise_n && (n == 0 || n == g_rise_n);
  if (ok) {
    *reinterpret_cast<uint8_t*>(mgr + 0x70) = 1;
    *reinterpret_cast<uint32_t*>(mgr + 0x78) = kFloodRise;
    g_rise_ptr = g_rise;
  }
  LOG("ps2maps: map %d flood %s (cells %s, %u water objects, %u rise entries)", kFloodMap,
      ok ? "armed" : "OFF", cells ? "loaded" : "missing", n, g_rise_n);
}

// The rise/drain loops (FUN_004c99e0 area): xmm3 / xmm4 = this water object's rise. ebx counts down from N,
// so the object index is N - ebx. ecx is free there; xmm0-2 are live and untouched. edx = mgr+0x70 (the
// argument, pushed at 0x4C3E71).
__declspec(naked) void Cave_FloodRise() {
  __asm {
    mov ecx, dword ptr [g_rise_ptr]
    test ecx, ecx
    jz stock
    cmp dword ptr [edx+0x24], 0x1A  // mgr+0x94 = map (edx = mgr+0x70): a stock flood keeps its own rise
    jne stock
    mov ecx, dword ptr [g_water_list]
    mov ecx, dword ptr [ecx]
    mov ecx, dword ptr [ecx+0x0C]
    sub ecx, ebx
    cmp ecx, dword ptr [g_rise_n]
    jae norise
    shl ecx, 2
    add ecx, dword ptr [g_rise_ptr]
    movss xmm3, dword ptr [ecx]
    jmp dword ptr [g_back_rise]
  norise:
    xorps xmm3, xmm3
    jmp dword ptr [g_back_rise]
  stock:
    movss xmm3, dword ptr [edx+0x08]
    jmp dword ptr [g_back_rise]
  }
}
__declspec(naked) void Cave_FloodDrain() {
  __asm {
    mov ecx, dword ptr [g_rise_ptr]
    test ecx, ecx
    jz stock
    cmp dword ptr [edx+0x24], 0x1A  // mgr+0x94 = map (edx = mgr+0x70): a stock flood keeps its own rise
    jne stock
    mov ecx, dword ptr [g_water_list]
    mov ecx, dword ptr [ecx]
    mov ecx, dword ptr [ecx+0x0C]
    sub ecx, ebx
    cmp ecx, dword ptr [g_rise_n]
    jae norise
    shl ecx, 2
    add ecx, dword ptr [g_rise_ptr]
    movss xmm4, dword ptr [ecx]
    jmp dword ptr [g_back_drain]
  norise:
    xorps xmm4, xmm4
    jmp dword ptr [g_back_drain]
  stock:
    movss xmm4, dword ptr [edx+0x08]
    jmp dword ptr [g_back_drain]
  }
}
// Replaces `cmp edi,0Ch; jne 482747` (edi = map). Map 12 and a flood-ready map 26 take map 12's three loads
// (failure -> 0x4826FE, as stock). xmm0-7 saved: the resolver calls into Windows.
__declspec(naked) void Cave_FloodCell() {
  __asm {
    pushfd
    pushad
    sub esp, 128
    movups [esp], xmm0
    movups [esp+16], xmm1
    movups [esp+32], xmm2
    movups [esp+48], xmm3
    movups [esp+64], xmm4
    movups [esp+80], xmm5
    movups [esp+96], xmm6
    movups [esp+112], xmm7
    push edi
    call FloodCellResolve
    add esp, 4
    mov byte ptr [g_flood_cell], al
    movups xmm0, [esp]
    movups xmm1, [esp+16]
    movups xmm2, [esp+32]
    movups xmm3, [esp+48]
    movups xmm4, [esp+64]
    movups xmm5, [esp+80]
    movups xmm6, [esp+96]
    movups xmm7, [esp+112]
    add esp, 128
    popad
    popfd
    cmp edi, 0x0C
    je go12
    cmp edi, 0x1A
    jne skip
    cmp byte ptr [g_flood_cell], 0
    je skip
  go12:
    jmp dword ptr [g_back_cell12]
  skip:
    jmp dword ptr [g_back_cellskip]
  }
}

struct Cave {
  const char* name;
  uintptr_t va;
  uint8_t len;
  const char* orig;
  void (*target)();
};
const Cave kCaves[] = {
    {"X-FLOODCELL", 0x482701, 5, "\x83\xFF\x0C\x75\x41", Cave_FloodCell},
    {"X-FLOODRISE", 0x4C9B47, 5, "\xF3\x0F\x10\x5A\x08", Cave_FloodRise},
    {"X-FLOODDRAIN", 0x4C9A2E, 5, "\xF3\x0F\x10\x62\x08", Cave_FloodDrain},
};

// ---------------------------------------------------------------------------
// Relocated tables
// ---------------------------------------------------------------------------
constexpr uintptr_t kTabWater = 0x74EB44;    // u8[23] -> stage+0x27FC0 (Opl2w load)
constexpr uintptr_t kTabFar = 0x74EB5C;      // u8[23] far ground (stageNNfar.*)
constexpr uintptr_t kTabEB74 = 0x74EB74;     // u8[23] -> stage+0x2B56C
constexpr uintptr_t kTabEB8C = 0x74EB8C;     // u8[23] -> stage+0x2B56D/E
constexpr uintptr_t kTabEBA8 = 0x74EBA8;     // u32[23] selects one of 3 floats
constexpr uintptr_t kTab715660 = 0x715660;   // f32[23], all 0.6 (FUN_004f4170)
constexpr uintptr_t kTabMinimap = 0x753B70;  // 0x1C-byte rows (FUN_00561170)
constexpr uintptr_t kTabGate = 0x715DD8;     // f32[23][3][3] gate positions (FUN_00429050)
constexpr uintptr_t kTabGArea = 0x720050;    // 2 x 14-byte gimmick areas (FUN_00539220)
constexpr uintptr_t kTabBrSize = 0x754C00;   // f32 {W,H}[18]: map-view centre (FUN_005f3710, docs/re/pause_map.md)
constexpr uintptr_t kTabGName = 0x750888;    // const char*[23][2] gimmick bar names (FUN_0054b9e0)
constexpr uintptr_t kGNameBound = 0x54BB6D;  // cmp eax,0x17 (map bound of the name read)
constexpr uintptr_t kSlideAngle = 0x724BB0;  // f32 0.6632251 rad (38 deg): dry ground this steep slides a unit
// Minimap sprite tables (FUN_00561470 builds the sprites, FUN_005618d0 moves map 7's ships; ps2_maps.md 19).
// Both are indexed by the 0x753B70 row's rect indices, 272 entries each. The rect table is file data; the
// position table is .bss, filled by the static initializer 0x6D9870 after DllMain, so its stock part is copied
// at every minimap load (F-MM). The new maps' base glyphs use entries 272+ (kMmGlyphs, from
// tools/stage/minimap.py, which also stamps them into mmNN.lzp).
constexpr uintptr_t kTabMmRect = 0x713910;  // {u16 tex, sub, x, y, w, h, tex w, tex h}
constexpr uintptr_t kTabMmPos = 0x7655E8;   // f32 {x, y}: the sprite's top-left in map texels
constexpr int kMmStock = 272;
constexpr int kMmGlyphMax = 20;             // base sprite slots of the minimap object (+0x160..+0x570, stride 0x34)
struct MmGlyph {
  int map;
  uint16_t x, y, w, h;  // atlas rect
  uint16_t px, py;      // top-left in map texels = 4 x the camp's area-cell bbox minimum
};
constexpr MmGlyph kMmGlyphs[] = {
#include "game/ps2maps_glyphs.inc"
};

uint8_t g_water[kMapSlots];
uint8_t g_far[kMapSlots];
uint8_t g_eb74[kMapSlots];
uint8_t g_eb8c[kMapSlots];
uint32_t g_eba8[kMapSlots];
float g_t715660[kMapSlots];
struct MinimapRow {
  uint32_t n_gimmick, n_base, map_rect, first_gimmick, first_base;
  float w, h;
};
static_assert(sizeof(MinimapRow) == 0x1C);
MinimapRow g_minimap[kMapSlots];
struct MmRect {
  uint16_t tex, sub, x, y, w, h, tw, th;
};
static_assert(sizeof(MmRect) == 0x10);
MmRect g_mm_rect[kMmStock + kNewMaps * kMmGlyphMax];
float g_mm_pos[kMmStock + kNewMaps * kMmGlyphMax][2];
uint32_t g_mm_nbase[kNewMaps];  // glyph count, applied to the row only while the map's own mmNN.lzp is served
float g_gate[kMapSlots][9];
uint8_t g_garea[kMapSlots][28];
const char* g_gname[kMapSlots][2];
// Pause-map / OVERVIEW view extent (world / 100). The exe table has only 18 rows; map 26 read FLT_MAX past
// its end and the camera flew off (blank pause map, user 2026-12-18). Row = minimap cell grid * 2.5 on
// all 18 stock maps.
float g_brsize[kMapSlots][2];
uint32_t g_env[kNewMaps];
// Slide angle (ps2_maps.md 18). The PC slides humans and horses on dry ground >= 38 deg (comiss at 0x4E5255,
// 0x51789D, 0x517CC5 human; 0x51B215, 0x51B545 horse); the PS2 has no angle term, only its slop grid. The
// new maps' banks rise 45-56 deg, so a horse leaving the shallow river slides back. Maps 24-28 get no angle
// slide (SlopeCell and NoEnter still apply); stock maps keep 38 deg. Set at each battle's SDF load.
uint32_t g_slide = 0;        // f32 bits, read by the five compares
uint32_t g_slide_stock = 0;  // the exe's value
constexpr uint32_t kSlideNone = 0x40800000;  // 4.0f rad: no slope reaches it
// Floodgate lean. FUN_004c3fb0 state 2 (a 64xx gimmick being damaged) eases the HP part's rot.x toward
// pi/2 - (1 - hp/max) * pi / 6: the gate leans up to 30 deg toward local -z. On Tong Gate that swings the gate's
// collision over the approach and knocks riders off their horses (user 2026-12-18: "near it, gate leaning").
// The pi is `mulsd xmm2,[0x724840]` at 0x4C4116 (0x724840 is shared, so the disp32 is repointed): map 26
// gets 0 (the gate stays upright until it breaks), every other map the stock pi. Set at each SDF load.
constexpr uintptr_t kLeanPi = 0x724840;
double g_lean = 0.0;
double g_lean_stock = 0.0;
constexpr int kLeanOffMap = 26;
// Floodgate lock (FloodgateAct / FloodgateHold below).
constexpr int kFgMap = 26;
constexpr uint32_t kFgLockAct = 2;    // records 2: ev0 (battle start) and ev47 (floodgate abandoned)
constexpr uint32_t kFgUnlockAct = 3;  // record 3: ev41 "Hurry, destroy the floodgate!"
bool g_fg_on = false;                 // this battle is map 26
bool g_fg_locked = true;
void FloodgateBar();

struct Disp {
  uintptr_t va;
  uint32_t expect;
};
struct Reloc {
  const char* name;
  uintptr_t old_base;
  const void* new_base;
  const Disp* sites;
  size_t count;
};
constexpr Disp kWaterSites[] = {{0x49029A, 0x74EB44}};
constexpr Disp kFarSites[] = {{0x491822, 0x74EB5C}, {0x492CA7, 0x74EB5C}, {0x498CF2, 0x74EB5C}};
constexpr Disp kEB74Sites[] = {{0x4902E3, 0x74EB74}};
constexpr Disp kEB8CSites[] = {{0x490316, 0x74EB8C}};
constexpr Disp kEBA8Sites[] = {{0x49035F, 0x74EBA8}};
constexpr Disp k715660Sites[] = {{0x4F4299, 0x715660}};
constexpr Disp kMinimapSites[] = {{0x5611CD, 0x753B70}};
constexpr Disp kMmRectSites[] = {{0x56148B, 0x713910}, {0x56153E, 0x713916}, {0x5616D5, 0x713916},
                                 {0x561A30, 0x713914}, {0x561A36, 0x713910}};
constexpr Disp kMmPosSites[] = {{0x5614A9, 0x7655E8}, {0x5614B7, 0x7655EC}, {0x5614C3, 0x7655E8},
                                {0x5614E1, 0x7655EC}, {0x561532, 0x7655E8}, {0x5616BC, 0x7655E8},
                                {0x561905, 0x7655E8}, {0x56195A, 0x7655E8}, {0x561961, 0x7655EC},
                                {0x56198D, 0x7655E8}, {0x561994, 0x7655EC}};
constexpr Disp kGateSites[] = {{0x42908E, 0x715DD8}, {0x4290A1, 0x715DDC}, {0x4290AF, 0x715DE0}};
constexpr Disp kGAreaSites[] = {{0x5392CF, 0x720052}};
constexpr Disp kGNameSites[] = {{0x54BB8B, 0x750888}};
constexpr Disp kSlideSites[] = {{0x4E5258, 0x724BB0}, {0x5178A0, 0x724BB0}, {0x517CC8, 0x724BB0},
                                {0x51B218, 0x724BB0}, {0x51B548, 0x724BB0}};  // 0x5150F3 (movss) stays
constexpr Disp kLeanSites[] = {{0x4C411A, 0x724840}};
constexpr Disp kBrSizeSites[] = {{0x5F3723, 0x754C00}, {0x5F3730, 0x754C04}};

#define RELOC(n, base, tab, sites) {n, base, tab, sites, sizeof(sites) / sizeof(sites[0])}
const Reloc kRelocs[] = {
    RELOC("T-WATER", kTabWater, g_water, kWaterSites),
    RELOC("T-FAR", kTabFar, g_far, kFarSites),
    RELOC("T-EB74", kTabEB74, g_eb74, kEB74Sites),
    RELOC("T-EB8C", kTabEB8C, g_eb8c, kEB8CSites),
    RELOC("T-EBA8", kTabEBA8, g_eba8, kEBA8Sites),
    RELOC("T-715660", kTab715660, g_t715660, k715660Sites),
    RELOC("T-MINIMAP", kTabMinimap, g_minimap, kMinimapSites),
    RELOC("T-MMRECT", kTabMmRect, g_mm_rect, kMmRectSites),
    RELOC("T-MMPOS", kTabMmPos, g_mm_pos, kMmPosSites),
    RELOC("T-GATE", kTabGate, g_gate, kGateSites),
    RELOC("T-GAREA", kTabGArea, g_garea, kGAreaSites),
    RELOC("T-GNAME", kTabGName, g_gname, kGNameSites),
    RELOC("T-SLIDE", kSlideAngle, &g_slide, kSlideSites),
    RELOC("T-LEAN", kLeanPi, &g_lean, kLeanSites),
    RELOC("T-BRSIZE", kTabBrSize, g_brsize, kBrSizeSites),
};
#undef RELOC

void BuildTables() {
  std::memcpy(g_water, reinterpret_cast<const void*>(kTabWater), kVanillaMaps);
  std::memcpy(g_far, reinterpret_cast<const void*>(kTabFar), kVanillaMaps);
  std::memcpy(g_eb74, reinterpret_cast<const void*>(kTabEB74), kVanillaMaps);
  std::memcpy(g_eb8c, reinterpret_cast<const void*>(kTabEB8C), kVanillaMaps);
  std::memcpy(g_eba8, reinterpret_cast<const void*>(kTabEBA8), kVanillaMaps * 4);
  std::memcpy(g_t715660, reinterpret_cast<const void*>(kTab715660), kVanillaMaps * 4);
  std::memcpy(g_minimap, reinterpret_cast<const void*>(kTabMinimap), kVanillaMaps * sizeof(MinimapRow));
  std::memcpy(g_gate, reinterpret_cast<const void*>(kTabGate), kVanillaMaps * sizeof(g_gate[0]));
  std::memcpy(g_garea, reinterpret_cast<const void*>(kTabGArea), kVanillaMaps * sizeof(g_garea[0]));
  std::memcpy(g_gname, reinterpret_cast<const void*>(kTabGName), kVanillaMaps * sizeof(g_gname[0]));
  g_slide_stock = g_slide = *reinterpret_cast<const uint32_t*>(kSlideAngle);
  g_lean_stock = g_lean = *reinterpret_cast<const double*>(kLeanPi);
  // 24 rows on purpose: rows 18-23 keep the bytes a vanilla read past the 18-row end gets.
  std::memcpy(g_brsize, reinterpret_cast<const void*>(kTabBrSize), 24 * sizeof(g_brsize[0]));
  for (int n = 0; n < kNewMaps; ++n) {
    g_brsize[kFirstNewMap + n][0] = kNew[n].mm_w * 2.5f;
    g_brsize[kFirstNewMap + n][1] = kNew[n].mm_h * 2.5f;
  }
  // Row 23 ("no map") copies row 0, as a read past the vanilla end never hit it.
  for (int m = kVanillaMaps; m < kMapSlots; ++m) {
    const int n = m - kFirstNewMap;
    const int d = n < 0 ? 0 : kNew[n].donor;
    g_water[m] = 0;  // set in RegisterFiles when the map ships an Opl2w
    g_far[m] = 0;    // set in RegisterFiles when the map ships stageNNfar.sdf and far.g1t
    g_eb74[m] = g_eb74[d];
    g_eb8c[m] = g_eb8c[d];
    g_eba8[m] = g_eba8[d];
    g_t715660[m] = g_t715660[d];
    std::memcpy(g_garea[m], g_garea[1], sizeof(g_garea[m]));  // map 1: two "none" (kind 78) areas
    g_gname[m][0] = g_gname[m][1] = reinterpret_cast<const char*>(0x71E1FB);  // ""
    std::memset(g_gate[m], 0, sizeof(g_gate[m]));
    if (n < 0) {
      g_minimap[m] = g_minimap[0];
      continue;
    }
    std::memcpy(g_gate[m], kNew[n].gate, sizeof(g_gate[m]));
    // Map at texel 0,0 through the stock rect of the same size. Base glyphs: entries kMmStock + n * kMmGlyphMax..,
    // their count set per load (MinimapLoad); no gimmick glyphs (count 0, index never read).
    const uint32_t r = static_cast<uint32_t>(kNew[n].mm_rect);
    const uint32_t first = static_cast<uint32_t>(kMmStock + n * kMmGlyphMax);
    g_minimap[m] = {0, 0, r, first, first, kNew[n].mm_w, kNew[n].mm_h};
    g_env[n] = kNew[n].env;
  }
  // Minimap rects: the exe's 272, then the new maps' base glyphs (atlas size = the map rect's).
  std::memcpy(g_mm_rect, reinterpret_cast<const void*>(kTabMmRect), kMmStock * sizeof(MmRect));
  for (const MmGlyph& g : kMmGlyphs) {
    if (!IsNewMap(g.map)) continue;
    const int n = g.map - kFirstNewMap;
    if (g_mm_nbase[n] >= static_cast<uint32_t>(kMmGlyphMax)) continue;
    const MmRect& mr = g_mm_rect[kNew[n].mm_rect];
    const uint32_t i = kMmStock + n * kMmGlyphMax + g_mm_nbase[n];
    g_mm_rect[i] = {0, static_cast<uint16_t>(g_mm_nbase[n] + 1), g.x, g.y, g.w, g.h, mr.tw, mr.th};
    g_mm_pos[i][0] = static_cast<float>(g.px);
    g_mm_pos[i][1] = static_cast<float>(g.py);
    ++g_mm_nbase[n];
  }
  // Tong Gate floodgate bar (ps2_maps.md 17.6): 64xx instance 0, x 13000-15500, z 12500-18500, shown while
  // Act 3 (armed, standing) holds; second entry none.
  const int16_t floodgate[14] = {0x40, 0, 130, 125, 155, 185, 3, 0x4E, 0, 0, 0, 0, 0, -1};
  std::memcpy(g_garea[26], floodgate, sizeof(floodgate));
  g_gname[26][0] = "Floodgate";
  FloodgateBar();
}

// Tong Gate floodgate lock (ps2_maps.md 17.9). The data arms the 64xx gate at ev0 (Act 4) so that it stands
// closed from the start and Act 5 ("broken" = state 0 or 4) stays false until it falls. On the PS2 it can only
// be broken after ev41 ("Hurry, destroy the floodgate!"). Scenario 54 performs gimmick record 2 at ev0 and at
// ev47 (the PS2 disarm) and record 3 at ev41 (the PS2 arm), and record k performs Act k, so FUN_004cf3c0
// sees id 2 = lock and id 3 = unlock (Act 2 is not in S26-Act.bin: the id is seen at the entry, before the
// lookup fails). While locked, FUN_004c3fb0 states 1/2 keep the HP part at +0x158 = 3, which the weapon hit
// test FUN_004b2a70 skips (it needs < 2), as the stock unarmed state 0 does; the bar row is "none" (0x4E).
void FloodgateBar() {
  const int16_t kind = g_fg_locked ? 0x4E : 0x40;
  std::memcpy(g_garea[kFgMap], &kind, sizeof(kind));
}

// X-FLOODINIT, every battle (gimmick manager init): lock, and enable the lock on Tong Gate only.
void FloodgateInit(uint32_t map) {
  g_fg_on = map == static_cast<uint32_t>(kFgMap);
  g_fg_locked = true;
  FloodgateBar();
}

// X-FGACT: FUN_004cf3c0 entry, eax = Act id.
void FloodgateAct(uint32_t id) {
  if (!g_fg_on || (id != kFgLockAct && id != kFgUnlockAct)) return;
  const bool lock = id == kFgLockAct;
  if (lock == g_fg_locked) return;
  g_fg_locked = lock;
  FloodgateBar();
  LOG("ps2maps: map %d floodgate %s (Act %u)", kFgMap, lock ? "locked" : "breakable", id);
}

// X-FGHOLD: FUN_004c3fb0 entry, ecx = 64xx record (+0x10 HP object, +0x20 state). Per frame.
void FloodgateHold(uint32_t rec) {
  if (!g_fg_on || !rec) return;
  const uint32_t state = *reinterpret_cast<const uint32_t*>(rec + 0x20);
  const uint32_t hp = *reinterpret_cast<const uint32_t*>(rec + 0x10);
  if ((state != 1 && state != 2) || !hp) return;
  uint32_t& life = *reinterpret_cast<uint32_t*>(hp + 0x158);
  if (g_fg_locked && life == 0)
    life = 3;  // 0 = the arm's value (FUN_0049ee30); 1 / 2 = dying / broken (FUN_0049de80) are left alone
  else if (!g_fg_locked && life == 3)
    life = 0;  // 3 in states 1/2 is only ever ours
}

// Act diagnostic, maps 24-28 only (ps2_maps.md 21.7). From X-FGACT (FUN_004cf3c0 entry: eax = Act id, esi = Act
// object, [esi+4] = table of {id, kind, b2, b3}, [esi+8] = record count): one line per Act, and for kind 0x48
// (72xx show / hide, FUN_004cb390: b2 = instance, b3 0 = show from state 0, 1 = hide from state 1) the whole 72xx
// list of the gimmick manager [0x75C4A0] (+0x40 count, +0x44 {object, state}). Each object: +0x160 (0 drawn +
// collides, 1 drawn, 2 collides, 3 neither), +0x150 type, +0xE4 / +0xE8 group / 100 and % 100, +0x110 position.
// The list is dumped before the Act runs, so each dump also shows what the previous Act did. Player 1's
// distance (FUN_004e7700's path: [0x75C4BC] or [0x75C4D0] +8 = block, record +0xE30, actor index word +0x2E8,
// actor block + 0x30D00 + i * 0x318, position +0x14) tells whether the player could have seen the object.
// Integer only (runs in a cave): floats are printed through F32Int. Capped per battle.
constexpr uintptr_t kGimmickMgr = 0x75C4A0;
constexpr uintptr_t kPlayerBaseA = 0x75C4BC, kPlayerBaseB = 0x75C4D0;
constexpr uint32_t kActKind72 = 0x48;
constexpr int kActLogCap = 160;  // lines per battle (Ru Xu Kou: 13 Acts x 7 lines)
constexpr uint32_t kList72Max = 8;
int g_act_map = -1;              // map of the battle whose gimmick manager was set up last (X-FLOODINIT)
int g_act_lines = 0;

// f32 bits -> int, truncated toward zero; |v| >= 2^31 saturates.
int32_t F32Int(uint32_t b) {
  const int e = static_cast<int>((b >> 23) & 0xFF) - 127;
  if (e < 0) return 0;
  const int32_t sign = (b >> 31) ? -1 : 1;
  if (e > 30) return sign * 0x7FFFFFFF;
  const uint32_t m = (b & 0x7FFFFF) | 0x800000;
  const uint32_t v = e >= 23 ? m << (e - 23) : m >> (23 - e);
  return sign * static_cast<int32_t>(v);
}

uint32_t ISqrt(uint64_t v) {
  uint64_t r = 0, bit = 1ull << 62;
  while (bit > v) bit >>= 2;
  while (bit) {
    if (v >= r + bit) {
      v -= r + bit;
      r = (r >> 1) + bit;
    } else {
      r >>= 1;
    }
    bit >>= 2;
  }
  return static_cast<uint32_t>(r);
}

// Player 1's x / z (game units), false when there is no live actor.
bool PlayerXZ(int32_t* x, int32_t* z) {
  __try {
    uintptr_t base = *reinterpret_cast<const uintptr_t*>(kPlayerBaseA);
    if (!base) base = *reinterpret_cast<const uintptr_t*>(kPlayerBaseB);
    if (!base) return false;
    const uintptr_t block = *reinterpret_cast<const uintptr_t*>(base + 8);
    if (!block) return false;
    const uint16_t idx = *reinterpret_cast<const uint16_t*>(block + 0xE30 + 0x2E8);
    if (idx == 0x64) return false;
    const uintptr_t actor = block + 0x30D00 + static_cast<uintptr_t>(idx) * 0x318;
    if (*reinterpret_cast<const uint32_t*>(actor + 0x2F8) != 0) return false;  // FUN_004e7700's gate (0x4E775C)
    *x = F32Int(*reinterpret_cast<const uint32_t*>(actor + 0x14));
    *z = F32Int(*reinterpret_cast<const uint32_t*>(actor + 0x1C));
    return true;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
}

int g_item_lines = 0;  // item spawn diagnostic lines this battle (ItemLogRoom)
int g_camp_lines = 0;  // camp owner change diagnostic lines this battle (CampLogRoom)
int g_move_lines = 0;  // movement diagnostic lines this battle (MoveLogRoom)

void ActDiagInit(uint32_t map) {
  g_act_map = static_cast<int>(map);
  g_act_lines = 0;
  g_item_lines = 0;
  g_camp_lines = 0;
  g_move_lines = 0;
}

bool ActLogRoom() {
  if (g_act_lines >= kActLogCap) return false;
  if (++g_act_lines == kActLogCap) LOG("ps2maps: map %d Act log: %d lines, the rest of this battle is not logged",
                                       g_act_map, kActLogCap);
  return g_act_lines < kActLogCap;
}

uint32_t U32At(uintptr_t p, uint32_t off) { return *reinterpret_cast<const uint32_t*>(p + off); }

void Dump72(int32_t px, int32_t pz, bool have_player) {
  __try {
    const uintptr_t mgr = *reinterpret_cast<const uintptr_t*>(kGimmickMgr);
    if (!mgr) {
      if (ActLogRoom()) LOG("ps2maps:   72xx: no gimmick manager");
      return;
    }
    const uint32_t n = *reinterpret_cast<const uint32_t*>(mgr + 0x40);
    const uintptr_t list = *reinterpret_cast<const uintptr_t*>(mgr + 0x44);
    if (!list || !n) {
      if (ActLogRoom()) LOG("ps2maps:   72xx: count %u list %08X (nothing registered)", n, static_cast<uint32_t>(list));
      return;
    }
    for (uint32_t i = 0; i < n && i < kList72Max; ++i) {
      const uintptr_t obj = *reinterpret_cast<const uintptr_t*>(list + 8 * i);
      const uint32_t state = *reinterpret_cast<const uint32_t*>(list + 8 * i + 4);
      if (!ActLogRoom()) return;
      if (!obj) {
        LOG("ps2maps:   72xx[%u/%u] no object, state %u", i, n, state);
        continue;
      }
      const int32_t x = F32Int(U32At(obj, 0x110)), y = F32Int(U32At(obj, 0x114)), z = F32Int(U32At(obj, 0x118));
      const uint32_t vis = U32At(obj, 0x160);
      uint32_t dist = 0;
      if (have_player) {
        const int64_t dx = static_cast<int64_t>(x) - px, dz = static_cast<int64_t>(z) - pz;
        dist = ISqrt(static_cast<uint64_t>(dx * dx + dz * dz));
      }
      LOG("ps2maps:   72xx[%u/%u] obj %08X state %u +160 %u (%s) type %u group %d/%d at (%d, %d, %d) player %s%u, "
          "H/M/L/C %08X %08X %08X %08X",
          i, n, static_cast<uint32_t>(obj), state, vis, vis < 2 ? "drawn" : "not drawn", U32At(obj, 0x150),
          static_cast<int32_t>(U32At(obj, 0xE4)), static_cast<int32_t>(U32At(obj, 0xE8)), x, y, z,
          have_player ? "" : "? ", dist, U32At(obj, 0x140), U32At(obj, 0x144), U32At(obj, 0x148), U32At(obj, 0x14C));
    }
    if (n > kList72Max && ActLogRoom()) LOG("ps2maps:   72xx: %u more not shown", n - kList72Max);
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    if (ActLogRoom()) LOG("ps2maps:   72xx: read fault");
  }
}

// X-FGACT: FUN_004cf3c0 entry. id = eax, act = esi (after the replayed `mov esi,ecx`).
void ActDiag(uint32_t id, uint32_t act) {
  if (!IsNewMap(g_act_map) || !ActLogRoom()) return;
  int32_t px = 0, pz = 0;
  const bool have_player = PlayerXZ(&px, &pz);
  uint32_t kind = 0, b2 = 0, b3 = 0, n = 0, table = 0;
  int found = -1;
  __try {
    table = act ? *reinterpret_cast<const uint32_t*>(act + 4) : 0;
    n = act ? *reinterpret_cast<const uint32_t*>(act + 8) : 0;
    for (uint32_t i = 0; table && i < n && i < 256; ++i) {
      const uint8_t* rec = reinterpret_cast<const uint8_t*>(table + 4 * i);
      if (rec[0] == (id & 0xFF)) {  // FUN_004cf3c0: movzx byte vs the id
        found = static_cast<int>(i);
        kind = rec[1];
        b2 = rec[2];
        b3 = rec[3];
        break;
      }
    }
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    table = 0;
  }
  if (!table) {
    LOG("ps2maps: map %d Act %d: no Act table (object %08X)", g_act_map, static_cast<int32_t>(id), act);
    return;
  }
  if (found < 0) {
    LOG("ps2maps: map %d Act %d: not in S%02d-Act (%u records) - nothing performed; player at (%d, %d)%s", g_act_map,
        static_cast<int32_t>(id), g_act_map, n, px, pz, have_player ? "" : " (none)");
    return;
  }
  if (kind != kActKind72) {
    LOG("ps2maps: map %d Act %d: record %d kind 0x%02X b2 %u b3 %u; player at (%d, %d)%s", g_act_map,
        static_cast<int32_t>(id), found, kind, b2, b3, px, pz, have_player ? "" : " (none)");
    return;
  }
  // FUN_004cb390's outcome: show only from state 0, hide only from state 1, no bound check on the instance.
  const char* outcome = "no 72xx list";
  uint32_t st = 0;
  __try {
    const uintptr_t mgr = *reinterpret_cast<const uintptr_t*>(kGimmickMgr);
    const uintptr_t list = mgr ? *reinterpret_cast<const uintptr_t*>(mgr + 0x44) : 0;
    const uint32_t cnt = mgr ? *reinterpret_cast<const uint32_t*>(mgr + 0x40) : 0;
    if (list && b2 >= cnt) {
      outcome = "instance >= count (out of bounds)";
    } else if (list) {
      st = *reinterpret_cast<const uint32_t*>(list + 8 * b2 + 4);
      outcome = b3 > 1 ? "no-op (op not 0/1)" : st == b3 ? "toggles" : "no-op (state)";
    }
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    outcome = "read fault";
  }
  LOG("ps2maps: map %d Act %d: record %d 72xx %s instance %u (group %u): state %u -> %s; player at (%d, %d)%s - "
      "list before:", g_act_map, static_cast<int32_t>(id), found, b3 == 0 ? "show" : b3 == 1 ? "hide" : "op?", b2,
      7200 + b2, st, outcome, px, pz, have_player ? "" : " (none)");
  Dump72(px, pz, have_player);
}

// ---------------------------------------------------------------------------
// Code sites
// ---------------------------------------------------------------------------
// Register numbers are the x86 encoding (EAX 0 .. EDI 7). Regs is the PUSHAD
// frame, in memory order.
enum Reg : uint8_t { EAX, ECX, EDX, EBX, ESP, EBP, ESI, EDI };
struct Regs {
  uint32_t edi, esi, ebp, esp, ebx, edx, ecx, eax;
  uint32_t& r(Reg x) { return (&edi)[7 - x]; }
};
static_assert(sizeof(Regs) == 32);

// kSet:  the original instruction(s) are dropped; SiteHook computes the result.
// kTemp: `src` is replaced for the replayed instruction(s), then restored.
// kPost: the instruction(s) are replayed first, then SiteHook edits `dst`.
// kCall: E8 rel32 whose target is replaced (no cave).
enum Mode : uint8_t { kSet, kTemp, kPost, kCall };
enum Special : uint8_t {
  S_FILE,      // dst = base + Resolve(fam, src)
  S_FILESIZE,  // src = Resolve(fam, src / 5) * 5 (folded size read)
  S_CLAMP,     // src = kHost for a new map
  S_STAGEBYTE, // byte [esi+edi+0x28018] = 1 only for map (esi) 0-1 (engine_fixes.cpp, STAGE-BYTE)
  S_ZERO,      // dst = 0 for a new map (FUN_0058fc90: map 0's flags are all 0)
  S_DONOR,     // dst = donor for a new map (FUN_00549ef0 stack pairs)
  S_BRIEF,     // dst = BriefResolve(dst) (FUN_0048b890 briefing set)
  S_GIM1,      // FUN_00541230: esi = record(map = eax, k = ebx), eax = map * 5
  S_GIM2,      // FUN_00541350: esi = record(map = edx / 5, k = eax)
  S_ENV,       // call FUN_0049bfc0 -> EnvThunk
  S_WATERGRID, // dst = 6 for a new map (water floor by grid search, ps2_maps.md §13)
  S_FLOOD,     // FloodInit(map = src, manager = dst) (Tong Gate flood)
  S_FGACT,     // ActDiag(Act id = eax, Act object = esi) + FloodgateAct(Act id = src)
  S_FGHOLD,    // FloodgateHold(64xx record = src)
};
enum Verify { kBytesOk, kSemOpen };
struct Site {
  const char* name;
  uintptr_t va;
  uint8_t len;
  const char* orig;
  Mode mode;
  Special special;
  Reg src, dst;
  int fam;  // F_* for S_FILE / S_FILESIZE, else -1
  Verify verify;
};

// Instruction boundaries and the absence of flag consumers after the kSet
// sites (whose `add` flags are not reproduced) were checked on the objdump.
const Site kSites[] = {
    // Archive ids (add reg,imm32 / lea dst,[src+imm32])
    {"F-MM", 0x5611EC, 5, "\x05\x9B\x00\x00\x00", kSet, S_FILE, EAX, EAX, F_MM, kBytesOk},
    {"F-AREA", 0x429D78, 6, "\x81\xC1\xB2\x00\x00\x00", kSet, S_FILE, ECX, ECX, F_AREA, kBytesOk},
    {"F-ALG1", 0x45EF50, 5, "\x05\xFC\x00\x00\x00", kSet, S_FILE, EAX, EAX, F_ALG, kBytesOk},
    {"F-ALG2", 0x45F520, 5, "\x05\xFC\x00\x00\x00", kSet, S_FILE, EAX, EAX, F_ALG, kBytesOk},
    {"F-MODELH", 0x492F06, 6, "\x81\xC6\x3F\x01\x00\x00", kSet, S_FILE, ESI, ESI, F_MODELH, kBytesOk},
    {"F-MODELM", 0x493032, 6, "\x81\xC6\x56\x01\x00\x00", kSet, S_FILE, ESI, ESI, F_MODELM, kBytesOk},
    {"F-MODELL", 0x493156, 6, "\x81\xC6\x6D\x01\x00\x00", kSet, S_FILE, ESI, ESI, F_MODELL, kBytesOk},
    {"F-MODELC", 0x49324B, 6, "\x81\xC6\x84\x01\x00\x00", kSet, S_FILE, ESI, ESI, F_MODELC, kBytesOk},
    {"F-MODELR", 0x493347, 6, "\x81\xC6\x9B\x01\x00\x00", kSet, S_FILE, ESI, ESI, F_MODELR, kBytesOk},
    {"F-MODELG1T", 0x49FF76, 6, "\x8D\x8F\xB2\x01\x00\x00", kSet, S_FILE, EDI, ECX, F_MODELG1T, kBytesOk},
    {"F-GROUND", 0x49FFFD, 6, "\x8D\x8F\x3C\x02\x00\x00", kSet, S_FILE, EDI, ECX, F_GROUND, kBytesOk},
    {"F-LOW", 0x4A0031, 6, "\x8D\x8F\x53\x02\x00\x00", kSet, S_FILE, EDI, ECX, F_LOW, kBytesOk},
    {"F-OPL2", 0x48AF5E, 5, "\x05\xC9\x01\x00\x00", kSet, S_FILE, EAX, EAX, F_OPL2, kBytesOk},
    {"F-OPL2W", 0x48B062, 5, "\x05\xE0\x01\x00\x00", kSet, S_FILE, EAX, EAX, F_OPL2W, kBytesOk},
    {"F-COLL", 0x492D54, 5, "\x05\xF7\x01\x00\x00", kSet, S_FILE, EAX, EAX, F_COLL, kBytesOk},
    {"F-SDF", 0x497EEF, 6, "\x81\xC6\x0E\x02\x00\x00", kSet, S_FILE, ESI, ESI, F_SDF, kBytesOk},
    {"F-FARSDF", 0x49891C, 6, "\x81\xC6\x25\x02\x00\x00", kSet, S_FILE, ESI, ESI, F_FARSDF, kBytesOk},
    {"F-FARG1T", 0x4987D4, 6, "\x81\xC1\x6A\x02\x00\x00", kSet, S_FILE, ECX, ECX, F_FARG1T, kBytesOk},
    {"F-NOENTER", 0x48261D, 6, "\x8D\x87\x81\x02\x00\x00", kSet, S_FILE, EDI, EAX, F_NOENTER, kBytesOk},
    {"F-SOUKA", 0x482637, 6, "\x8D\x8F\xAF\x02\x00\x00", kSet, S_FILE, EDI, ECX, F_SOUKA, kBytesOk},
    {"F-BURNED", 0x482657, 6, "\x8D\x97\xC6\x02\x00\x00", kSet, S_FILE, EDI, EDX, F_BURNED, kBytesOk},
    {"F-SLOPECELL", 0x482677, 6, "\x8D\x87\xDF\x02\x00\x00", kSet, S_FILE, EDI, EAX, F_SLOPECELL, kBytesOk},
    {"F-STEP", 0x482693, 6, "\x8D\x8F\xF8\x02\x00\x00", kSet, S_FILE, EDI, ECX, F_STEP, kBytesOk},
    {"F-ACT", 0x4CF351, 6, "\x8D\x86\x6E\x03\x00\x00", kSet, S_FILE, ESI, EAX, F_ACT, kBytesOk},
    {"F-WINCAM", 0x4EE274, 5, "\x05\x05\x06\x00\x00", kSet, S_FILE, EAX, EAX, F_WINCAM, kBytesOk},
    // Size reads folded into the entry table: mov reg,[eax+ecx*4+0x240+base*0x14], ecx = map*5.
    {"Z-SDF", 0x497EC3, 7, "\x8B\xBC\x88\x58\x2B\x00\x00", kTemp, S_FILESIZE, ECX, ECX, F_SDF, kBytesOk},
    {"Z-FARG1T", 0x4987AA, 7, "\x8B\xB4\x88\x88\x32\x00\x00", kTemp, S_FILESIZE, ECX, ECX, F_FARG1T, kBytesOk},
    {"Z-ACT", 0x4CF3A0, 7, "\x8B\x94\x88\xD8\x46\x00\x00", kTemp, S_FILESIZE, ECX, ECX, F_ACT, kBytesOk},
    // Stage setup (FUN_00490280, esi = map, edi = stage): `mov byte [esi+edi+0x28018],1` indexes a two-entry
    // per-viewport array by map id, so stock maps 2-22 already write past it (maps 12-21 into viewport 0's
    // slot cache at +0x28024) and maps 24-28 would reach the dword array at +0x28030. Only maps 0-1 write
    // (the same rule as engine_fixes.cpp, which patches these bytes when ps2maps is off).
    {"X-STAGEBYTE", 0x4902BB, 8, "\xC6\x84\x3E\x18\x80\x02\x00\x01", kSet, S_STAGEBYTE, ESI, ESI, -1, kBytesOk},
    // FUN_0058fc90: 4 flags per map in a stack array, no bound. eax is used
    // only as that index afterwards.
    {"X-FLAGS4", 0x58FE3A, 6, "\x8B\x80\xAC\x06\x00\x00", kPost, S_ZERO, EAX, EAX, -1, kBytesOk},
    // FUN_00549ef0: float pair per map in a stack array, no bound. ebx is used
    // only as that index ([esp+ebx*8+0x9C], [esp+ebx*8+0xA0]).
    {"X-PAIR", 0x54A13C, 6, "\x8B\x58\x10\x0F\x5A\xC8", kPost, S_DONOR, EBX, EBX, -1, kSemOpen},
    // gimmickpac records: the loader (FUN_00541180) copies 23 sub-files of
    // 0x6B8 bytes, and the object continues at +0x9A88, so new maps read
    // from DLL buffers.
    {"X-GIM1", 0x54123E, 11, "\x8D\x04\x80\x8D\x34\xC3\x6B\xF6\x2B\x03\xF7", kSet, S_GIM1, EAX, ESI, -1, kBytesOk},
    {"X-GIM2", 0x541399, 8, "\x8D\x34\xD0\x6B\xF6\x2B\x03\xF7", kSet, S_GIM2, EDX, ESI, -1, kBytesOk},
    // Briefing screen (FUN_0048b890, called by FUN_005f98d0, which ignores its result): it loads the
    // briefing set (0x314/0x326/0x338/0x34A/0x35C + map, 18 maps) only for map <= 0x11, and the screen
    // then draws [obj+0x420] (FUN_0048cb50) -> null read at 0x48CB6A for a new map (seen in game,
    // 2026-12-13). esi is the only map source of FUN_0048b890, FUN_0048ce50 and FUN_0048d2e0 (stored in
    // [obj+0x4340]). A new map uses its own set through kBriefHost's entries, else its donor's set.
    {"X-BRIEF", 0x48B8AD, 6, "\x8B\xB0\xAC\x06\x00\x00", kPost, S_BRIEF, ESI, ESI, -1, kBytesOk},
    // Stage sound emitters (FUN_0059a010: cmp eax,0x16; ja -> skip, then sndstg 0x385 + map). A
    // skipped load leaves [obj+0x98] null and the per-frame update reads it at 0x59A61D (seen in game
    // on He Bei and Tong Gate, 2026-12-13). Map 22 ships the same 24-byte empty file the new maps use.
    // That form has only the dry emitter set. Tong Gate's flood (state 2) selects set 1 (FUN_0059A5E0), which
    // read past the file and crashed in the flood movie at 0x59A662 (2026-12-18), so mods\sound\sndstg\
    // sndstg22.bin is a 32-byte two-set empty form (ps2_maps.md, sndstg).
    {"X-SNDSTG", 0x59A015, 6, "\x8B\x80\xAC\x06\x00\x00", kPost, S_CLAMP, EAX, EAX, -1, kBytesOk},
    // Water floor (ps2_maps.md §13): FUN_00485210 (BurnedCell bit 3 -> floor height) and the stage
    // water sound (FUN_0059a6c0) test map == 6/8/11/16 and then search the Opl2w objects in the
    // grid at stage+0x282a4 for the bbox under the point; any other map takes object 0's top. A new
    // map has several water levels, so it takes the grid path. eax is rewritten after both branches.
    {"X-WATERH", 0x48523C, 6, "\x8B\x80\xAC\x06\x00\x00", kPost, S_WATERGRID, EAX, EAX, -1, kBytesOk},
    {"X-WATERSND", 0x59AADF, 5, "\xA1\xC4\x56\x77\x00", kPost, S_WATERGRID, EAX, EAX, -1, kBytesOk},
    // Gimmick manager init (tail at 0x4C32DC, ebp = map, ebx = manager; map 12 sets +0x70/+0x78 at 0x4C31F2):
    // Tong Gate's flood is enabled here when its flooded cells loaded (ps2_maps.md 16.6).
    {"X-FLOODINIT", 0x4C32DC, 6, "\x89\xAB\x94\x00\x00\x00", kPost, S_FLOOD, EBP, EBX, -1, kBytesOk},
    // Floodgate lock (ps2_maps.md 17.9). Act perform FUN_004cf3c0 entry (push ebx; push esi; mov esi,ecx;
    // mov ecx,[esi+4]; eax = id, unchanged), and the 64xx update FUN_004c3fb0 entry (mov eax,[ecx+20h];
    // mov edx,3; ecx = record, the only argument). No branch lands inside either range.
    {"X-FGACT", 0x4CF3C0, 7, "\x53\x56\x8B\xF1\x8B\x4E\x04", kPost, S_FGACT, EAX, EAX, -1, kBytesOk},
    {"X-FGHOLD", 0x4C3FB0, 8, "\x8B\x41\x20\xBA\x03\x00\x00\x00", kPost, S_FGHOLD, ECX, ECX, -1, kBytesOk},
    // Env set switch (FUN_0049bfc0: cmp eax,0x16; ja -> 0). Call from FUN_0049c070.
    {"K-ENV", 0x49C0AD, 5, "\xE8\x0E\xFF\xFF\xFF", kCall, S_ENV, EAX, EAX, -1, kSemOpen},
};
constexpr size_t kSiteCount = sizeof(kSites) / sizeof(kSites[0]);
constexpr uintptr_t kEnvFunc = 0x49BFC0;

uint32_t GimmickRecord(uint32_t map, uint32_t k, uint32_t obj) {
  if (IsNewMap(static_cast<int>(map)) && k < kGimmickSize / kGimmickRecord)
    return static_cast<uint32_t>(reinterpret_cast<uintptr_t>(&g_gimmick[map - kFirstNewMap][k * kGimmickRecord]));
  return (k + map * 40) * kGimmickRecord + obj;  // vanilla: (k + map*5*8) * 0x2B + obj
}

// F-MM (FUN_00561170's load path; FUN_00561470 builds the sprites right after, at 0x561251): copy the stock
// positions (filled by the static initializer, which has run by now) and give a new map its base glyphs only
// while its own mmNN.lzp is served (out == kHost); a donor's atlas has other art at those rects. Runs inside a cave.
void MinimapLoad(int map, int out) {
  std::memcpy(g_mm_pos, reinterpret_cast<const void*>(kTabMmPos), sizeof(float) * 2 * kMmStock);
  if (IsNewMap(map)) g_minimap[map].n_base = out == kHost ? g_mm_nbase[map - kFirstNewMap] : 0;
}

void __cdecl SiteHook(uint32_t index, Regs* r) {
  if (index >= kSiteCount) return;
  const Site& s = kSites[index];
  const auto map_of = [](uint32_t v) { return static_cast<int>(v); };
  switch (s.special) {
    case S_FILE: {
      const int map = map_of(r->r(s.src));
      if (s.fam == F_SDF) {
        g_slide = IsNewMap(map) ? kSlideNone : g_slide_stock;
        g_lean = map == kLeanOffMap ? 0.0 : g_lean_stock;
      }
      const int out = Resolve(s.fam, map);
      if (s.fam == F_MM) MinimapLoad(map, out);
      r->r(s.dst) = kFam[s.fam].base + static_cast<uint32_t>(out);
      break;
    }
    case S_FILESIZE: {
      const uint32_t v = r->r(s.src);
      if (v % 5 == 0) r->r(s.src) = static_cast<uint32_t>(Resolve(s.fam, map_of(v / 5))) * 5;
      break;
    }
    case S_CLAMP:
      if (IsNewMap(map_of(r->r(s.src)))) r->r(s.src) = kHost;
      break;
    case S_STAGEBYTE:
      if (r->esi < 2) *reinterpret_cast<uint8_t*>(static_cast<uintptr_t>(r->esi + r->edi + 0x28018)) = 1;
      break;
    case S_ZERO:
      if (IsNewMap(map_of(r->r(s.dst)))) r->r(s.dst) = 0;
      break;
    case S_DONOR:
      if (IsNewMap(map_of(r->r(s.dst)))) r->r(s.dst) = static_cast<uint32_t>(kNew[r->r(s.dst) - kFirstNewMap].donor);
      break;
    case S_BRIEF:
      r->r(s.dst) = static_cast<uint32_t>(BriefResolve(map_of(r->r(s.dst))));
      break;
    case S_GIM1:  // in: eax map, ebx k, edi object. out: eax map*5, esi record
      r->esi = GimmickRecord(r->eax, r->ebx, r->edi);
      r->eax *= 5;
      break;
    case S_GIM2:  // in: edx map*5, eax k, edi object. out: esi record
      r->esi = (r->edx % 5 == 0) ? GimmickRecord(r->edx / 5, r->eax, r->edi)
                                  : (r->eax + r->edx * 8) * kGimmickRecord + r->edi;
      break;
    case S_WATERGRID:
      if (IsNewMap(map_of(r->r(s.dst)))) r->r(s.dst) = 6;
      break;
    case S_FLOOD:
      ActDiagInit(r->r(s.src));
      FloodgateInit(r->r(s.src));
      FloodInit(r->r(s.src), r->r(s.dst));
      break;
    case S_FGACT:
      ActDiag(r->eax, r->esi);
      FloodgateAct(r->r(s.src));
      break;
    case S_FGHOLD:
      FloodgateHold(r->r(s.src));
      break;
    default:
      break;
  }
}

// [esp+4] site index, [esp+8] Regs*. Saves xmm0-7 around SiteHook.
__declspec(naked) void HookEntry() {
  __asm {
    sub esp, 128
    movups [esp], xmm0
    movups [esp+16], xmm1
    movups [esp+32], xmm2
    movups [esp+48], xmm3
    movups [esp+64], xmm4
    movups [esp+80], xmm5
    movups [esp+96], xmm6
    movups [esp+112], xmm7
    push dword ptr [esp+136]  // Regs*
    push dword ptr [esp+136]  // site index
    call SiteHook
    add esp, 8
    movups xmm0, [esp]
    movups xmm1, [esp+16]
    movups xmm2, [esp+32]
    movups xmm3, [esp+48]
    movups xmm4, [esp+64]
    movups xmm5, [esp+80]
    movups xmm6, [esp+96]
    movups xmm7, [esp+112]
    add esp, 128
    ret
  }
}

// FUN_0049bfc0 for maps 24-28 (eax = map, returns eax; other registers kept).
uintptr_t g_env_orig = kEnvFunc;
__declspec(naked) void EnvThunk() {
  __asm {
    cmp eax, 24
    jb vanilla
    cmp eax, 28
    ja vanilla
    mov eax, dword ptr [g_env + eax*4 - 96]
    ret
  vanilla:
    jmp dword ptr [g_env_orig]
  }
}

// ---------------------------------------------------------------------------
// Cave stubs, generated at install:
//   [kTemp: push src] [kPost: orig]
//   pushfd; pushad; push esp; push index; call HookEntry; add esp,8; popad; popfd
//   [kTemp: orig; pop src]
//   jmp va+len
// ---------------------------------------------------------------------------
uint8_t* g_stubs = nullptr;
constexpr size_t kStubSize = 64;

void Put32(uint8_t*& p, uint32_t v) {
  std::memcpy(p, &v, 4);
  p += 4;
}
void PutRel(uint8_t*& p, uint8_t op, uintptr_t target) {
  *p++ = op;
  Put32(p, static_cast<uint32_t>(target - (reinterpret_cast<uintptr_t>(p) + 4)));
}

bool EmitStub(size_t index, uint8_t* p) {
  const Site& s = kSites[index];
  uint8_t* const start = p;
  if (s.mode == kTemp) *p++ = static_cast<uint8_t>(0x50 + s.src);
  if (s.mode == kPost) {
    std::memcpy(p, s.orig, s.len);
    p += s.len;
  }
  *p++ = 0x9C;  // pushfd
  *p++ = 0x60;  // pushad
  *p++ = 0x54;  // push esp (-> Regs)
  *p++ = 0x68;  // push imm32
  Put32(p, static_cast<uint32_t>(index));
  PutRel(p, 0xE8, reinterpret_cast<uintptr_t>(&HookEntry));
  *p++ = 0x83;  // add esp,8
  *p++ = 0xC4;
  *p++ = 0x08;
  *p++ = 0x61;  // popad
  *p++ = 0x9D;  // popfd
  if (s.mode == kTemp) {
    std::memcpy(p, s.orig, s.len);
    p += s.len;
    *p++ = static_cast<uint8_t>(0x58 + s.src);
  }
  PutRel(p, 0xE9, s.va + s.len);
  return static_cast<size_t>(p - start) <= kStubSize;
}

bool WriteJmpTo(const Site& s, const void* target) {
  uint8_t buf[16];
  if (s.len < 5 || s.len > sizeof(buf)) return false;
  std::memset(buf, 0x90, s.len);
  buf[0] = 0xE9;
  const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(target) - (s.va + 5));
  std::memcpy(buf + 1, &rel, 4);
  return hooks::WriteMemory(reinterpret_cast<void*>(s.va), buf, s.len);
}

// ---------------------------------------------------------------------------
// Data files
// ---------------------------------------------------------------------------
std::wstring Widen(const char* s) {
  std::wstring w;
  for (; *s; ++s) w.push_back(static_cast<wchar_t>(static_cast<unsigned char>(*s)));
  return w;
}

void RegisterFiles() {
  for (int n = 0; n < kNewMaps; ++n) {
    const int map = kFirstNewMap + n;
    int missing = 0;
    for (int f = 0; f < F_COUNT; ++f) {
      char rel[96];
      std::snprintf(rel, sizeof(rel), kFam[f].path, map);
      const std::wstring path = config::GameDir() + L"mods\\ps2\\" + Widen(rel);
      g_file[n][f] = GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES ? -1 : RegisterVirtualFile(path);
      if (g_file[n][f] < 0 && kFam[f].required) {
        if (missing++ < 3) LOG("ps2maps: map %d: no %s", map, rel);
      }
    }
    g_registered[n] = missing == 0;
    // Water flag (0x74EB44 row, copied to stage+0x27FC0): FUN_0048b040 loads Opl2w only when it is set and
    // fails the stage load if the file is missing, so it follows the file (Tong Gate; ps2_maps.md water).
    g_water[map] = g_registered[n] && g_file[n][F_OPL2W] >= 0 ? 1 : 0;

    // Far ground flag (0x74EB5C row): loads, draws and moves stageNNfar (docs/re/ps2_maps.md "Horizon").
    g_far[map] = g_registered[n] && g_file[n][F_FARSDF] >= 0 && g_file[n][F_FARG1T] >= 0 ? 1 : 0;

    // gimmickpac record set: 0xFF in byte 0 is "no gimmick" (FUN_00541350).
    std::memset(g_gimmick[n], 0xFF, kGimmickSize);
    wchar_t gp[64];
    std::swprintf(gp, 64, kGimmickPath, map);
    const std::wstring gpath = config::GameDir() + gp;
    bool gim = false;
    HANDLE h = CreateFileW(gpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
    if (h != INVALID_HANDLE_VALUE) {
      DWORD got = 0;
      gim = GetFileSize(h, nullptr) == kGimmickSize && ReadFile(h, g_gimmick[n], kGimmickSize, &got, nullptr) &&
            got == kGimmickSize;
      CloseHandle(h);
      if (!gim) std::memset(g_gimmick[n], 0xFF, kGimmickSize);
    }
    LOG("ps2maps: map %d (%s): %s, %d required file(s) missing, gimmick records %s", map, kNew[n].name,
        g_registered[n] ? "complete" : "INCOMPLETE - battles use the donor's files", missing,
        gim ? "loaded" : "none");

    // Briefing set: all five or none (BriefResolve).
    int brief = 0;
    for (int f = 0; f < kBriefFams; ++f) {
      char rel[96];
      std::snprintf(rel, sizeof(rel), kBrief[f].path, map);
      const std::wstring path = config::GameDir() + L"mods\\ps2\\" + Widen(rel);
      g_brief_file[n][f] = GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES ? -1 : RegisterVirtualFile(path);
      brief += g_brief_file[n][f] >= 0;
    }
    g_brief_registered[n] = brief == kBriefFams;
    LOG("ps2maps: map %d briefing set: %s (%d of %d files)", map,
        g_brief_registered[n] ? "own" : "donor's", brief, kBriefFams);
  }

  // Tong Gate flood: the three flooded cell files (virtual) and the per-object rise table (read here).
  int flood = 0;
  for (int f = 0; f < kFloodFams; ++f) {
    char rel[96];
    std::snprintf(rel, sizeof(rel), kFlood[f].path, kFloodMap);
    const std::wstring path = config::GameDir() + L"mods\\ps2\\" + Widen(rel);
    g_flood_file[f] = GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES ? -1 : RegisterVirtualFile(path);
    flood += g_flood_file[f] >= 0;
  }
  g_rise_n = 0;
  wchar_t rp[64];
  std::swprintf(rp, 64, kRisePath, kFloodMap);
  const std::wstring rpath = config::GameDir() + rp;
  HANDLE h = CreateFileW(rpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  if (h != INVALID_HANDLE_VALUE) {
    const DWORD sz = GetFileSize(h, nullptr);
    DWORD got = 0;
    if (sz && sz % 4 == 0 && sz / 4 <= kRiseMax && ReadFile(h, g_rise, sz, &got, nullptr) && got == sz) g_rise_n = sz / 4;
    CloseHandle(h);
  }
  if (flood < kFloodFams) g_rise_n = 0;
  LOG("ps2maps: map %d flood: %d of %d cell files, %u rise entries%s", kFloodMap, flood, kFloodFams, g_rise_n,
      g_rise_n ? "" : " - no flood");
}

// ---------------------------------------------------------------------------
// Item / base diagnostic, maps 24-28 only (docs/re/ps2_maps.md 23). Logs nothing on a stock map.
//  - every item spawn, FUN_004FFA40(id, pos, f, f) (stdcall, ret 0x10, at most 100 items, NULL when full),
//    with its caller: 0x49Dxxx = a broken pot or crate (FUN_0049D730 / FUN_0049DAE0),
//    0x4EB43C = FUN_004EB3D0 (then also its caller: 0x526Fxx = a base's item, FUN_00526F20),
//    0x431xxx = an officer's drop (FUN_00430FB0), 0x52Cxxx = FUN_0052C590 (not traced);
//  - every camp owner change. FUN_005277D0(camp, counts) (cdecl, called only from the per-camp task
//    FUN_00528640, so it runs on every camp tick and mostly returns early); the hook compares owner +0x1EC
//    before and after and logs a change with the fields FUN_00526F20 tests before it gives a base item: type +0xC4 (not 1 / 4, table 0x71FED0[type] < 0x14), owner +0x1EC == the player's
//    force [0x75C434]+0x94, countdown +0x1E4 == 0; interval +0x1E8, item position +0x1D4.
// ---------------------------------------------------------------------------
constexpr uintptr_t kItemSpawn = 0x4FFA40, kCampCapture = 0x5277D0;
constexpr uintptr_t kItemViaSpawner = 0x4EB43C;  // return address inside FUN_004EB3D0
constexpr uintptr_t kCampState = 0x75C430, kForceState = 0x75C434, kCampItemTable = 0x71FED0;
constexpr int kItemLogCap = 120;  // item spawn lines per battle
constexpr int kCampLogCap = 60;   // camp owner change lines per battle

using ItemSpawnFn = void*(__stdcall*)(uint32_t id, const uint32_t* pos, uint32_t a, uint32_t b);
using CampCaptureFn = uint32_t(__cdecl*)(uint32_t camp, const uint32_t* counts);
ItemSpawnFn g_item_spawn = nullptr;
CampCaptureFn g_camp_capture = nullptr;

bool LogRoom(int* lines, int cap, const char* what) {
  if (*lines >= cap) return false;
  if (++*lines == cap) LOG("ps2maps: map %d %s log: %d lines, the rest of this battle is not logged", g_act_map, what, cap);
  return *lines < cap;
}
bool ItemLogRoom() { return LogRoom(&g_item_lines, kItemLogCap, "item"); }
bool CampLogRoom() { return LogRoom(&g_camp_lines, kCampLogCap, "camp"); }

void LogItemSpawn(uint32_t id, const uint32_t* pos, uint32_t a, uint32_t b, uintptr_t ra, uintptr_t outer,
                  const void* item) {
  if (!ItemLogRoom()) return;
  int32_t px = 0, pz = 0;
  const bool have_player = PlayerXZ(&px, &pz);
  __try {
    LOG("ps2maps: map %d item %u at (%d, %d, %d) f %d/%d from %08X%s%08X -> %08X; player (%d, %d)%s", g_act_map, id,
        F32Int(pos[0]), F32Int(pos[1]), F32Int(pos[2]), F32Int(a), F32Int(b), static_cast<unsigned>(ra),
        outer ? " via " : "", static_cast<unsigned>(outer), static_cast<unsigned>(reinterpret_cast<uintptr_t>(item)),
        px, pz, have_player ? "" : " (none)");
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    LOG("ps2maps: map %d item %u from %08X: read fault", g_act_map, id, static_cast<unsigned>(ra));
  }
}

void* __stdcall Hook_ItemSpawn(uint32_t id, const uint32_t* pos, uint32_t a, uint32_t b) {
  const auto* ra = static_cast<const uintptr_t*>(_AddressOfReturnAddress());
  const uintptr_t ret = ra[0];
  // FUN_004EB3D0 calls with ESP 0x30 below its own return address (sub 0x18, push esi, sub 8, 2 pushes, call).
  const uintptr_t outer = IsNewMap(g_act_map) && ret == kItemViaSpawner ? ra[12] : 0;
  void* item = g_item_spawn(id, pos, a, b);
  if (IsNewMap(g_act_map)) LogItemSpawn(id, pos, a, b, ret, outer, item);
  return item;
}

// Camp record of `camp`, 0 when there is no camp state.
uintptr_t CampRecord(uint32_t camp) {
  __try {
    const uintptr_t st = *reinterpret_cast<const uintptr_t*>(kCampState);
    return st && camp < 0x50 ? st + 0x65508 + static_cast<uintptr_t>(camp) * 0x2A4 : 0;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return 0;
  }
}

bool CampOwner(uintptr_t c, uint32_t* owner) {
  __try {
    *owner = U32At(c, 0x1EC);
    return true;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
}

void LogCampCapture(uint32_t camp, uintptr_t c, uint32_t before) {
  if (!CampLogRoom()) return;
  __try {
    const uintptr_t fs = *reinterpret_cast<const uintptr_t*>(kForceState);
    if (!fs) {
      LOG("ps2maps: map %d camp %u owner %u -> %u (no force state)", g_act_map, camp, before, U32At(c, 0x1EC));
      return;
    }
    const uint32_t type = U32At(c, 0xC4);
    const uint32_t item = type < 8 ? *reinterpret_cast<const uint8_t*>(kCampItemTable + type) : 0xFF;
    const uint32_t owner = U32At(c, 0x1EC), player = U32At(fs, 0x94);
    const uint32_t timer = U32At(c, 0x1E4);
    LOG("ps2maps: map %d camp %u captured: type %u (base item %u%s), owner %u -> %u, player force %u, countdown %u, "
        "interval %u, item pos (%d, %d, %d) - %s",
        g_act_map, camp, type, item, item < 0x14 ? "" : " = none", before, owner, player, timer, U32At(c, 0x1E8),
        F32Int(U32At(c, 0x1D4)), F32Int(U32At(c, 0x1D8)), F32Int(U32At(c, 0x1DC)),
        type == 1 || type == 4 || item >= 0x14 ? "no base item for this type"
        : owner != player                       ? "not the player's force, no item"
                                                : "an item is due at the next camp tick");
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    LOG("ps2maps: map %d camp %u captured: read fault", g_act_map, camp);
  }
}

uint32_t __cdecl Hook_CampCapture(uint32_t camp, const uint32_t* counts) {
  if (!IsNewMap(g_act_map)) return g_camp_capture(camp, counts);
  const uintptr_t c = CampRecord(camp);
  uint32_t before = 0, after = 0;
  const bool have = c && CampOwner(c, &before);
  const uint32_t r = g_camp_capture(camp, counts);
  if (have && CampOwner(c, &after) && after != before) LogCampCapture(camp, c, before);
  return r;
}

void InstallItemDiag() {
  // FUN_004FFA40: mov eax, [0x75C4BC]; test eax, eax; push ebx. FUN_005277D0: push -1; push 0x6D0661.
  if (!hooks::Matches(kItemSpawn, reinterpret_cast<const uint8_t*>("\xA1\xBC\xC4\x75\x00\x85\xC0\x53"), 8) ||
      !hooks::Matches(kCampCapture, reinterpret_cast<const uint8_t*>("\x6A\xFF\x68\x61\x06\x6D\x00"), 7)) {
    LOG("ps2maps: item diagnostic: exe mismatch, not installed");
    return;
  }
  bool ok = hooks::Detour(reinterpret_cast<void*>(kItemSpawn), reinterpret_cast<void*>(&Hook_ItemSpawn),
                          reinterpret_cast<void**>(&g_item_spawn), "ps2maps item spawn (diagnostic)");
  ok &= hooks::Detour(reinterpret_cast<void*>(kCampCapture), reinterpret_cast<void*>(&Hook_CampCapture),
                      reinterpret_cast<void**>(&g_camp_capture), "ps2maps camp capture (diagnostic)");
  if (!ok) LOG("ps2maps: item diagnostic: a hook failed");
}

// ---------------------------------------------------------------------------
// Movement diagnostic, Ru Xu Kou (PC map 27) only (ps2_maps.md 22.9)
// ---------------------------------------------------------------------------
// Logs what stops or moves player 1 (or the horse under them), from the engine's own answers:
//   FUN_004e0e80 (__fastcall, ecx = unit; al = the unit was pushed back): the per-frame move resolve. It
//     calls FUN_004d8dc0, which asks the object walls (FUN_004b17c0), then the cell edges (FUN_004ad220), then
//     the ceilings (BurnedCell bit 6; never set on maps 24-28).
//   FUN_004ad220 (__stdcall, 7 stack arguments; al = blocked): cell blocker. A NoEnter code blocks always; a
//     SlopeCell code blocks as well when its last argument is 1, which FUN_004d8c90 passes for every action
//     whose row (unit +0x15C -> +0x14, 0x40 bytes per action, index = word +0x58) has neither 0x4000 nor 0x8000.
//   FUN_004b17c0 (__stdcall(ctx, object**); al = hit): object wall push; the object is written to the second
//     argument. Object: +0x150 type, +0xB0 / +0xC0 box. Type row = [0x75C444] +0x30 + type * 100
//     (+0x14 collision kind, +0x30 slide flag, +0x38 unit class filter).
//   FUN_004b1070 (eax = position, __stdcall(height*, normal*, object**); al = found): highest object floor that
//     is less than 90 above the given y. Called here twice: with the unit's y (the floor the engine sees) and
//     with y = 100,000 (anything overhead).
// Unit: +0x14 position, +0x1A0 previous position, +0x1D0 ground, +0x1E8 slide flag, +0x3B ground kind,
// +0x58 action, +0xE8 flags (bit 28: carried, FUN_004e0e80 skips it), +0x224 carrier.
// None of the three hooked functions reads a register on entry other than ecx (FUN_004e0e80); the hooks are
// integer only and the logging part saves xmm0-7.
constexpr int kMoveDiagMap = 27;
constexpr int kMoveLogCap = 200;       // lines per battle
constexpr int kMoveBlockFrames = 6;    // pushed back this many frames in one cell before a line is written
constexpr int kMoveRepeatFrames = 600; // the same event in the same cell is not repeated sooner
constexpr int kMoveStep = 60;          // ground height change per frame that is logged as a step
constexpr int kMoveCover = 200;        // an object floor this far above the unit counts as overhead
constexpr uintptr_t kMoveResolve = 0x4E0E80, kCellBlock = 0x4AD220, kWallPush = 0x4B17C0, kObjFloor = 0x4B1070;
constexpr uintptr_t kCellFiles = 0x75C440, kTypeTable = 0x75C444, kCollReady = 0x75C4C4, kQueryStamp = 0x75CD14;

using MoveResolveFn = uint32_t(__fastcall*)(uintptr_t unit);
using CellBlockFn = uint32_t(__stdcall*)(uintptr_t grid, const uint32_t* from, const uint32_t* to, uint32_t* out,
                                         uint32_t* normal, uint32_t radius, uint32_t slope_blocks);
using WallPushFn = uint32_t(__stdcall*)(uintptr_t ctx, uintptr_t* object);
MoveResolveFn g_move_resolve = nullptr;
CellBlockFn g_cell_block = nullptr;
WallPushFn g_wall_push = nullptr;

bool g_mv_in = false;         // inside FUN_004e0e80 for the watched unit
bool g_mv_cell = false;       // FUN_004ad220 blocked during that call
uint32_t g_mv_slope_blocks = 0;
uintptr_t g_mv_wall = 0;      // object FUN_004b17c0 hit during that call
uint32_t g_mv_frame = 0;
int g_mv_streak = 0, g_mv_gap = 0;
uint32_t g_mv_streak_key = 0;
bool g_mv_streak_logged = false;
int32_t g_mv_ground = 0;
bool g_mv_have_ground = false;
uint8_t g_mv_slide = 0;
int g_mv_cover = -1;          // -1 unknown, 0 open, 1 under an object floor
struct MoveSeen {
  uint32_t key, frame;
};
MoveSeen g_mv_seen[16];
int g_mv_seen_at = 0;

bool MoveLogRoom() { return LogRoom(&g_move_lines, kMoveLogCap, "move"); }

// Player 1's actor (the same path as PlayerXZ), 0 when there is none.
uintptr_t PlayerActor() {
  __try {
    uintptr_t base = *reinterpret_cast<const uintptr_t*>(kPlayerBaseA);
    if (!base) base = *reinterpret_cast<const uintptr_t*>(kPlayerBaseB);
    if (!base) return 0;
    const uintptr_t block = *reinterpret_cast<const uintptr_t*>(base + 8);
    if (!block) return 0;
    const uint16_t idx = *reinterpret_cast<const uint16_t*>(block + 0xE30 + 0x2E8);
    if (idx == 0x64) return 0;
    const uintptr_t actor = block + 0x30D00 + static_cast<uintptr_t>(idx) * 0x318;
    return *reinterpret_cast<const uint32_t*>(actor + 0x2F8) != 0 ? 0 : actor;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return 0;
  }
}

// 0 not watched, 'P' player 1 on foot, 'M' the unit that carries player 1 (the horse).
char MoveWatched(uintptr_t unit) {
  const uintptr_t p = PlayerActor();
  if (!p) return 0;
  __try {
    if (U32At(unit, 0xE8) & 0x10000000) return 0;  // carried: FUN_004e0e80 does nothing for it
    if (unit == p) return 'P';
    if (!(U32At(p, 0xE8) & 0x10000000)) return 0;
    if (U32At(p, 0x224) == unit) return 'M';
    const int32_t dx = F32Int(U32At(unit, 0x14)) - F32Int(U32At(p, 0x14));
    const int32_t dz = F32Int(U32At(unit, 0x1C)) - F32Int(U32At(p, 0x1C));
    return dx > -30 && dx < 30 && dz > -30 && dz < 30 ? 'M' : 0;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return 0;
  }
}

uint32_t __stdcall Hook_CellBlock(uintptr_t grid, const uint32_t* from, const uint32_t* to, uint32_t* out,
                                  uint32_t* normal, uint32_t radius, uint32_t slope_blocks) {
  const uint32_t r = g_cell_block(grid, from, to, out, normal, radius, slope_blocks);
  if (g_mv_in) {
    g_mv_slope_blocks = slope_blocks & 0xFF;
    if (r & 0xFF) g_mv_cell = true;
  }
  return r;
}

uint32_t __stdcall Hook_WallPush(uintptr_t ctx, uintptr_t* object) {
  const uint32_t r = g_wall_push(ctx, object);
  if (g_mv_in && (r & 0xFF) && object) g_mv_wall = *object;
  return r;
}

// FUN_004b1070 for `pos` (x, y, z, w as f32 bits). The caller checks that the collision data is loaded.
uint32_t CallObjFloor(const uint32_t* pos, uint32_t* height, uintptr_t* object) {
  uint32_t normal[4] = {0, 0, 0, 0};
  uint32_t found = 0;
  const uintptr_t fn = kObjFloor;
  ++*reinterpret_cast<uint32_t*>(kQueryStamp);  // every engine caller advances the bucket stamp first
  __asm {
    mov ecx, object
    push ecx
    lea ecx, normal
    push ecx
    mov ecx, height
    push ecx
    mov eax, pos
    mov edx, fn
    call edx
    movzx eax, al
    mov found, eax
  }
  return found;
}

struct MoveFloor {
  bool found;
  int32_t h;
  uint32_t type;
  int32_t kind, slide;  // type row +0x14, +0x30
};

void TypeRow(uint32_t type, int32_t* kind, int32_t* slide, int32_t* filter) {
  *kind = *slide = *filter = -1;
  const uintptr_t tab = *reinterpret_cast<const uintptr_t*>(kTypeTable);
  if (!tab) return;
  const uintptr_t rows = U32At(tab, 0x30);
  if (!rows || type > U32At(tab, 0x2C)) return;
  *kind = static_cast<int32_t>(U32At(rows + type * 100, 0x14));
  *slide = static_cast<int32_t>(U32At(rows + type * 100, 0x30));
  *filter = static_cast<int32_t>(U32At(rows + type * 100, 0x38));
}

// Highest object floor at (x, z) that the engine would give a unit standing at y (f32 bits).
MoveFloor ObjFloorAt(uint32_t x, uint32_t y, uint32_t z) {
  MoveFloor f = {false, 0, 0, -1, -1};
  if (!*reinterpret_cast<const uint32_t*>(kCollReady) || !*reinterpret_cast<const uintptr_t*>(kCellFiles)) return f;
  const uint32_t pos[4] = {x, y, z, 0x3F800000};
  uint32_t h = 0;
  uintptr_t obj = 0;
  if (!CallObjFloor(pos, &h, &obj) || !obj) return f;
  int32_t filter = 0;
  f.found = true;
  f.h = F32Int(h);
  f.type = U32At(obj, 0x150);
  TypeRow(f.type, &f.kind, &f.slide, &filter);
  return f;
}

// Byte of the cell at (cx, cz) in a cell file whose data starts at `header` (celbin: 4, BurnedCell: 0), -1 outside.
int CellCode(uintptr_t file, int cx, int cz, uint32_t header) {
  const uintptr_t ne = U32At(*reinterpret_cast<const uintptr_t*>(kCellFiles), 0);
  if (!file || !ne) return -1;
  const uint32_t dim = U32At(ne, 0);  // NoEnter's header gives the grid of every cell file
  const int w = static_cast<int>(dim & 0xFFFF), h = static_cast<int>(dim >> 16);
  if (cx < 0 || cz < 0 || cx >= w || cz >= h) return -1;
  return *reinterpret_cast<const uint8_t*>(file + header + static_cast<uintptr_t>(cz) * w + cx);
}

// "abc/def/ghi": the codes of the 3 x 3 cells round (cx, cz), z + 1 row first (south on the minimap), then x - 1 (west) first; '-' outside.
void CellGrid(uintptr_t file, int cx, int cz, char* out) {
  for (int dz = 1; dz >= -1; --dz) {
    for (int dx = -1; dx <= 1; ++dx) {
      const int c = CellCode(file, cx + dx, cz + dz, 4);
      *out++ = c < 0 ? '-' : c < 10 ? static_cast<char>('0' + c) : '+';
    }
    *out++ = dz > -1 ? '/' : '\0';
  }
}

bool MoveSeenLately(uint32_t key) {
  for (const MoveSeen& s : g_mv_seen)
    if (s.key == key && s.frame && g_mv_frame - s.frame < static_cast<uint32_t>(kMoveRepeatFrames)) return true;
  g_mv_seen[g_mv_seen_at] = {key, g_mv_frame ? g_mv_frame : 1};
  g_mv_seen_at = (g_mv_seen_at + 1) % 16;
  return false;
}

struct MoveIn {
  uint32_t want[3];  // position before the resolve (the move the action asked for), f32 bits
  char who;
};

void MoveDiagBody(uintptr_t unit, const MoveIn& in, uint32_t pushed) {
  __try {
    ++g_mv_frame;
    const uintptr_t files = *reinterpret_cast<const uintptr_t*>(kCellFiles);
    if (!files) return;
    const uint32_t gx = U32At(unit, 0x14), gy = U32At(unit, 0x18), gz = U32At(unit, 0x1C);
    const int32_t x = F32Int(gx), y = F32Int(gy), z = F32Int(gz);
    const int32_t wx = F32Int(in.want[0]), wz = F32Int(in.want[2]);
    const int32_t px = F32Int(U32At(unit, 0x1A0)), pz = F32Int(U32At(unit, 0x1A8));
    const int32_t ground = F32Int(U32At(unit, 0x1D0));
    const uint8_t slide = *reinterpret_cast<const uint8_t*>(unit + 0x1E8);
    const uint8_t gkind = *reinterpret_cast<const uint8_t*>(unit + 0x3B);
    const int action = *reinterpret_cast<const int16_t*>(unit + 0x58);
    const int cx = x / 250, cz = z / 250;
    const uintptr_t ne = U32At(files, 0), sc = U32At(files, 8), bc = U32At(files, 0x10);
    const uint32_t cell = (static_cast<uint32_t>(cx) << 12) | static_cast<uint32_t>(cz);

    const bool block_now = pushed != 0;
    uint32_t key = 0;
    const char* what = nullptr;
    if (block_now) {
      const uint32_t reason = g_mv_wall ? 1u : g_mv_cell ? 2u : 3u;
      key = (reason << 28) | cell;
      if (key == g_mv_streak_key) {
        ++g_mv_streak;
      } else {
        g_mv_streak_key = key;
        g_mv_streak = 1;
        g_mv_streak_logged = false;
      }
      g_mv_gap = 0;
      if (!g_mv_streak_logged && g_mv_streak >= kMoveBlockFrames) {
        g_mv_streak_logged = true;
        if (!MoveSeenLately(key))
          what = g_mv_wall   ? "BLOCKED by an object wall"
                 : g_mv_cell ? "BLOCKED by a cell edge"
                             : "PUSHED (no wall or cell answer)";
      }
    } else if (++g_mv_gap > 20) {
      g_mv_streak_key = 0;
      g_mv_streak = 0;
    }
    if (!what && slide == 1 && g_mv_slide != 1 && !MoveSeenLately((4u << 28) | cell)) what = "SLIDE flag set";
    if (!what && g_mv_have_ground && (ground - g_mv_ground > kMoveStep || g_mv_ground - ground > kMoveStep) &&
        !MoveSeenLately((5u << 28) | cell))
      what = "STEP in the ground";
    const int32_t last_ground = g_mv_ground;
    const bool had_ground = g_mv_have_ground;
    g_mv_slide = slide;
    g_mv_ground = ground;
    g_mv_have_ground = true;

    int cover = g_mv_cover;
    MoveFloor top = {false, 0, 0, -1, -1};
    if (what || (g_mv_frame & 7) == 0) {
      top = ObjFloorAt(gx, 0x47C35000 /* 100000.0f */, gz);
      cover = top.found && top.h > y + kMoveCover ? 1 : 0;
    }
    if (!what && cover != g_mv_cover && g_mv_cover != -1 && !MoveSeenLately((static_cast<uint32_t>(6 + cover) << 28) | cell))
      what = cover ? "UNDER an object floor" : "OUT from under the object floor";
    g_mv_cover = cover;
    if (!what || !MoveLogRoom()) return;

    const MoveFloor at = ObjFloorAt(gx, gy, gz);
    char ne_s[12], sc_s[12];
    CellGrid(ne, cx, cz, ne_s);
    CellGrid(sc, cx, cz, sc_s);
    const int burned = bc ? CellCode(bc, cx, cz, 0) : -1;
    uint32_t act_row = 0;
    {
      uintptr_t u = unit;
      for (int i = 0; i < 4 && (U32At(u, 0xE8) & 0x20) && U32At(u, 0x224); ++i) u = U32At(u, 0x224);
      const uintptr_t tab = U32At(u, 0x15C);
      const uintptr_t rows = tab ? U32At(tab, 0x14) : 0;
      if (rows && action >= 0) act_row = U32At(rows + static_cast<uintptr_t>(action) * 0x40, 0);
    }
    LOG("ps2maps: map %d move %c %s at (%d, %d, %d) cell (%d, %d): wanted (%d, %d), from (%d, %d), %d frames; "
        "ground %d%s (was %d), slide flag %u, ground kind %02X; NoEnter %s SlopeCell %s (z+1 row first) Burned %02X; "
        "action %d row %08X, slide cells %s",
        g_act_map, in.who, what, x, y, z, cx, cz, wx, wz, px, pz, g_mv_streak, ground,
        at.found && at.h >= ground ? " = object floor" : " = terrain", had_ground ? last_ground : ground, slide, gkind, ne_s,
        sc_s, burned < 0 ? 0xFF : burned, action, act_row,
        g_mv_slope_blocks ? "block this action" : "do not block this action");
    if (at.found)
      LOG("ps2maps: map %d move   floor object: type %u (row +0x14 %d, +0x30 %d) at %d", g_act_map, at.type, at.kind,
          at.slide, at.h);
    if (top.found && top.h > y + kMoveCover)
      LOG("ps2maps: map %d move   overhead: object floor type %u (row +0x14 %d, +0x30 %d) at %d, %d above the unit",
          g_act_map, top.type, top.kind, top.slide, top.h, top.h - y);
    if (g_mv_wall && block_now) {
      int32_t kind = 0, wslide = 0, filter = 0;
      const uint32_t type = U32At(g_mv_wall, 0x150);
      TypeRow(type, &kind, &wslide, &filter);
      LOG("ps2maps: map %d move   wall object: type %u (row +0x14 %d, +0x30 %d, +0x38 %d), box x %d..%d y %d..%d z %d..%d",
          g_act_map, type, kind, wslide, filter, F32Int(U32At(g_mv_wall, 0xB0)), F32Int(U32At(g_mv_wall, 0xC0)),
          F32Int(U32At(g_mv_wall, 0xB4)), F32Int(U32At(g_mv_wall, 0xC4)), F32Int(U32At(g_mv_wall, 0xB8)),
          F32Int(U32At(g_mv_wall, 0xC8)));
    }
  } __except (EXCEPTION_EXECUTE_HANDLER) {
  }
}

// The logging part runs after the engine function returned; its callers were compiled as one program and may
// keep values in xmm registers across the call, so xmm0-7 are put back.
void MoveDiag(uintptr_t unit, const MoveIn& in, uint32_t pushed) {
  uint8_t xmm[128];
  __asm {
    lea eax, xmm
    movups [eax], xmm0
    movups [eax + 0x10], xmm1
    movups [eax + 0x20], xmm2
    movups [eax + 0x30], xmm3
    movups [eax + 0x40], xmm4
    movups [eax + 0x50], xmm5
    movups [eax + 0x60], xmm6
    movups [eax + 0x70], xmm7
  }
  MoveDiagBody(unit, in, pushed);
  __asm {
    lea eax, xmm
    movups xmm0, [eax]
    movups xmm1, [eax + 0x10]
    movups xmm2, [eax + 0x20]
    movups xmm3, [eax + 0x30]
    movups xmm4, [eax + 0x40]
    movups xmm5, [eax + 0x50]
    movups xmm6, [eax + 0x60]
    movups xmm7, [eax + 0x70]
  }
}

bool MoveRead(uintptr_t unit, MoveIn* in) {
  __try {
    in->want[0] = U32At(unit, 0x14);
    in->want[1] = U32At(unit, 0x18);
    in->want[2] = U32At(unit, 0x1C);
    return true;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
}

uint32_t __fastcall Hook_MoveResolve(uintptr_t unit) {
  if (g_act_map != kMoveDiagMap) return g_move_resolve(unit);
  MoveIn in = {{0, 0, 0}, MoveWatched(unit)};
  if (!in.who || !MoveRead(unit, &in)) return g_move_resolve(unit);
  g_mv_in = true;
  g_mv_cell = false;
  g_mv_wall = 0;
  const uint32_t r = g_move_resolve(unit);
  g_mv_in = false;
  MoveDiag(unit, in, r & 0xFF);
  return r;
}

void InstallMoveDiag() {
  // FUN_004e0e80: push ebp; mov ebp, esp; and esp, -8; push -1; push 0x6D1148.
  // FUN_004ad220: push ebp; mov ebp, esp; and esp, -8; mov eax, [ebp+0x10]; mov ecx, [ebp+0xC].
  // FUN_004b17c0: push ebp; mov ebp, esp; and esp, -8; sub esp, 0xD4.
  // FUN_004b1070 (called, not hooked): sub esp, 0x30; mov ecx, [0x75C440].
  if (!hooks::Matches(kMoveResolve, reinterpret_cast<const uint8_t*>("\x55\x8B\xEC\x83\xE4\xF8\x6A\xFF\x68\x48\x11\x6D\x00"), 13) ||
      !hooks::Matches(kCellBlock, reinterpret_cast<const uint8_t*>("\x55\x8B\xEC\x83\xE4\xF8\x8B\x45\x10\x8B\x4D\x0C"), 12) ||
      !hooks::Matches(kWallPush, reinterpret_cast<const uint8_t*>("\x55\x8B\xEC\x83\xE4\xF8\x81\xEC\xD4\x00\x00\x00"), 12) ||
      !hooks::Matches(kObjFloor, reinterpret_cast<const uint8_t*>("\x83\xEC\x30\x8B\x0D\x40\xC4\x75\x00"), 9)) {
    LOG("ps2maps: move diagnostic: exe mismatch, not installed");
    return;
  }
  bool ok = hooks::Detour(reinterpret_cast<void*>(kMoveResolve), reinterpret_cast<void*>(&Hook_MoveResolve),
                          reinterpret_cast<void**>(&g_move_resolve), "ps2maps move resolve (diagnostic)");
  ok &= hooks::Detour(reinterpret_cast<void*>(kCellBlock), reinterpret_cast<void*>(&Hook_CellBlock),
                      reinterpret_cast<void**>(&g_cell_block), "ps2maps cell blocker (diagnostic)");
  ok &= hooks::Detour(reinterpret_cast<void*>(kWallPush), reinterpret_cast<void*>(&Hook_WallPush),
                      reinterpret_cast<void**>(&g_wall_push), "ps2maps wall push (diagnostic)");
  if (!ok) LOG("ps2maps: move diagnostic: a hook failed");
}

}  // namespace

// Before the BIN is opened (DllMain: ps2content registering scenario files) a map counts when all its
// files are registered; afterwards only when they were also placed in the BIN's address space.
bool Ps2MapPlayable(int map) {
  if (!g_installed || !IsNewMap(map) || !g_registered[map - kFirstNewMap]) return false;
  return !VirtualFilesPlaced() || MapFilesReady(map - kFirstNewMap);
}

void InstallPs2Maps(uint32_t stage) {
  if (stage == 0) return;

  // 1. Verify every site before touching anything.
  bool ok = true;
  for (const Site& s : kSites) {
    if (!hooks::Matches(s.va, reinterpret_cast<const uint8_t*>(s.orig), s.len)) {
      LOG("ps2maps: %s at 0x%08X does not match", s.name, static_cast<unsigned>(s.va));
      ok = false;
    }
  }
  for (const Cave& c : kCaves) {
    if (!hooks::Matches(c.va, reinterpret_cast<const uint8_t*>(c.orig), c.len)) {
      LOG("ps2maps: %s at 0x%08X does not match", c.name, static_cast<unsigned>(c.va));
      ok = false;
    }
  }
  if (!hooks::Matches(kGNameBound, reinterpret_cast<const uint8_t*>("\x83\xF8\x17\x7C\x07"), 5)) {
    LOG("ps2maps: B-GNAMEBOUND at 0x%08X does not match", static_cast<unsigned>(kGNameBound));
    ok = false;
  }
  int disp_count = 0;
  for (const Reloc& r : kRelocs) {
    for (size_t i = 0; i < r.count; ++i, ++disp_count) {
      if (*reinterpret_cast<const uint32_t*>(r.sites[i].va) != r.sites[i].expect) {
        LOG("ps2maps: %s operand at 0x%08X does not match", r.name, static_cast<unsigned>(r.sites[i].va));
        ok = false;
      }
    }
  }
  if (!ok) {
    LOG("ps2maps: exe mismatch - new maps disabled, nothing patched");
    return;
  }
  LOG("ps2maps: all %zu code sites and %d operands match", kSiteCount, disp_count);
  if (stage == 1) {
    LOG("ps2maps: stage 1 (verify only) - nothing patched");
    return;
  }

  // 2. Data. RegisterVirtualFile only works before the BIN is first opened,
  //    so this must run from DllMain.
  for (Host& h : g_host) h = {false, {}, -1};
  BuildTables();
  RegisterFiles();

  g_stubs = static_cast<uint8_t*>(
      VirtualAlloc(nullptr, kSiteCount * kStubSize, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  if (!g_stubs) {
    LOG("ps2maps: VirtualAlloc failed - nothing patched");
    return;
  }
  for (size_t i = 0; i < kSiteCount; ++i) {
    if (kSites[i].mode != kCall && !EmitStub(i, g_stubs + i * kStubSize)) {
      LOG("ps2maps: stub for %s too long - nothing patched", kSites[i].name);
      return;
    }
  }
  FlushInstructionCache(GetCurrentProcess(), g_stubs, kSiteCount * kStubSize);

  // 3. Tables, then code.
  for (const Reloc& r : kRelocs) {
    const uintptr_t base = reinterpret_cast<uintptr_t>(r.new_base);
    for (size_t i = 0; i < r.count; ++i)
      ok &= hooks::WriteValue(r.sites[i].va, static_cast<uint32_t>(base + (r.sites[i].expect - r.old_base)));
  }
  for (size_t i = 0; i < kSiteCount; ++i) {
    const Site& s = kSites[i];
    if (s.mode == kCall) {
      const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&EnvThunk) - (s.va + 5));
      ok &= hooks::WriteValue(s.va + 1, rel);
    } else {
      ok &= WriteJmpTo(s, g_stubs + i * kStubSize);
    }
  }
  {
    const uint8_t bound = static_cast<uint8_t>(kMapSlots);  // the name read follows the relocated table
    ok &= hooks::WriteMemory(reinterpret_cast<void*>(kGNameBound + 2), &bound, 1);
  }
  for (const Cave& c : kCaves) {
    const Site s{c.name, c.va, c.len, c.orig, kSet, S_FILE, EAX, EAX, -1, kBytesOk};
    ok &= WriteJmpTo(s, reinterpret_cast<const void*>(c.target));
  }
  g_installed = true;
  // The item / camp and movement logs are test aids: [Debug] ps2_diag=1 (off by default, no hooks without it).
  if (GetPrivateProfileIntW(L"Debug", L"ps2_diag", 0, (config::GameDir() + L"dw6overhaul.ini").c_str()) != 0) {
    LOG("ps2maps: [Debug] ps2_diag=1 - item, camp and movement diagnostics on");
    InstallItemDiag();
    InstallMoveDiag();
  }
  LOG("ps2maps: %zu sites, %zu caves and %d operands patched%s", kSiteCount, sizeof(kCaves) / sizeof(kCaves[0]),
      disp_count, ok ? "" : " (a write FAILED)");
}

}  // namespace dw6::game
