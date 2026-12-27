// Draw distance, LOD and pop-in (docs/re/draw_distance.md).
//
// [Quality] draw_distance: stage props (Opl2 parts). 1 = stock, 2 = High, >= 3 = Ultra (values: s10.5). The distances
//   live in the scene and are written once per stage load by FUN_00490280; the call at 0x4905E6
//   (FUN_00487A70, the object quadtree's culling camera, far = band 6 pushed as its first argument)
//   is redirected to a thunk that rewrites them first. Single player only (the second argument, the
//   split-screen flag, must be 0, and the scene must hold the stock single-player values).
// [Quality] crowd_detail: character model LOD. 0 = stock, 1 = High, 2 = Ultra.
//   C1 0x508776 jbe -> jmp (the "more than 20 visible: every 2-LOD soldier uses its low model" shortcut),
//   C2/C3 crowd penalties -> 0, C4/C5 LOD distances 1,000/2,000 -> 2,000/4,000 or 4,000/8,000. The
//   constants are shared (0x7248F8 has 93 readers), so each instruction's disp32 is pointed at a value
//   owned here, never the .rdata copy.
//   C6 character cull: FUN_004E9C10 (0x4E9C41, units) and FUN_004D6C90 (0x4D6D57, soldier squads) stop drawing
//   past 10,000 ([0x715AF4], 92 readers): 15,000 on High, 20,000 on Ultra. The unit site goes through a thunk
//   that also logs at what distance units first appear (spawn radius, draw_distance.md s2.6).
//   C8 squad spawn radius: the spawn manager [0x75C4E4] materialises squad members within R + 1,500 of the
//   player and releases them past R + 3,000 (R = int16 at +0x54FBC, stock 8,000). The store at 0x52FD6D goes
//   through a thunk (the raise to 10,500 / 13,500 is switched off: the pool was full). The 150-unit soldier
//   pool ([0x75C430]+0x34F34) cannot be raised.
//   P1-P3 soldier pool policy (High/Ultra, single player; draw_distance.md s2.7): squad leaders get a reserve
//   of free ids (10 / 16) so they appear at the spawn ring, evictions take the farthest non-leader of any
//   category that is over its quota, and leader spawns are logged with their distance.
// [Quality] fog_scale: fog END distances (table 0x7174BC, one reader at 0x40514A), start unchanged.
//
// All three are applied at each stage load, so a change takes effect from the next battle.
#include <windows.h>

#include <cstdint>
#include <cstring>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

// --- characters (C1-C5) -----------------------------------------------------
struct DispSite {
  const char* name;
  uintptr_t va;           // instruction
  uint8_t len;
  const char* orig;
  uint8_t disp_at;        // offset of the disp32 inside the instruction
  uintptr_t stock_addr;   // the constant it reads
};
const DispSite kCrowd[] = {
    {"C2-PEN300", 0x5087A8, 8, "\xF2\x0F\x58\x05\xD0\x4D\x72\x00", 4, 0x724DD0},  // addsd xmm0,[+300.0]
    {"C2-PEN500", 0x5087B5, 8, "\xF2\x0F\x58\x05\x18\x48\x72\x00", 4, 0x724818},  // addsd xmm0,[+500.0]
    {"C3-PEN600", 0x50869E, 8, "\xF3\x0F\x10\x05\x20\x48\x72\x00", 4, 0x724820},  // movss xmm0,[600.0f]
    {"C3-PEN800", 0x5086A8, 8, "\xF3\x0F\x10\x05\xA0\x4A\x72\x00", 4, 0x724AA0},  // movss xmm0,[800.0f]
    {"C4-LOD1", 0x5086D9, 8, "\x66\x0F\x2F\x05\xF8\x48\x72\x00", 4, 0x7248F8},    // comisd xmm0,[1000.0]
    {"C5-LOD2", 0x5086B0, 8, "\xF2\x0F\x10\x1D\x28\x4A\x72\x00", 4, 0x724A28},    // movsd xmm3,[2000.0]
};
// C6: the two 10,000 character culls. The unit site is replaced by a call (Thunk_CharCull), the squad site's
// disp32 is pointed at g_char_cull.
constexpr uintptr_t kCharCullUnit = 0x4E9C41;   // 0F 2F 05 F4 5A 71 00  comiss xmm0,[10000.0f]; ja follows
constexpr uintptr_t kCharCullSquad = 0x4D6D57;  // same bytes
float g_char_cull = 10000.0f;
constexpr uintptr_t kShortcut = 0x508776;  // 76 19 jbe -> EB 19
double g_pen300 = 300.0, g_pen500 = 500.0, g_lod1 = 1000.0, g_lod2 = 2000.0;
float g_pen600 = 600.0f, g_pen800 = 800.0f;
void* const kCrowdValue[] = {&g_pen300, &g_pen500, &g_pen600, &g_pen800, &g_lod1, &g_lod2};

// --- fog (F1) ---------------------------------------------------------------
constexpr uintptr_t kFogEnd = 0x7174BC;  // f32[3] per FOG DISTANCE option: 45k / 20k / 10k
float g_fog_end_stock[3];

// --- stage (S1-S4) ----------------------------------------------------------
constexpr uintptr_t kStageCall = 0x4905E6;  // E8 rel32 -> FUN_00487A70
// Ground detail (draw_distance.md s11). The layer textures are drawn within R cells of 250 units round the camera; past
// that the ground is one baked picture. R is a constant of the ground's constructor, which runs after kStageCall in
// every battle load; its readers (0x4ABF4A, 0x4AEB8B, 0x4AEBAD) take it from the object. The window must fit into the
// fixed 5 x 5 patches of 32 cells, so 64 is the most. The picture starts to show kFade cells before the end (stock 5).
constexpr uintptr_t kGroundCells = 0x48FB34;  // C7 46 20 1E 00 00 00  mov dword [esi+0x20], 30
constexpr uintptr_t kGroundFade = 0x4AEB8E;   // 83 C0 FA              add eax, -6 (not used in split screen)
constexpr uintptr_t kQuadCamera = 0x487A70;
uintptr_t g_quad_camera = kQuadCamera;
// Quadtree cell fill (draw_distance.md s10.1). FUN_004880D0 rasterises the view triangle onto 32x32 cells of
// 2,500 units, but FUN_0048A800 keeps at most 32 cells per edge, so past a far distance of ~44,000 the far rows
// collapse and props blink as the camera turns. The call at 0x488725 (FUN_00489500, edx = quadtree, esi =
// viewport; it derives every coarser level from level 0) goes through a thunk that first marks all 32 level-0
// dwords of the viewport (quadtree+0x1574+vp*0x80). FUN_00489DB0's plane test and FUN_004948F0's band and
// frustum culls still run per part, so this only costs a walk over the map's instances.
constexpr uintptr_t kQuadMarkCall = 0x488725;  // E8 D6 0D 00 00 -> FUN_00489500
uintptr_t g_quad_mark = 0x489500;
uint32_t g_fill_cells = 0;

