// PS2 battles 24-28 as PC battle ids 25-29: the battle-indexed sites that
// ps2content.cpp does not cover (docs/re/battle_ids.md).
//
// Wired from dllmain with the [Content] ps2_maps value (battles 25-29 occur only
// on the new maps; 0 off, 1 verify, 2 on). It must run from DllMain (it registers virtual files, which only works
// before the BIN is first opened). It depends on ps2content's R-SCN_BATTLE
// relocation: without it no scenario ever yields a battle id >= 25.
//
// Id rule (shared with ps2content.cpp): PC battle 0x18 is the live "no battle"
// value, so PS2 battle k >= 24 becomes PC battle k + 1. PC 19-23 are the
// Challenge Mode battles; PC 24 never reaches a battle.
//
// What it patches (every byte string read from DW6_WIN.exe; all of them are
// checked before anything is written):
//   C-BTLBOUND1/2  FUN_00571da0 `cmp ebp,0x18; jge`: battles 25-29 now load and
//                  release the ui/battle banner like 0-23. Without this the
//                  banner slot at [0x75C588]+4 stays NULL for 25-29 and the
//                  loading screen (FUN_005ab5c0 -> FUN_00566a20) dereferences it.
//   K-BTLFILE      the banner load `call FUN_00572d30(0x5A + battle)`. 0x5A+25..29
//                  is ui/chara/chara01-05, so the id is swapped for a surrogate
//                  entry (0x5A + 23) pointed at mods\ps2\ui\battle\btlNN_e.lzp for
//                  the duration of the call, as K-SCNFILE does. No file: a donor
//                  battle's banner.
//   B-FREENAME +   Free Mode battle name text (FUN_005bc010): bound 0x18 -> 0x1E
//   R-FREENAME     and the char*[24] table 0x74FA70 -> 30 entries.
//   R-NARRPOS      Musou narration map position f32[19][2] at 0x7544F0 (no bound;
//                  ids 19+ read unrelated constants) -> 30 rows.
//   C-NARRLIST     Narration battle-name sprite list (0x7117A8, 19 rows of 40 px)
//   C-FREELIST     and the Free Mode one (0x711708): battles 25-29 use rows 19-23,
//                  which are empty in both stock textures, so the new names can be
//                  painted there without changing the texture size.
//   B-VIEWBOUND    Battle-start overview camera (FUN_00420850, common/viewdata.bin,
//                  19 records, `cmp eax,0x12`): raised to 0x1D only when
//                  mods\common\viewdata.bin holds 30 records.
//   C-PREVIEW +    Free Mode preview picture (FUN_005baa20: `cmp eax,0x13; jge skip`,
//   R-PREVIEW      then desc 0x7115D8 + 16*b = ui/snsel_e.lzp texture b+1, 1024x416).
//                  Battles 25-29 now draw too, from a 30-entry copy of the table:
//                  textures 24-28 when mods\ui\snsel_e.lzp is the extended pack
//                  (tools/ui/battle_banners.py previews), else the donor's picture.
//                  0x18 (the "none" value of the cross-fade slot) is still skipped.
#include <windows.h>

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

// ---------------------------------------------------------------------------
// Ids
// ---------------------------------------------------------------------------
constexpr int kVanillaBattles = 24;  // 0-18 story, 19-23 challenge
constexpr int kBattleNone = 0x18;
constexpr int kFirstNewBattle = 25;  // PS2 24
constexpr int kNewBattles = 5;       // PC 25-29 = PS2 24-28
constexpr int kBattleSlots = 30;     // relocated tables hold rows 0-29
constexpr int kListRemap = 6;        // sprite lists: battle 25-29 -> row 19-23

bool IsNewBattle(int b) { return b >= kFirstNewBattle && b < kFirstNewBattle + kNewBattles; }

// PC battle used where a new battle has no file or no value (same region):
// Jiang Dong -> Conquest of Wu, He Bei -> Guan Du, Tong Gate -> Hu Lao Gate,
// Ru Xu Kou -> He Fei, Jie Ting -> Wu Zhang Plains.
constexpr int kDonor[kNewBattles] = {3, 5, 1, 11, 18};
// PS2 ELF title table (pointer table at file 0x2795F0), entries 24-28.
constexpr const char* kNewName[kNewBattles] = {"Battle of Jiang Dong", "Struggle at He Bei", "Battle of Tong Gate",
                                              "Battle of Ru Xu Kou", "Battle of Jie Ting"};

