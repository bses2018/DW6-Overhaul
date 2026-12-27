// PS2 content engine extension: new Musou rows, scenarios 51-63, PS2 movie
// ids, PS2 starting roster and the save_ps2.dat side save.
//
// Built and wired (dllmain), gated by [Content] ps2_content (test stages, see
// InstallPs2Content). In-game status per feature: docs/re/engine_extension.md
// section 4 and docs/re/scenario_port.md section 8.
//
// The added officers (slot42.cpp) use some of these hooks too. Without the PS2 content they get only those
// (InstallOfficerSites; docs/re/new_characters.md, section 19).
//
// Design, the id rules and the full patch table (VA, original bytes, risk):
// docs/re/engine_extension.md. Every byte string below was read from
// DW6_WIN.exe and checked by the generator (patches.py, scratch) against the
// objdump of .text: instruction boundaries, disp32 values and call targets.
// Each patch carries one of two marks:
//   kBytesOk    - bytes, instruction boundaries and register use around the
//                 site were read and checked;
//   kSemOpen    - bytes checked, but some register or field meaning the hook
//                 relies on was inferred rather than proven (comment says what).
//
// Id rules (one rule everywhere: a PS2 id at or above a PC sentinel shifts +1):
//   Musou row   PC 0x11 is a live "none" value. PS2 rows 17-22 -> PC 18-23;
//               row 17 is a dummy, row tables have 24 rows.
//   Scenario    PC 0x32 is the "no scenario" sentinel. PS2 50-62 -> PC 51-63.
//   Battle/map  PS2 battles 24-28 -> PC 25-29, maps 23-27 -> PC 24-28 (phase 2).
//   Force       PC 0x11 = none (PS2 0x14). PS2 0x11-0x13 have no PC force yet;
//               phase 1 maps them to Wei (2), Yuan Shao (12) and Han (0).
#include "game/ps2content.h"

#include <windows.h>
#include <shlobj.h>  // SHGetFolderPathW (shell32) - fallback save path only

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include <iterator>
#include <mutex>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "game/movesets.h"
#include "game/sel_wheel.h"
#include "game/slot42.h"
#include "game/slot42_content.h"