// --- palette arena (draw_distance.md s10.2) --------------------------------------------
// Each drawn part and tree record takes bones*0x30 bytes from a 64 KB arena per viewport bank, allocated by
// FUN_00491FC0 (0x492A4F / 0x492A7F, cap `and eax,0x10000` at 0x492A60 / 0x492A90) from the 1 MiB stage heap.
// When it is full, FUN_0048F5E0 leaves the record's matrix pointer (+0x28) null and FUN_00667820 writes
// through it: Xia Pi on Ultra (12,000 tree distance, skinned trees) crashed at 0x667967. High/Ultra double the
// arenas (+128 KB of heap), and the failure path hands out a scratch buffer instead of null (a few parts may
// draw with stale matrices for a frame instead of crashing).
constexpr uintptr_t kArenaPush[2] = {0x492A4F, 0x492A7F};  // 68 00 00 01 00
constexpr uintptr_t kArenaCap[2] = {0x492A60, 0x492A90};   // 25 00 00 01 00
constexpr uintptr_t kArenaFail = 0x48F60D;  // 33 C9 85 C9 89 4A 28 0F 95 C0 5E C2 04 00
alignas(16) uint8_t g_arena_scratch[0x10000];
bool g_arena_ok = false;

void SetArenaSize(uint32_t size) {
  if (!g_arena_ok) return;
  for (int i = 0; i < 2; ++i) {
    hooks::WriteValue(kArenaPush[i] + 1, size);
    hooks::WriteValue(kArenaCap[i] + 1, size);
  }
}

// --- spawn watch (draw_distance.md s2.6) ------------------------------------------------
// Every unit in the list passes the C6 cull test each frame with its distance in xmm0. A unit not seen for
// 1.5 s (new, or a reused slot) counts as an appearance at that distance. SlotWatch logs the histogram.
DWORD g_spawn_watch_from = 0;
constexpr float kSpawnEdges[] = {2000, 4000, 6000, 8000, 10000, 15000, 20000, 30000};
constexpr int kSpawnBins = sizeof(kSpawnEdges) / sizeof(kSpawnEdges[0]) + 1;
volatile LONG g_spawn_hist[kSpawnBins];
volatile LONG g_unit_max_d;  // farthest unit in the list this window (int units)
struct SeenUnit {
  uintptr_t ptr;
  DWORD last;
};
SeenUnit g_seen[4096];

void __cdecl NoteUnit(uintptr_t unit, float dist) {
  const DWORD now = GetTickCount();
  if (dist > static_cast<float>(g_unit_max_d) && dist < 1e7f) g_unit_max_d = static_cast<LONG>(dist);
  const uint32_t h = (static_cast<uint32_t>(unit >> 4) * 2654435761u) >> 20;
  SeenUnit* slot = nullptr;
  for (uint32_t i = 0; i < 16; ++i) {
    SeenUnit& e = g_seen[(h + i) & 4095];
    if (e.ptr == unit) { slot = &e; break; }
    if (!slot && (e.ptr == 0 || now - e.last > 10000)) slot = &e;
  }
  if (!slot) return;
  const bool appeared = slot->ptr != unit || now - slot->last > 1500;
  slot->ptr = unit;
  slot->last = now;
  if (!appeared || static_cast<LONG>(now - g_spawn_watch_from) < 0) return;
  int b = 0;
  while (b < kSpawnBins - 1 && dist >= kSpawnEdges[b]) ++b;
  InterlockedIncrement(&g_spawn_hist[b]);
}

// Replaces `comiss xmm0,[0x715AF4]` at 0x4E9C41 (call + 2 nops); EDI = unit, xmm0 = its distance. Leaves the
// flags of `comiss xmm0,[g_char_cull]` for the `ja` that follows. All XMM registers are preserved.
__declspec(naked) void Thunk_CharCull() {
  __asm {
    sub esp, 0x80
    movups [esp], xmm0
    movups [esp + 0x10], xmm1
    movups [esp + 0x20], xmm2
    movups [esp + 0x30], xmm3
    movups [esp + 0x40], xmm4
    movups [esp + 0x50], xmm5
    movups [esp + 0x60], xmm6
    movups [esp + 0x70], xmm7
    pushad
    sub esp, 4
    movss dword ptr [esp], xmm0
    push edi
    call NoteUnit
    add esp, 8
    popad
    movups xmm0, [esp]
    movups xmm1, [esp + 0x10]
    movups xmm2, [esp + 0x20]
    movups xmm3, [esp + 0x30]
    movups xmm4, [esp + 0x40]
    movups xmm5, [esp + 0x50]
    movups xmm6, [esp + 0x60]
    movups xmm7, [esp + 0x70]
    add esp, 0x80
    comiss xmm0, dword ptr [g_char_cull]
    ret
  }
}

// --- squad spawn radius (C8, draw_distance.md s2.6) -------------------------------------
// FUN_0052fca0 (battle init 0x42A141, manager constructor 0x52D167) computes R = 8,000 (20,000 when
// [FUN_00528700()+0x14] == 0x31) and stores it at 0x52FD6D. Readers: FUN_00530520 / FUN_005303f0 spawn members
// of squads within R + 1,500 ([0x7248B8], shared, untouched); FUN_0052fbb0 and the FUN_0052e400 family release
// or refuse at R + 3,000 (`add dx,0xBB8`, signed 16-bit, distances clamped to 0x7FFF). Both follow R, so the
// 1,500 hysteresis band is kept.
constexpr uintptr_t kSpawnStore = 0x52FD6D;  // 66 89 96 BC 4F 05 00  mov [esi+0x54FBC],dx
constexpr uintptr_t kSpawnMgr = 0x75C4E4;
constexpr uintptr_t kBattle = 0x75C430;
volatile LONG g_spawn_radius = 0;  // last value stored (for the watch log)
// Soldier pool policy (P1-P3 below, draw_distance.md s2.7), set per battle by SpawnRadius.
bool g_pool_hooks_ok = false;        // the three FUN_00530180 sites matched and were patched
volatile LONG g_leader_reserve = 0;  // P3: free ids only leaders may take (0 = stock)
volatile LONG g_pool_policy = 0;     // P1 + P2: cross-category eviction, leaders spared