// ---------------------------------------------------------------------------
// Game addresses
// ---------------------------------------------------------------------------
constexpr uintptr_t kTabNames = 0x0074FA70;    // const char*[24]
constexpr uintptr_t kNoName = 0x0071E1FB;      // "" (FUN_005bc010's default for ids >= 0x18)
constexpr uintptr_t kTabNarrPos = 0x007544F0;  // f32[19][2]
constexpr uint32_t kBannerBase = 0x5A;         // ui/battle/btl00_e.lzp
constexpr uint32_t kBannerHost = kBannerBase + 23;  // btl23_e.lzp (GAUNTLET), swapped only during the call
constexpr uint32_t kViewSize = 12 + kBattleSlots * 0x9C;  // header + 30 records
constexpr uintptr_t kTabPreview = 0x007115D8;  // 16-byte sprite descriptors [19], entry b = texture b+1
constexpr int kVanillaPreviews = 19;
// Story-end recap (docs/re/story_end.md): one battle thumbnail per chapter line, 16-byte sprite
// descriptors [19] on ui/stend_e.lzp texture 2, indexed by BATTLE id in FUN_005a2640. Battles 25-29 read
// past the end -> a garbage texture pointer -> crash at 0x62603F after the PS2 stories' ending.
constexpr uintptr_t kTabStendThumb = 0x00712300;
constexpr int kVanillaStendThumbs = 19;
constexpr uint16_t kPreviewFirstTex = 24;  // extended snsel_e.lzp: textures 24-28 = battles 25-29
// LZP2 size field (decompressed G1T) of the extended pack: stock 8,552,860 + 5 DXT1 1024x512
// textures (8-byte record header each) + 5 offset and 5 flag dwords.
constexpr uint32_t kSnselExtSize = 8552860 + kNewBattles * (8 + 8 + 1024 * 512 / 2);

// ---------------------------------------------------------------------------
// Relocated tables
// ---------------------------------------------------------------------------
const char* g_names[kBattleSlots];
float g_narr_pos[kBattleSlots][2];
uint16_t g_preview[kBattleSlots][8];
bool g_preview_ext = false;  // mods\ui\snsel_e.lzp carries textures 24-28
uint16_t g_stend_thumb[kBattleSlots][8];

struct Disp {
  uintptr_t va;
  uint32_t expect;
};
constexpr Disp kNameSites[] = {{0x5BC04A, 0x74FA70}};
constexpr Disp kNarrPosSites[] = {{0x5AEF6C, 0x7544F0}, {0x5AEF86, 0x7544F0}};
// The only reference to [0x7115D8, 0x711708) in the image (whole-file dword scan).
constexpr Disp kPreviewSites[] = {{0x5BAD6A, 0x7115D8}};  // add eax,0x7115D8
// The only operands in [0x7122C0, 0x7124C0) that address this table (0x7122C0, 0x7122E0, 0x712440 are other data).
constexpr Disp kStendThumbSites[] = {{0x5A27A8, 0x712300},   // movzx esi,word [ecx+0x712300]
                                     {0x5A27AE, 0x712300}};  // lea ecx,[ecx+0x712300]
struct Reloc {
  const char* name;
  uintptr_t old_base;
  const void* new_base;
  const Disp* sites;
  size_t count;
};
#define RELOC(n, base, tab, sites) {n, base, tab, sites, sizeof(sites) / sizeof(sites[0])}
const Reloc kRelocs[] = {
    RELOC("R-FREENAME", kTabNames, g_names, kNameSites),
    RELOC("R-NARRPOS", kTabNarrPos, g_narr_pos, kNarrPosSites),
    RELOC("R-PREVIEW", kTabPreview, g_preview, kPreviewSites),
    RELOC("R-STENDTHUMB", kTabStendThumb, g_stend_thumb, kStendThumbSites),
};
#undef RELOC