namespace dw6::game {

// RegisterVirtualFile / VirtualFileRange: loose_files.cpp (declared in game.h).

namespace {

// ---------------------------------------------------------------------------
// Ids and limits
// ---------------------------------------------------------------------------
constexpr int kVanillaRows = 17;  // PC Musou rows 0-16 (row id == char id)
constexpr int kRowNone = 0x11;    // live "no row" value, also stored in save.dat
constexpr int kFirstNewRow = 18;
constexpr int kRows = 24;         // 0-16 vanilla, 17 dummy, 18-23 PS2
constexpr int kChapters = 6;

constexpr int kVanillaScenarios = 50;  // 0-44 story, 45-49 challenge
constexpr int kFirstNewScenario = 51;  // 0x32 stays the sentinel
constexpr int kNewScenarios = 13;      // PC 51-63
constexpr int kScenarioCount = 64;
constexpr int kScenarioTable = 80;     // >= 69: banner loop scans ids 0-64 and reads [s+4]
constexpr uint8_t kBattleNone = 0x18;  // first id past the PC battle list
constexpr uint8_t kMapNone = 0x17;
constexpr uint8_t kForceNone = 0x11;
constexpr int kFirstNewMap = 0x18;     // PC 24; maps >= this need phase 2

constexpr uint16_t kMovieNone = 0xFFFF;
constexpr uint8_t kMovieNoneU8 = 0xC1;  // vanilla u8 tables
constexpr uint8_t kCharNone = 0x29;

// ---------------------------------------------------------------------------
// Game addresses (DW6_WIN.exe, base 0x400000, PE timestamp addr::kPeTimestamp)
// ---------------------------------------------------------------------------
constexpr uintptr_t kFlow = 0x00775018;     // flow object (FUN_00404110 returns it)
constexpr uint32_t kFlowRow = 0x1C4;        // Musou row (progress struct +0x150, +0x74)
constexpr uint32_t kFlowChapter = 0x1CC;
constexpr uint32_t kFlowMode = 0x694;       // 2 = Musou
constexpr uint32_t kFlowChar = 0x69C;
constexpr uint32_t kFlowScenario = 0x6B0;   // 0x32 = none (FUN_00404180)
constexpr uintptr_t kLiveSave = addr::OptionsSingleton;  // 0x7B2A88, FUN_0060e550
constexpr uint32_t kSaveSize = 0x33D18;
constexpr uint32_t kSaveChars = 0xBFC;      // + char * 0xA8: byte, unlocked
constexpr uint32_t kSaveCharStride = 0xA8;
constexpr uint32_t kSaveRecords = 0xB58;    // the officer records themselves
constexpr uint32_t kSaveScenarios = 0x2640; // + s * 0x14: +0xC cleared, +0xD ranks, +0x10 available
constexpr uint32_t kScnRecSize = 0x14;
constexpr uint32_t kSaveRows = 0x29C4;      // + row * 4: +0 unlocked, +1 cleared
constexpr uintptr_t kSavePathBuf = 0x007E67B0;  // char[], FUN_006103b0 (CSIDL 5) - content unverified

constexpr uintptr_t kKingdomOfChar = 0x00423490;  // cdecl int(int char), grid 0x716A2C
constexpr uintptr_t kCrtMemcpy = 0x006AE490;      // cdecl
constexpr uintptr_t kLoadEntry = 0x00520E20;      // ESI = out*, [esp+4] = entry, ret 4
constexpr uintptr_t kClearCommit = 0x0042CB60;    // EAX = results, 2 args, ret 8
constexpr uint32_t kScenarioEntryBase = 0xC9;     // scenario/NNsn_e.bin = entry 0xC9 + s
constexpr uint32_t kSurrogateEntry = 0xC9 + 49;   // 250, scenario/49sn_e.bin

// Vanilla tables that get relocated (sizes are the vanilla element counts).
constexpr uintptr_t kTabMusouScn = 0x00716BC8;    // u8[17][6]
constexpr uintptr_t kTabMovPre = 0x00716C30;      // u8[17][6], 0xC1 = none
constexpr uintptr_t kTabMovMid = 0x00716C98;      // u8[17][6]
constexpr uintptr_t kTabMovPost = 0x00716D00;     // u8[17][6]
constexpr uintptr_t kTabMovEnd = 0x00716D68;      // u8[17]
constexpr uintptr_t kTabForceFlag = 0x00716350;   // u8[17][6][3]
constexpr uintptr_t kTabNarrPortrait = 0x00711808;  // u8[17*12][5]
constexpr uintptr_t kTabStselArt = 0x007135C8;    // 16 bytes per row
// Select ring art (FUN_005a3e80, docs/re/story_select.md R-WHEEL_ART/_W):
// 16-byte sprite descriptors from entry -1 at 0x712008; row r uses entries
// 2r+1 and 2r+2 relative to 0x712018. Anchor float per row at 0x712258.
constexpr uintptr_t kTabWheelArt = 0x00712008;    // entries -1..35 (0x250 bytes)
constexpr uint32_t kWheelArtVanilla = 0x250;
constexpr uintptr_t kTabWheelW = 0x00712258;      // float[17]
constexpr uintptr_t kTabScnBattle = 0x00716A60;   // u8[52]
constexpr uintptr_t kTabScnMap = 0x00716A94;      // u8[52]
constexpr uintptr_t kTabScnForces = 0x00716AC8;   // u8[50][3] + 2
constexpr uintptr_t kTabForceNames = 0x0074F9F0;  // const char*[17], Free Mode side labels (battle_ids.md 11)
constexpr uintptr_t kTabScnStars = 0x00716B60;    // u8[52]
constexpr uintptr_t kTabScnRoster = 0x00716B94;   // u8[52]

// ---------------------------------------------------------------------------
// PS2 data (PS2 ELF file offsets in the doc). Already converted to PC ids.
// ---------------------------------------------------------------------------
// Row -> character. Rows 0-16: row id == char id. 0x29 = none.
constexpr uint8_t kRowChar[kRows] = {0,  1,  2,  3,  4,  5,  6,  7,  8,  9,  10, 11,
                                     12, 13, 14, 15, 16, kCharNone, 22, 20, 27, 23, 30, 40};
// Cao Pi, Zhang He, Ling Tong, Taishi Ci, Ma Chao, Yue Ying

// Musou scenario per row/chapter, PC ids (PS2 0x2AFD10 rows 17-22).
constexpr uint8_t kNewMusouScn[6][kChapters] = {
    {3, 53, 29, 61, 62, 60},   // 18 Cao Pi
    {52, 15, 26, 35, 58, 62},  // 19 Zhang He
    {16, 19, 23, 57, 29, 33},  // 20 Ling Tong
    {0, 51, 63, 10, 23, 29},   // 21 Taishi Ci
    {54, 55, 56, 27, 34, 59},  // 22 Ma Chao
    {14, 16, 56, 27, 36, 44},  // 23 Yue Ying (only row with no new-map scenario)
};

// Movies for rows 18-23 (PS2 rows 17-22). 0xFFFF = none.
constexpr uint16_t N = kMovieNone;
constexpr uint16_t kNewMovPre[6][kChapters] = {
    {203, 205, 206, 208, 210, 211}, {193, 195, 196, 198, 199, 201}, {223, 224, 225, 226, 228, 230},
    {213, 214, 216, 217, 219, 221}, {233, 235, 237, 238, 239, 240}, {243, 245, 247, 248, 249, 251}};
constexpr uint16_t kNewMovMid[6][kChapters] = {
    {N, N, N, 209, N, N}, {N, N, 197, N, 200, N}, {N, N, N, 227, N, 231},
    {N, N, N, 218, N, N}, {N, 236, N, N, N, 241}, {N, 246, N, N, N, N}};
constexpr uint16_t kNewMovPost[6][kChapters] = {
    {204, N, 207, N, N, N}, {194, N, N, N, N, N}, {N, N, N, N, 229, N},
    {N, 215, N, N, 220, N}, {234, N, N, N, N, N}, {244, N, N, N, 250, N}};
constexpr uint16_t kNewMovEnd[6] = {212, 202, 232, 222, 242, 252};

// New scenarios 51-63 (PS2 50-62): battle, map, forces, stars, roster.
struct NewScenario {
  uint8_t battle, map;
  uint8_t force[3];
  uint8_t stars, roster;
};
// PS2 force 0x14 -> 0x11 (none). PS2 0x11/0x12/0x13 -> 2/12/0 (phase 1 stand-ins).
constexpr NewScenario kNewScn[kNewScenarios] = {
    {25, 24, {0, 7, kForceNone}, 1, 0},    // 51 new map 24
    {5, 4, {12, 5, kForceNone}, 0, 0},     // 52 Guan Du (map 4)          phase 1
    {26, 25, {5, 12, 12}, 1, 0},           // 53 new map 25
    {27, 26, {1, 5, kForceNone}, 0, 0},    // 54 new map 26
    {9, 8, {14, 9, kForceNone}, 1, 1},     // 55 map 8                    phase 1
    {10, 9, {4, 3, kForceNone}, 2, 1},     // 56 map 9                    phase 1
    {28, 27, {3, 2, kForceNone}, 3, 1},    // 57 new map 27
    {29, 28, {2, 4, kForceNone}, 4, 1},    // 58 new map 28
    {29, 28, {4, 2, kForceNone}, 5, 1},    // 59 new map 28
    {6, 5, {2, 16, 1}, 5, 1},              // 60 map 5                    phase 1
    {16, 15, {2, 3, kForceNone}, 3, 1},    // 61 map 15                   phase 1
    {18, 17, {2, 4, kForceNone}, 5, 1},    // 62 map 17                   phase 1
    {2, 2, {7, 11, kForceNone}, 2, 0},     // 63 map 2                    phase 1
};

// PS2 starting roster additions (the 9 PC starters stay): chars and the
// first-chapter scenario of each new row.
constexpr uint8_t kRosterChars[] = {20, 22, 23, 27, 30, 40};

// Placeholder art / portrait donors for rows 17-23 until the PS2 tables are
// found (open question in the doc): a vanilla row of the same kingdom.
constexpr uint8_t kArtDonor[kRows - kVanillaRows] = {0, 4, 3, 8, 9, 10, 13};

// Narration portraits of PS2 rows 17-22 (PC rows 18-23): OVL_00.BIN 0x349EC, right after
// the 17 vanilla rows at 0x345F0, which equal the PC table 0x711808 byte for byte.
// 12 pages x {u8 count-1, u8 char[4] (0x29 = none)}.
constexpr uint8_t kPs2NarrPortrait[(kRows - kFirstNewRow) * 12 * 5] = {
    // PC row 18 = PS2 row 17 (Cao Pi)
    0x00, 0x04, 0x29, 0x29, 0x29, 0x01, 0x10, 0x16, 0x29, 0x29, 0x01, 0x24, 0x04, 0x29, 0x29, 0x00, 0x16, 0x29, 0x29, 0x29, 0x02, 0x04, 0x0E, 0x1D, 0x29, 0x01, 0x0B, 0x16, 0x29, 0x29,
    0x01, 0x04, 0x16, 0x29, 0x29, 0x00, 0x16, 0x29, 0x29, 0x29, 0x03, 0x19, 0x07, 0x1D, 0x06, 0x00, 0x0E, 0x29, 0x29, 0x29, 0x01, 0x0E, 0x16, 0x29, 0x29, 0x01, 0x02, 0x16, 0x29, 0x29,
    // PC row 19 = PS2 row 18 (Zhang He)
    0x01, 0x24, 0x04, 0x29, 0x29, 0x02, 0x24, 0x04, 0x14, 0x29, 0x01, 0x24, 0x04, 0x29, 0x29, 0x01, 0x0E, 0x1D, 0x29, 0x29, 0x02, 0x04, 0x0E, 0x1D, 0x29, 0x01, 0x12, 0x14, 0x29, 0x29,
    0x02, 0x16, 0x0E, 0x0D, 0x29, 0x01, 0x16, 0x14, 0x29, 0x29, 0x03, 0x1D, 0x0E, 0x0D, 0x06, 0x00, 0x02, 0x29, 0x29, 0x29, 0x03, 0x20, 0x0D, 0x0A, 0x0E, 0x00, 0x14, 0x29, 0x29, 0x29,
    // PC row 20 = PS2 row 19 (Ling Tong)
    0x02, 0x09, 0x1C, 0x1D, 0x29, 0x01, 0x08, 0x1B, 0x29, 0x29, 0x02, 0x04, 0x0E, 0x1D, 0x29, 0x01, 0x0E, 0x1D, 0x29, 0x29, 0x00, 0x04, 0x29, 0x29, 0x29, 0x01, 0x03, 0x1B, 0x29, 0x29,
    0x01, 0x04, 0x1D, 0x29, 0x29, 0x01, 0x08, 0x1B, 0x29, 0x29, 0x02, 0x04, 0x0B, 0x1D, 0x29, 0x02, 0x0B, 0x08, 0x1B, 0x29, 0x01, 0x0B, 0x0E, 0x29, 0x29, 0x01, 0x08, 0x1B, 0x29, 0x29,
    // PC row 21 = PS2 row 20 (Taishi Ci)
    0x00, 0x25, 0x29, 0x29, 0x29, 0x01, 0x17, 0x1C, 0x29, 0x29, 0x03, 0x24, 0x23, 0x10, 0x04, 0x01, 0x17, 0x1C, 0x29, 0x29, 0x01, 0x04, 0x1C, 0x29, 0x29, 0x02, 0x10, 0x1C, 0x17, 0x29,
    0x01, 0x04, 0x1C, 0x29, 0x29, 0x00, 0x17, 0x29, 0x29, 0x29, 0x02, 0x04, 0x0E, 0x1D, 0x29, 0x01, 0x1D, 0x17, 0x29, 0x29, 0x01, 0x0E, 0x1D, 0x29, 0x29, 0x00, 0x17, 0x29, 0x29, 0x29,
    // PC row 22 = PS2 row 21 (Ma Chao)
    0x03, 0x25, 0x23, 0x24, 0x04, 0x01, 0x04, 0x1E, 0x29, 0x29, 0x01, 0x04, 0x1E, 0x29, 0x29, 0x00, 0x0E, 0x29, 0x29, 0x29, 0x02, 0x04, 0x1D, 0x0E, 0x29, 0x00, 0x1D, 0x29, 0x29, 0x29,
    0x00, 0x0E, 0x29, 0x29, 0x29, 0x03, 0x14, 0x12, 0x1F, 0x1E, 0x02, 0x04, 0x0E, 0x1D, 0x29, 0x01, 0x0B, 0x0E, 0x29, 0x29, 0x02, 0x1D, 0x04, 0x0E, 0x29, 0x00, 0x1E, 0x29, 0x29, 0x29,
    // PC row 23 = PS2 row 22 (Yue Ying)
    0x01, 0x04, 0x0E, 0x29, 0x29, 0x00, 0x28, 0x29, 0x29, 0x29, 0x02, 0x04, 0x1D, 0x0E, 0x29, 0x01, 0x0D, 0x28, 0x29, 0x29, 0x02, 0x04, 0x1D, 0x0E, 0x29, 0x01, 0x0B, 0x1D, 0x29, 0x29,
    0x01, 0x04, 0x0E, 0x29, 0x29, 0x01, 0x0D, 0x28, 0x29, 0x29, 0x03, 0x0B, 0x0E, 0x1D, 0x06, 0x01, 0x04, 0x28, 0x29, 0x29, 0x01, 0x04, 0x0E, 0x29, 0x29, 0x01, 0x0D, 0x28, 0x29, 0x29,
};


// ---------------------------------------------------------------------------
// Relocated tables (owned by the DLL; the disp32 operands point here)
// ---------------------------------------------------------------------------
uint8_t g_musou_scn[kRows * kChapters];
uint8_t g_mov_post_gal[kRows * kChapters];  // gallery reader 0x42CE28, u8, 0xC1 = none
uint8_t g_mov_end_gal[kRows];               // gallery reader 0x42CE86
uint8_t g_force_flag[kRows * kChapters * 3];
uint8_t g_narr_portrait[kRows * 12 * 5];
uint8_t g_stsel_art[kRows * 16];
uint8_t g_wheel_art[(2 * kRows + 2) * 16];  // entry -1 .. 2*23+2 = 48 -> 0x320 bytes
float g_wheel_w[kRows];
uint8_t g_scn_battle[kScenarioTable];
uint8_t g_scn_map[kScenarioTable];
uint8_t g_scn_forces[kScenarioTable * 3];
// Free Mode side labels: 0-16 stock, 0x11 "" (the stock "none" string), 0x12-0x14 the PS2 menu names. Only the
// menu force bytes (g_scn_forces) use the new ids; the scenario files keep their gameplay force.
constexpr uint8_t kForceCaoPi = 0x12;
constexpr int kForceNames = 0x15;
const char* g_force_name[kForceNames];
uint8_t g_scn_stars[kScenarioTable];
uint8_t g_scn_roster[kScenarioTable];

// u16 movie tables read by the flow caves.
uint16_t g_mov_pre[kRows * kChapters];
uint16_t g_mov_mid[kRows * kChapters];
uint16_t g_mov_post[kRows * kChapters];
uint16_t g_mov_end[kRows];

int g_scn_file[kScenarioCount];  // virtual-file id per new scenario, -1 = none
bool g_active = false;           // every hook is a no-op until Install finished
bool g_officer_sites = false;    // no PS2 content, but the sites the added officers need (InstallOfficerSites)

// ---------------------------------------------------------------------------
// Side save: save_ps2.dat next to save.dat. save.dat itself is never changed
// in layout or checksum.
// ---------------------------------------------------------------------------
#pragma pack(push, 1)
struct SideRow {
  uint8_t unlocked, cleared, pad[2];  // same layout as save+0x29C4 records
};
struct SideScn {
  uint8_t b[kScnRecSize];  // same layout as save+0x2640 records
};
struct SideSave {
  char magic[8];  // "DW6PS2SV"
  uint32_t version;
  uint32_t size;
  uint8_t roster_applied;
  uint8_t pad[3];
  SideRow rows[kRows];
  SideScn scn[kScenarioCount];
  uint32_t crc;  // CRC32 of every byte before this field
};
#pragma pack(pop)
constexpr uint32_t kSideVersion = 1;

SRWLOCK g_side_lock = SRWLOCK_INIT;
SideSave g_side = {};      // state of the live save
// Mirrors the staging buffer (0x77EAA8): set by the save.dat read, by every
// live -> staging copy and by a new-save init on staging; copied into g_side
// at every staging -> live copy; written next to save.dat. One buffer, so a
// write can never carry a stale or unset state.
SideSave g_staging_side = {};
constexpr uintptr_t kStagingSave = 0x0077EAA8;

// --- small helpers -----------------------------------------------------------
template <typename T>
T& At(uintptr_t base, uint32_t off) {
  return *reinterpret_cast<T*>(base + off);
}
uint8_t* LiveSave() { return reinterpret_cast<uint8_t*>(kLiveSave); }
uint8_t* ScnRec(uint8_t* save, int s) { return save + kSaveScenarios + s * kScnRecSize; }
int KingdomOfChar(int ch) { return reinterpret_cast<int(__cdecl*)(int)>(kKingdomOfChar)(ch); }
void* CrtMemcpy(void* d, const void* s, size_t n) {
  return reinterpret_cast<void*(__cdecl*)(void*, const void*, size_t)>(kCrtMemcpy)(d, s, n);
}

uint32_t Crc32(const void* data, size_t n) {
  uint32_t c = 0xFFFFFFFFu;
  const auto* p = static_cast<const uint8_t*>(data);
  for (size_t i = 0; i < n; ++i) {
    c ^= p[i];
    for (int k = 0; k < 8; ++k) c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
  }
  return ~c;
}

void ResetSide(SideSave& s) {
  std::memset(&s, 0, sizeof(s));
  std::memcpy(s.magic, "DW6PS2SV", 8);
  s.version = kSideVersion;
  s.size = sizeof(SideSave);
}

bool ScenarioPlayable(int s) {
  if (s >= 0 && s < 45) return true;
  if (s < kFirstNewScenario || s >= kScenarioCount) return false;
  const NewScenario& n = kNewScn[s - kFirstNewScenario];
  return (n.map < kFirstNewMap || Ps2MapPlayable(n.map)) && g_scn_file[s] >= 0;  // new maps: ps2maps.cpp
}

bool RowPlayable(int row) {
  if (row < kFirstNewRow || row >= kRows) return false;
  for (int ch = 0; ch < kChapters; ++ch)
    if (!ScenarioPlayable(g_musou_scn[row * kChapters + ch])) return false;
  return true;
}

bool RowUnlocked(int row, const uint8_t* save) {
  if (row < kFirstNewRow || row >= kRows) return false;
  const uint32_t at = kRowChar[row] * kSaveCharStride + kSaveChars;
  // With the 42nd slot the live officer records are outside the save object.
  const uint8_t* records = Slot42Records();
  return g_side.rows[row].unlocked || (records ? records[at - kSaveRecords] : save[at]) != 0;
}

int RowOfChar(int ch) {
  if (ch >= 0 && ch < kVanillaRows) return ch;
  for (int r = kFirstNewRow; r < kRows; ++r)
    if (kRowChar[r] == ch) return r;
  return -1;
}

// Row cleared byte with the vanilla clamp (row >= 17 -> row 0) kept for ids
// that are neither vanilla nor new.
uint8_t RowClearedByte(int row, const uint8_t* save) {
  if (row >= kFirstNewRow && row < kRows) return g_side.rows[row].cleared;
  if (row < 0 || row >= kVanillaRows) row = 0;
  return save[kSaveRows + row * 4 + 1];
}

// ---------------------------------------------------------------------------
// Table construction
// ---------------------------------------------------------------------------
int g_missing_movies = 0;
uint16_t MovieOrNone(uint16_t id) {
  if (id == kMovieNone) return kMovieNone;
  if (id >= 0x100) return kMovieNone;  // movie screen gate is 0x100 after B-MOVGATE
  if (id < kMovieNoneU8) return id;    // shipped PC movie
  wchar_t name[32];
  for (const wchar_t* ext : {L"wmv", L"mp4"}) {  // movies.cpp plays either
    swprintf_s(name, L"mods\\movie\\movie%03u.%s", id, ext);
    const DWORD a = GetFileAttributesW((config::GameDir() + name).c_str());
    if (a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY)) return id;
  }
  ++g_missing_movies;
  return kMovieNone;
}

// The extended ring pack (stock 37 textures + 12, tools/ui/stsel_art.py) is recognised by the
// decompressed size in its single LZP2 block header (+8).
constexpr uint32_t kStselStockSize = 14811756;
constexpr uint32_t kStselExtSize = kStselStockSize + 6 * (8 + 1024 * 1024 / 2) + 6 * (8 + 512 * 512) + 12 * 8;

// The extended global UI pack (ui/station_e.lzp = [[0x75C588]], tools/ui/station_banners.py): stock 39
// textures + 39 (1024x256 DXT5, six 320x120 "Legend of" cells) + 40 (512x2048 DXT5, the battle-name
// list with 30 rows of 48 px: stock rows 0-18, blank 19-24, new battles 25-29).
constexpr uint32_t kStationStockSize = 18899884;
constexpr uint32_t kStationExtSize = kStationStockSize + (8 + 1024 * 256) + (8 + 512 * 2048) + 2 * 2 * 4;
// The same with the four picture sheets of the added officers behind it (tools/newchars/art.py): rgba8 1024x1024, DXT5
// 1024x2048, 256x2048, 1024x2048.
constexpr uint32_t kStationOfficersSize = kStationExtSize + 4 * 1024 * 1024 + 2 * 1024 * 2048 + 256 * 2048 + 4 * (8 + 2 * 4);
// The horse pictures behind them (45, tools/ui/horse_cards.py); without the officers' sheets four of 4x4 hold their place.
static_assert(kStationExtSize == 20210636 && kStationOfficersSize == 29123596);
constexpr uint32_t kStationHorsesSize = 2048 * 1024 + (8 + 2 * 4), kStationHolders = 4 * (4 * 4 + 8 + 2 * 4);
static_assert(kStationOfficersSize + kStationHorsesSize == 31220764 && kStationExtSize + kStationHolders + kStationHorsesSize == 22307932);
// And the pictures of the mythic weapons behind the horses (46-48, tools/ui/mythic_cards.py).
constexpr uint32_t kStationWeaponsSize = 2 * 2048 * 2048 + 2048 * 1024 + 3 * (8 + 2 * 4);
constexpr uint32_t kStationMoreWeaponsSize = kStationWeaponsSize + 2048 * 1024 + (8 + 2 * 4);  // with places 60-71
constexpr uint16_t kStationBannerTex = 39;
constexpr uint16_t kStationBattleTex = 40;
constexpr uint8_t kBattleListRows = 30;
// Sprite descriptor for the extended battle-name list (replaces 0x7135B8 = texture 35, 0,968 384x912).
alignas(4) uint16_t g_battle_list[8] = {kStationBattleTex, 0, 0, 0, 384, 48 * kBattleListRows, 512, 2048};

bool LoosePackHasSize(const wchar_t* rel, uint32_t want) {
  const std::wstring path = config::GameDir() + rel;
  FILE* f = _wfopen(path.c_str(), L"rb");
  if (!f) return false;
  uint8_t hdr[16] = {};
  const size_t got = fread(hdr, 1, sizeof(hdr), f);
  fclose(f);
  uint32_t size = 0;
  std::memcpy(&size, hdr + 8, 4);
  return got == sizeof(hdr) && std::memcmp(hdr, "LZP2", 4) == 0 && size == want;
}

bool StselPackHasNewArt() { return LoosePackHasSize(L"mods\\ui\\stsel_e.lzp", kStselExtSize); }
bool StationPackHasBanners() {
  constexpr const wchar_t* kPack = L"mods\\ui\\station_e.lzp";
  constexpr uint32_t kHorses = kStationOfficersSize + kStationHorsesSize, kOnlyHorses = kStationExtSize + kStationHolders + kStationHorsesSize;
  for (const uint32_t size : {kStationExtSize, kStationOfficersSize, kHorses, kOnlyHorses, kHorses + kStationWeaponsSize, kOnlyHorses + kStationWeaponsSize,
                              kHorses + kStationMoreWeaponsSize, kOnlyHorses + kStationMoreWeaponsSize})
    if (LoosePackHasSize(kPack, size)) return true;
  return false;
}

// mods\bgm\BGMLink.g1l from tools/bgm/g1l.py: "_L1G0000", u32 file size, u32 header size 0xC4,
// u32 0, u32 count 43, u32 offset[43]; every stream starts with "KOVS" and lies inside the file.
constexpr uint32_t kBgmStreams = 43;
constexpr uint32_t kBgmHeader = 0x18 + 4 * kBgmStreams;  // 0xC4
bool BgmPackOk() {
  const std::wstring path = config::GameDir() + L"mods\\bgm\\BGMLink.g1l";
  FILE* f = _wfopen(path.c_str(), L"rb");
  if (!f) return false;
  uint32_t hdr[kBgmHeader / 4] = {};
  bool ok = fread(hdr, 1, kBgmHeader, f) == kBgmHeader && std::memcmp(hdr, "_L1G0000", 8) == 0 &&
            hdr[3] == kBgmHeader && hdr[5] == kBgmStreams && _fseeki64(f, 0, SEEK_END) == 0;
  const long long size = ok ? _ftelli64(f) : 0;
  ok = ok && size == static_cast<long long>(hdr[2]);
  for (uint32_t i = 0; ok && i < kBgmStreams; ++i) {
    char magic[4] = {};
    ok = hdr[6 + i] >= kBgmHeader && hdr[6 + i] + 0x20ull <= static_cast<unsigned long long>(size) &&
         _fseeki64(f, hdr[6 + i], SEEK_SET) == 0 && fread(magic, 1, 4, f) == 4 && std::memcmp(magic, "KOVS", 4) == 0;
  }
  fclose(f);
  if (!ok) LOG("ps2: mods\\bgm\\BGMLink.g1l is not the 43-stream pack - PS2 tracks 40-42 use stand-ins");
  return ok;
}

void BuildTables() {
  auto v = [](uintptr_t va) { return reinterpret_cast<const uint8_t*>(va); };
  // Musou rows. Row 17 (dummy) gets scenario 0 everywhere; it is never selected.
  std::memset(g_musou_scn, 0, sizeof(g_musou_scn));
  std::memcpy(g_musou_scn, v(kTabMusouScn), kVanillaRows * kChapters);
  for (int r = 0; r < 6; ++r)
    std::memcpy(&g_musou_scn[(kFirstNewRow + r) * kChapters], kNewMusouScn[r], kChapters);

  // Movies. Vanilla 0xC1 -> none; all four flow tables become u16.
  for (int i = 0; i < kRows * kChapters; ++i) g_mov_pre[i] = g_mov_mid[i] = g_mov_post[i] = kMovieNone;
  for (int i = 0; i < kRows; ++i) g_mov_end[i] = kMovieNone;
  for (int i = 0; i < kVanillaRows * kChapters; ++i) {
    const uint8_t a = v(kTabMovPre)[i], b = v(kTabMovMid)[i], c = v(kTabMovPost)[i];
    g_mov_pre[i] = a >= kMovieNoneU8 ? kMovieNone : a;
    g_mov_mid[i] = b >= kMovieNoneU8 ? kMovieNone : b;
    g_mov_post[i] = c >= kMovieNoneU8 ? kMovieNone : c;
  }
  for (int r = 0; r < kVanillaRows; ++r) g_mov_end[r] = v(kTabMovEnd)[r] >= kMovieNoneU8 ? kMovieNone : v(kTabMovEnd)[r];
  for (int r = 0; r < 6; ++r) {
    for (int ch = 0; ch < kChapters; ++ch) {
      const int i = (kFirstNewRow + r) * kChapters + ch;
      g_mov_pre[i] = MovieOrNone(kNewMovPre[r][ch]);
      g_mov_mid[i] = MovieOrNone(kNewMovMid[r][ch]);
      g_mov_post[i] = MovieOrNone(kNewMovPost[r][ch]);
    }
    g_mov_end[kFirstNewRow + r] = MovieOrNone(kNewMovEnd[r]);
  }
  if (g_missing_movies) LOG("ps2: %d PS2 movie(s) not in mods\\movie - treated as none", g_missing_movies);
  // Gallery copies stay u8 (new rows: none).
  std::memset(g_mov_post_gal, kMovieNoneU8, sizeof(g_mov_post_gal));
  std::memset(g_mov_end_gal, kMovieNoneU8, sizeof(g_mov_end_gal));
  std::memcpy(g_mov_post_gal, v(kTabMovPost), kVanillaRows * kChapters);
  std::memcpy(g_mov_end_gal, v(kTabMovEnd), kVanillaRows);

  // Force flags (FUN_00432600): new rows all zero, as on the PS2 (SLUS_217.74 0x2AE3A0,
  // u32[23][6][3]; rows 0-16 equal the PC table, rows 17-22 are all zero).
  std::memset(g_force_flag, 0, sizeof(g_force_flag));
  std::memcpy(g_force_flag, v(kTabForceFlag), kVanillaRows * kChapters * 3);

  // Narration portraits: vanilla rows from the exe, dummy row 17 (unreachable)
  // one empty slot, rows 18-23 from the PS2 table.
  std::memcpy(g_narr_portrait, v(kTabNarrPortrait), kVanillaRows * 12 * 5);
  for (int e = 0; e < 12; ++e) {
    uint8_t* dst = &g_narr_portrait[(kVanillaRows * 12 + e) * 5];
    dst[0] = 0;
    dst[1] = dst[2] = dst[3] = dst[4] = kCharNone;
  }
  std::memcpy(&g_narr_portrait[kFirstNewRow * 12 * 5], kPs2NarrPortrait, sizeof(kPs2NarrPortrait));

  // Info-panel title ("Legend of <name>"): placeholder = donor row's sprite, or the
  // generated banners when the extended station pack is installed. Descriptor:
  // u16 texture (global pack), u16 unused, u, v, w, h, texture w, texture h (FUN_00566a20).
  std::memcpy(g_stsel_art, v(kTabStselArt), kVanillaRows * 16);
  for (int r = kVanillaRows; r < kRows; ++r)
    std::memcpy(&g_stsel_art[r * 16], v(kTabStselArt) + kArtDonor[r - kVanillaRows] * 16, 16);
  if (StationPackHasBanners()) {
    for (int r = kFirstNewRow; r < kRows; ++r) {
      const int k = r - kFirstNewRow;
      const uint16_t d[8] = {kStationBannerTex, 0, static_cast<uint16_t>(k % 3 * 320), static_cast<uint16_t>(k / 3 * 120),
                             320, 120, 1024, 256};
      std::memcpy(&g_stsel_art[r * 16], d, 16);
    }
    LOG("ps2: info panel uses the generated banners for rows %d-%d (mods\\ui\\station_e.lzp)", kFirstNewRow, kRows - 1);
  }

  // Select ring art: same donors. g_wheel_art + 0x10 + 16k = entry k.
  std::memset(g_wheel_art, 0, sizeof(g_wheel_art));
  std::memcpy(g_wheel_art, v(kTabWheelArt), kWheelArtVanilla);
  std::memcpy(g_wheel_w, v(kTabWheelW), kVanillaRows * sizeof(float));
  for (int r = kVanillaRows; r < kRows; ++r) {
    const int d = kArtDonor[r - kVanillaRows];
    std::memcpy(&g_wheel_art[0x10 + 16 * (2 * r + 1)], v(kTabWheelArt) + 0x10 + 16 * (2 * d + 1), 32);
    g_wheel_w[r] = g_wheel_w[d];
  }
  // Real PS2 art when the extended pack from tools/ui/stsel_art.py is installed:
  // row r uses textures 37 + 2(r-18) (1024 render) and 38 + 2(r-18) (512 silhouette).
  if (StselPackHasNewArt()) {
    for (int r = kFirstNewRow; r < kRows; ++r) {
      const uint16_t t = static_cast<uint16_t>(37 + 2 * (r - kFirstNewRow));
      const uint16_t front[8] = {t, t, 0, 0, 1024, 1024, 1024, 1024};
      const uint16_t back[8] = {static_cast<uint16_t>(t + 1), static_cast<uint16_t>(t + 1), 0, 0, 512, 512, 512, 512};
      std::memcpy(&g_wheel_art[0x10 + 16 * (2 * r + 1)], front, 16);
      std::memcpy(&g_wheel_art[0x10 + 16 * (2 * r + 2)], back, 16);
      g_wheel_w[r] = 0.5f;
    }
    LOG("ps2: select ring uses the PS2 art for rows %d-%d (mods\\ui\\stsel_e.lzp)", kFirstNewRow, kRows - 1);
  }

  // Scenario tables: 0-49 vanilla, 50 vanilla pad (0, the 0x32 sentinel slot),
  // 51-63 new, 64-79 pads.
  std::memset(g_scn_battle, kBattleNone, sizeof(g_scn_battle));
  std::memset(g_scn_map, kMapNone, sizeof(g_scn_map));
  std::memset(g_scn_forces, kForceNone, sizeof(g_scn_forces));
  std::memset(g_scn_stars, 0, sizeof(g_scn_stars));
  std::memset(g_scn_roster, 0, sizeof(g_scn_roster));
  std::memcpy(g_scn_battle, v(kTabScnBattle), kVanillaScenarios + 2);  // 50-51 keep vanilla 0
  std::memcpy(g_scn_map, v(kTabScnMap), kVanillaScenarios + 2);
  std::memcpy(g_scn_forces, v(kTabScnForces), kVanillaScenarios * 3 + 2);
  std::memcpy(g_force_name, v(kTabForceNames), 17 * sizeof(const char*));
  g_force_name[0x11] = reinterpret_cast<const char*>(0x71E1FB);  // ""
  g_force_name[0x12] = "Cao Pi's Forces";
  g_force_name[0x13] = "Yuan Tan's Forces";
  g_force_name[0x14] = "Liu Yong's Forces";
  std::memcpy(g_scn_stars, v(kTabScnStars), kVanillaScenarios + 2);
  std::memcpy(g_scn_roster, v(kTabScnRoster), kVanillaScenarios + 2);
  for (int i = 0; i < kNewScenarios; ++i) {
    const int s = kFirstNewScenario + i;
    g_scn_battle[s] = kNewScn[i].battle;
    g_scn_map[s] = kNewScn[i].map;
    std::memcpy(&g_scn_forces[s * 3], kNewScn[i].force, 3);
    g_scn_stars[s] = kNewScn[i].stars;
    g_scn_roster[s] = kNewScn[i].roster;
  }
}

void RegisterScenarioFiles() {
  for (int& id : g_scn_file) id = -1;
  for (int s = kFirstNewScenario; s < kScenarioCount; ++s) {
    if (kNewScn[s - kFirstNewScenario].map >= kFirstNewMap && !Ps2MapPlayable(kNewScn[s - kFirstNewScenario].map))
      continue;  // new map without its files: the scenario stays hidden
    wchar_t name[48];
    swprintf_s(name, L"mods\\ps2\\scenario\\%02dsn_e.bin", s);
    const std::wstring path = config::GameDir() + name;
    if (GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES) continue;
    g_scn_file[s] = RegisterVirtualFile(path);
    LOG("ps2: scenario %d <- %ls (%s)", s, path.c_str(), g_scn_file[s] >= 0 ? "ok" : "register failed");
  }
}

// ---------------------------------------------------------------------------
// Patch list. 'orig' is what DW6_WIN.exe holds; Install checks all of them
// before writing anything.
// ---------------------------------------------------------------------------
enum Verify { kBytesOk, kSemOpen };

// disp32 / imm32 operands that hold a vanilla table address (+ small offset).
struct Disp {
  uintptr_t va;
  uint32_t expect;  // value found in the exe
};
struct Reloc {
  const char* name;
  uintptr_t old_base;
  const void* new_base;
  const Disp* sites;
  size_t count;
};

// All 56: bytes read from the exe, kBytesOk (instruction boundaries checked).
constexpr Disp kMusouScnSites[] = {{0x4042F3, 0x716BC8}, {0x4043C8, 0x716BC8}, {0x42CC5A, 0x716BC8},
                                   {0x42CDF7, 0x716BC9}, {0x5A209F, 0x716BC8}, {0x5AD53E, 0x716BC8},
                                   {0x5AE391, 0x716BC8}, {0x60E684, 0x716BC8}, {0x60E6C7, 0x716BC8},
                                   {0x60E70A, 0x716BC8}};
constexpr Disp kMovPostGalSites[] = {{0x42CE28, 0x716D00}};
constexpr Disp kMovEndGalSites[] = {{0x42CE86, 0x716D68}};
constexpr Disp kForceFlagSites[] = {{0x4326A1, 0x716350}, {0x4326A8, 0x716352}};
constexpr Disp kNarrSites[] = {{0x5AE798, 0x711809}, {0x5B0272, 0x711809}, {0x5B03EF, 0x711808}};
constexpr Disp kStselSites[] = {{0x5A1256, 0x7135C8}, {0x5A4B14, 0x7135C8}, {0x5AD5DF, 0x7135C8}};
// Whole-exe scan: 6 operands in [0x712008, 0x7122A0). Not moved: 0x5A2F9E
// (push 0x712018, title entry 0) and 0x5A3B9A (mov eax,0x712008, entry -1).
constexpr Disp kWheelArtSites[] = {{0x5A3EFB, 0x712018}, {0x5A3FAE, 0x712018}, {0x5A401E, 0x712008}};
constexpr Disp kWheelWSites[] = {{0x5A3E88, 0x712258}};
// The banner loop (FUN_00571da0) mixes base, base+1..+4 and the immediate of
// `sub ebx,0x716a61`: every one of these must move by the same delta.
constexpr Disp kScnBattleSites[] = {
    {0x420870, 0x716A60}, {0x571DEA, 0x716A60}, {0x571DF5, 0x716A61}, {0x571E06, 0x716A61},
    {0x571E0C, 0x716A61}, {0x571E23, 0x716A60}, {0x571E36, 0x716A61}, {0x571E49, 0x716A62},
    {0x571E54, 0x716A61}, {0x571E63, 0x716A63}, {0x571E72, 0x716A61}, {0x571E81, 0x716A64},
    {0x571E90, 0x716A61}, {0x5A20A6, 0x716A60}, {0x5AD545, 0x716A60}, {0x5AE398, 0x716A60},
    {0x5B9AE5, 0x716A60}, {0x5BB63E, 0x716A60}, {0x5C27B0, 0x716A60}};
constexpr Disp kScnMapSites[] = {{0x4042FA, 0x716A94}, {0x4043CF, 0x716A94}, {0x40494C, 0x716A94},
                                 {0x404D38, 0x716A94}, {0x4073D3, 0x716A94}};
constexpr Disp kScnForcesSites[] = {{0x5BB41C, 0x716AC8}, {0x5BB6E8, 0x716AC8}, {0x5BB6F3, 0x716AC9},
                                    {0x5BB6FB, 0x716ACA}, {0x5BC267, 0x716AC8}};
// The three Free Mode label drawers and FUN_00423df0 (matchup line; also called from 0x5EDAFE, where ids
// <= 0x11 print as stock).
constexpr Disp kForceNameSites[] = {{0x5BB451, 0x74F9F0}, {0x5BB715, 0x74F9F0}, {0x5BC27A, 0x74F9F0},
                                    {0x423E07, 0x74F9F0}, {0x423E18, 0x74F9F0}};
constexpr Disp kScnStarsSites[] = {{0x528850, 0x716B60}, {0x5BA41C, 0x716B60}};
constexpr Disp kScnRosterSites[] = {{0x42A250, 0x716B94}};

#define RELOC(n, base, tab, sites) {n, base, tab, sites, sizeof(sites) / sizeof(sites[0])}
const Reloc kRelocs[] = {
    RELOC("MUSOU_SCN", kTabMusouScn, g_musou_scn, kMusouScnSites),
    RELOC("MOV_POST_GAL", kTabMovPost, g_mov_post_gal, kMovPostGalSites),
    RELOC("MOV_END_GAL", kTabMovEnd, g_mov_end_gal, kMovEndGalSites),
    RELOC("FORCEFLAG", kTabForceFlag, g_force_flag, kForceFlagSites),
    RELOC("NARR_PORTRAIT", kTabNarrPortrait, g_narr_portrait, kNarrSites),
    RELOC("STSEL_ART", kTabStselArt, g_stsel_art, kStselSites),
    RELOC("WHEEL_ART", kTabWheelArt, g_wheel_art, kWheelArtSites),
    RELOC("WHEEL_W", kTabWheelW, g_wheel_w, kWheelWSites),
    RELOC("SCN_BATTLE", kTabScnBattle, g_scn_battle, kScnBattleSites),
    RELOC("SCN_MAP", kTabScnMap, g_scn_map, kScnMapSites),
    RELOC("SCN_FORCES", kTabScnForces, g_scn_forces, kScnForcesSites),
    RELOC("SCN_STARS", kTabScnStars, g_scn_stars, kScnStarsSites),
    RELOC("FORCE_NAMES", kTabForceNames, g_force_name, kForceNameSites),
    RELOC("SCN_ROSTER", kTabScnRoster, g_scn_roster, kScnRosterSites),
};
#undef RELOC

enum Kind { kByte, kCave, kCall, kDetour };
struct Site {
  const char* name;
  uintptr_t va;
  uint8_t len;
  const char* orig;  // bytes in the exe
  Kind kind;
  Verify verify;
};

// C-SELREAD1/2/3 are verified but NOT applied: the select ring keeps its 5
// slots and windows longer lists (K-SELPREV/NEXT/TICK, docs/re/story_select.md).
const Site kSites[] = {
    // Byte edits
    {"B-MOD17", 0x404326, 24, "\xB8\x79\x78\x78\x78\xF7\xEF\xC1\xFA\x03\x8B\xC2\xC1\xE8\x1F\x03\xC2\x8B\xC8\xC1\xE1\x04\x03\xC8", kByte, kBytesOk},
    {"B-BANNERLOOP", 0x571EA2, 3, "\x83\xFA\x33", kByte, kBytesOk},
    {"B-SLOTEMPTY", 0x5A367D, 3, "\x0F\x9D\xC3", kByte, kBytesOk},
    {"B-PROGROW", 0x5AD518, 6, "\x0F\x8D\x64\x03\x00\x00", kByte, kBytesOk},
    // Story-save slot load (FUN_005ac900, load mode): `cmp [save+0x17C+slot*0x84],0x11` (record +0x74,
    // the row) at 0x5AC990, then `jge` = "empty slot" buzzer (sound 5). Same test as B-PROGROW, so a
    // slot saved on rows 18-23 drew but could not be loaded. jge -> je: only 0x11 is empty.
    {"B-LOADROW", 0x5AC9A0, 2, "\x7D\x52", kByte, kBytesOk},
    // Ids 0xC1-0xFF now pass the movie screen gate; other per-movie-id tables
    // past this gate were not traced (kSemOpen).
    {"B-MOVGATE", 0x5B25E6, 5, "\x3D\xC1\x00\x00\x00", kByte, kSemOpen},
    // The story flow's movie manager (FUN_0060f730 stores the id, FUN_0060f8xx plays it) has its own
    // id < 0xC1 gates; B-MOVGATE alone left ids 193-252 as "none" (seen in game: row 22 asked for 233,
    // nothing played, 2026-12-13). Its other id uses are list searches (FUN_0060d760/7e0), safe.
    {"B-MOVGATE2", 0x60F75F, 5, "\x3D\xC1\x00\x00\x00", kByte, kBytesOk},
    {"B-MOVGATE3", 0x60F8E2, 5, "\x3D\xC1\x00\x00\x00", kByte, kBytesOk},
    // 0xC1 doubles as "no movie" / "keep the stored id" in the movie manager 0x77E900 (+8 = id). The
    // in-battle player (scenario action 60 stores the id, FUN_0053dba0) calls FUN_0060f730(mgr, 0xC1) at
    // 0x40A8E0 so that the store gate skips; with the gates at 0x100 that stored 193 instead, so EVERY
    // event movie played movie193 (Zhang He's first story movie; seen at the Tong Gate flood 2026-12-18).
    // The sentinel and the five id initialisers become 0xFFFF, which all three gates reject.
    {"B-MOVKEEP", 0x40A8E0, 5, "\x68\xC1\x00\x00\x00", kByte, kBytesOk},
    {"B-MOVINIT1", 0x40A05E, 7, "\xC7\x40\x08\xC1\x00\x00\x00", kByte, kBytesOk},
    {"B-MOVINIT2", 0x40A094, 7, "\xC7\x46\x08\xC1\x00\x00\x00", kByte, kBytesOk},
    {"B-MOVINIT3", 0x40A0C4, 7, "\xC7\x46\x08\xC1\x00\x00\x00", kByte, kBytesOk},
    {"B-MOVINIT4", 0x5AA877, 7, "\xC7\x40\x08\xC1\x00\x00\x00", kByte, kBytesOk},
    {"B-MOVINIT5", 0x60F5A7, 10, "\xC7\x05\x08\xE9\x77\x00\xC1\x00\x00\x00", kByte, kBytesOk},
    // Caves
    {"C-ROW2CHAR", 0x4042A7, 6, "\x89\xBE\x9C\x06\x00\x00", kCave, kBytesOk},
    {"C-MOVPRE", 0x404547, 15, "\x0F\xB6\x84\x50\x30\x6C\x71\x00\x3D\xC1\x00\x00\x00\x7D\x27", kCave, kBytesOk},
    {"C-MOVMID", 0x404649, 15, "\x0F\xB6\x84\x4A\x98\x6C\x71\x00\x3D\xC1\x00\x00\x00\x7D\x27", kCave, kBytesOk},
    {"C-MOVPOST", 0x4046C9, 15, "\x0F\xB6\x84\x50\x00\x6D\x71\x00\x3D\xC1\x00\x00\x00\x7D\x27", kCave, kBytesOk},
    // Ending: vanilla never tests for none here; 0xFFFF relies on the movie
    // screen gate (B-MOVGATE) skipping ids >= 0x100.
    {"C-MOVEND", 0x40475A, 7, "\x0F\xB6\x88\x68\x6D\x71\x00", kCave, kSemOpen},
    // Exit registers equal vanilla (ECX clamped row, EAX save, EDX 0).
    {"C-SELCLEARED", 0x5A4B68, 15, "\x83\xF9\x11\x7C\x02\x33\xC9\x80\xBC\x88\xC5\x29\x00\x00\x00", kCave, kBytesOk},
    // Exit registers equal vanilla (EBX kingdom, EAX clamped char).
    {"C-LASTCH", 0x42C5A5, 19, "\x83\xFD\x11\x8B\xD8\x8B\xC5\x7C\x02\x33\xC0\x80\xBC\x87\xC5\x29\x00\x00\x00", kCave, kBytesOk},
    // Skips the vanilla call to FUN_0060e550 (save getter, no side effect assumed).
    {"C-FREESEL", 0x5BA160, 39, "\x83\xFE\x2D\x89\xB7\x84\xB0\x00\x00\x7D\x35\xE8\xE0\x43\x05\x00\x3B\xF3\x8B\xCE\x7C\x05\x83\xFE\x2C\x7E\x02\x33\xC9\x8D\x14\x89\x38\x9C\x90\x4C\x26\x00\x00", kCave, kSemOpen},
    {"C-FREEREC1", 0x5BA5D3, 13, "\x85\xF6\x8B\xCE\x7C\x05\x83\xFE\x2C\x7E\x02\x33\xC9", kCave, kBytesOk},
    {"C-FREEREC2", 0x5BB9C8, 13, "\x8B\x8E\x84\xB0\x00\x00\x83\xF9\x2C\x76\x02\x33\xC9", kCave, kBytesOk},
    {"C-LOADTXT", 0x5AB44E, 5, "\x8B\x07\x3B\x41\x28", kCave, kBytesOk},
    // Narration voice id = 3812 + index (docs/re/story_text.md 3); the 0x5AE849 je lands on byte 0.
    {"C-NARRVOICE", 0x5AE859, 6, "\x8D\x9E\xE4\x0E\x00\x00", kCave, kBytesOk},
    // Battle-name list (FUN_00566ba0(desc 0x7135B8, 1 col, 0x13 rows, battle id)); written only with the
    // extended station pack: desc -> g_battle_list, rows -> 30 (new battle ids 25-29).
    {"B-BLROWS1", 0x571908, 2, "\x6A\x13", kByte, kBytesOk},
    {"B-BLDESC1", 0x57190C, 5, "\xB9\xB8\x35\x71\x00", kByte, kBytesOk},
    {"B-BLROWS2", 0x571994, 2, "\x6A\x13", kByte, kBytesOk},
    {"B-BLDESC2", 0x571998, 5, "\xB9\xB8\x35\x71\x00", kByte, kBytesOk},
    {"B-BLROWS3", 0x5A20D7, 2, "\x6A\x13", kByte, kBytesOk},
    {"B-BLDESC3", 0x5A20DF, 5, "\xB9\xB8\x35\x71\x00", kByte, kBytesOk},
    // Call-site redirects (E8 rel32; the rel32 is part of 'orig')
    {"K-SCNFILE", 0x429D4A, 5, "\xE8\xD1\x70\x0F\x00", kCall, kSemOpen},  // entry swap needs loose_files API
    {"K-CLEAR", 0x609E9A, 5, "\xE8\xC1\x2C\xE2\xFF", kCall, kBytesOk},
    {"K-HUDNAME", 0x432065, 5, "\xE8\x26\xDB\xFF\xFF", kCall, kBytesOk},  // FUN_00431FC0 officer target name
    {"K-HUDID1", 0x5621A0, 5, "\xE8\xEB\x1C\xEC\xFF", kCall, kBytesOk},   // overhead name image (FUN_00562060)
    {"K-HUDID2", 0x556F2D, 5, "\xE8\x5E\xCF\xEC\xFF", kCall, kBytesOk},   // target gauge line 2 (FUN_00556e90)
    {"K-GENBIND", 0x4FDB35, 5, "\xE8\xD6\x09\x00\x00", kCall, kBytesOk},  // actor bind tail (FUN_004fd8b0), log only
    {"K-STORE1", 0x5A5A69, 5, "\xE8\x22\x8A\x10\x00", kCall, kBytesOk},
    {"K-STORE2", 0x5ACC06, 5, "\xE8\x85\x18\x10\x00", kCall, kBytesOk},
    {"K-STORE3", 0x5D0A0F, 5, "\xE8\x7C\xDA\x0D\x00", kCall, kBytesOk},
    {"K-STORE4", 0x5FBCBF, 5, "\xE8\xCC\x27\x0B\x00", kCall, kBytesOk},
    {"K-STORE5", 0x60A445, 5, "\xE8\x46\x40\x0A\x00", kCall, kBytesOk},
    // Select ring (call 0x5A3DA0 / 0x5A3E10). Prev/next: ECX = EBP = this,
    // EDI = new slot. Tick: EAX = ESI = this; both callees end in a plain ret.
    {"K-SELPREV", 0x5A38BA, 5, "\xE8\xE1\x04\x00\x00", kCall, kBytesOk},
    {"K-SELNEXT", 0x5A3925, 5, "\xE8\x76\x04\x00\x00", kCall, kBytesOk},
    {"K-SELTICK", 0x5A31E2, 5, "\xE8\x29\x0C\x00\x00", kCall, kBytesOk},
    // Event action 70 (play BGM): FUN_00540000 case 0x46 calls FUN_0053dc80 with EAX = EBX = the
    // action record {u32 op, u32 bgm id}. The twin call at 0x5401A9 passes EAX = 0 and is left alone.
    {"K-EVENTBGM", 0x540196, 5, "\xE8\xE5\xDA\xFF\xFF", kCall, kBytesOk},
    // PS2 battle themes 40-42 (docs/re/stages.md "Porting the PS2 tracks"). Written only when
    // mods\bgm\BGMLink.g1l is the 43-stream pack (BgmPackOk). FUN_0059b700 opens .\bgm\BGMLink.g1l
    // twice (header fread, then the ksg2::CSoundStreamset) and hard-codes the 0xB8 header three times.
    {"B-BGMPATH1", 0x59B79D, 5, "\x68\xCC\x20\x72\x00", kByte, kBytesOk},
    {"B-BGMHDR1", 0x59B7C6, 5, "\x68\xB8\x00\x00\x00", kByte, kBytesOk},
    {"B-BGMHDR2", 0x59B7D8, 5, "\x68\xB8\x00\x00\x00", kByte, kBytesOk},
    {"B-BGMHDR3", 0x59B7EF, 7, "\xC7\x47\x08\xB8\x00\x00\x00", kByte, kBytesOk},
    {"B-BGMPATH2", 0x59B813, 5, "\x68\xCC\x20\x72\x00", kByte, kBytesOk},
    // Id bounds: request (FUN_0059b8e0 `cmp esi,0x27; ja`), resume (FUN_0059be60), parked id replay
    // (FUN_00433390). 0x28 is also the "nothing parked" sentinel of battle object +0x3B4 (init at
    // 0x4322AE, reset after each replay at 0x43340E): moved to 0xFF, the interim-save snapshot's own
    // "none", or every battle would start track 40.
    {"B-BGMMAX", 0x59B8F2, 3, "\x83\xFE\x27", kByte, kBytesOk},
    {"B-BGMRESUME", 0x59BE68, 3, "\x83\xF8\x28", kByte, kBytesOk},
    {"B-BGMPARK", 0x43339C, 3, "\x83\xFB\x28", kByte, kBytesOk},
    {"B-BGMNONE1", 0x4322AE, 10, "\xC7\x86\xB4\x03\x00\x00\x28\x00\x00\x00", kByte, kBytesOk},
    {"B-BGMNONE2", 0x43340E, 10, "\xC7\x85\xB4\x03\x00\x00\x28\x00\x00\x00", kByte, kBytesOk},
    // Restart after an unexpected stream stop: vanilla retries ids 0-0x15 only
    // (`test eax,eax; jl; cmp eax,0x15; jg`, both to 0x59BB17); the cave adds 40-42.
    {"C-BGMRESTART", 0x59BABE, 9, "\x85\xC0\x7C\x55\x83\xF8\x15\x7F\x50", kCave, kBytesOk},
    // Story-save slot icon: FUN_005ad1a0 draws each of the 20 slots (record save+0x108+slot*0x84, a copy
    // of flow+0x150 made by FUN_0060e970) and passes the record's row (+0x74, loaded at 0x5AD50E, EAX
    // untouched since) to FUN_00570e40, which uses EAX as a character cell of the face grid 0x713558
    // (4x16, hidden >= 0x3C). Row 18 drew character 18 (Xiahou Yuan) for Cao Pi. EAX := Row2Char(EAX).
    // ECX = widget, EDI = position, two stack args (ret 8); the caller reloads EAX at 0x5AD5A2.
    {"K-SLOTICON", 0x5AD59D, 5, "\xE8\x9E\x38\xFC\xFF", kCall, kBytesOk},
    // FUN_0052d290 (EAX = player slot 0/1, one stack arg, ret 4) reads the slot's officer record
    // [[0x75C434] + slot*0xF8 + 0x88] without a null check. Its callers (0x52F483, 0x52FA50) pick
    // slot 1 when a unit id equals player 2's reserved unit 0x1D2 (FUN_00429c40), which a 1P game
    // never has: crashed on He Bei (scenario 53) at 0x60DE18, 2026-12-13. Guard: skip when null.
    {"C-PLAYERREC", 0x52D290, 12, "\x8B\x0D\x34\xC4\x75\x00\x69\xC0\xF8\x00\x00\x00", kCave, kBytesOk},
    // FUN_004fdc20 binds an actor's motion set (actor +0x0C = set id, +0x15C = the CUnitMotionData
    // found in the battle's preloaded bank, 0 if absent) and then dereferences FUN_004e1d40's result
    // ([eax+0x14] at 0x4FDC84) with no null check. Tong Gate (near the end) and He Bei (at the start)
    // crashed there, 2026-12-13: some actor's set was never preloaded (cause not yet known). Guard:
    // on null, log the set/actor/caller once per set and bind player 1's set instead.
    {"K-MOTIONBIND", 0x4FDC7D, 5, "\xE8\xBE\x40\xFE\xFF", kCall, kBytesOk},
    // The real cause of both crashes above (log, 2026-12-13): the per-frame squad spawner
    // FUN_00530520 calls FUN_00530180(ctx, squad, member bit, ?) (stdcall, ret 0x10) for the squad
    // whose leader ([squad rec +0x30], rec = [0x75C430] + 0x5020 + squad*0x268) is player 2's
    // reserved unit ([[0x75C434] + 0x19C] = 0x1D2) in a 1P game; FUN_0052f280 then builds a player-2
    // actor with no officer record. Guard: skip that call while player 2 has no officer record.
    {"K-SQUADSPAWN", 0x53072E, 5, "\xE8\x4D\xFA\xFF\xFF", kCall, kBytesOk},
    // Event action dispatcher call (FUN_00540000, [esp+4] = action record, ECX = [state+0x10]).
    // Diagnostic only: a ring of the last 32 actions, dumped when K-SQUADSPAWN first fires.
    {"K-ACTIONLOG", 0x54175C, 5, "\xE8\x9F\xE8\xFF\xFF", kCall, kBytesOk},
    // FUN_004bb680 (EDX = owner, stack: effect id, owner, pos; ret 0xC) takes one of 16 effect slots
    // and searches the battle's loaded effect table [0x75C444] (+0x20 entries of 0x3C0, +0x28 count,
    // id at +0x10) for the id. A miss leaves the slot index at 0x7FFFFFFF and FUN_004bbb80 then reads
    // [0+0x10]: crashed on He Bei 2026-12-14 (id 0x13, from the hit code at 0x4FB2D3: attack ids 1 and
    // 245 -> 0x13, 2/246 -> 0x12, 247 -> 0x11). Guard: free the slot and return 0 (the "no free slot"
    // result every caller already handles), logging each missing id once.
    {"C-EFFECTID", 0x4BB6FC, 8, "\x8B\x4C\x24\x18\xF3\x0F\x7E\x01", kCave, kBytesOk},
    // Victory/defeat camera (docs/re/movesets.md section 7). FUN_00422cf0 (EAX = player, stack: view manager,
    // mode, out size; ret 0xC) maps the player actor's motion set (EAX, compared with 0x30 at 0x422D71) to a
    // camera through a 48-dword table it builds at [esp+0xC] and returns entry 2*cam+mode of camera/wlview.bin
    // ([manager+0x2D0], u32 count + {offset,size}). Stock sends the six PS2 sets to their clone family's
    // camera, which never follows the PS2 poses. Replaces `jge; mov eax,[esp+eax*4+0xC]; cmp eax,0x1B; jbe;
    // xor eax,eax` (0x422EC7-0x422ED3; the only branch into it is the jge itself); ECX/EDX/ESI are reloaded
    // after 0x422ED4, so the cave may clobber them.
    // FUN_00428a90 (battle setup, ESI = state) gets the battle's distinct unit types from FUN_0042a9b0
    // into [esp+0xC] (count in EAX, stdcall ret 8) and stores {type, rand%3} for each named character
    // (type <= 0x28) into the 10-pair array state+0x71DEC with no bound; pair 10 lands on the unit list
    // header state+0x71E3C. PS2 Guan Du (scenario 52) has 10 named officers, so an outside player
    // (Lu Bu, Cao Pi) made 11: crash at 0x42AB39 in the load preload (watch log 2026-12-18). Every
    // reader of the array scans 10 pairs and treats a miss as variant 0. Replaces `mov ebx,eax;
    // xor edi,edi; test ebx,ebx` (0x428AA6); the cave keeps the first 10 named types.
    // Free Mode list beyond 19 columns (docs/re/battle_ids.md section 10): the 14 readers of the
    // in-object arrays +0x2C/+0x7C/+0xC8 read g_fl_* instead (all-or-nothing with FreeListPost).
    {"C-FL1", 0x5B9C3D, 10, "\x8B\x44\x83\x7C\x89\x83\xCC\x3E\x00\x00", kCave, kBytesOk},
    {"C-FL2", 0x5B9DA2, 5, "\x8B\x4C\x8B\x2C\x56", kCave, kBytesOk},
    {"C-FL3", 0x5B9EC4, 6, "\x8B\x54\x93\x7C\xEB\x64", kCave, kBytesOk},
    {"C-FL4", 0x5B9F24, 10, "\x8B\x8B\x0C\x02\x00\x00\x8B\x54\x8B\x7C", kCave, kBytesOk},
    {"C-FL5", 0x5BA0B5, 10, "\x8B\x97\x0C\x02\x00\x00\x8B\x74\x97\x2C", kCave, kBytesOk},
    {"C-FL6", 0x5BA0D1, 10, "\x8B\x4C\x87\x2C\x8B\xB7\x10\x02\x00\x00", kCave, kBytesOk},
    {"R-FL7", 0x5BA159, 7, "\x8B\xB4\x8F\xC8\x00\x00\x00", kByte, kBytesOk},
    {"R-FL8", 0x5BA229, 7, "\x8B\x94\x87\xC8\x00\x00\x00", kByte, kBytesOk},
    {"B-FREENONE", 0x5BA124, 5, "\xB8\x18\x00\x00\x00", kByte, kBytesOk},
    // Side-label bound `cmp reg,0x11` -> 0x15 (g_force_name). 0x423E2C (third force) stays: raising it would
    // append " vs " to every matchup.
    {"B-FORCEBOUND1", 0x5BB420, 3, "\x83\xF8\x11", kByte, kBytesOk},
    {"B-FORCEBOUND2", 0x5BB6EC, 3, "\x83\xF9\x11", kByte, kBytesOk},
    {"B-FORCEBOUND3", 0x5BC26B, 3, "\x83\xF8\x11", kByte, kBytesOk},
    {"B-FORCEBOUND4", 0x423DF0, 3, "\x83\xF8\x11", kByte, kBytesOk},
    {"B-FORCEBOUND5", 0x423E0B, 3, "\x83\xFA\x11", kByte, kBytesOk},
    {"C-FL9", 0x5BB305, 8, "\x8B\x4C\x83\x2C\x8B\x44\x83\x7C", kCave, kBytesOk},
    {"R-FL11", 0x5BB40D, 7, "\x8B\x8C\x93\xC8\x00\x00\x00", kByte, kBytesOk},
    {"R-FL12", 0x5BC028, 13, "\x8B\x82\xEC\x1C\x00\x00\x8B\x7D\x10\x8B\x44\xB8\x7C", kByte, kBytesOk},
    {"C-FL13", 0x5BC1D0, 6, "\xF3\x0F\x2A\x44\x90\x2C", kCave, kBytesOk},
    {"R-FL14", 0x5BC25C, 7, "\x8B\x84\x88\xC8\x00\x00\x00", kByte, kBytesOk},
    {"C-NAMEDCAP", 0x428AA6, 6, "\x8B\xD8\x33\xFF\x85\xDB", kCave, kBytesOk},
    {"C-WINCAM", 0x422EC7, 13, "\x7D\x09\x8B\x44\x84\x0C\x83\xF8\x1B\x76\x02\x33\xC0", kCave, kBytesOk},
    // MinHook detours (prologue bytes checked; MinHook relocates them)
    {"D-SELBUILD", 0x5A3320, 6, "\x83\xEC\x0C\x53\x55\x57", kDetour, kSemOpen},  // other readers of +0x54 not all found
    {"D-KCOUNT", 0x60E8B0, 6, "\x53\x55\x8B\x6C\x24\x0C", kDetour, kBytesOk},
    {"D-ANYCLR", 0x60E8F0, 6, "\x33\xC0\x81\xC1\xC5\x29", kDetour, kBytesOk},
    {"D-FREELIST", 0x5B9A70, 6, "\x83\xEC\x08\x53\x55\x57", kDetour, kBytesOk},  // +0x78/+0x1F8 = difficulty list (battle_ids.md 10)
    {"D-SAVEW", 0x610880, 5, "\x51\x56\x57\xE8\x78", kDetour, kSemOpen},  // assumed no stack args
    {"D-SAVER", 0x610830, 5, "\x51\x56\x57\xE8\x48", kDetour, kSemOpen},  // assumed no stack args
};

// Design B of docs/re/story_select.md (a real 7-slot ring), not used. Bytes
// verified; not applied - the ring layout (0x5A4434-0x5A4633) has exactly 5
// widget slots at esi+0x74EC, stride 0xD0, and 5 stack records.
[[maybe_unused]] const Site kDeferredSites[] = {
    {"C-SELREAD1", 0x5A3663, 21, "\x8B\x85\xB8\x00\x00\x00\x8D\x0C\x80\x03\x8C\x85\xBC\x00\x00\x00\x53\x8B\x4C\x8D\x54", kCave, kBytesOk},
    {"C-SELREAD2", 0x5A39B9, 14, "\x8D\x0C\x80\x03\x8C\x85\xBC\x00\x00\x00\x8B\x44\x8D\x54", kCave, kBytesOk},
    // EDX = carousel slot index from the depth-sorted 12-byte stack records ([edi-4]).
    {"C-SELREAD3", 0x5A45D0, 17, "\x8D\x0C\x80\xF3\x0F\x11\x0C\x24\x0F\x5A\xC0\x03\xD1\x8B\x4C\x97\x54", kCave, kSemOpen},
};

// Return addresses for the caves (memory operands for `jmp dword ptr [..]`).
uintptr_t g_back_row2char = 0x4042AD;
uintptr_t g_back_movpre = 0x404556, g_skip_movpre = 0x40457D;
uintptr_t g_back_movmid = 0x404658, g_skip_movmid = 0x40467F;
uintptr_t g_back_movpost = 0x4046D8, g_skip_movpost = 0x4046FF;
uintptr_t g_back_movend = 0x404761;
uintptr_t g_back_selcleared = 0x5A4B77;
uintptr_t g_back_lastch = 0x42C5B8;
uintptr_t g_back_freesel = 0x5BA187, g_skip_freesel = 0x5BA1A0;
uintptr_t g_back_freerec1 = 0x5BA5E0;
uintptr_t g_back_freerec2 = 0x5BB9D5;
uintptr_t g_back_loadtxt = 0x5AB453;
uintptr_t g_back_narrvoice = 0x5AE85F;
uintptr_t g_clear_target = kClearCommit;
uintptr_t g_selrotate_target = 0x5A3DA0;  // FUN_005a3da0: ECX = this, EDI = slot
uintptr_t g_selanim_target = 0x5A3E10;    // FUN_005a3e10: EAX = this
uintptr_t g_event_bgm_target = 0x53DC80;  // FUN_0053dc80: EAX = action record, plain ret
uintptr_t g_bgm_restart = 0x59BAC7;       // C-BGMRESTART: restart the stream
uintptr_t g_bgm_giveup = 0x59BB17;        // C-BGMRESTART: give up (+0x54 = -1)
// The game opens its BGM pack with a relative path (.\bgm\BGMLink.g1l), and keeps the pointer.
const char kBgmPackPath[] = ".\\mods\\bgm\\BGMLink.g1l";
bool g_bgm_port = false;  // the 43-stream pack is in use: ids 40-42 play as themselves
uintptr_t g_slot_icon_target = 0x570E40;  // FUN_00570e40: EAX = char, ECX = widget, EDI = pos, ret 8
uintptr_t g_back_playerrec = 0x52D29C;
uintptr_t g_back_effectid = 0x4BB704;
uintptr_t g_back_wincam = 0x422ED4;  // EAX = camera index
uintptr_t g_back_fl1 = 0x5B9C47, g_back_fl2 = 0x5B9DA7, g_back_fl34 = 0x5B9F2E, g_back_fl5 = 0x5BA0BF,
          g_back_fl6 = 0x5BA0DB, g_back_fl9 = 0x5BB30D, g_back_fl13 = 0x5BC1D6;
uintptr_t g_back_namedcap = 0x428AAC;  // jbe 0x428AFA, flags from `test ebx,ebx`
// C-WINCAM: motion set 0-47 -> camera/wlview.bin camera for the six PS2 movesets (0xFF = stock table).
// Cameras 28-33 are appended by tools/moveset/victory_camera.py (PORT_CAMS there must match).
uint8_t g_wincam_set[0x30] = {
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,  // 0-9
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,  // 10-19
    28,   0xFF, 29,   30,   0xFF, 0xFF, 0xFF, 31,   0xFF, 0xFF,  // 20 Zhang He, 22 Cao Pi, 23 Taishi Ci, 27 Ling Tong
    32,   0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,  // 30 Ma Chao
    33,   0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};             // 40 Yue Ying
uintptr_t g_squad_spawn_target = 0x530180;  // FUN_00530180: stdcall (ctx, squad, bit, ?), ret 0x10
uintptr_t g_action_target = 0x540000;       // FUN_00540000: event action dispatcher
uintptr_t g_motion_get_target = 0x4E1D40;  // FUN_004e1d40: ECX = actor, returns its (or its parent's) +0x15C

void* g_orig_selbuild = nullptr;
void* g_orig_kcount = nullptr;
void* g_orig_anyclr = nullptr;
void* g_orig_freelist = nullptr;
void* g_orig_savew = nullptr;
void* g_orig_saver = nullptr;

// ---------------------------------------------------------------------------
// C helpers called from the thunks (cdecl)
// ---------------------------------------------------------------------------
int __cdecl Row2Char(int row) {
  return (row >= 0 && row < kRows && kRowChar[row] != kCharNone) ? kRowChar[row] : row;
}

// which: 0 pre, 1 mid, 2 post. Returns the movie id or -1.
int __cdecl MovieFor(int which, const uint8_t* flow) {
  const int row = *reinterpret_cast<const int*>(flow + kFlowRow);
  const int ch = *reinterpret_cast<const int*>(flow + kFlowChapter);
  if (row < 0 || row >= kRows || ch < 0 || ch >= kChapters) return -1;
  const uint16_t* t = which == 0 ? g_mov_pre : which == 1 ? g_mov_mid : g_mov_post;
  const uint16_t id = t[row * kChapters + ch];
  // Called once per flow step (not per frame). Diagnostic for the Musou movie report (2026-12-13).
  LOG("ps2: story movie %s row %d chapter %d -> %d", which == 0 ? "pre" : which == 1 ? "mid" : "post", row, ch,
      id == kMovieNone ? -1 : id);
  return id == kMovieNone ? -1 : id;
}

int __cdecl MovieEnd(int row) {
  LOG("ps2: story movie end row %d -> %d", row, (row >= 0 && row < kRows) ? g_mov_end[row] : -1);
  return (row >= 0 && row < kRows) ? g_mov_end[row] : kMovieNone;
}

// Battle music (docs/re/stages.md "Battle music"). A scenario picks its BGM in its own event
// script: action 70 {op, id}, normally in event 0 at battle start, plus mid-battle changes.
// The PS2 has 43 tracks (ELF id list 0x3AE6D6, names 0x378E70); 40-42 are the PS2-only themes
// of three new battlefields. PC BGMLink.g1l holds 0x28 streams and the BGM manager drops any
// request above 0x27 (FUN_0059b8e0, `cmp esi,0x27; ja` at 0x59B8F2), so scenarios 54, 57, 58
// and 59 played no music. Until the PS2 streams are ported, each gets its terrain donor map's
// opening track (ps2maps.cpp kNew, the PC scenarios on that map):
constexpr int kFirstPs2Bgm = 40;
constexpr uint8_t kPs2BgmDonor[] = {
    2,   // 40 Battle of Tong Gate  (scn 54, map 26): donor map 4 Guan Du, scenarios 8/9 open with 2
    6,   // 41 Battle of Ru Xu Kou  (scn 57, map 27): donor map 10 He Fei, scenarios 22-24 open with 6
    14,  // 42 Battle of Jie Ting   (scn 58/59, map 28): donor map 11 Ding Jun (no stage theme),
         //    scenarios 26/27 open with 14 Skirmish
};

// K-EVENTBGM: rewrites a PS2-only id in the action record before FUN_0053dc80 reads it (both
// its branches read [rec+4]: the request at 0x53DCA0 and the deferred store at 0x53DC8E), so
// everything downstream (current id +0xC, the interim-save byte, resume) holds a PC id.
// Runs once per action 70.
void __cdecl EventBgm(uint32_t* rec) {
  const uint32_t id = rec[1];
  const uint32_t k = id - kFirstPs2Bgm;
  if (k >= sizeof(kPs2BgmDonor)) return;
  if (g_bgm_port) {
    static volatile LONG logged[sizeof(kPs2BgmDonor)];
    if (InterlockedCompareExchange(&logged[k], 1, 0) == 0)
      LOG("ps2: event BGM %u plays the PS2 track (mods\\bgm\\BGMLink.g1l)", static_cast<unsigned>(id));
    return;
  }
  rec[1] = kPs2BgmDonor[k];
  LOG("ps2: event BGM %u (PS2-only track) -> PC track %u", static_cast<unsigned>(id), static_cast<unsigned>(rec[1]));
}

int __cdecl SelRowCleared(int row, const uint8_t* save) { return RowClearedByte(row, save); }

int __cdecl CharRowCleared(int ch, const uint8_t* save) {
  const int row = RowOfChar(ch);
  return RowClearedByte(row < 0 ? 0 : row, save);  // no row: vanilla clamp to row 0
}

// Free Mode record for scenario s: live save for 0-44, side save for 51-63.
uint8_t* __cdecl FreeRecordOrNull(int s) {
  if (s >= 0 && s < 45) return ScnRec(LiveSave(), s);
  if (s >= kFirstNewScenario && s < kScenarioCount && ScenarioPlayable(s)) return g_side.scn[s].b;
  return nullptr;
}
uint8_t* __cdecl FreeRecord(int s) {
  uint8_t* r = FreeRecordOrNull(s);
  return r ? r : ScnRec(LiveSave(), 0);  // vanilla clamp
}

// --- scenario file (K-SCNFILE) ------------------------------------------------
struct LinkEntry {
  uint32_t size, offset, zsize, chunk_table, loaded_size;
};
static_assert(sizeof(LinkEntry) == 0x14);
std::mutex g_entry_mutex;
LinkEntry g_saved_entry;
bool g_entry_swapped = false;

uint32_t __cdecl ScnFilePre(uint32_t entry) {
  const int s = static_cast<int>(entry) - static_cast<int>(kScenarioEntryBase);
  if (!g_active || s < kFirstNewScenario || s >= kScenarioCount || g_scn_file[s] < 0) return entry;
  uint32_t off = 0, size = 0;
  if (!VirtualFileRange(g_scn_file[s], &off, &size)) return entry;
  g_entry_mutex.lock();  // released in ScnFilePost; FUN_00402270 reads synchronously
  auto* e = reinterpret_cast<LinkEntry*>(addr::LinkArchive + addr::LinkTableOffset) + kSurrogateEntry;
  g_saved_entry = *e;
  e->size = size;
  e->offset = off;
  e->zsize = 0;
  e->chunk_table = 0;
  g_entry_swapped = true;
  return kSurrogateEntry;
}
void __cdecl ScnFilePost() {
  if (!g_entry_swapped) return;
  *(reinterpret_cast<LinkEntry*>(addr::LinkArchive + addr::LinkTableOffset) + kSurrogateEntry) = g_saved_entry;
  g_entry_swapped = false;
  g_entry_mutex.unlock();
}

// --- post-battle commit (K-CLEAR) --------------------------------------------
struct ClearCtx {
  int s, row, ch, mode;
  uint8_t rec0[kScnRecSize];
  uint8_t row0[4];
} g_clr;

void __cdecl ClearPre() {
  if (!g_active) return;
  uint8_t* save = LiveSave();
  g_clr.s = At<int>(kFlow, kFlowScenario);
  g_clr.row = At<int>(kFlow, kFlowRow);
  g_clr.ch = At<int>(kFlow, kFlowChapter);
  g_clr.mode = At<int>(kFlow, kFlowMode);
  std::memcpy(g_clr.rec0, ScnRec(save, 0), kScnRecSize);
  std::memcpy(g_clr.row0, save + kSaveRows, 4);
  // FUN_0042cb60 clamps s > 0x2C to record 0: let it write the side record.
  if (g_clr.s >= kFirstNewScenario && g_clr.s < kScenarioCount) {
    uint8_t* rec = ScnRec(save, 0);
    std::memcpy(rec, g_side.scn[g_clr.s].b, kScnRecSize);
    // The best time only ever gets shorter, and a new save of the game starts it at 90 minutes (+8, in frames). Ours began with 0.
    if (!At<uint32_t>(reinterpret_cast<uintptr_t>(rec), 8)) At<uint32_t>(reinterpret_cast<uintptr_t>(rec), 8) = 324000;
  }
}

void __cdecl ClearPost() {
  if (!g_active) return;
  uint8_t* save = LiveSave();
  const int s = g_clr.s, row = g_clr.row, ch = g_clr.ch;
  bool restore_avail0 = false;
  if (s >= kFirstNewScenario && s < kScenarioCount) {
    std::memcpy(g_side.scn[s].b, ScnRec(save, 0), kScnRecSize);
    // A Musou chapter that was played is reachable in Free Mode. Vanilla (and the PS2, 0x2B7E80) only marks
    // the played scenario cleared; Free Mode clears add no availability, so a scenario played only through
    // [Debug] freemode_all_ps2 does not stay unlocked once the switch is off (docs/re/unlocks.md).
    if (g_clr.mode == 2) g_side.scn[s].b[0x10] = 1;
    std::memcpy(ScnRec(save, 0), g_clr.rec0, kScnRecSize);
  }
  if (g_clr.mode == 2 && row >= kFirstNewRow && row < kRows) {
    if (ch == kChapters - 1) {
      g_side.rows[row].cleared = 1;
      save[kSaveRows + 1] = g_clr.row0[1];  // vanilla wrote row 0's cleared byte
    } else if (ch >= 0) {
      const int next = g_musou_scn[row * kChapters + ch + 1];
      if (next >= kFirstNewScenario && next < kScenarioCount) {
        g_side.scn[next].b[0x10] = 1;
        restore_avail0 = true;  // vanilla clamp marked record 0 available
      }
    }
  }
  if (restore_avail0) ScnRec(save, 0)[0x10] = g_clr.rec0[0x10];
}

// --- save.dat flow ------------------------------------------------------------
std::wstring SaveFolderPath(const wchar_t* name) {
  // The game's save directory buffer (CSIDL 5 based). Content not verified:
  // accept it only if it looks like an absolute path.
  const char* buf = reinterpret_cast<const char*>(kSavePathBuf);
  std::string dir;
  if (buf[0] && buf[1] == ':') {
    dir.assign(buf, strnlen(buf, MAX_PATH));
    const size_t slash = dir.find_last_of("\\/");
    if (dir.size() > 4 && _stricmp(dir.c_str() + dir.size() - 4, ".dat") == 0 && slash != std::string::npos)
      dir.resize(slash);
    return std::wstring(dir.begin(), dir.end()) + L"\\" + name;
  }
  wchar_t docs[MAX_PATH] = {};
  if (FAILED(SHGetFolderPathW(nullptr, CSIDL_PERSONAL, nullptr, 0, docs))) return L"";
  return std::wstring(docs) + L"\\KOEI\\Dynasty Warriors 6\\Savedata\\" + name;
}

std::wstring SidePath() { return SaveFolderPath(L"save_ps2.dat"); }

bool ReadSide(SideSave& out, bool& present) {
  present = false;
  const std::wstring path = SidePath();
  if (path.empty()) return false;
  HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  if (h == INVALID_HANDLE_VALUE) return false;
  present = true;
  DWORD got = 0;
  const BOOL ok = ReadFile(h, &out, sizeof(out), &got, nullptr);
  CloseHandle(h);
  if (!ok || got != sizeof(out) || std::memcmp(out.magic, "DW6PS2SV", 8) != 0 || out.version != kSideVersion ||
      out.size != sizeof(out) || out.crc != Crc32(&out, offsetof(SideSave, crc))) {
    LOG("ps2: %ls is invalid - ignored", path.c_str());
    return false;
  }
  return true;
}

bool WriteSide(SideSave s) {
  const std::wstring path = SidePath();
  if (path.empty()) return false;
  s.crc = Crc32(&s, offsetof(SideSave, crc));
  const std::wstring tmp = path + L".tmp";
  HANDLE h = CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
  if (h == INVALID_HANDLE_VALUE) return false;
  DWORD put = 0;
  const BOOL ok = WriteFile(h, &s, sizeof(s), &put, nullptr) && put == sizeof(s) && FlushFileBuffers(h);
  CloseHandle(h);
  if (!ok || !MoveFileExW(tmp.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
    LOG("ps2: writing %ls failed (%lu)", path.c_str(), GetLastError());
    return false;
  }
  return true;
}

// PS2 roster: the save-object half (chars + scenario records) goes into any
// save object; the side half into the matching SideSave.
void ApplyRosterToSave(uint8_t* save) {
  for (int r = kFirstNewRow; r < kRows; ++r) {
    const int first = g_musou_scn[r * kChapters];
    if (first < 45) ScnRec(save, first)[0x10] = 1;
  }
}
void ApplyRosterToSide(SideSave& side) {
  for (int r = kFirstNewRow; r < kRows; ++r) {
    side.rows[r].unlocked = 1;
    const int first = g_musou_scn[r * kChapters];
    if (first >= kFirstNewScenario && first < kScenarioCount) side.scn[first].b[0x10] = 1;
  }
  side.roster_applied = 1;
}

// Called by roster.cpp, which owns the new-save hook (FUN_0060e5d0 post).
void __cdecl OnNewSave(uint8_t* save) {
  if (!g_active) return;
  ApplyRosterToSave(save);
  const auto at = reinterpret_cast<uintptr_t>(save);
  SideSave* side = at == kLiveSave ? &g_side : at == kStagingSave ? &g_staging_side : nullptr;
  if (!side) return;
  AcquireSRWLockExclusive(&g_side_lock);
  ResetSide(*side);
  ApplyRosterToSide(*side);
  ReleaseSRWLockExclusive(&g_side_lock);
}

// Called by roster.cpp, which owns the staging -> live copies (K-LOAD1/2),
// after the copy into the live save object.
void OnSaveLoaded(uint8_t* dst) {
  if (!g_active) return;
  AcquireSRWLockExclusive(&g_side_lock);
  g_side = g_staging_side;
  if (!g_side.roster_applied) {  // existing PC save, first run with the DLL
    ApplyRosterToSave(dst);
    ApplyRosterToSide(g_side);
    LOG("ps2: PS2 rows and first chapters applied to the loaded save");
  }
  ReleaseSRWLockExclusive(&g_side_lock);
}

void* __cdecl LiveToSave(void* dst, const void* src, size_t n) {  // K-STORE1-5
  const bool live = reinterpret_cast<uintptr_t>(src) == kLiveSave;
  if (live) Slot42BeforeStore(LiveSave());
  void* r = CrtMemcpy(dst, src, n);
  if (live) Slot42AfterStore(static_cast<uint8_t*>(dst));
  if (!g_active || !live) return r;
  AcquireSRWLockExclusive(&g_side_lock);
  g_staging_side = g_side;
  ReleaseSRWLockExclusive(&g_side_lock);
  // TODO(optional, off): scrub row ids >= 18 / scenario ids >= 51 out of the
  // staging copy (+0x108 records' +0x74, +0x3390) so save.dat stays loadable
  // without the DLL. Field meanings unconfirmed.
  return r;
}

void __cdecl OnSaveWritten(int result) {  // worker thread, after FUN_00610880
  if (result != 0) return;
  if (g_officer_sites) Slot42OnSaveWritten(reinterpret_cast<const uint8_t*>(kStagingSave));  // no save_ps2.dat
  if (!g_active) return;
  AcquireSRWLockShared(&g_side_lock);
  const SideSave copy = g_staging_side;
  ReleaseSRWLockShared(&g_side_lock);
  WriteSide(copy);
  Slot42OnSaveWritten(reinterpret_cast<const uint8_t*>(kStagingSave));
}

void __cdecl OnSaveRead(int result) {  // worker thread, after FUN_00610830
  if (result != 0) return;
  if (g_officer_sites) Slot42OnSaveRead(reinterpret_cast<uint8_t*>(kStagingSave));
  if (!g_active) return;
  SideSave s;
  bool present = false;
  const bool ok = ReadSide(s, present);
  if (!ok) {
    ResetSide(s);  // roster_applied = 0: the roster is applied at the next load
    LOG("ps2: no usable side save (%s) - starting empty", present ? "invalid" : "missing");
  }
  AcquireSRWLockExclusive(&g_side_lock);
  g_staging_side = s;
  ReleaseSRWLockExclusive(&g_side_lock);
  Slot42OnSaveRead(reinterpret_cast<uint8_t*>(kStagingSave));
}

// --- select screen (D-SELBUILD post, K-SELPREV/NEXT/TICK) --------------------
// Keeps the vanilla [4][5] row array at +0x54 and the 5-slot ring. Each new row
// joins its kingdom's column. A column with m <= 5 stories is written as is; a
// column with m = 6..7 shows 5 of them and rewrites the slot passing the back
// of the ring on every step (sel_wheel.h, docs/re/story_select.md design A).
wheel::Wheel g_wheel[4];
const uint8_t* g_sel = nullptr;  // screen the wheels belong to
struct {
  bool on;
  int col, slot, row;
} g_sel_pend = {};

// Rows shown on the ring. [Content] ps2_select_all=1 (debug) also shows rows
// whose scenarios are not all installed: do not confirm those.
bool RowSelectable(int r) { return RowPlayable(r) || (config::Get().ps2_select_all != 0 && kRowChar[r] != kCharNone); }

void SelCommitPending(uint8_t* self) {
  if (!g_sel_pend.on) return;
  reinterpret_cast<int(*)[5]>(self + 0x54)[g_sel_pend.col][g_sel_pend.slot] = g_sel_pend.row;
  g_sel_pend.on = false;
}

void __cdecl SelBuildPost(uint8_t* self) {
  if (!g_active) return;
  g_sel = nullptr;
  g_sel_pend.on = false;
  for (wheel::Wheel& w : g_wheel) w = {};
  const uint8_t* save = LiveSave();
  int& cols = *reinterpret_cast<int*>(self + 0x2C);
  int* counts = reinterpret_cast<int*>(self + 0x30);
  int* kingdom = reinterpret_cast<int*>(self + 0x44);
  auto rows = reinterpret_cast<int(*)[5]>(self + 0x54);
  int* sel = reinterpret_cast<int*>(self + 0xBC);
  auto column_for = [&](int k) {
    for (int c = 0; c < cols; ++c)
      if (kingdom[c] == k) return c;
    if (cols >= 4) return -1;
    kingdom[cols] = k;
    counts[cols] = 0;
    return cols++;
  };
  // Vanilla rows first, in the order the vanilla build left them.
  for (int c = 0; c < cols && c < 4; ++c) {
    g_wheel[c].m = counts[c] < 0 ? 0 : (counts[c] > 5 ? 5 : counts[c]);
    for (int i = 0; i < g_wheel[c].m; ++i) g_wheel[c].list[i] = rows[c][i];
  }
  bool any_cleared = false;
  for (int r = kFirstNewRow; r < kRows; ++r) {
    if (!RowUnlocked(r, save) || !RowSelectable(r)) continue;
    any_cleared |= g_side.rows[r].cleared != 0;
    int c = column_for(KingdomOfChar(kRowChar[r]));
    if (c < 0 || g_wheel[c].m >= wheel::kMaxList) c = column_for(3);
    if (c < 0 || g_wheel[c].m >= wheel::kMaxList) {
      LOG("ps2: no select slot for row %d", r);
      continue;
    }
    g_wheel[c].list[g_wheel[c].m++] = r;
  }
  const int last = **reinterpret_cast<int**>(self + 0xC);
  for (int c = 0; c < cols; ++c) {
    wheel::Wheel& w = g_wheel[c];
    const int at = wheel::IndexOf(w, last);
    if (!wheel::Windowed(w)) {
      for (int i = 0; i < w.m; ++i) rows[c][i] = w.list[i];
      counts[c] = w.m;
      if (at >= 0 && last >= kFirstNewRow) {  // vanilla rows: the vanilla build placed them
        *reinterpret_cast<int*>(self + 0xB8) = c;
        sel[c] = at;
      }
      continue;
    }
    counts[c] = wheel::kSlots;
    w.s = wheel::Mod(sel[c], wheel::kSlots);
    if (at >= 0) {
      w.p = at;
      *reinterpret_cast<int*>(self + 0xB8) = c;
    } else {
      const int front = wheel::IndexOf(w, rows[c][w.s]);
      w.p = front < 0 ? 0 : front;
    }
    wheel::Fill(w, rows[c]);
    LOG("ps2: select column %d (kingdom %d): %d stories, front row %d in slot %d", c, kingdom[c], w.m,
        w.list[w.p], w.s);
    g_sel = self;
  }
  // Tab 3 needs a cleared row; vanilla only scans rows 0-16 inline (0x5A34B0).
  int& ntabs = *reinterpret_cast<int*>(self + 0x40);
  int* tabs = reinterpret_cast<int*>(self + 0xA4);
  bool has3 = false;
  for (int i = 0; i < ntabs; ++i) has3 |= tabs[i] == 3;
  if (any_cleared && !has3 && ntabs < 5) {
    int i = ntabs;
    while (i > 0 && tabs[i - 1] > 3) { tabs[i] = tabs[i - 1]; --i; }
    tabs[i] = 3;
    ++ntabs;
  }
}

// K-SELPREV / K-SELNEXT, before FUN_005a3da0 starts the 14-frame rotation.
// Vanilla has already stored new_slot in +0xBC[col].
void __cdecl SelStep(uint8_t* self, int new_slot, int next) {
  if (!g_active || self != g_sel) return;
  const int col = *reinterpret_cast<int*>(self + 0xB8);
  if (col < 0 || col >= 4 || !wheel::Windowed(g_wheel[col])) return;
  SelCommitPending(self);
  wheel::Wheel& w = g_wheel[col];
  int* rows = reinterpret_cast<int(*)[5]>(self + 0x54)[col];
  const wheel::Pending pend = wheel::Step(w, rows, new_slot, next ? 1 : -1);
  if (pend.on) g_sel_pend = {true, col, pend.slot, pend.row};
  LOG("ps2: select %s: front row %d (slot %d), back slot %d <- row %d%s", next ? "next" : "prev", w.list[w.p],
      w.s, pend.slot, pend.row, pend.on ? "" : " (resync)");
}

// K-SELTICK, after FUN_005a3e10 laid out this frame. The pending row is written
// once the rotation reaches frame 6, so the frame-7 layout (slot at 180 deg,
// smallest, behind the two front portraits) is the first to show it.
void __cdecl SelTick(uint8_t* self) {
  if (!g_active || self != g_sel || !g_sel_pend.on) return;
  const int state = *reinterpret_cast<const int*>(self + 0x7924);
  const int frame = *reinterpret_cast<const int*>(self + 0x7928);
  if (state != 10 || frame >= 6) SelCommitPending(self);
}

int __cdecl KCountExtra(int k, int base) {  // D-KCOUNT post
  if (!g_active) return base;
  for (int r = kFirstNewRow; r < kRows; ++r)
    if (g_side.rows[r].cleared && KingdomOfChar(kRowChar[r]) == k) ++base;
  return base;
}

int __cdecl AnySideRowCleared() {  // D-ANYCLR post
  if (!g_active) return 0;
  for (int r = kFirstNewRow; r < kRows; ++r)
    if (g_side.rows[r].cleared) return 1;
  return 0;
}

// --- Free Mode list (D-FREELIST post) -------------------------------------------
// The vanilla builder FUN_005b9a70 fills +0x28 battle count, +0x2C[19] scenario counts, +0x7C[19]
// battle ids and +0xC8[19][4] scenario ids (packed: they cannot grow), +0x20C/+0x210 current battle/
// scenario index, +0xC -> last scenario. Its 14 readers are redirected to DLL arrays of 32 columns
// (C-FL*/R-FL*, B-FREENONE; docs/re/battle_ids.md section 10), the PS2 layout with a larger size: the
// PS2 holds 24 columns (OVL_00 0x74AA70) and the list scrolls (10 visible rows on PC). The post-hook
// copies the vanilla columns, adds the PS2 scenarios and orders the columns the PS2 way (its scenario
// table OVL_00 0x76C180, historical order). +0x78/+0x1F8/+0x214 are the difficulty list: untouched.
// Test switch [Debug] freemode_all_ps2=1: every playable PS2 scenario is listed, unlocked or not. It changes
// the list only: clearing such a scenario in Free Mode unlocks nothing (ClearPost; docs/re/unlocks.md).
constexpr int kFreeCap = 32;
int g_fl_counts[kFreeCap];
int g_fl_battles[kFreeCap];
int g_fl_scns[kFreeCap * 4];
const void* g_fl_owner = nullptr;
bool g_free_all = false;

// PS2 Free Mode scenario order (OVL_00 0x76C180), PS2 ids 50-62 shown as PC 51-63.
constexpr uint8_t kFreeOrder[] = {0,  1,  2,  3,  4,  63, 5,  6,  7,  51, 8,  52, 9,  53, 60, 10, 11, 12, 13, 14,
                                  15, 16, 17, 54, 18, 55, 19, 20, 56, 21, 22, 23, 24, 25, 57, 26, 27, 28, 29, 30,
                                  31, 32, 33, 34, 35, 36, 37, 38, 61, 39, 40, 58, 59, 41, 42, 43, 62, 44};

bool g_fl_ready = false;  // the C-FL/R-FL sites are written: the readers use g_fl_*

void __cdecl FreeListPost(uint8_t* self) {
  if (!g_fl_ready) return;
  int& nb = *reinterpret_cast<int*>(self + 0x28);
  const int* counts = reinterpret_cast<const int*>(self + 0x2C);
  const int* battles = reinterpret_cast<const int*>(self + 0x7C);
  auto scns = reinterpret_cast<const int(*)[4]>(self + 0xC8);
  int& cur = *reinterpret_cast<int*>(self + 0x20C);
  int& cur_scn = *reinterpret_cast<int*>(self + 0x210);
  const int last = **reinterpret_cast<int**>(self + 0xC);
  g_fl_owner = self;

  // Every listed scenario and its battle: the vanilla columns first (their battle ids are the
  // builder's own), then the PS2 scenarios.
  int battle_of[kScenarioCount];
  bool listed[kScenarioCount] = {};
  const int vanilla_nb = nb < 0 ? 0 : (nb > 19 ? 19 : nb);
  for (int j = 0; j < vanilla_nb; ++j)
    for (int k = 0; k < counts[j] && k < 4; ++k) {
      const int s = scns[j][k];
      if (s < 0 || s >= kScenarioCount) continue;
      listed[s] = true;
      battle_of[s] = battles[j];
    }
  if (g_active)
    for (int s = kFirstNewScenario; s < kScenarioCount; ++s)
      if (ScenarioPlayable(s) && (g_free_all || g_side.scn[s].b[0x10])) {
        listed[s] = true;
        battle_of[s] = g_scn_battle[s];
      }

  // Rebuild in the PS2 order (scenarios missing from the table go last, in id order).
  for (int j = 0; j < kFreeCap; ++j) {  // the vanilla pads
    g_fl_counts[j] = 0;
    g_fl_battles[j] = 0x18;
    for (int k = 0; k < 4; ++k) g_fl_scns[j * 4 + k] = 0x32;
  }
  int n = 0;
  int cur_col = 0, cur_k = 0;
  auto add = [&](int s) {
    if (!listed[s]) return;
    listed[s] = false;
    const int b = battle_of[s];
    int j = 0;
    while (j < n && g_fl_battles[j] != b) ++j;
    if (j == n) {
      if (n >= kFreeCap) {
        LOG("ps2: Free Mode holds %d battles - scenario %d (battle %d) not listed", kFreeCap, s, b);
        return;
      }
      g_fl_battles[n++] = b;
    }
    if (g_fl_counts[j] >= 4) {
      LOG("ps2: Free Mode battle %d full, scenario %d not listed", b, s);
      return;
    }
    g_fl_scns[j * 4 + g_fl_counts[j]] = s;
    if (s == last) cur_col = j, cur_k = g_fl_counts[j];
    ++g_fl_counts[j];
  };
  for (uint8_t s : kFreeOrder) add(s);
  for (int s = 0; s < kScenarioCount; ++s) add(s);
  nb = n;
  cur = cur_col;
  cur_scn = cur_k;
  static int logged_n = -1;
  if (n != logged_n) {
    logged_n = n;
    LOG("ps2: Free Mode lists %d battles (vanilla %d)", n, vanilla_nb);
  }
}

// ---------------------------------------------------------------------------
// Thunks
// ---------------------------------------------------------------------------
// xmm registers: the caves save general registers only. The game may keep
// live xmm values across a mid-function cave, so this file is compiled with
// /arch:IA32 (src/CMakeLists.txt): no SSE in its code. The helpers called
// from mid-function caves (Row2Char, MovieFor, MovieEnd, SelRowCleared,
// CharRowCleared, FreeRecord[OrNull]) are table lookups with no CRT calls.
// Hooks at function boundaries (detours, replaced calls) are safe anyway:
// xmm registers are caller-saved across calls.
// C-ROW2CHAR 0x4042A7: was `mov [esi+0x69C],edi` (char := row). EDI stays the row.
__declspec(naked) void Cave_Row2Char() {
  __asm {
    pushad
    push edi
    call Row2Char
    add esp, 4
    mov [esi + 0x69C], eax
    popad
    jmp dword ptr [g_back_row2char]
  }
}

// C-MOVPRE/MID/POST: EDI = flow. ECX/EDX keep their vanilla values. On none
// EAX = 0xC1 (the vanilla value) and the jge target is taken.
__declspec(naked) void Cave_MovPre() {
  __asm {
    push ecx
    push edx
    push edi
    push 0
    call MovieFor
    add esp, 8
    pop edx
    pop ecx
    cmp eax, -1
    je none
    jmp dword ptr [g_back_movpre]
  none:
    mov eax, 0xC1
    jmp dword ptr [g_skip_movpre]
  }
}

__declspec(naked) void Cave_MovMid() {
  __asm {
    push ecx
    push edx
    push edi
    push 1
    call MovieFor
    add esp, 8
    pop edx
    pop ecx
    cmp eax, -1
    je none
    jmp dword ptr [g_back_movmid]
  none:
    mov eax, 0xC1
    jmp dword ptr [g_skip_movmid]
  }
}

__declspec(naked) void Cave_MovPost() {
  __asm {
    push ecx
    push edx
    push edi
    push 2
    call MovieFor
    add esp, 8
    pop edx
    pop ecx
    cmp eax, -1
    je none
    jmp dword ptr [g_back_movpost]
  none:
    mov eax, 0xC1
    jmp dword ptr [g_skip_movpost]
  }
}

// C-MOVEND 0x40475A: EAX = row; out ECX = ending id.
__declspec(naked) void Cave_MovEnd() {
  __asm {
    push eax
    push edx
    push eax
    call MovieEnd
    add esp, 4
    mov ecx, eax
    pop edx
    pop eax
    jmp dword ptr [g_back_movend]
  }
}

// C-SELCLEARED 0x5A4B68: ECX = row, EAX = save, EDX = 0. Out: ZF = not cleared.
__declspec(naked) void Cave_SelCleared() {
  __asm {
    push eax
    push edx
    mov edx, ecx
    cmp edx, 0x11
    jl keep
    xor edx, edx
  keep:
    push edx  // vanilla exit ECX (row clamped to 0 when >= 17)
    push eax
    push ecx
    call SelRowCleared
    add esp, 8
    test al, al
    pop ecx  // pops keep the flags
    pop edx
    pop eax
    jmp dword ptr [g_back_selcleared]
  }
}

// C-LASTCH 0x42C5A5: EBP = char, EAX = kingdom, EDI = save. Out: EBX = kingdom,
// ZF = not cleared (jne 0x42C7EE follows).
__declspec(naked) void Cave_LastCh() {
  __asm {
    mov ebx, eax
    push ecx
    push edx
    mov eax, ebp
    cmp eax, 0x11
    jl keep
    xor eax, eax
  keep:
    push eax  // vanilla exit EAX (char clamped to 0 when >= 17)
    push edi
    push ebp
    call CharRowCleared
    add esp, 8
    test al, al
    pop eax  // pops keep the flags
    pop edx
    pop ecx
    jmp dword ptr [g_back_lastch]
  }
}

// C-FREESEL 0x5BA160: ESI = scenario, EDI = this, EBX = 0.
__declspec(naked) void Cave_FreeSel() {
  __asm {
    mov [edi + 0xB084], esi
    push esi
    call FreeRecordOrNull
    add esp, 4
    test eax, eax
    jz skip
    cmp byte ptr [eax + 0x0C], 0
    jmp dword ptr [g_back_freesel]
  skip:
    jmp dword ptr [g_skip_freesel]
  }
}

// C-FREEREC1 0x5BA5D3: ESI = scenario, EAX = save. Out: ECX = 0, EAX = R - 0x2640.
__declspec(naked) void Cave_FreeRec1() {
  __asm {
    push edx
    push esi
    call FreeRecord
    add esp, 4
    pop edx
    sub eax, 0x2640
    xor ecx, ecx
    jmp dword ptr [g_back_freerec1]
  }
}

// C-FREEREC2 0x5BB9C8: ESI = this. EDX is dead (written at 0x5BB9E9 first).
__declspec(naked) void Cave_FreeRec2() {
  __asm {
    push dword ptr [esi + 0xB084]
    call FreeRecord
    add esp, 4
    sub eax, 0x2640
    xor ecx, ecx
    jmp dword ptr [g_back_freerec2]
  }
}

// C-LOADTXT 0x5AB44E: EDI -> scenario id, ECX = loading_e.mes. 51-63 -> 92-104
// (entries 50-91 are the character bios, 0x5AB57E `add eax,0x32`).
__declspec(naked) void Cave_LoadTxt() {
  __asm {
    mov eax, [edi]
    cmp eax, 51
    jl done
    cmp eax, 63
    jg done
    add eax, 92 - 51
  done:
    cmp eax, [ecx + 0x28]
    jmp dword ptr [g_back_loadtxt]
  }
}

// C-NARRVOICE 0x5AE859: ESI = narration index (row*12 + chapter*2 + page).
// Vanilla EBX = 3812 + index. Rows 18-23 (index 216-287) are PS2 rows 17-22, whose narration the PS2 plays
// as LINKVOI 4325 + PS2 index (base in OVL_00 0x76BF9C): clips 4529-4600, which the extended voice bank
// holds at 4869-4940 (docs/re/voices.md 7), so EBX = index + 0x122D. Without the extended bank the stock
// bound (0xFAF) rejects those ids and the pages stay silent. Row 17 (204-215, the empty pad) gets 4016:
// "no voice" with the stock bank, the silent clip with the extended one.
__declspec(naked) void Cave_NarrVoice() {
  __asm {
    cmp esi, 17 * 12
    jb van
    cmp esi, 18 * 12
    jb silent                          // row 17: empty pad row
    lea ebx, [esi + 0x122D]            // rows 18-23 (PS2 rows 17-22): PS2 clips 4529-4600 = PC voice 4869-4940
    jmp dword ptr [g_back_narrvoice]
  van:
    lea ebx, [esi + 0xEE4]
    jmp dword ptr [g_back_narrvoice]
  silent:
    mov ebx, 0xFB0
    jmp dword ptr [g_back_narrvoice]
  }
}

// K-SCNFILE 0x429D4A: replaces `call FUN_00520e20` (ESI = out, [esp+4] = entry, ret 4).
__declspec(naked) void Thunk_LoadScenario() {
  __asm {
    push dword ptr [esp + 4]
    call ScnFilePre
    add esp, 4
    push eax
    mov eax, kLoadEntry
    call eax
    push eax
    call ScnFilePost
    push dword ptr [esi]  // the file in memory, null if the read failed
    call Slot42FixScenario
    add esp, 4
    pop eax
    ret 4
  }
}

// K-HUDNAME 0x432065: replaces `call FUN_0042FB90` (EAX = character; returns its unittype name id) in the
// officer cases of FUN_00431FC0, the HUD target name and gauge (EBP = target descriptor). The PS2-only
// officers 326-330 keep their PC placeholder unittype records (name id 0 = "Xiahou Dun"; the PS2 records
// spawned them invisible); their name id equals their unittype id, read from the character (+0x30).
// Diagnostic (Han Sui's generals still showed "Xiahou Dun"): log each distinct (case, slot, slot name id,
// unittype name id, result) seen here, at most 30 lines, to learn whether this path draws their name at all.
void __cdecl NoteHudName(uint32_t kind, uint32_t slot, uint32_t slot_name, uint32_t unit_name, uint32_t result) {
  static uint32_t seen[30][3];
  static int n = 0;
  if (n >= 30) return;
  const uint32_t key[3] = {kind << 16 | (slot & 0xFFFF), slot_name, unit_name};
  for (int i = 0; i < n; ++i)
    if (seen[i][0] == key[0] && seen[i][1] == key[1] && seen[i][2] == key[2]) return;
  std::memcpy(seen[n++], key, sizeof(key));
  LOG("ps2: HUD name case %u slot %u: unittype %u, its name id %u -> %u", kind, slot, slot_name, unit_name,
      result);
}

__declspec(naked) void Thunk_HudName() {
  __asm {
    push ebx
    mov ebx, eax                       // character (+0x30 = unittype id)
    mov ecx, 0x42FB90
    call ecx                           // eax = unittype name id
    push edx
    mov edx, eax
    mov ecx, dword ptr [ebx + 0x30]    // unittype id: 326-330 are the placeholders whose name id is their id
    cmp ecx, 326
    jb keep
    cmp ecx, 330
    ja keep
    mov eax, ecx
  keep:
    pushad
    push eax                           // result
    push edx                           // unittype name id
    push ecx                           // unittype id
    push dword ptr [ebp + 4]
    push dword ptr [ebp]
    call NoteHudName
    add esp, 20
    popad
    pop edx
    pop ebx
    ret
  }
}

// K-HUDID1 0x5621A0 / K-HUDID2 0x556F2D: replace `call FUN_00423E90` (ESI = unittype id; returns its 72-byte
// record, of which both sites read only dword 0, the name id) where the overhead name and the target gauge's
// unit line pick their image from ui/name_e.lzp (docs/re/officer_names.md). The PS2-only officers' unittype
// records 326-330 are the PC placeholders (name id 0 = "Xiahou Dun"), so for those ids return a stand-in
// whose dword 0 is the id itself: name image cells 326-330, painted by tools/ui/officer_names.py into
// mods\ui\name_e.lzp. Stock battles never use unittypes 326-330. ESI is kept; EAX and flags are dead after.
const uint32_t g_self_name[5] = {326, 327, 328, 329, 330};

__declspec(naked) void Thunk_HudId() {
  __asm {
    mov eax, 0x423E90
    call eax
    cmp esi, 326
    jb done
    cmp esi, 330
    ja done
    lea eax, [esi * 4 + g_self_name - 326 * 4]
  done:
    ret
  }
}

// K-GENBIND 0x4FDB35: replaces the last call of the actor bind FUN_004fd8b0, `call FUN_004fe510` (one stack
// argument, the actor; ESI = actor, EBP = the character's unittype id). Log only, for Han Sui's generals
// (unittypes 326-330): which model, colour and motion set the actor was bound to and whether each was in the
// battle's resource manager. On 2026-12-18 the PS2 unittype records (models 43/44) spawned them invisible but
// killable and the cause was not found statically (docs/re/officer_names.md 9); an actor whose model or
// texture lookup fails here is drawn without a body. At most 4 lines per officer.
//   actor +0x04 model resource (FUN_004fdbb0), +0x0A model id, +0x0B texture id, +0x0C motion set,
//   +0x0D colour 0-5 (texture _A.._F), +0x15C motion data (FUN_004fdc20)
//   manager = [[0x75C4BC] or [0x75C4D0] + 4]: models {count +4, used +8, entries +0xC}, textures {+0x18, +0x1C,
//   +0x20}; an entry is {resource, id, flags}
void __cdecl NoteGeneralBind(uint32_t unit, const uint8_t* actor) {
  static int lines[5];
  if (unit < 326 || unit > 330 || !actor || lines[unit - 326] >= 4) return;
  ++lines[unit - 326];
  static const char* const kNames[5] = {"Hou Xuan", "Cheng Yi", "Cheng Yin", "Yang Qiu", "Liang Xing"};
  const uint32_t model = actor[0x0A], tex = actor[0x0B], motion = actor[0x0C], colour = actor[0x0D];
  const bool has_model = *reinterpret_cast<const uint32_t*>(actor + 0x04) != 0;
  const bool has_motion = *reinterpret_cast<const uint32_t*>(actor + 0x15C) != 0;
  uintptr_t scene = *reinterpret_cast<const uintptr_t*>(0x75C4BC);
  if (!scene) scene = *reinterpret_cast<const uintptr_t*>(0x75C4D0);
  const uintptr_t mgr = scene ? *reinterpret_cast<const uintptr_t*>(scene + 4) : 0;
  int has_tex = -1, models = -1, textures = -1;
  if (mgr) {
    models = *reinterpret_cast<const int*>(mgr + 0x08);
    textures = *reinterpret_cast<const int*>(mgr + 0x1C);
    const int cap = *reinterpret_cast<const int*>(mgr + 0x18);
    const uint32_t* e = *reinterpret_cast<const uint32_t* const*>(mgr + 0x20);
    has_tex = 0;
    for (int i = 0; e && i < cap && i < 0x6C; ++i)
      if (e[i * 3 + 1] == tex && e[i * 3] != 0) has_tex = 1;
  }
  LOG("ps2: general bind: unit %u (%s) model %u (%s), colour %c = texture %u (%s), motion set %u (%s); "
      "manager holds %d models, %d textures",
      unit, kNames[unit - 326], model, has_model ? "loaded" : "MISSING", static_cast<int>(colour < 6 ? 'A' + colour : '?'), tex,
      has_tex < 0 ? "no manager" : has_tex ? "loaded" : "MISSING", motion, has_motion ? "loaded" : "MISSING",
      models, textures);
}

__declspec(naked) void Thunk_GeneralBind() {
  __asm {
    cmp ebp, 326
    jb go
    cmp ebp, 330
    ja go
    pushad
    push esi                           // actor
    push ebp                           // unittype id
    call NoteGeneralBind
    add esp, 8
    popad
  go:
    push 0x4FE510                      // FUN_004fe510 returns to the bind, its argument is still on the stack
    ret
  }
}

// K-CLEAR 0x609E9A: replaces `call FUN_0042cb60` (EAX = results, 2 args, ret 8).
__declspec(naked) void Thunk_ClearCommit() {
  __asm {
    pushad
    call ClearPre
    popad
    push dword ptr [esp + 8]
    push dword ptr [esp + 8]
    call dword ptr [g_clear_target]
    pushad
    call ClearPost
    popad
    ret 8
  }
}

// Detour bodies. Each calls the trampoline with the registers it received.
__declspec(naked) void Hook_SelBuild() {  // ESI = this, plain ret
  __asm {
    call dword ptr [g_orig_selbuild]
    pushad
    push esi
    call SelBuildPost
    add esp, 4
    popad
    ret
  }
}

// K-SELPREV / K-SELNEXT: replace `call 0x5A3DA0` (ECX = this, EDI = slot).
__declspec(naked) void Thunk_SelPrev() {
  __asm {
    pushad
    push 0
    push edi
    push ecx
    call SelStep
    add esp, 12
    popad
    jmp dword ptr [g_selrotate_target]
  }
}

__declspec(naked) void Thunk_SelNext() {
  __asm {
    pushad
    push 1
    push edi
    push ecx
    call SelStep
    add esp, 12
    popad
    jmp dword ptr [g_selrotate_target]
  }
}

// K-SELTICK: replaces `call 0x5A3E10` (EAX = ESI = this; caller keeps ESI).
__declspec(naked) void Thunk_SelTick() {
  __asm {
    call dword ptr [g_selanim_target]
    pushad
    push esi
    call SelTick
    add esp, 4
    popad
    ret
  }
}

void __cdecl EffectIdMissing(uint32_t id, uint32_t caller) {
  static volatile LONG logged[64] = {};
  if (id < 64 && InterlockedCompareExchange(&logged[id], 1, 0) != 0) return;
  LOG("ps2: effect id 0x%X is not in this battle's effect table (caller %08X) - skipped (C-EFFECTID)", id, caller);
}

// C-EFFECTID 0x4BB6FC: EBX = "effect id" = Opl2 sec4 part TYPE looked up in COpl+0x20 (types 12-16 siege weapons,
// 17-19 bullets 247/246/1+245; docs/re/ps2_maps.md section 12), ESI = the slot taken, [esi+0x38] = part index or
// 0x7FFFFFFF. A miss means the map's Opl2 lacks the origin template models; kept as a safety net.
__declspec(naked) void Cave_EffectId() {
  __asm {
    cmp dword ptr [esi + 0x38], 0x7FFFFFFF
    je missing
    mov ecx, dword ptr [esp + 0x18]
    movq xmm0, qword ptr [ecx]
    jmp dword ptr [g_back_effectid]
  missing:
    mov byte ptr [esi + 0x34], 0
    mov byte ptr [esi + 0x35], 0
    pushad
    push dword ptr [esp + 0x30]  // return address of FUN_004bb680 (4 saved regs + pushad above it)
    push ebx
    call EffectIdMissing
    add esp, 8
    popad
    xor al, al
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret 0xC
  }
}

void __cdecl PlayerRecMissing(int slot, int unit) {
  static LONG logged = 0;
  if (InterlockedCompareExchange(&logged, 1, 0) == 0)
    LOG("ps2: player slot %d has no officer record (unit %d) - skipped FUN_0052d290 (C-PLAYERREC)", slot, unit);
}

// C-PLAYERREC 0x52D290: replays `mov ecx,[0x75C434]; imul eax,eax,0xF8` unless the slot's officer
// record is null, in which case it returns like the function (ret 4) without touching its output.
__declspec(naked) void Cave_PlayerRec() {
  __asm {
    mov ecx, dword ptr ds:[0x75C434]
    push edx
    imul edx, eax, 0xF8
    cmp dword ptr [edx + ecx + 0x88], 0
    pop edx
    je missing
    imul eax, eax, 0xF8
    jmp dword ptr [g_back_playerrec]
  missing:
    pushad
    push esi  // the caller's unit id (FUN_0052f280 keeps it in ESI)
    push eax
    call PlayerRecMissing
    add esp, 8
    popad
    ret 4
  }
}

void __cdecl WinCamNote(int set, int cam, uint32_t count) {
  static volatile LONG logged[0x80][2] = {};
  const int used = count >= static_cast<uint32_t>(2 * cam + 2) ? 1 : 0;
  if (set < 0 || set >= 0x80 || InterlockedCompareExchange(&logged[set][used], 1, 0) != 0) return;
  if (used)
    LOG("ps2: victory camera for motion set %d = wlview camera %d (C-WINCAM)", set, cam);
  else
    LOG("ps2: camera/wlview.bin has %u entries, no camera %d - motion set %d keeps its stock camera (C-WINCAM)",
        count, cam, set);
}

// The cameras 28-33 follow the poses of the PS2. With a moveset set he has another pose, which ends where that of the game's own
// file ends, so the game's own camera fits.
void OwnCameraWithSet() {
  for (int set = 0; set < kStockOfficers; ++set)
    if (g_wincam_set[set] != 0xFF && ActiveMoveset(set)) {
      g_wincam_set[set] = 0xFF;
      LOG("ps2: motion set %d has a moveset set, so the game's own victory camera (C-WINCAM)", set);
    }
}

struct WinCamGuests {
  uint8_t stand_in[kGuests];
  constexpr WinCamGuests() : stand_in{} {
    for (int g = 0; g < kGuests; ++g) stand_in[g] = static_cast<uint8_t>(StockMotionSetOf(kGuestTable[g].stand_in));
  }
};
constexpr WinCamGuests g_wincam_guests;
// Meng Huo has a camera of his own in Empires; tools/ps3/menghuo_kit.py (CAMERA) appends it behind the six PS2 ones.
struct WinCamOwn {
  uint8_t cam[kGuests];
  constexpr WinCamOwn() : cam{} {
    for (int g = 0; g < kGuests; ++g) cam[g] = kGuestTable[g].stand_in == 17 ? 34 : 0xFF;
  }
};
constexpr WinCamOwn g_wincam_own;
enum { kGuestMotion = kFirstMotionSet, kAfterGuests = kFirstMotionSet + kGuests };  // the assembler needs enumerators

// C-WINCAM 0x422EC7: EAX = motion set, flags from `cmp eax,0x30` (redone here). [esp+0xD0] = the view
// manager (FUN_00422cf0's first stack arg after its 3 pushes and sub esp,0xC0). Takes the PS2 camera only
// when the loaded wlview.bin holds both of its entries, so a stock wlview.bin keeps the stock cameras.
__declspec(naked) void Cave_WinCam() {
  __asm {
    cmp eax, kGuestMotion  // the added officers (slot42_guests.h): the camera of the stand-in, who has their build
    jb stock_set
    cmp eax, kAfterGuests
    jae stock_set
    movzx ecx, byte ptr g_wincam_own[eax - kGuestMotion]
    movzx eax, byte ptr g_wincam_guests[eax - kGuestMotion]
    cmp ecx, 0xFF
    je stock_set
    mov edx, dword ptr [esp + 0xD0]
    mov edx, dword ptr [edx + 0x2D0]  // camera/wlview.bin
    test edx, edx
    je stock_set
    lea esi, [ecx * 2 + 2]
    cmp dword ptr [edx], esi
    jb stock_set
    mov eax, ecx
    jmp dword ptr [g_back_wincam]
  stock_set:
    cmp eax, 0x30
    jge zero
    movzx ecx, byte ptr g_wincam_set[eax]
    mov eax, dword ptr [esp + eax * 4 + 0xC]  // stock table entry
    cmp ecx, 0xFF
    je stock
    mov edx, dword ptr [esp + 0xD0]
    mov edx, dword ptr [edx + 0x2D0]  // camera/wlview.bin
    test edx, edx
    je stock
    pushad
    push dword ptr [edx]  // entry count
    push ecx
    movzx eax, byte ptr [ebx + 0xC]  // EBX = player actor (0x422D2B), +0x0C = motion set
    push eax
    call WinCamNote
    add esp, 12
    popad
    lea esi, [ecx * 2 + 2]
    cmp dword ptr [edx], esi
    jb stock
    mov eax, ecx
    jmp dword ptr [g_back_wincam]
  stock:
    cmp eax, 0x1B
    jbe done
  zero:
    xor eax, eax
  done:
    jmp dword ptr [g_back_wincam]
  }
}

// The motion bank FUN_004fdc20 searches: holder = [0x75C4BC] ? : [0x75C4D0]; bank = [holder+4] + 0x28;
// [bank+8] != 0 when built, [bank+4] = count, [bank+0xC] = 12-byte entries {CUnitMotionData*, set id, ?}.
// Returns the entry for `set`; *any = the first loaded non-horse (0x38) set, as a last resort.
uintptr_t MotionBankFind(int set, uintptr_t* any, int* count, char* ids, size_t ids_len) {
  uintptr_t holder = *reinterpret_cast<uintptr_t*>(0x75C4BC);
  if (!holder) holder = *reinterpret_cast<uintptr_t*>(0x75C4D0);
  if (!holder) return 0;
  const uintptr_t mgr = *reinterpret_cast<uintptr_t*>(holder + 4);
  if (!mgr) return 0;
  const uintptr_t bank = mgr + 0x28;
  if (!*reinterpret_cast<uint32_t*>(bank + 8)) return 0;
  const int n = *reinterpret_cast<int*>(bank + 4);
  const auto* e = *reinterpret_cast<const uint32_t* const*>(bank + 0xC);
  if (!e || n <= 0 || n > 256) return 0;
  if (count) *count = n;
  uintptr_t found = 0;
  size_t len = 0;
  if (ids && ids_len) ids[0] = 0;
  for (int i = 0; i < n; ++i) {
    const int id = static_cast<int>(e[i * 3 + 1]);
    if (id == set && e[i * 3]) found = e[i * 3];
    if (any && !*any && e[i * 3] && id != 0x38) *any = e[i * 3];
    if (ids && len + 8 < ids_len) len += std::snprintf(ids + len, ids_len - len, "%s%d", i ? "," : "", id);
  }
  return found;
}

// K-MOTIONBIND: FUN_004e1d40 returned 0 for `actor`. Returns the set to use instead (0 = none found).
uintptr_t __cdecl MotionMissing(uintptr_t actor, uintptr_t caller) {
  const int set = *reinterpret_cast<uint8_t*>(actor + 0x0C);
  // Player 1's unit id ([0x75C434] + 0xA4) -> unittype record (0x76AC28 + id*0x48) +0x10 = its set.
  int p1_set = -1;
  if (const uintptr_t pl = *reinterpret_cast<uintptr_t*>(0x75C434)) {
    const uint32_t unit = *reinterpret_cast<uint32_t*>(pl + 0xA4);
    if (unit < 0x1D3) p1_set = *reinterpret_cast<int*>(0x76AC28 + unit * 0x48 + 0x10);
  }
  int count = 0;
  char ids[512];
  uintptr_t any = 0;
  uintptr_t fb = MotionBankFind(p1_set, &any, &count, ids, sizeof(ids));
  if (!fb) fb = any;
  const uintptr_t parent = (*reinterpret_cast<uint8_t*>(actor + 0xE8) & 0x20) ? *reinterpret_cast<uintptr_t*>(actor + 0x224) : 0;
  static uint8_t logged[256];
  if (!logged[set & 0xFF]) {
    logged[set & 0xFF] = 1;
    LOG("ps2: motion set %d is not loaded (actor %08X, own +0x15C %08X, parent %08X, called from %08X); "
        "bank has %d sets [%s]; using player 1's set %d%s (K-MOTIONBIND)",
        set, static_cast<unsigned>(actor), *reinterpret_cast<uint32_t*>(actor + 0x15C), static_cast<unsigned>(parent),
        static_cast<unsigned>(caller), count, ids, p1_set,
        fb ? "" : " - none loaded, will still crash");
    const auto* w = reinterpret_cast<const uint32_t*>(actor);
    for (int r = 0; r < 4; ++r)
      LOG("ps2:   actor +%03X: %08X %08X %08X %08X %08X %08X %08X %08X", r * 0x20, w[r * 8], w[r * 8 + 1], w[r * 8 + 2],
          w[r * 8 + 3], w[r * 8 + 4], w[r * 8 + 5], w[r * 8 + 6], w[r * 8 + 7]);
  }
  if (!fb) return 0;
  // Fill every null +0x15C on the parent chain FUN_004e1d40 walks, so FUN_004e1d80 (called next) finds it too.
  uintptr_t a = actor;
  for (int depth = 0; a && depth < 8; ++depth) {
    if (!*reinterpret_cast<uint32_t*>(a + 0x15C)) *reinterpret_cast<uint32_t*>(a + 0x15C) = static_cast<uint32_t>(fb);
    a = (*reinterpret_cast<uint8_t*>(a + 0xE8) & 0x20) ? *reinterpret_cast<uintptr_t*>(a + 0x224) : 0;
  }
  return fb;
}

// K-MOTIONBIND 0x4FDC7D: replaces `call FUN_004e1d40` (ECX = EBX = actor). On entry [esp] = 0x4FDC82,
// then FUN_004fdc20's saved EDI, ESI, EBX, ECX, and at [esp+0x14] its caller's return address.
__declspec(naked) void Thunk_MotionBind() {
  __asm {
    call dword ptr [g_motion_get_target]
    test eax, eax
    jnz done
    pushad
    push dword ptr [esp + 0x34]  // FUN_004fdc20's caller
    push ebx
    call MotionMissing
    add esp, 8
    mov dword ptr [esp + 0x1C], eax  // pushad's EAX slot
    popad
  done:
    ret
  }
}

// K-ACTIONLOG ring: the last 32 event actions (tick, ECX, first 5 dwords of the record).
struct ActionNote {
  uint32_t tick, ecx, w[5];
};
ActionNote g_actions[32];
volatile LONG g_action_count = 0;

void BattleEndNote(uint32_t kind);

void __cdecl NoteAction(const uint32_t* a, uint32_t ecx) {
  const LONG i = InterlockedIncrement(&g_action_count) - 1;
  ActionNote& n = g_actions[i & 31];
  n.tick = GetTickCount();
  n.ecx = ecx;
  for (int k = 0; k < 5; ++k) n.w[k] = a ? a[k] : 0;
  if (!a) return;
  // Live trace of the actions that pace a battle, with the battle clock (timer 0: event state [0x75C4F0] +
  // 0x18C0, 16 u32 timers in 60 Hz ticks, read by condition 10 FUN_0053b990). Message 0 [0, msg], dialogue
  // [10, slot, line] / [20, …, line] (logged with the sec 8 line), timer start [90, t], deploy [200, slot], warp
  // [210, slot, x, z], withdraw [410, slot], gimmick record [570, rec]. A battle whose reinforcements never come
  // shows here which event chain stopped, or, if the log goes quiet after a dialogue line, that the action queue
  // is held by it (docs/re/scenario_port.md 9). Every battle logs, stock ones too.
  const uint32_t op = a[0];
  if (op == 0 || op == 10 || op == 20 || op == 90 || op == 200 || op == 210 || op == 410 || op == 570) {
    const uintptr_t ev = *reinterpret_cast<uintptr_t*>(0x75C4F0);
    const uint32_t t = ev ? *reinterpret_cast<uint32_t*>(ev + 0x18C0) / 60 : 0;
    if (op == 10 || op == 20)
      LOG("ps2: event action at %u:%02u  %u %d line %d", t / 60, t % 60, op, static_cast<int>(a[1]),
          static_cast<int>(a[op == 10 ? 2 : 5]));
    else
      LOG("ps2: event action at %u:%02u  %u %d", t / 60, t % 60, op, static_cast<int>(a[1]));
  }
  if (op == 160) BattleEndNote(a[1]);
}

void DumpActions() {
  const LONG total = g_action_count;
  const LONG first = total > 32 ? total - 32 : 0;
  LOG("ps2: last %ld of %ld event actions (op, args...):", total - first, total);
  for (LONG i = first; i < total; ++i) {
    const ActionNote& n = g_actions[i & 31];
    LOG("ps2:   #%ld t=%u ecx=%08X  %d %d %d %d %d", i, n.tick, n.ecx, static_cast<int>(n.w[0]), static_cast<int>(n.w[1]),
        static_cast<int>(n.w[2]), static_cast<int>(n.w[3]), static_cast<int>(n.w[4]));
  }
}

// Action 160 = end the battle ([160, 0] victory, [160, 1] defeat; docs/re/scenario_victory.md). Logs the
// force commanders (cmdr[3] at state + 0x34F28, FUN_00433270) and their officer flags, then the action ring,
// so an instant win or loss names its cause (He Bei lost at once for a non-Cao Pi player, 2026-12-14).
void BattleEndNote(uint32_t kind) {
  const uintptr_t ctx = *reinterpret_cast<uintptr_t*>(0x75C430);
  const uintptr_t pl = *reinterpret_cast<uintptr_t*>(0x75C434);
  LOG("ps2: battle end [160,%u] (%s)", kind, kind == 0 ? "victory" : kind == 1 ? "defeat" : "?");
  if (pl) LOG("ps2:   player characters p1 %d p2 %d", *reinterpret_cast<int*>(pl + 0x8C), *reinterpret_cast<int*>(pl + 0x184));
  if (ctx) {
    const auto* cmdr = reinterpret_cast<const uint32_t*>(ctx + 0x34F28);
    for (int f = 0; f < 3; ++f) {
      if (cmdr[f] < 0x50) {
        const uint8_t* o = reinterpret_cast<const uint8_t*>(ctx + 0x2A0 + cmdr[f] * 0xF8);
        LOG("ps2:   force %d commander officer %u: flags word %04X, +00 %08X %08X %08X %08X", f, cmdr[f],
            *reinterpret_cast<const uint16_t*>(o + 0x5E), reinterpret_cast<const uint32_t*>(o)[0],
            reinterpret_cast<const uint32_t*>(o)[1], reinterpret_cast<const uint32_t*>(o)[2],
            reinterpret_cast<const uint32_t*>(o)[3]);
      } else {
        LOG("ps2:   force %d commander %u (none / out of range)", f, cmdr[f]);
      }
    }
  }
  DumpActions();
}

__declspec(naked) void Thunk_ActionLog() {
  __asm {
    pushad
    push ecx
    push dword ptr [esp + 0x28]  // the action record (entry [esp+4], +0x20 pushad, +4 ecx)
    call NoteAction
    add esp, 8
    popad
    jmp dword ptr [g_action_target]
  }
}

// K-SQUADSPAWN: nonzero = skip FUN_00530180 for this squad/member.
int __cdecl SquadSpawnBlocked(uint32_t squad, uint32_t bit) {
  const uintptr_t ctx = *reinterpret_cast<uintptr_t*>(0x75C430);
  const uintptr_t pl = *reinterpret_cast<uintptr_t*>(0x75C434);
  if (!ctx || !pl || squad >= 300) return 0;
  const auto* rec = reinterpret_cast<const uint32_t*>(ctx + 0x5020 + squad * 0x268);
  const uint32_t leader = rec[0x30 / 4];
  const uint32_t p2_unit = *reinterpret_cast<uint32_t*>(pl + 0x19C);
  const uint32_t p2_rec = *reinterpret_cast<uint32_t*>(pl + 0xF8 + 0x88);
  if (bit != 0 || leader != p2_unit || p2_rec != 0) return 0;
  static LONG logged = 0;
  if (InterlockedCompareExchange(&logged, 1, 0) == 0) {
    LOG("ps2: squad %u (leader unit %u = player 2's) wants to spawn in a 1P game - blocked (K-SQUADSPAWN)", squad,
        leader);
    LOG("ps2:   squad +10 want %08X +14 spawned %08X +24 count %u +2C %08X +44 officer %u +48 %u +50 flags %08X "
        "+64 %u; pos %.0f %.0f %.0f",
        rec[0x10 / 4], rec[0x14 / 4], rec[0x24 / 4], rec[0x2C / 4], rec[0x44 / 4], rec[0x48 / 4], rec[0x50 / 4],
        rec[0x64 / 4], reinterpret_cast<const float*>(rec)[0], reinterpret_cast<const float*>(rec)[1],
        reinterpret_cast<const float*>(rec)[2]);
    const uint32_t off = rec[0x44 / 4];
    if (off < 0x50)
      LOG("ps2:   officer %u flags word %04X", off, *reinterpret_cast<uint16_t*>(ctx + 0x2FE + off * 0xF8));
    DumpActions();
  }
  return 1;
}

// K-SQUADSPAWN 0x53072E: replaces `call FUN_00530180`. Entry: [esp] = 0x530733, [esp+4] = ctx,
// [esp+8] = squad, [esp+0xC] = member bit, [esp+0x10] = 4th arg.
__declspec(naked) void Thunk_SquadSpawn() {
  __asm {
    pushad
    push dword ptr [esp + 0x2C]  // bit   (entry +0xC, +0x20 pushad)
    push dword ptr [esp + 0x2C]  // squad (entry +0x8, +0x20 pushad, +4 push)
    call SquadSpawnBlocked
    add esp, 8
    test eax, eax
    popad  // flags survive popad
    jnz skip
    jmp dword ptr [g_squad_spawn_target]
  skip:
    ret 0x10
  }
}

// C-FL caves (docs/re/battle_ids.md 10.5): the same loads from g_fl_*; no flags written.
__declspec(naked) void Cave_Fl1() {  // EAX = column, EBX = this
  __asm {
    mov eax, dword ptr [g_fl_battles + eax * 4]
    mov dword ptr [ebx + 0x3ECC], eax
    jmp dword ptr [g_back_fl1]
  }
}
__declspec(naked) void Cave_Fl2() {  // ECX = column
  __asm {
    mov ecx, dword ptr [g_fl_counts + ecx * 4]
    push esi
    jmp dword ptr [g_back_fl2]
  }
}
__declspec(naked) void Cave_Fl3() {  // EDX = column; replaces the jmp short to 0x5B9F2E
  __asm {
    mov edx, dword ptr [g_fl_battles + edx * 4]
    jmp dword ptr [g_back_fl34]
  }
}
__declspec(naked) void Cave_Fl4() {  // EBX = this
  __asm {
    mov ecx, dword ptr [ebx + 0x20C]
    mov edx, dword ptr [g_fl_battles + ecx * 4]
    jmp dword ptr [g_back_fl34]
  }
}
__declspec(naked) void Cave_Fl5() {  // EDI = this
  __asm {
    mov edx, dword ptr [edi + 0x20C]
    mov esi, dword ptr [g_fl_counts + edx * 4]
    jmp dword ptr [g_back_fl5]
  }
}
__declspec(naked) void Cave_Fl6() {  // EAX = column, EDI = this
  __asm {
    mov ecx, dword ptr [g_fl_counts + eax * 4]
    mov esi, dword ptr [edi + 0x210]
    jmp dword ptr [g_back_fl6]
  }
}
__declspec(naked) void Cave_Fl9() {  // EAX = panel column
  __asm {
    mov ecx, dword ptr [g_fl_counts + eax * 4]
    mov eax, dword ptr [g_fl_battles + eax * 4]
    jmp dword ptr [g_back_fl9]
  }
}
__declspec(naked) void Cave_Fl13() {  // EDX = column
  __asm {
    cvtsi2ss xmm0, dword ptr [g_fl_counts + edx * 4]
    jmp dword ptr [g_back_fl13]
  }
}

// C-NAMEDCAP: compacts the unit-type list to its named characters (<= 0x28, or the added officers too; the only ones the
// loop stores) and keeps at most the 10 the pair array holds. Identical result for <= 10.
uint32_t __cdecl NamedCap(uint32_t* list, uint32_t n) {
  constexpr uint32_t kPairs = 10;
  const uint32_t last = Slot42LastOfficer();
  uint32_t out = 0, dropped = 0;
  for (uint32_t i = 0; i < n && i < 0x1D3; ++i) {
    if (list[i] > last) continue;
    if (out < kPairs)
      list[out++] = list[i];
    else
      ++dropped;
  }
  if (dropped) LOG("ps2: battle has %u named characters; the last %u use their default variant (C-NAMEDCAP)", out + dropped, dropped);
  return out;
}

__declspec(naked) void Cave_NamedCap() {
  __asm {
    push esi
    lea ecx, [esp + 0x10]  // the list at [esp+0xC] before the push
    push eax
    push ecx
    call NamedCap
    add esp, 8
    pop esi
    mov ebx, eax
    xor edi, edi
    test ebx, ebx
    jmp dword ptr [g_back_namedcap]
  }
}

// C-BGMRESTART 0x59BABE: EAX = the stopped stream's id. Same exits as vanilla plus ids 40-42;
// 0x59BAC7 (xor esi,esi) does not read flags.
__declspec(naked) void Cave_BgmRestart() {
  __asm {
    cmp eax, 0x15
    jbe restart  // 0..0x15 (unsigned: also rejects < 0, like the vanilla jl)
    cmp eax, 0x28
    jb giveup
    cmp eax, 0x2A
    jbe restart
  giveup:
    jmp dword ptr [g_bgm_giveup]
  restart:
    jmp dword ptr [g_bgm_restart]
  }
}

// K-EVENTBGM 0x540196: replaces `call FUN_0053dc80` (EAX = action record, plain ret). All
// registers reach the callee unchanged; the return address on the stack is the original one.
__declspec(naked) void Thunk_EventBgm() {
  __asm {
    pushad
    push eax
    call EventBgm
    add esp, 4
    popad
    jmp dword ptr [g_event_bgm_target]
  }
}

// K-SLOTICON 0x5AD59D: replaces `call FUN_00570e40` (EAX = the slot record's Musou row). EAX becomes
// Row2Char(row) (rows 0-17 unchanged); every other register and the stack reach the callee unchanged.
__declspec(naked) void Thunk_SlotIcon() {
  __asm {
    pushad
    push eax
    call Row2Char
    add esp, 4
    mov [esp + 0x1C], eax  // pushad slot of EAX
    popad
    jmp dword ptr [g_slot_icon_target]
  }
}

__declspec(naked) void Hook_FreeList() {  // ESI = this, plain ret
  __asm {
    call dword ptr [g_orig_freelist]
    pushad
    push esi
    call FreeListPost
    add esp, 4
    popad
    ret
  }
}

__declspec(naked) void Hook_KCount() {  // EAX = save, [esp+4] = kingdom, ret 4
  __asm {
    push dword ptr [esp + 4]
    call dword ptr [g_orig_kcount]
    push ecx
    push edx
    push eax
    push dword ptr [esp + 16]
    call KCountExtra
    add esp, 8
    pop edx
    pop ecx
    ret 4
  }
}

__declspec(naked) void Hook_AnyClr() {  // ECX = save, returns AL; EDX preserved
  __asm {
    call dword ptr [g_orig_anyclr]
    test al, al
    jnz done
    push ecx
    push edx
    call AnySideRowCleared
    pop edx
    pop ecx
  done:
    ret
  }
}

__declspec(naked) void Hook_SaveWrite() {  // int(), 0 = success
  __asm {
    call dword ptr [g_orig_savew]
    push eax
    push eax
    call OnSaveWritten
    add esp, 4
    pop eax
    ret
  }
}

__declspec(naked) void Hook_SaveRead() {  // int(), 0 = success
  __asm {
    call dword ptr [g_orig_saver]
    push eax
    push eax
    call OnSaveRead
    add esp, 4
    pop eax
    ret
  }
}

// ---------------------------------------------------------------------------
// Install
// ---------------------------------------------------------------------------
const Site* FindSite(const char* name) {
  for (const Site& s : kSites)
    if (std::strcmp(s.name, name) == 0) return &s;
  return nullptr;
}

bool WriteJmp(const char* name, const void* thunk) {
  const Site* s = FindSite(name);
  uint8_t buf[64];
  if (!s || s->len < 5 || s->len > sizeof(buf)) return false;
  std::memset(buf, 0x90, s->len);
  buf[0] = 0xE9;
  const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(thunk) - (s->va + 5));
  std::memcpy(buf + 1, &rel, 4);
  return hooks::WriteMemory(reinterpret_cast<void*>(s->va), buf, s->len);
}

bool WriteCall(const char* name, const void* thunk) {  // rel32 of an E8 already checked
  const Site* s = FindSite(name);
  if (!s) return false;
  const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(thunk) - (s->va + 5));
  return hooks::WriteValue(s->va + 1, rel);
}