uint32_t __cdecl SpawnRadius(const uint8_t* mgr, uint32_t stock) {
  const uint32_t crowd = config::Get().crowd_detail;
  // +0x54FA0 was just set to 20 (single player) or 10 (split screen: a 75-slot reserve and smaller quotas).
  const bool single = *reinterpret_cast<const uint32_t*>(mgr + 0x54FA0) == 0x14;
  uint32_t r = stock;
  // Materialise at 15,000 (Ultra) / 12,000 (High), not at the 20,000 / 15,000 cull: the 150-soldier pool is
  // fixed, and 4.4x the stock spawn area would mostly fill it with far squads (its eviction can take near units).
  // Raise from the "soldier pool peak" log once it shows headroom.
  // 2026-12-20 in game (Ultra, R 13,500): the pool sat at 150/150 in 92-100% of samples on every stage and
  // category 1 (quota 15) fell to 0 while category 0 held 65-81 (quota 20) - far squads churn the pool. Until
  // the pool policy is understood the radius stays stock; the pool log keeps measuring it.
  static bool raise = false;  // not constexpr: keeps the High/Ultra values compiled (no C4127)
  if (raise && stock == 8000 && single && crowd >= 1) r = crowd >= 2 ? 13500 : 10500;
  g_spawn_radius = static_cast<LONG>(r);
  LOG("draw distance: squad spawn radius %u -> %u (materialise at %u, release at %u; %s)", stock, r, r + 1500,
      r + 3000, stock != 8000 ? "not the stock value, kept" : !single ? "split screen, kept" :
      crowd >= 2 ? "Ultra" : crowd == 1 ? "High" : "stock");
  // The pool policy follows the same gates (stock R, single player, High/Ultra); split screen stays stock.
  const bool policy = g_pool_hooks_ok && stock == 8000 && single && crowd >= 1;
  g_leader_reserve = policy ? (crowd >= 2 ? 16 : 10) : 0;
  g_pool_policy = policy ? 1 : 0;
  LOG("draw distance: soldier pool policy %s (leader reserve %ld of 150, cross-category eviction %s, "
      "leaders spared from eviction %s)", policy ? "on" : "stock", static_cast<long>(g_leader_reserve),
      policy ? "on" : "off", policy ? "on" : "off");
  return r;
}

// Replaces the 7-byte store at 0x52FD6D (call + 2 nops); esi = manager, dx = R. Nothing after it reads flags.
__declspec(naked) void Thunk_SpawnRadius() {
  __asm {
    pushad
    movzx eax, dx
    push eax
    push esi
    call SpawnRadius
    add esp, 8
    mov word ptr [esi + 0x54FBC], ax
    popad
    ret
  }
}

// --- soldier pool policy (P1-P3, draw_distance.md s2.7) ---------------------------------
// FUN_00530180 (mgr, squad, member, category; ret 0x10) gives one squad member a pool id. Member 0 is the squad
// leader (named officer, captain, base captain); FUN_005300e0 also puts each player in list 0 as member 0.
// With no free id it evicts a list tail: its own category's if that category is at its quota (only when the
// newcomer's key is 100 nearer), else FUN_0052d910's (the over-quota category with the farthest tail; no
// distance check). Keys are distance + FUN_0052da00 (-1,000 for the mask side, -1,500 for flag 0x10, leaders
// -1,000 named / -2,000 base role), sorted ascending. Stock consequences: a category at quota can only push
// out its own units, so far units of another over-quota category stay (the 65-81 category-0 log), and a
// pending leader appears only once it is nearer than its category's farthest unit.
//   P3 (0x5301F5, `test esi,esi / sete bl`): soldiers see the pool as empty while <= g_leader_reserve ids are
//      free; leaders only at 0. Leaders therefore get a free id at the ring. Free ids only, no extra eviction.
//   P2 + P1 (0x53023D, the victim pick): the victim is the farthest non-leader entry over every category that
//      may give one up (over quota, or the newcomer's own at its quota). The stock distance check that
//      follows (0x5302DF-0x5302F9) still applies on the at-quota path; the under-quota path is unchanged.
//   0x5303BF (`call FUN_0052F280`, the create): counts and logs leader spawns with their distance.
constexpr uintptr_t kPoolEmptyTest = 0x5301F5;  // 85 F6 0F 94 C3
constexpr uintptr_t kVictimPick = 0x53023D;     // 47 bytes up to the non-empty path at 0x53026C
constexpr uintptr_t kCreateCall = 0x5303BF;     // E8 BC EE FF FF
uintptr_t g_create_unit = 0x52F280;             // FUN_0052F280 (mgr, squad, member, id, &pos, ?), ret 0x18
uintptr_t g_key_bias = 0x52DA00;                // FUN_0052DA00: eax = squad, [esp+4] = member; ret 4
constexpr uint32_t kRetRing = 0x530733;         // FUN_00530180 called by the ring spawner FUN_00530520
constexpr uint32_t kRetNow = 0x530505;          // ... by FUN_005303F0 (deploy, base captain, battle start)

// Counters for the watch log (game thread writes, SlotWatch swaps them out).
volatile LONG g_pp_held = 0;       // soldier spawns sent to the eviction path by the reserve
volatile LONG g_pp_reserved = 0;   // leaders that took one of the reserved ids
volatile LONG g_pp_spared = 0;     // evictions that skipped a leader at a list tail
volatile LONG g_pp_crossed = 0;    // evictions that took another category's unit than stock would
volatile LONG g_pp_lead_only = 0;  // every candidate tail was a leader: stock pick kept
volatile LONG g_pp_soldiers = 0;   // soldier spawns (after load)
constexpr int kLeadBins = 6;       // <2k, 2-4k, 4-6k, 6-8k, 8-10k, >=10k (raw distance)
volatile LONG g_pp_ring[kLeadBins], g_pp_now[kLeadBins];
volatile LONG g_pp_role = 0;       // leaders with a base role (officer flags & 0xE0)
LONG g_pp_last_reserve = 0;        // set by PoolEmpty for the FUN_00530180 call in flight
struct LeadNote {
  uint16_t squad, unit, flags, free_ids;
  int16_t raw, key;
  uint8_t now, reserve;
};
constexpr int kLeadNotes = 8;
LeadNote g_lead_notes[kLeadNotes];
volatile LONG g_lead_note_n = 0;