void BuildTables() {
  std::memcpy(g_names, reinterpret_cast<const void*>(kTabNames), kVanillaBattles * sizeof(g_names[0]));
  for (int b = kVanillaBattles; b < kBattleSlots; ++b) g_names[b] = reinterpret_cast<const char*>(kNoName);
  for (int n = 0; n < kNewBattles; ++n) g_names[kFirstNewBattle + n] = kNewName[n];

  // Rows 19-24 are never read by the narration screen (challenge / none);
  // they copy row 0. Rows 25-29: the donor's position until a PS2 value is
  // found (no PS2 copy of this table was found in the ELF or the overlays).
  std::memcpy(g_narr_pos, reinterpret_cast<const void*>(kTabNarrPos), 19 * sizeof(g_narr_pos[0]));
  for (int b = 19; b < kBattleSlots; ++b) {
    const int src = IsNewBattle(b) ? kDonor[b - kFirstNewBattle] : 0;
    g_narr_pos[b][0] = g_narr_pos[src][0];
    g_narr_pos[b][1] = g_narr_pos[src][1];
  }

  // Story-end thumbnails: 0-18 copied; 19-24 entry 0 (no story chapter uses them); 25-29 the donor battle's.
  std::memcpy(g_stend_thumb, reinterpret_cast<const void*>(kTabStendThumb), kVanillaStendThumbs * sizeof(g_stend_thumb[0]));
  for (int b = kVanillaStendThumbs; b < kBattleSlots; ++b)
    std::memcpy(g_stend_thumb[b], g_stend_thumb[IsNewBattle(b) ? kDonor[b - kFirstNewBattle] : 0], sizeof(g_stend_thumb[b]));

  // Free Mode previews: 0-18 copied; 19-24 copy entry 0 (C-PREVIEW never lets them
  // through); 25-29 the appended textures, or the donor battle's picture.
  std::memcpy(g_preview, reinterpret_cast<const void*>(kTabPreview), kVanillaPreviews * sizeof(g_preview[0]));
  for (int b = kVanillaPreviews; b < kBattleSlots; ++b) {
    if (IsNewBattle(b) && g_preview_ext) {
      const auto t = static_cast<uint16_t>(kPreviewFirstTex + (b - kFirstNewBattle));
      const uint16_t d[8] = {t, t, 0, 0, 1024, 416, 1024, 512};  // the stock entries' layout
      std::memcpy(g_preview[b], d, sizeof(d));
    } else {
      std::memcpy(g_preview[b], g_preview[IsNewBattle(b) ? kDonor[b - kFirstNewBattle] : 0], sizeof(g_preview[b]));
    }
  }
}

// ---------------------------------------------------------------------------
// Code sites
// ---------------------------------------------------------------------------
enum Kind { kByte, kCave, kCall };
struct Site {
  const char* name;
  uintptr_t va;
  uint8_t len;
  const char* orig;
  Kind kind;
};
// Instruction boundaries checked on the objdump; the only branches into these
// ranges land on their first byte (0x571EC6 -> 0x571F24, 0x571FA8 -> 0x571FC4,
// 0x5AFB75 -> 0x5AFB7D). No flag consumer follows any cave exit.
const Site kSites[] = {
    {"C-BTLBOUND1", 0x571F24, 5, "\x83\xFD\x18\x7D\x44", kCave},  // cmp ebp,0x18; jge 0x571F6D
    {"C-BTLBOUND2", 0x571FC4, 5, "\x83\xFD\x18\x7D\x1B", kCave},  // cmp ebp,0x18; jge 0x571FE4
    {"K-BTLFILE", 0x571FD2, 5, "\xE8\x59\x0D\x00\x00", kCall},    // call FUN_00572d30 (cdecl, 1 arg)
    {"B-FREENAME", 0x5BC035, 3, "\x83\xF8\x18", kByte},           // cmp eax,0x18
    {"C-NARRLIST", 0x5AFB7D, 9, "\x8B\x47\x6C\xF3\x0F\x10\x44\x24\x10", kCave},  // mov eax,[edi+0x6C]; movss xmm0,[esp+0x10]
    {"C-FREELIST", 0x5BA3A0, 5, "\x50\x6A\x13\x6A\x01", kCave},   // push eax; push 0x13; push 1
    {"B-VIEWBOUND", 0x420874, 3, "\x83\xF8\x12", kByte},          // cmp eax,0x12 (jbe follows)
    // FUN_005baa20 loop head 0x5BAD50 (the two branches into the loop land there, not
    // in the site); the next instructions (mov/mov/shl) set their own flags.
    {"C-PREVIEW", 0x5BAD57, 9, "\x83\xF8\x13\x0F\x8D\xAA\x04\x00\x00", kCave},  // cmp eax,0x13; jge 0x5BB20A
};