bool WriteBytes(const char* name, const void* bytes, size_t n) {
  const Site* s = FindSite(name);
  return s && n <= s->len && hooks::WriteMemory(reinterpret_cast<void*>(s->va), bytes, n);
}

// R-FL*: `mov reg,[base+idx*4+disp8/32]` -> `mov reg,[idx*4+abs32]` (mod 00, SIB base 101).
bool WriteAbsIndexed(const char* name, uint8_t modrm, uint8_t sib, const void* table) {
  uint8_t b[7] = {0x8B, modrm, sib};
  const uint32_t a = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(table));
  std::memcpy(b + 3, &a, 4);
  return WriteBytes(name, b, sizeof(b));
}

bool DetourSite(const char* name, void* hook, void** orig) {
  const Site* s = FindSite(name);
  return s && hooks::Detour(reinterpret_cast<void*>(s->va), hook, orig, name);
}

bool DetourSaves() {
  return DetourSite("D-SAVEW", reinterpret_cast<void*>(&Hook_SaveWrite), &g_orig_savew) &&
         DetourSite("D-SAVER", reinterpret_cast<void*>(&Hook_SaveRead), &g_orig_saver);
}
bool WriteStoreCalls() {
  bool ok = true;
  for (const char* n : {"K-STORE1", "K-STORE2", "K-STORE3", "K-STORE4", "K-STORE5"}) ok &= WriteCall(n, &LiveToSave);
  return ok;
}