uint32_t __cdecl PoolEmpty(int32_t free_ids, uint32_t member) {
  const int32_t k = g_leader_reserve;
  g_pp_last_reserve = 0;
  if (k <= 0 || free_ids <= 0) return free_ids == 0 ? 1u : 0u;  // stock
  if (free_ids > k) return 0;
  if (member == 0) {
    g_pp_last_reserve = 1;
    return 0;
  }
  InterlockedIncrement(&g_pp_held);
  return 1;
}

// Replaces `test esi,esi / sete bl` at 0x5301F5 (call). ESI = free ids (minus the split-screen 75). Only BL
// changes; `xor esi,esi` follows, so the flags are not read.
__declspec(naked) void Thunk_PoolEmpty() {
  __asm {
    push eax
    push ecx
    push edx
    push dword ptr [esp + 0x50]  // member: [esp+0x40] in FUN_00530180 = entry +4 (ret) +0xC (pushes)
    push esi
    call PoolEmpty
    add esp, 8
    mov bl, al
    pop edx
    pop ecx
    pop eax
    ret
  }
}

bool IsLeader(const uint8_t* st, uint32_t id) {
  return id < 150 && *reinterpret_cast<const uint32_t*>(st + 0x32200 + id * 0x2C + 0x18) == 0;
}

// Returns the victim index and writes its category. `cat` is the stock choice (own category when at quota,
// FUN_0052d910's otherwise), so policy off (or nothing but leaders to take) returns the stock tail.
int32_t __cdecl PickVictim(const uint8_t* mgr, uint32_t cat, uint32_t own, uint32_t at_quota, uint32_t* out) {
  const auto count = [mgr](uint32_t c) { return *reinterpret_cast<const int32_t*>(mgr + 0x54F68 + c * 0x10); };
  *out = cat;
  const int32_t stock_idx = count(cat) - 1;  // cat 4 (no list over quota) reads the quota block, as stock does
  if (!g_pool_policy || own > 3) return stock_idx;
  const uint8_t* st = *reinterpret_cast<uint8_t* const*>(kBattle);
  int32_t best_key = INT32_MIN, best_i = -1;
  uint32_t best_c = 0;
  bool spared = false;
  for (uint32_t c = 0; c < 4; ++c) {
    const int32_t n = count(c), quota = *reinterpret_cast<const int32_t*>(mgr + 0x54FA0 + c * 4);
    if (!(n > quota || (at_quota && c == own && n > 0))) continue;
    const uint32_t* arr = *reinterpret_cast<const uint32_t* const*>(mgr + 0x54F60 + c * 0x10);
    for (int32_t i = n - 1; i >= 0; --i) {
      const uint32_t e = arr[i];
      if (IsLeader(st, e & 0xFFFF)) {
        spared = true;
        continue;
      }
      const int32_t key = static_cast<int16_t>(e >> 16);
      if (key > best_key) {
        best_key = key;
        best_c = c;
        best_i = i;
      }
      break;
    }
  }
  if (best_i < 0) {
    InterlockedIncrement(&g_pp_lead_only);
    return stock_idx;
  }
  if (spared && best_i != count(best_c) - 1) InterlockedIncrement(&g_pp_spared);
  if (best_c != cat) InterlockedIncrement(&g_pp_crossed);
  *out = best_c;
  return best_i;
}

// Replaces 0x53023D-0x53026B (call + `jmp 0x53027F`). In: EAX = stock category, EDI = manager, [E+0x13] =
// at-quota flag, [E+0x44] = own category (E = FUN_00530180's ESP). Out, as stock: ESI = list, EBP = index,
// [E+0x14] = entry, EDI = id. EAX/ECX/EDX are reloaded after 0x53027F; EBX (BL = pool empty) is kept.
__declspec(naked) void Thunk_Victim() {
  __asm {
    sub esp, 4                            // out category (E-8)
    mov ecx, esp
    push ecx                              // E-0xC
    movzx edx, byte ptr [esp + 0x1F]      // E+0x13
    push edx                              // E-0x10
    push dword ptr [esp + 0x54]           // E+0x44
    push eax
    push edi
    call PickVictim
    add esp, 20
    mov ebp, eax
    pop eax                               // chosen category (E-4)
    lea esi, [eax + 0x54F6]
    shl esi, 4
    add esi, edi
    xor eax, eax
    cmp ebp, dword ptr [esi + 8]
    jge store                             // as stock: index >= count reads 0
    mov eax, dword ptr [esi]
    mov eax, dword ptr [eax + ebp * 4]
  store:
    mov dword ptr [esp + 0x18], eax       // E+0x14
    movzx edi, ax
    ret
  }
}

__declspec(naked) int32_t __cdecl KeyBias(uint32_t /*squad*/, uint32_t /*member*/) {
  __asm {
    push ebx
    push esi
    push edi
    push ebp
    mov eax, dword ptr [esp + 0x14]
    push dword ptr [esp + 0x18]
    call dword ptr [g_key_bias]
    pop ebp
    pop edi
    pop esi
    pop ebx
    ret
  }
}

void __cdecl NoteCreate(uint32_t squad, uint32_t member, uint32_t key_dw, uint32_t ret) {
  if (static_cast<LONG>(GetTickCount() - g_spawn_watch_from) < 0) return;  // battle-start placement
  if (member != 0) {
    InterlockedIncrement(&g_pp_soldiers);
    return;
  }
  const uint8_t* st = *reinterpret_cast<uint8_t* const*>(kBattle);
  if (!st || squad >= 300) return;
  const int32_t key = static_cast<int16_t>(key_dw & 0xFFFF);
  const int32_t raw = key - KeyBias(squad, 0);
  const uint32_t unit = *reinterpret_cast<const uint32_t*>(st + 0x5020 + squad * 0x268 + 0x44);
  const uint16_t flags = unit < 80 ? *reinterpret_cast<const uint16_t*>(st + 0x2A0 + unit * 0xF8 + 0x5E) : 0;
  int b = raw < 0 ? 0 : raw / 2000;
  if (b >= kLeadBins) b = kLeadBins - 1;
  const bool now = ret != kRetRing;
  InterlockedIncrement(now ? &g_pp_now[b] : &g_pp_ring[b]);
  if (flags & 0xE0) InterlockedIncrement(&g_pp_role);
  if (g_pp_last_reserve) InterlockedIncrement(&g_pp_reserved);
  if (raw >= 5000) return;  // detail only for the near ones (the pop-in report)
  const LONG i = InterlockedIncrement(&g_lead_note_n) - 1;
  if (i >= kLeadNotes) return;
  LeadNote& n = g_lead_notes[i];
  n.squad = static_cast<uint16_t>(squad);
  n.unit = static_cast<uint16_t>(unit);
  n.flags = flags;
  n.free_ids = static_cast<uint16_t>(*reinterpret_cast<const uint32_t*>(st + 0x35194));
  n.raw = static_cast<int16_t>(raw);
  n.key = static_cast<int16_t>(key);
  n.now = now ? (ret == kRetNow ? 1 : 2) : 0;
  n.reserve = static_cast<uint8_t>(g_pp_last_reserve);
}