uintptr_t g_back_bound1 = 0x571F29, g_skip_bound1 = 0x571F6D;
uintptr_t g_back_bound2 = 0x571FC9, g_skip_bound2 = 0x571FE4;
uintptr_t g_back_narrlist = 0x5AFB86;
uintptr_t g_back_freelist = 0x5BA3A5;
uintptr_t g_back_preview = 0x5BAD60, g_skip_preview = 0x5BB20A;
uintptr_t g_load_pack = 0x572D30;  // FUN_00572d30: cdecl void*(entry)

bool g_active = false;

// --- banner file (K-BTLFILE) --------------------------------------------------
struct LinkEntry {
  uint32_t size, offset, zsize, chunk_table, loaded_size;
};
static_assert(sizeof(LinkEntry) == 0x14);
LinkEntry* Entry(uint32_t id) {
  return reinterpret_cast<LinkEntry*>(addr::LinkArchive + addr::LinkTableOffset) + id;
}
int g_banner_file[kNewBattles];  // RegisterVirtualFile ids, -1 = missing
bool g_logged_donor[kNewBattles];
SRWLOCK g_entry_lock = SRWLOCK_INIT;
LinkEntry g_saved_entry;
bool g_entry_swapped = false;

uint32_t __cdecl BannerPre(uint32_t entry) {
  const int b = static_cast<int>(entry) - static_cast<int>(kBannerBase);
  if (!g_active || !IsNewBattle(b)) return entry;
  const int n = b - kFirstNewBattle;
  uint32_t off = 0, size = 0;
  if (g_banner_file[n] >= 0 && VirtualFileRange(g_banner_file[n], &off, &size)) {
    AcquireSRWLockExclusive(&g_entry_lock);  // released in BannerPost; FUN_00402270 reads synchronously
    LinkEntry* e = Entry(kBannerHost);
    g_saved_entry = *e;
    e->size = size;
    e->offset = off;
    e->zsize = 0;
    e->chunk_table = 0;  // loaded_size kept, as K-SCNFILE does
    g_entry_swapped = true;
    return kBannerHost;
  }
  if (!g_logged_donor[n]) {
    g_logged_donor[n] = true;
    LOG("ps2battles: no banner for battle %d - using battle %d's", b, kDonor[n]);
  }
  return kBannerBase + static_cast<uint32_t>(kDonor[n]);
}

void __cdecl BannerPost() {
  if (!g_entry_swapped) return;
  *Entry(kBannerHost) = g_saved_entry;
  g_entry_swapped = false;
  ReleaseSRWLockExclusive(&g_entry_lock);
}

// K-BTLFILE 0x571FD2: replaces `call FUN_00572d30` ([esp+4] = entry; the caller pops it).
__declspec(naked) void Thunk_LoadBanner() {
  __asm {
    push dword ptr [esp + 4]
    call BannerPre
    add esp, 4
    push eax
    call dword ptr [g_load_pack]
    add esp, 4
    push eax
    call BannerPost
    pop eax
    ret
  }
}

// --- bounds (C-BTLBOUND1/2): pass ids 0-23 and 25-29 (0x18 keeps the vanilla skip) ---
__declspec(naked) void Cave_BtlBound1() {
  __asm {
    cmp ebp, 0x18
    jl pass
    cmp ebp, 25
    jl skip
    cmp ebp, 30
    jge skip
  pass:
    jmp dword ptr [g_back_bound1]
  skip:
    jmp dword ptr [g_skip_bound1]
  }
}
__declspec(naked) void Cave_BtlBound2() {
  __asm {
    cmp ebp, 0x18
    jl pass
    cmp ebp, 25
    jl skip
    cmp ebp, 30
    jge skip
  pass:
    jmp dword ptr [g_back_bound2]
  skip:
    jmp dword ptr [g_skip_bound2]
  }
}