// What the added officers need of the sites above: save_guests.dat follows save.dat (D-SAVE*, K-STORE*), stock unit types
// make room for them (K-SCNFILE), their victory camera (C-WINCAM), the bound of the list of named characters (C-NAMEDCAP: with
// them it takes higher numbers), and the four checks for null they have always been played with.
constexpr const char* kOfficerSites[] = {"D-SAVEW", "D-SAVER", "K-STORE1", "K-STORE2", "K-STORE3", "K-STORE4", "K-STORE5",
                                         "K-SCNFILE", "C-WINCAM", "C-NAMEDCAP", "C-PLAYERREC", "C-EFFECTID", "K-MOTIONBIND", "K-SQUADSPAWN"};

}  // namespace

void Ps2OnNewSave(uint8_t* save) { OnNewSave(save); }
void Ps2OnSaveLoaded(uint8_t* live) { OnSaveLoaded(live); }
bool Ps2ContentActive() { return g_active; }
bool Ps2MusicPackActive() { return g_active && g_bgm_port; }
std::wstring SaveFolderFile(const wchar_t* name) { return SaveFolderPath(name); }
uint32_t SaveCrc32(const void* data, size_t n) { return Crc32(data, n); }

bool InstallOfficerSites() {
  if (g_active || g_officer_sites) return true;
  if (config::Get().ps2_content != 0) return false;  // its test stages, or a mismatch: some of the sites may be taken
  bool ok = true;
  for (const char* name : kOfficerSites) {
    const Site* s = FindSite(name);
    if (s && hooks::Matches(s->va, reinterpret_cast<const uint8_t*>(s->orig), s->len)) continue;
    LOG("slot42: %s does not match", name);
    ok = false;
  }
  if (!ok) return false;
  if (!DetourSaves()) {  // they do nothing until g_officer_sites
    LOG("slot42: a detour failed");
    return false;
  }
  ok &= WriteStoreCalls();
  ok &= WriteCall("K-SCNFILE", &Thunk_LoadScenario);
  OwnCameraWithSet();
  ok &= WriteJmp("C-WINCAM", &Cave_WinCam);
  ok &= WriteJmp("C-NAMEDCAP", &Cave_NamedCap);
  ok &= WriteJmp("C-PLAYERREC", &Cave_PlayerRec);
  ok &= WriteJmp("C-EFFECTID", &Cave_EffectId);
  ok &= WriteCall("K-MOTIONBIND", &Thunk_MotionBind);
  ok &= WriteCall("K-SQUADSPAWN", &Thunk_SquadSpawn);
  if (!ok) {
    LOG("slot42: a write FAILED - restart with the added officers switched off");
    return false;
  }
  g_officer_sites = true;
  LOG("slot42: the added officers without the PS2 content (%zu code sites)", std::size(kOfficerSites));
  return true;
}