// Replaces `call FUN_0052F280` at 0x5303BF. Entry: [esp+4..] = its six args; FUN_00530180's ESP E = esp+0x1C,
// so its key ([E+0x44], set at 0x5302D9) is [esp+0x60] and its return address ([E+0x34]) is [esp+0x50].
__declspec(naked) void Thunk_CreateUnit() {
  __asm {
    pushad
    push dword ptr [esp + 0x70]           // ret of FUN_00530180 (0x50 + 0x20)
    push dword ptr [esp + 0x84]           // key (0x60 + 0x20 + 4)
    push dword ptr [esp + 0x34]           // member (0xC + 0x20 + 8)
    push dword ptr [esp + 0x34]           // squad (0x8 + 0x20 + 0xC)
    call NoteCreate
    add esp, 16
    popad
    jmp dword ptr [g_create_unit]
  }
}

bool g_ground_ok = false;

void SetGroundDetail(uint32_t level) {
  if (!g_ground_ok) return;
  static const uint32_t kCells[3] = {30, 45, 62};
  static const int8_t kFade[3] = {-6, -13, -21};
  hooks::WriteMemory(reinterpret_cast<void*>(kGroundCells + 3), &kCells[level], 4);
  hooks::WriteMemory(reinterpret_cast<void*>(kGroundFade + 2), &kFade[level], 1);
}

float* F(uint8_t* scene, uint32_t off) { return reinterpret_cast<float*>(scene + off); }

// Returns the quadtree far distance to use (f32 bits), or 0 to keep the pushed one.
uint32_t __cdecl ApplyStageDistances(uint8_t* scene, uint32_t split) {
  const auto& s = config::Get();

  // Characters and fog: values the patched instructions read live.
  const uint32_t crowd = s.crowd_detail;
  const bool raise = crowd >= 1;
  g_pen300 = raise ? 0.0 : 300.0;
  g_pen500 = raise ? 0.0 : 500.0;
  g_pen600 = raise ? 0.0f : 600.0f;
  g_pen800 = raise ? 0.0f : 800.0f;
  g_lod1 = crowd >= 2 ? 6000.0 : crowd == 1 ? 2000.0 : 1000.0;
  g_lod2 = crowd >= 2 ? 12000.0 : crowd == 1 ? 4000.0 : 2000.0;
  g_char_cull = crowd >= 2 ? 20000.0f : crowd == 1 ? 15000.0f : 10000.0f;
  g_spawn_watch_from = GetTickCount() + 8000;  // units placed at load are not spawns
  const uint8_t jcc = raise ? 0xEB : 0x76;
  hooks::WriteMemory(reinterpret_cast<void*>(kShortcut), &jcc, 1);
  float fog[3];
  for (int i = 0; i < 3; ++i) fog[i] = g_fog_end_stock[i] * s.fog_scale;
  hooks::WriteMemory(reinterpret_cast<void*>(kFogEnd), fog, sizeof(fog));

  // Stage props.
  const float dd = s.draw_distance;
  const uint32_t level = dd >= 2.5f ? 2 : dd >= 1.5f ? 1 : 0;
  g_fill_cells = 0;
  SetArenaSize(0x10000);
  SetGroundDetail((split & 0xFF) != 0 ? 0 : level);  // the constant outlives the battle: written on every path
  const char* chars = crowd >= 2 ? "Ultra" : crowd == 1 ? "High" : "stock";
  if (!scene || (split & 0xFF) != 0 || level == 0) {
    LOG("draw distance: battle load, stage props stock (%s), characters %s, fog x%.2f",
        level == 0 ? "setting" : "split screen", chars, s.fog_scale);
    return 0;
  }
  if (*F(scene, 0x2B53C) != 40000.0f || *F(scene, 0x2B508) != 4000.0f) {  // not the stock single branch
    LOG("draw distance: battle load, stage props left as loaded (cull %.0f, LOD %.0f: not the stock values)",
        *F(scene, 0x2B53C), *F(scene, 0x2B508));
    return 0;
  }
  // draw_distance.md s10.5. Shadow distance +0x2B510 and the second list +0x2B514 stay stock: doubling the
  // shadow distance overran the 128 stage shadow casters (first come, so near casters lost their shadows).
  // +0x2B518 is the tree/foliage distance (FUN_00495D80; stock 6,000), capped at 12,000 by the shared 64 KB
  // palette arena. The buffer counts are allocated by FUN_00491FC0 right after this hook from a fixed 1 MiB heap
  // (stock single 399 KB, split screen 559 KB; Ultra totals about 503 KB).
  static const float kBands[2][7] = {{6000, 10000, 20000, 20000, 30000, 40000, 60000},
                                     {8000, 12000, 25000, 25000, 40000, 60000, 90000}};
  const int l = static_cast<int>(level) - 1;
  // LOD is read only at draw time and props swap models hard (no blend, s3.3), so push the swaps out of sight.
  *F(scene, 0x2B508) = level == 1 ? 12000.0f : 30000.0f;  // LOD H->M
  *F(scene, 0x2B50C) = level == 1 ? 24000.0f : 60000.0f;  // LOD M->L
  const float trees = level == 1 ? 9000.0f : 12000.0f;
  *F(scene, 0x2B518) = trees;
  *F(scene, 0x2B51C) = 1.0f / trees;
  for (int b = 0; b < 7; ++b) *F(scene, 0x2B520 + 4 * b) = kBands[l][b];
  const float hard = kBands[l][6];
  *F(scene, 0x2B53C) = hard;
  *F(scene, 0x2B540) = 1.0f / hard;
  auto U = [&](uint32_t off) { return reinterpret_cast<uint32_t*>(scene + off); };
  if (*U(0x2B550) == 0x80) *U(0x2B550) = 0x100;                       // fade list
  if (level >= 2 && *U(0x2B54C) == 0x280) *U(0x2B54C) = 0x3C0;       // opaque props (640 -> 960)
  if (level >= 2 && *U(0x2B548) == 0x800) *U(0x2B548) = 0xC00;       // sort nodes, scaled with the above
  g_fill_cells = 1;
  SetArenaSize(0x20000);
  LOG("draw distance: battle load, stage props %s (LOD %.0f/%.0f, trees %.0f, cull to %.0f, all quadtree cells, ground %s), "
      "characters %s (cull %.0f), fog x%.2f, palette arenas %s",
      level == 1 ? "High" : "Ultra", *F(scene, 0x2B508), *F(scene, 0x2B50C), trees, hard,
      !g_ground_ok ? "stock" : level == 1 ? "11,000" : "15,250", chars, g_char_cull,
      s.fog_scale, g_arena_ok ? "128 KB + guard" : "64 KB, NO guard");
  uint32_t bits;
  std::memcpy(&bits, &hard, 4);
  return bits;
}