// --- sprite lists: battle 25-29 -> row 19-23 -----------------------------------
// C-NARRLIST 0x5AFB7D: eax is only pushed as the row index (0x5AFB89) before
// the call to FUN_00566ba0, which overwrites it.
__declspec(naked) void Cave_NarrList() {
  __asm {
    mov eax, dword ptr [edi + 0x6C]
    cmp eax, 25
    jl done
    cmp eax, 29
    jg done
    sub eax, 6
  done:
    movss xmm0, dword ptr [esp + 0x10]
    jmp dword ptr [g_back_narrlist]
  }
}
// C-FREELIST 0x5BA3A0 (FUN_005ba390): eax = battle, pushed as the row index.
__declspec(naked) void Cave_FreeList() {
  __asm {
    cmp eax, 25
    jl done
    cmp eax, 29
    jg done
    sub eax, 6
  done:
    push eax
    push 0x13
    push 1
    jmp dword ptr [g_back_freelist]
  }
}
static_assert(kListRemap == 6, "the caves hard-code 25-29 -> 19-23");

// --- Free Mode preview (C-PREVIEW): eax = battle of the cross-fade slot; draw 0-18 and 25-29 ---
__declspec(naked) void Cave_Preview() {
  __asm {
    cmp eax, 0x13
    jl pass
    cmp eax, 25
    jl skip
    cmp eax, 30
    jge skip
  pass:
    jmp dword ptr [g_back_preview]
  skip:
    jmp dword ptr [g_skip_preview]
  }
}
static_assert(kFirstNewBattle == 25 && kBattleSlots == 30, "Cave_Preview hard-codes 25-29");

// ---------------------------------------------------------------------------
// Install helpers
// ---------------------------------------------------------------------------
const Site* FindSite(const char* name) {
  for (const Site& s : kSites)
    if (std::strcmp(s.name, name) == 0) return &s;
  return nullptr;
}
bool WriteJmp(const char* name, const void* target) {
  const Site* s = FindSite(name);
  uint8_t buf[16];
  if (!s || s->len < 5 || s->len > sizeof(buf)) return false;
  std::memset(buf, 0x90, s->len);
  buf[0] = 0xE9;
  const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(target) - (s->va + 5));
  std::memcpy(buf + 1, &rel, 4);
  return hooks::WriteMemory(reinterpret_cast<void*>(s->va), buf, s->len);
}
bool WriteCall(const char* name, const void* target) {  // E8 rel32 already verified
  const Site* s = FindSite(name);
  if (!s) return false;
  const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(target) - (s->va + 5));
  return hooks::WriteValue(s->va + 1, rel);
}
bool WriteBytes(const char* name, const void* bytes, size_t n) {
  const Site* s = FindSite(name);
  return s && n <= s->len && hooks::WriteMemory(reinterpret_cast<void*>(s->va), bytes, n);
}

// mods\common\viewdata.bin with 30 records: {u32 1, u32 0xC, u32 30*0x9C} + records.
bool ExtendedViewData() {
  const std::wstring path = config::GameDir() + L"mods\\common\\viewdata.bin";
  HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  if (h == INVALID_HANDLE_VALUE) return false;
  uint32_t hdr[3] = {};
  DWORD got = 0;
  const bool ok = GetFileSize(h, nullptr) == kViewSize && ReadFile(h, hdr, sizeof(hdr), &got, nullptr) &&
                  got == sizeof(hdr) && hdr[0] == 1 && hdr[1] == 12 && hdr[2] == kBattleSlots * 0x9C;
  CloseHandle(h);
  return ok;
}

// mods\ui\snsel_e.lzp whose first LZP2 block declares the extended G1T size (as ps2content's
// LoosePackHasSize for stsel/station).
bool SnselPackHasPreviews() {
  const std::wstring path = config::GameDir() + L"mods\\ui\\snsel_e.lzp";
  HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  if (h == INVALID_HANDLE_VALUE) return false;
  uint8_t hdr[16] = {};
  DWORD got = 0;
  const bool read = ReadFile(h, hdr, sizeof(hdr), &got, nullptr) && got == sizeof(hdr);
  CloseHandle(h);
  uint32_t size = 0;
  std::memcpy(&size, hdr + 8, 4);
  return read && std::memcmp(hdr, "LZP2", 4) == 0 && size == kSnselExtSize;
}