void InstallPs2Content() {
  // Test stages (docs/re/engine_extension.md section 4): 0 off, 1 verify only,
  // 2 + detours (inert) and table relocations, 3 everything.
  const uint32_t stage = config::Get().ps2_content;
  if (stage == 0) return;

  // 1. Verify every site before touching anything.
  bool ok = true;
  for (const Site& s : kSites) {
    if (!hooks::Matches(s.va, reinterpret_cast<const uint8_t*>(s.orig), s.len)) {
      LOG("ps2: %s at 0x%08X does not match", s.name, static_cast<unsigned>(s.va));
      ok = false;
    }
  }
  int disp_count = 0;
  for (const Reloc& r : kRelocs) {
    for (size_t i = 0; i < r.count; ++i, ++disp_count) {
      if (*reinterpret_cast<const uint32_t*>(r.sites[i].va) != r.sites[i].expect) {
        LOG("ps2: %s operand at 0x%08X does not match", r.name, static_cast<unsigned>(r.sites[i].va));
        ok = false;
      }
    }
  }
  if (!ok) {
    LOG("ps2: exe mismatch - PS2 content disabled, nothing patched");
    return;
  }
  LOG("ps2: all %zu code sites and %d operands match", sizeof(kSites) / sizeof(kSites[0]), disp_count);
  if (stage == 1) {
    LOG("ps2: stage 1 (verify only) - nothing patched");
    return;
  }

  // 2. Data.
  g_free_all = GetPrivateProfileIntW(L"Debug", L"freemode_all_ps2", 0, (config::GameDir() + L"dw6overhaul.ini").c_str()) != 0;
  if (g_free_all) LOG("ps2: [Debug] freemode_all_ps2=1 - Free Mode lists every PS2 scenario");
  BuildTables();
  RegisterScenarioFiles();
  ResetSide(g_side);
  ResetSide(g_staging_side);

  // 3. Detours first: their bodies are no-ops until g_active, so a failure
  //    here leaves the game unchanged.
  ok = DetourSite("D-SELBUILD", reinterpret_cast<void*>(&Hook_SelBuild), &g_orig_selbuild) &&
       DetourSite("D-KCOUNT", reinterpret_cast<void*>(&Hook_KCount), &g_orig_kcount) &&
       DetourSite("D-ANYCLR", reinterpret_cast<void*>(&Hook_AnyClr), &g_orig_anyclr) &&
       DetourSite("D-FREELIST", reinterpret_cast<void*>(&Hook_FreeList), &g_orig_freelist) &&
       DetourSaves();
  if (!ok) {
    LOG("ps2: a detour failed - PS2 content disabled (detours stay inert)");
    return;
  }

  // 4. Table relocations (56 operands).
  for (const Reloc& r : kRelocs) {
    const uintptr_t base = reinterpret_cast<uintptr_t>(r.new_base);
    for (size_t i = 0; i < r.count; ++i)
      ok &= hooks::WriteValue(r.sites[i].va, static_cast<uint32_t>(base + (r.sites[i].expect - r.old_base)));
  }

  if (stage == 2) {
    LOG("ps2: stage 2 - %d operands relocated%s; no code sites patched", disp_count, ok ? "" : " (a write FAILED)");
    return;
  }

  // 5. Byte edits.
  static const uint8_t kMod17[24] = {0x33, 0xC9, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90,
                                     0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90};
  static const uint8_t kBanner[3] = {0x83, 0xFA, 0x42};
  static const uint8_t kSlotEmpty[3] = {0x0F, 0x94, 0xC3};
  static const uint8_t kProgRow[2] = {0x0F, 0x84};
  static const uint8_t kLoadRow[1] = {0x74};  // jge -> je
  static const uint8_t kMovGate[5] = {0x3D, 0x00, 0x01, 0x00, 0x00};
  ok &= WriteBytes("B-MOD17", kMod17, sizeof(kMod17));
  ok &= WriteBytes("B-BANNERLOOP", kBanner, sizeof(kBanner));
  ok &= WriteBytes("B-SLOTEMPTY", kSlotEmpty, sizeof(kSlotEmpty));
  ok &= WriteBytes("B-PROGROW", kProgRow, sizeof(kProgRow));
  ok &= WriteBytes("B-LOADROW", kLoadRow, sizeof(kLoadRow));
  ok &= WriteBytes("B-MOVGATE", kMovGate, sizeof(kMovGate));
  ok &= WriteBytes("B-MOVGATE2", kMovGate, sizeof(kMovGate));
  ok &= WriteBytes("B-MOVGATE3", kMovGate, sizeof(kMovGate));
  {
    // PS2-only named officers (scenario_port.md 1.1): name ids 326-330 are empty strings in the PC officer
    // name table (char*[0x18A] at 0x74F3C8). Units 326-330 stay PC placeholders (name id 0); scenario 54's
    // sec 1 name override (ps2_to_pc.py) gives the officer slots ids 326-330, read by kill messages and K-HUDNAME.
    static const char* const kNames[] = {"Hou Xuan", "Cheng Yi", "Cheng Yin", "Yang Qiu", "Liang Xing"};
    constexpr uintptr_t kOfficerNames = 0x74F3C8;
    constexpr uint32_t kEmpty = 0x71E1FB;
    int named = 0;
    for (int i = 0; i < 5; ++i) {
      const uintptr_t slot = kOfficerNames + 4 * (326 + i);
      if (*reinterpret_cast<const uint32_t*>(slot) != kEmpty) continue;
      if (hooks::WriteValue(slot, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(kNames[i])))) ++named;
    }
    LOG("ps2: officer names 326-330 (Han Sui's generals): %d of 5 set", named);
  }
  {
    // Movie "none / keep" sentinel 0xC1 -> 0xFFFF (B-MOVKEEP, B-MOVINIT1-5).
    static const uint8_t kKeep[5] = {0x68, 0xFF, 0xFF, 0x00, 0x00};
    static const uint8_t kInit40[7] = {0xC7, 0x40, 0x08, 0xFF, 0xFF, 0x00, 0x00};
    static const uint8_t kInit46[7] = {0xC7, 0x46, 0x08, 0xFF, 0xFF, 0x00, 0x00};
    static const uint8_t kInitAbs[10] = {0xC7, 0x05, 0x08, 0xE9, 0x77, 0x00, 0xFF, 0xFF, 0x00, 0x00};
    ok &= WriteBytes("B-MOVKEEP", kKeep, sizeof(kKeep));
    ok &= WriteBytes("B-MOVINIT1", kInit40, sizeof(kInit40));
    ok &= WriteBytes("B-MOVINIT2", kInit46, sizeof(kInit46));
    ok &= WriteBytes("B-MOVINIT3", kInit46, sizeof(kInit46));
    ok &= WriteBytes("B-MOVINIT4", kInit40, sizeof(kInit40));
    ok &= WriteBytes("B-MOVINIT5", kInitAbs, sizeof(kInitAbs));
  }
  {
    // Labels: the PS2 menu says "Cao Pi's Forces" for Shi Ting 61 and Wu Zhang 62 (stock 38-40 / 43 say Wei).
    // Xu Chang 60 (Cao Pi vs Sima Yi's rebellion) too, at the user's request (2026-12-20): Wei on the PS2.
    static const uint8_t kB1[3] = {0x83, 0xF8, kForceNames}, kB2[3] = {0x83, 0xF9, kForceNames},
                         kB5[3] = {0x83, 0xFA, kForceNames};
    const bool fb = WriteBytes("B-FORCEBOUND1", kB1, 3) && WriteBytes("B-FORCEBOUND2", kB2, 3) &&
                    WriteBytes("B-FORCEBOUND3", kB1, 3) && WriteBytes("B-FORCEBOUND4", kB1, 3) &&
                    WriteBytes("B-FORCEBOUND5", kB5, 3);
    if (fb) {
      g_scn_forces[60 * 3] = kForceCaoPi;
      g_scn_forces[61 * 3] = kForceCaoPi;
      g_scn_forces[62 * 3] = kForceCaoPi;
      LOG("ps2: Free Mode labels scenarios 60/61/62 \"Cao Pi's Forces\"");
    } else {
      LOG("ps2: B-FORCEBOUND write failed - scenarios 60/61/62 keep the Wei label");
    }
    ok &= fb;
  }
  if (StationPackHasBanners()) {
    const uint8_t rows[2] = {0x6A, kBattleListRows};
    uint8_t desc[5] = {0xB9};
    const uint32_t a = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(g_battle_list));
    std::memcpy(desc + 1, &a, 4);
    for (const char* n : {"B-BLROWS1", "B-BLROWS2", "B-BLROWS3"}) ok &= WriteBytes(n, rows, sizeof(rows));
    for (const char* n : {"B-BLDESC1", "B-BLDESC2", "B-BLDESC3"}) ok &= WriteBytes(n, desc, sizeof(desc));
    LOG("ps2: battle names use the extended list (battles 25-29)");
  }
  if (BgmPackOk()) {
    uint8_t path[5] = {0x68};
    const uint32_t a = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(kBgmPackPath));
    std::memcpy(path + 1, &a, 4);
    static const uint8_t kHdrPush[5] = {0x68, kBgmHeader, 0x00, 0x00, 0x00};
    static const uint8_t kHdrLen[7] = {0xC7, 0x47, 0x08, kBgmHeader, 0x00, 0x00, 0x00};
    static const uint8_t kMax[3] = {0x83, 0xFE, kFirstPs2Bgm + 2};       // ja above 42
    static const uint8_t kResume[3] = {0x83, 0xF8, kFirstPs2Bgm + 3};    // jge 43
    static const uint8_t kPark[3] = {0x83, 0xFB, kFirstPs2Bgm + 3};      // jge 43
    static const uint8_t kNone1[10] = {0xC7, 0x86, 0xB4, 0x03, 0x00, 0x00, 0xFF, 0x00, 0x00, 0x00};
    static const uint8_t kNone2[10] = {0xC7, 0x85, 0xB4, 0x03, 0x00, 0x00, 0xFF, 0x00, 0x00, 0x00};
    ok &= WriteBytes("B-BGMPATH1", path, sizeof(path));
    ok &= WriteBytes("B-BGMPATH2", path, sizeof(path));
    ok &= WriteBytes("B-BGMHDR1", kHdrPush, sizeof(kHdrPush));
    ok &= WriteBytes("B-BGMHDR2", kHdrPush, sizeof(kHdrPush));
    ok &= WriteBytes("B-BGMHDR3", kHdrLen, sizeof(kHdrLen));
    ok &= WriteBytes("B-BGMNONE1", kNone1, sizeof(kNone1));
    ok &= WriteBytes("B-BGMNONE2", kNone2, sizeof(kNone2));
    ok &= WriteBytes("B-BGMMAX", kMax, sizeof(kMax));
    ok &= WriteBytes("B-BGMRESUME", kResume, sizeof(kResume));
    ok &= WriteBytes("B-BGMPARK", kPark, sizeof(kPark));
    ok &= WriteJmp("C-BGMRESTART", &Cave_BgmRestart);
    g_bgm_port = ok;
    LOG("ps2: BGM pack mods\\bgm\\BGMLink.g1l (43 streams): PS2 tracks 40-42 play as themselves");
  }

  // 6. Caves.
  ok &= WriteJmp("C-ROW2CHAR", &Cave_Row2Char);
  ok &= WriteJmp("C-MOVPRE", &Cave_MovPre);
  ok &= WriteJmp("C-MOVMID", &Cave_MovMid);
  ok &= WriteJmp("C-MOVPOST", &Cave_MovPost);
  ok &= WriteJmp("C-MOVEND", &Cave_MovEnd);
  ok &= WriteJmp("C-SELCLEARED", &Cave_SelCleared);
  ok &= WriteJmp("C-LASTCH", &Cave_LastCh);
  ok &= WriteJmp("C-FREESEL", &Cave_FreeSel);
  ok &= WriteJmp("C-FREEREC1", &Cave_FreeRec1);
  ok &= WriteJmp("C-FREEREC2", &Cave_FreeRec2);
  ok &= WriteJmp("C-LOADTXT", &Cave_LoadTxt);
  ok &= WriteJmp("C-NARRVOICE", &Cave_NarrVoice);

  // 7. Call-site redirects.
  ok &= WriteCall("K-SCNFILE", &Thunk_LoadScenario);
  ok &= WriteCall("K-CLEAR", &Thunk_ClearCommit);
  ok &= WriteCall("K-HUDNAME", &Thunk_HudName);
  ok &= WriteCall("K-HUDID1", &Thunk_HudId);
  ok &= WriteCall("K-HUDID2", &Thunk_HudId);
  // Log only (Han Sui's generals, docs/re/officer_names.md 9): [Debug] ps2_diag=1.
  if (GetPrivateProfileIntW(L"Debug", L"ps2_diag", 0, (config::GameDir() + L"dw6overhaul.ini").c_str()) != 0)
    ok &= WriteCall("K-GENBIND", &Thunk_GeneralBind);
  ok &= WriteStoreCalls();
  ok &= WriteCall("K-SELPREV", &Thunk_SelPrev);
  ok &= WriteCall("K-SELNEXT", &Thunk_SelNext);
  ok &= WriteCall("K-SELTICK", &Thunk_SelTick);
  ok &= WriteCall("K-EVENTBGM", &Thunk_EventBgm);
  ok &= WriteCall("K-SLOTICON", &Thunk_SlotIcon);
  ok &= WriteJmp("C-PLAYERREC", &Cave_PlayerRec);
  ok &= WriteJmp("C-EFFECTID", &Cave_EffectId);
  OwnCameraWithSet();
  ok &= WriteJmp("C-WINCAM", &Cave_WinCam);
  ok &= WriteJmp("C-NAMEDCAP", &Cave_NamedCap);
  {
    bool fl = WriteJmp("C-FL1", &Cave_Fl1) && WriteJmp("C-FL2", &Cave_Fl2) && WriteJmp("C-FL3", &Cave_Fl3) &&
              WriteJmp("C-FL4", &Cave_Fl4) && WriteJmp("C-FL5", &Cave_Fl5) && WriteJmp("C-FL6", &Cave_Fl6) &&
              WriteJmp("C-FL9", &Cave_Fl9) && WriteJmp("C-FL13", &Cave_Fl13) &&
              WriteAbsIndexed("R-FL7", 0x34, 0x8D, g_fl_scns) &&    // mov esi,[ecx*4+g_fl_scns]
              WriteAbsIndexed("R-FL8", 0x14, 0x85, g_fl_scns) &&    // mov edx,[eax*4+g_fl_scns]
              WriteAbsIndexed("R-FL11", 0x0C, 0x95, g_fl_scns) &&   // mov ecx,[edx*4+g_fl_scns]
              WriteAbsIndexed("R-FL14", 0x04, 0x8D, g_fl_scns);     // mov eax,[ecx*4+g_fl_scns]
    // R-FL12: mov edi,[ebp+0x10]; mov eax,[edi*4+g_fl_battles]; 3 nops (the owner load fed only this).
    uint8_t r12[13] = {0x8B, 0x7D, 0x10, 0x8B, 0x04, 0xBD, 0, 0, 0, 0, 0x90, 0x90, 0x90};
    const uint32_t a = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(g_fl_battles));
    std::memcpy(r12 + 6, &a, 4);
    static const uint8_t kNone[5] = {0xB8, kFreeCap, 0x00, 0x00, 0x00};
    fl = fl && WriteBytes("R-FL12", r12, sizeof(r12)) && WriteBytes("B-FREENONE", kNone, sizeof(kNone));
    ok &= fl;
    g_fl_ready = fl;
    LOG("ps2: Free Mode list holds %d battles (C-FL/R-FL)%s", kFreeCap, fl ? "" : " - a write FAILED");
  }
  ok &= WriteCall("K-MOTIONBIND", &Thunk_MotionBind);
  ok &= WriteCall("K-SQUADSPAWN", &Thunk_SquadSpawn);
  ok &= WriteCall("K-ACTIONLOG", &Thunk_ActionLog);

  if (!ok) {
    // WriteMemory only fails on VirtualProtect errors; the image is now partly
    // patched and the session should not be trusted.
    LOG("ps2: a write failed after verification - restart without PS2 content");
    return;
  }
  g_active = true;
  LOG("ps2: PS2 content active (%d relocations, %zu code sites, %zu deferred)", disp_count,
      sizeof(kSites) / sizeof(kSites[0]), sizeof(kDeferredSites) / sizeof(kDeferredSites[0]));
}

}  // namespace dw6::game