// Replaces `call FUN_00487A70` (esi = quadtree, edi = scene; [esp+4] far f32, [esp+8] split flag).
__declspec(naked) void Thunk_StageDistances() {
  __asm {
    pushad
    push dword ptr [esp+0x28]  // split flag (entry [esp+8])
    push edi
    call ApplyStageDistances
    add esp, 8
    test eax, eax
    jz keep
    mov dword ptr [esp+0x24], eax  // far (entry [esp+4])
  keep:
    popad
    jmp dword ptr [g_quad_camera]
  }
}

// --- diagnostics: how full the per-frame stage lists get --------------------
// scene+0x27FC4 = draw slots used this frame (cap 0x4C0 at 0x494650: the candidate list's tail is dropped);
// scene+0x27FE4 = viewport 0's second list (compared with +0x2B550 at 0x49589D). Sampled every 5 ms; the
// peaks are logged every 10 s while a battle scene exists.
constexpr uintptr_t kScenePtr = 0x75C468;
struct Sample {
  uint32_t slots, opaque, fade, casters, trees, cap_opaque, cap_fade, cap_casters;
};
bool ReadSample(Sample* s) {
  __try {
    const auto scene = *reinterpret_cast<uint8_t* volatile*>(kScenePtr);
    if (!scene) return false;
    const auto u = [scene](uint32_t off) { return *reinterpret_cast<volatile uint32_t*>(scene + off); };
    s->slots = u(0x27FC4);
    s->opaque = u(0x27FDC);
    s->fade = u(0x27FE4);
    s->casters = u(0x27FF4);
    s->trees = u(0x27FFC);
    s->cap_opaque = u(0x2B54C);
    s->cap_fade = u(0x2B550);
    s->cap_casters = u(0x2B55C) >> 1;
    return true;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
}

// Soldier pool: [0x75C430]+0x34F34 is a ring of free unit ids (+0x25C capacity 150, +0x260 free count). The spawn
// manager's four per-category lists (+0x54F60 + c*0x10: array, capacity, count) hold the spawned units by
// distance; quotas at +0x54FA0 (20/15/50/20) only matter when the pool is empty (FUN_00530180 evicts).
struct Pool {
  uint32_t used, cap, list[4], leaders;
};
bool ReadPool(Pool* p) {
  __try {
    const auto st = *reinterpret_cast<uint8_t* volatile*>(kBattle);
    const auto mgr = *reinterpret_cast<uint8_t* volatile*>(kSpawnMgr);
    if (!st || !mgr) return false;
    const auto u = [](const uint8_t* b, uint32_t off) { return *reinterpret_cast<const volatile uint32_t*>(b + off); };
    p->cap = u(st, 0x34F34 + 0x25C);
    const uint32_t free_n = u(st, 0x34F34 + 0x260);
    if (p->cap == 0 || p->cap > 0x1000 || free_n > p->cap) return false;
    p->used = p->cap - free_n;
    p->leaders = 0;
    for (int c = 0; c < 4; ++c) {
      p->list[c] = u(mgr, 0x54F68 + 0x10 * c);
      const auto arr = *reinterpret_cast<const uint32_t* const volatile*>(mgr + 0x54F60 + 0x10 * c);
      if (!arr || p->list[c] > 150) return false;
      for (uint32_t i = 0; i < p->list[c]; ++i)
        if (IsLeader(st, arr[i] & 0xFFFF)) ++p->leaders;  // includes the player(s)
    }
    return true;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
}

DWORD WINAPI SlotWatch(void*) {
  Sample pk{}, cap{};
  Pool pool_pk{}, pool_last{};
  uint32_t pool_n = 0, pool_full = 0;
  uint32_t n = 0;
  DWORD last = GetTickCount();
  const auto mx = [](uint32_t& a, uint32_t b) { if (b <= 0x10000 && b > a) a = b; };
  for (;;) {
    Sleep(5);
    Sample s;
    if (ReadSample(&s) && s.slots <= 0x10000) {
      mx(pk.slots, s.slots);
      mx(pk.opaque, s.opaque);
      mx(pk.fade, s.fade);
      mx(pk.casters, s.casters);
      mx(pk.trees, s.trees);
      cap = s;
      ++n;
    }
    Pool p;
    if (ReadPool(&p)) {
      if (p.used > pool_pk.used) pool_pk = p;
      if (p.used >= p.cap) ++pool_full;
      pool_last = p;
      ++pool_n;
    }
    if (GetTickCount() - last >= 10000) {
      if (n && pk.slots)
        LOG("draw distance: peaks slots %u/1216, opaque %u/%u, fade %u/%u, shadow casters %u/%u, trees %u/512",
            pk.slots, pk.opaque, cap.cap_opaque, pk.fade, cap.cap_fade, pk.casters, cap.cap_casters, pk.trees);
      LONG hist[kSpawnBins], total = 0;
      for (int b = 0; b < kSpawnBins; ++b) total += hist[b] = InterlockedExchange(&g_spawn_hist[b], 0);
      const LONG far_unit = InterlockedExchange(&g_unit_max_d, 0);
      if (total)
        LOG("draw distance: units appeared %ld: <2k %ld, 2-4k %ld, 4-6k %ld, 6-8k %ld, 8-10k %ld, 10-15k %ld, "
            "15-20k %ld, 20-30k %ld, >30k %ld; farthest unit %ld, cull %.0f",
            total, hist[0], hist[1], hist[2], hist[3], hist[4], hist[5], hist[6], hist[7], hist[8], far_unit,
            g_char_cull);
      if (pool_n && pool_pk.used)
        LOG("draw distance: soldier pool peak %u/%u (full in %u%% of samples), lists now %u/%u/%u/%u "
            "(quotas 20/15/50/20), leaders now %u, spawn radius %ld, leader reserve %ld",
            pool_pk.used, pool_last.cap, pool_full * 100 / pool_n, pool_last.list[0], pool_last.list[1],
            pool_last.list[2], pool_last.list[3], pool_last.leaders, static_cast<long>(g_spawn_radius),
            static_cast<long>(g_leader_reserve));
      LONG ring[kLeadBins], now[kLeadBins], leads = 0;
      for (int b = 0; b < kLeadBins; ++b) {
        leads += ring[b] = InterlockedExchange(&g_pp_ring[b], 0);
        leads += now[b] = InterlockedExchange(&g_pp_now[b], 0);
      }
      const LONG held = InterlockedExchange(&g_pp_held, 0), reserved = InterlockedExchange(&g_pp_reserved, 0);
      const LONG spared = InterlockedExchange(&g_pp_spared, 0), crossed = InterlockedExchange(&g_pp_crossed, 0);
      const LONG lead_only = InterlockedExchange(&g_pp_lead_only, 0), role = InterlockedExchange(&g_pp_role, 0);
      const LONG soldiers = InterlockedExchange(&g_pp_soldiers, 0);
      if (leads || held || spared || crossed)
        LOG("draw distance: leader spawns %ld - ring spawner <2k %ld, 2-4k %ld, 4-6k %ld, 6-8k %ld, 8-10k %ld, "
            ">=10k %ld; immediate (deploy/base/event) <2k %ld, 2-4k %ld, 4-6k %ld, 6-8k %ld, 8-10k %ld, >=10k %ld; "
            "base roles %ld, from the reserve %ld. Soldier spawns %ld, held back for leaders %ld. Evictions: "
            "leader spared %ld, other category %ld, only leaders to take %ld",
            leads, ring[0], ring[1], ring[2], ring[3], ring[4], ring[5], now[0], now[1], now[2], now[3], now[4],
            now[5], role, reserved, soldiers, held, spared, crossed, lead_only);
      const LONG notes = InterlockedExchange(&g_lead_note_n, 0);
      for (LONG i = 0; i < notes && i < kLeadNotes; ++i) {
        const LeadNote& e = g_lead_notes[i];
        LOG("draw distance: near leader spawn: squad %u unit %u flags 0x%04X at %d (key %d), %s, %u ids free%s",
            e.squad, e.unit, e.flags, e.raw, e.key,
            e.now == 0 ? "ring spawner" : e.now == 1 ? "immediate (FUN_005303F0)" : "other caller", e.free_ids,
            e.reserve ? ", reserved id" : "");
      }
      if (notes > kLeadNotes) LOG("draw distance: ... %ld more near leader spawns", notes - kLeadNotes);
      pool_pk = Pool{};
      pool_n = pool_full = 0;
      pk = Sample{};
      n = 0;
      last = GetTickCount();
    }
  }
}

// Replaces `call FUN_00489500` at 0x488725 (edx = quadtree, esi = viewport; FUN_00489500 takes no stack args).
__declspec(naked) void Thunk_QuadMark() {
  __asm {
    cmp dword ptr [g_fill_cells], 0
    je go
    push eax
    push ecx
    push edi
    mov eax, esi
    shl eax, 7
    lea edi, [edx + eax + 0x1574]
    mov ecx, 32
    or eax, -1
    cld
    rep stosd
    pop edi
    pop ecx
    pop eax
  go:
    jmp dword ptr [g_quad_mark]
  }
}

}  // namespace

void InstallDrawDistance() {
  bool ok = hooks::Matches(kShortcut, reinterpret_cast<const uint8_t*>("\x76\x19"), 2) &&
            hooks::Matches(kStageCall, reinterpret_cast<const uint8_t*>("\xE8\x85\x74\xFF\xFF"), 5) &&
            hooks::Matches(0x40514A, reinterpret_cast<const uint8_t*>("\xF3\x0F\x10\x04\x85\xBC\x74\x71\x00"), 9) &&
            hooks::Matches(kQuadMarkCall, reinterpret_cast<const uint8_t*>("\xE8\xD6\x0D\x00\x00"), 5);
  for (const DispSite& d : kCrowd)
    ok = ok && hooks::Matches(d.va, reinterpret_cast<const uint8_t*>(d.orig), d.len);
  static const uint8_t kCullOrig[7] = {0x0F, 0x2F, 0x05, 0xF4, 0x5A, 0x71, 0x00};
  ok = ok && hooks::Matches(kCharCullUnit, kCullOrig, 7) && hooks::Matches(kCharCullSquad, kCullOrig, 7);
  {
    static const uint8_t kPush[5] = {0x68, 0x00, 0x00, 0x01, 0x00}, kCap[5] = {0x25, 0x00, 0x00, 0x01, 0x00};
    static const uint8_t kFail[14] = {0x33, 0xC9, 0x85, 0xC9, 0x89, 0x4A, 0x28, 0x0F, 0x95, 0xC0, 0x5E, 0xC2, 0x04, 0x00};
    g_arena_ok = hooks::Matches(kArenaPush[0], kPush, 5) && hooks::Matches(kArenaPush[1], kPush, 5) &&
                 hooks::Matches(kArenaCap[0], kCap, 5) && hooks::Matches(kArenaCap[1], kCap, 5) &&
                 hooks::Matches(kArenaFail, kFail, 14);
    if (g_arena_ok) {
      // mov ecx,scratch / mov [edx+0x28],ecx / xor al,al / pop esi / ret 4
      uint8_t f[14] = {0xB9, 0, 0, 0, 0, 0x89, 0x4A, 0x28, 0x32, 0xC0, 0x5E, 0xC2, 0x04, 0x00};
      const auto a = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(g_arena_scratch));
      std::memcpy(f + 1, &a, 4);
      g_arena_ok = hooks::WriteMemory(reinterpret_cast<void*>(kArenaFail), f, sizeof(f));
    }
    if (!g_arena_ok) LOG("draw distance: palette arena sites do not match - arena guard off");
  }
  if (!ok) {
    LOG("draw distance: exe mismatch - not installed");
    return;
  }
  g_ground_ok = hooks::Matches(kGroundCells, reinterpret_cast<const uint8_t*>("\xC7\x46\x20\x1E\x00\x00\x00"), 7) &&
                hooks::Matches(kGroundFade, reinterpret_cast<const uint8_t*>("\x83\xC0\xFA"), 3);
  if (!g_ground_ok) LOG("draw distance: ground detail sites do not match - left stock");
  // Stock values from the exe (so "stock" is exact).
  g_pen300 = *reinterpret_cast<const double*>(0x724DD0);
  g_pen500 = *reinterpret_cast<const double*>(0x724818);
  g_pen600 = *reinterpret_cast<const float*>(0x724820);
  g_pen800 = *reinterpret_cast<const float*>(0x724AA0);
  g_lod1 = *reinterpret_cast<const double*>(0x7248F8);
  g_lod2 = *reinterpret_cast<const double*>(0x724A28);
  std::memcpy(g_fog_end_stock, reinterpret_cast<const void*>(kFogEnd), sizeof(g_fog_end_stock));
  for (size_t i = 0; i < sizeof(kCrowd) / sizeof(kCrowd[0]); ++i) {
    const auto a = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(kCrowdValue[i]));
    ok &= hooks::WriteValue(kCrowd[i].va + kCrowd[i].disp_at, a);
  }
  const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&Thunk_StageDistances) - (kStageCall + 5));
  ok &= hooks::WriteValue(kStageCall + 1, rel);
  {
    uint8_t call[7] = {0xE8, 0, 0, 0, 0, 0x90, 0x90};
    const auto r = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&Thunk_CharCull) - (kCharCullUnit + 5));
    std::memcpy(call + 1, &r, 4);
    ok &= hooks::WriteMemory(reinterpret_cast<void*>(kCharCullUnit), call, sizeof(call));
    ok &= hooks::WriteValue(kCharCullSquad + 3, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(&g_char_cull)));
  }
  const auto rel2 = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&Thunk_QuadMark) - (kQuadMarkCall + 5));
  ok &= hooks::WriteValue(kQuadMarkCall + 1, rel2);
  {
    // C8. Also check the and/add that compute R (0x52FD5E), so a different build is left alone.
    static const uint8_t kStore[7] = {0x66, 0x89, 0x96, 0xBC, 0x4F, 0x05, 0x00};
    static const uint8_t kCalc[14] = {0x81, 0xE2, 0x20, 0xD1, 0xFF, 0xFF, 0x33, 0xC0, 0x81, 0xC2, 0x20, 0x4E, 0x00, 0x00};
    bool sp = hooks::Matches(kSpawnStore, kStore, 7) && hooks::Matches(0x52FD5E, kCalc, 14);
    if (sp) {
      uint8_t call[7] = {0xE8, 0, 0, 0, 0, 0x90, 0x90};
      const auto r = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&Thunk_SpawnRadius) - (kSpawnStore + 5));
      std::memcpy(call + 1, &r, 4);
      sp = hooks::WriteMemory(reinterpret_cast<void*>(kSpawnStore), call, sizeof(call));
    }
    if (!sp) LOG("draw distance: squad spawn radius site does not match - spawn radius stock");
    // P1-P3 (s2.7). Only with C8, whose thunk switches them per battle; all three or none.
    static const uint8_t kEmpty[24] = {0x8B, 0xB6, 0x94, 0x51, 0x03, 0x00, 0xE8, 0x13, 0x85, 0xFF, 0xFF, 0xF6,
                                       0x00, 0x01, 0x74, 0x03, 0x83, 0xEE, 0x4B, 0x85, 0xF6, 0x0F, 0x94, 0xC3};
    static const uint8_t kVictim[47] = {
        0x8D, 0xB0, 0xF6, 0x54, 0x00, 0x00, 0xC1, 0xE6, 0x04, 0x8B, 0x44, 0x3E, 0x08, 0x03, 0xF7, 0x8D,
        0x68, 0xFF, 0x3B, 0xE8, 0x7C, 0x0B, 0x33, 0xC0, 0x89, 0x44, 0x24, 0x14, 0x0F, 0xB7, 0xF8, 0xEB,
        0x21, 0x8B, 0x06, 0x8B, 0x04, 0xA8, 0x89, 0x44, 0x24, 0x14, 0x0F, 0xB7, 0xF8, 0xEB, 0x13};
    static const uint8_t kCreate[5] = {0xE8, 0xBC, 0xEE, 0xFF, 0xFF};
    bool pp = sp && hooks::Matches(kPoolEmptyTest - 0x13, kEmpty, 24) && hooks::Matches(kVictimPick, kVictim, 47) &&
              hooks::Matches(kCreateCall, kCreate, 5);
    if (pp) {
      const auto rel_to = [](uintptr_t at, void* to) {
        return static_cast<int32_t>(reinterpret_cast<uintptr_t>(to) - (at + 5));
      };
      uint8_t c5[5] = {0xE8, 0, 0, 0, 0};
      int32_t r = rel_to(kVictimPick, reinterpret_cast<void*>(&Thunk_Victim));
      uint8_t v[7] = {0xE8, 0, 0, 0, 0, 0xEB, 0x3B};  // call; jmp 0x53027F
      std::memcpy(v + 1, &r, 4);
      pp = hooks::WriteMemory(reinterpret_cast<void*>(kVictimPick), v, sizeof(v));
      r = rel_to(kCreateCall, reinterpret_cast<void*>(&Thunk_CreateUnit));
      std::memcpy(c5 + 1, &r, 4);
      pp = pp && hooks::WriteMemory(reinterpret_cast<void*>(kCreateCall), c5, sizeof(c5));
      r = rel_to(kPoolEmptyTest, reinterpret_cast<void*>(&Thunk_PoolEmpty));
      std::memcpy(c5 + 1, &r, 4);
      pp = pp && hooks::WriteMemory(reinterpret_cast<void*>(kPoolEmptyTest), c5, sizeof(c5));
    }
    g_pool_hooks_ok = pp;
    if (!pp) LOG("draw distance: soldier pool sites do not match - pool policy and leader log off");
  }
  const auto& s = config::Get();
  LOG("draw distance: %s (draw_distance=%.1f, crowd_detail=%u, fog_scale=%.2f; applied at each stage load)",
      ok ? "hooked" : "a write FAILED", s.draw_distance, s.crowd_detail, s.fog_scale);
  if (HANDLE t = CreateThread(nullptr, 0, SlotWatch, nullptr, 0, nullptr)) {
    SetThreadPriority(t, THREAD_PRIORITY_LOWEST);
    CloseHandle(t);
  }
}

}  // namespace dw6::game