void RegisterFiles() {
  for (int n = 0; n < kNewBattles; ++n) {
    wchar_t rel[64];
    std::swprintf(rel, 64, L"mods\\ps2\\ui\\battle\\btl%02d_e.lzp", kFirstNewBattle + n);
    const std::wstring path = config::GameDir() + rel;
    g_banner_file[n] = GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES ? -1 : RegisterVirtualFile(path);
    g_logged_donor[n] = false;
    LOG("ps2battles: battle %d (%s): banner %s", kFirstNewBattle + n, kNewName[n],
        g_banner_file[n] >= 0 ? "registered" : "missing - donor banner");
  }
}

}  // namespace

void InstallPs2Battles(uint32_t stage) {
  if (stage == 0) return;

  // 1. Verify every site before touching anything.
  bool ok = true;
  for (const Site& s : kSites) {
    if (!hooks::Matches(s.va, reinterpret_cast<const uint8_t*>(s.orig), s.len)) {
      LOG("ps2battles: %s at 0x%08X does not match", s.name, static_cast<unsigned>(s.va));
      ok = false;
    }
  }
  int disp_count = 0;
  for (const Reloc& r : kRelocs) {
    for (size_t i = 0; i < r.count; ++i, ++disp_count) {
      if (*reinterpret_cast<const uint32_t*>(r.sites[i].va) != r.sites[i].expect) {
        LOG("ps2battles: %s operand at 0x%08X does not match", r.name, static_cast<unsigned>(r.sites[i].va));
        ok = false;
      }
    }
  }
  if (!ok) {
    LOG("ps2battles: exe mismatch - nothing patched");
    return;
  }
  LOG("ps2battles: all %zu code sites and %d operands match", sizeof(kSites) / sizeof(kSites[0]), disp_count);
  if (stage == 1) {
    LOG("ps2battles: stage 1 (verify only) - nothing patched");
    return;
  }

  // 2. Data. RegisterVirtualFile only works before the BIN is first opened.
  g_preview_ext = SnselPackHasPreviews();
  BuildTables();
  LOG("ps2battles: Free Mode previews for battles 25-29: %s",
      g_preview_ext ? "textures 24-28 of mods\\ui\\snsel_e.lzp" : "donor pictures (no extended snsel_e.lzp)");
  RegisterFiles();
  g_active = true;  // BannerPre is reachable only after the writes below

  // 3. Tables, then code.
  for (const Reloc& r : kRelocs) {
    const uintptr_t base = reinterpret_cast<uintptr_t>(r.new_base);
    for (size_t i = 0; i < r.count; ++i)
      ok &= hooks::WriteValue(r.sites[i].va, static_cast<uint32_t>(base + (r.sites[i].expect - r.old_base)));
  }
  static const uint8_t kFreeName[3] = {0x83, 0xF8, kBattleSlots};  // cmp eax,0x1E
  ok &= WriteBytes("B-FREENAME", kFreeName, sizeof(kFreeName));
  const bool view = ExtendedViewData();
  if (view) {
    static const uint8_t kViewBound[3] = {0x83, 0xF8, kBattleSlots - 1};  // cmp eax,0x1D; jbe
    ok &= WriteBytes("B-VIEWBOUND", kViewBound, sizeof(kViewBound));
  }
  ok &= WriteJmp("C-BTLBOUND1", &Cave_BtlBound1);
  ok &= WriteJmp("C-BTLBOUND2", &Cave_BtlBound2);
  ok &= WriteJmp("C-NARRLIST", &Cave_NarrList);
  ok &= WriteJmp("C-FREELIST", &Cave_FreeList);
  ok &= WriteJmp("C-PREVIEW", &Cave_Preview);
  ok &= WriteCall("K-BTLFILE", &Thunk_LoadBanner);
  static_assert(kBattleNone == 0x18 && kVanillaBattles == kBattleNone, "id rule");
  LOG("ps2battles: %d operands and %zu code sites patched (overview camera %s)%s", disp_count,
      sizeof(kSites) / sizeof(kSites[0]) - (view ? 0 : 1), view ? "extended" : "stock: battles 25-29 skip it",
      ok ? "" : " - a write FAILED, restart without it");
}

}  // namespace dw6::game
