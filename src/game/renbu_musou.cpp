// Musou-full glow, Tome enraged aura and Renbu hold (docs/re/renbu_musou.md).
//
// [Quality] musou_glow (0 off, 1 stock), [Quality] tome_aura (0 off, 1 enraged
// aura of rage level 3, 2 of rage level 2, while a Tome special attack runs),
// [Gameplay] renbu_mode (0 stock, 1 Renbu held at the unlocked maximum). All
// three are live.
//
// Per-player frame hook. FUN_0057da80 (called per human player from
// FUN_0057da40, every frame of the effect manager pass, after the actor's
// model check at 0x57DE6E) keeps effect 0xA0 on 15 bones while the Musou gauge
// is full (+0x110 == +0x10C). The 45 bytes of that test (0x57DE74..0x57DEA0)
// become a call to PlayerFrame(actor, manager), which
//   - returns the stock "full" test, gated by musou_glow;
//   - holds the Renbu gauge in renbu_mode 1 (see below);
//   - opens the enraged-aura slot while the Tome timer runs (see below);
//   - writes the rate-limited "renbu diag" log line.
//
// Enraged aura. Scenario action 270 (slot, v) sets actor+0xFC = v (0..3,
// FUN_0053eb10 -> FUN_004781c0). The effect code maps it to an attached-effect
// slot type with FUN_00576d80: {-, 10, 11, 12, 10}[+0xFC]. Type 10 respawns
// effect 169, type 11 keeps effect 170, type 12 keeps effect 171 on bone 1;
// each type's update (0x579710 / 0x579770 / 0x5797D0) keeps the slot only
// while FUN_00576d80(actor) still gives its type. +0xFC also scales stats
// (+0x130 / +0x134 in 0x4E1B50, 0x4E1C30, 0x4DADA3; a multiplier at 0x50E76A
// ...), so it is never written here. Instead:
//   - the three calls to FUN_00576d80 (0x579740, 0x579796, 0x5797F6) go to
//     RageType, which returns the wanted type for a human player with the
//     Tome timer (+0xE0) running, and the stock result otherwise (type 12
//     through RageType12, for the evolved outfit's aura: evolved_aura.cpp);
//   - PlayerFrame opens that slot type with the game's opener FUN_00574310
//     (it skips a slot already open for the same type and actor).
// When the timer ends, RageType gives the stock type again and the game's own
// update closes the slot. Lu Bu at Hu Lao Gate is level 3 ([270,15,3], PC
// scenario 1); Xiahou Yuan at Tong Gate / Mt Ding Jun is level 2.
// Tome = DW6's special attack (FUN_004f6cc0 needs actor+0x145 Tomes > 0, sets
// the timer actor+0xE0 > 0, type actor+0x150: 0 True Speed, 1 Swift Attack,
// 2 Volley, 3 Fire, 4 Rockfall).
//
// Renbu hold. Gauge actor+0x118 (float, 0..1000), max level +0x11C (players:
// 1 + skill 0x16 Rank 3 or 3 with skill 0x17 highest rank, FUN_004feee0),
// level +0x11D (thresholds 100/400/950 at 0x74D6D8). In mode 1, for players
// (+0xE8 & 3):
//   - PlayerFrame raises the gauge to thresholds[max] - 1 every frame through
//     the game's setter FUN_004f5310, so the battle starts at the unlocked
//     maximum; skipped while the Renbu item (+0xD8) or Swift Attack runs, where
//     the game forces level 3 itself;
//   - 0x51C159 time decay (FUN_0051bf10) fills to the same cap instead of
//     decaying (the decay is reached only under conditions of its own: skill
//     0x47, Swift Attack, Musou attack, the unit loop's +0x38 < 150);
//   - 0x50C53C level drop on a hit (FUN_004f54b0) and 0x50C5AF gauge loss on a
//     hit (FUN_004e18a0 with -19/55/91/10) are skipped.
// AI officers keep the stock code: their max is 3 (FUN_004feb70), they never
// decay, and every hook passes them through.
#include <windows.h>

#include <cstdint>
#include <initializer_list>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/evolved_aura.h"
#include "game/game.h"

namespace dw6::game {
namespace {

// Per-player frame hook (FUN_0057da80).
constexpr uintptr_t kFullTest = 0x0057DE74;     // 45 bytes, up to 0x57DEA1 (cmp word ptr [edi+4], 0x123)
constexpr uintptr_t kFullTestEnd = 0x0057DEA1;
constexpr uintptr_t kOneF = 0x00715A3C;         // 1.0f, the caller's xmm1 at the full test
// Enraged aura.
constexpr uintptr_t kRageTypeFn = 0x00576D80;   // stdcall(actor) -> slot type {-1,10,11,12,10}[+0xFC], ret 4
constexpr uintptr_t kRageCall10 = 0x00579740;   // E8 -> FUN_00576d80 in the type 10 update (0x579710)
constexpr uintptr_t kRageCall11 = 0x00579796;   // ... type 11 update (0x579770)
constexpr uintptr_t kRageCall12 = 0x005797F6;   // ... type 12 update (0x5797D0)
constexpr uintptr_t kOpenSlotFn = 0x00574310;   // edi = type, stdcall(manager, actor), ret 8, al = opened
constexpr uintptr_t kInitTable11 = 0x005743DE;  // C7 44 24 38 <0x579750>: type 11 init (effect 0xAA)
constexpr uintptr_t kInitTable12 = 0x005743E6;  // C7 44 24 3C <0x5797B0>: type 12 init (effect 0xAB)
// Players and battle.
constexpr uintptr_t kPlayerBase1 = 0x0075C4BC;  // [p]+8 -> player block, actor i at +0xE30 + i*0x2F0
constexpr uintptr_t kPlayerBase2 = 0x0075C4D0;  // (the same pointers FUN_0057da80 uses)
constexpr uintptr_t kPlayerChars = 0x0075C434;  // [p] + 0x8C + i*0xF8 = character id of player i
constexpr uintptr_t kBattleDesc = 0x0075C4DC;   // FUN_00528700's object; +0x10 = battle map id
// Renbu.
constexpr uintptr_t kDecayCall = 0x0051C159;    // E8 -> FUN_0051bf10 (eax = actor+0x100, push byte, ret 4)
constexpr uintptr_t kDecayFn = 0x0051BF10;
constexpr uintptr_t kDropCall = 0x0050C53C;     // E8 -> FUN_004f54b0 (esi = actor+0x118, ret)
constexpr uintptr_t kDropFn = 0x004F54B0;
constexpr uintptr_t kLossCall = 0x0050C5AF;     // E8 -> FUN_004e18a0 (ecx = actor, push float, ret 4)
constexpr uintptr_t kLossFn = 0x004E18A0;
constexpr uintptr_t kSetGaugeFn = 0x004F5310;   // esi = actor+0x118, xmm1 = value; clamps 0..1000, sets the level
constexpr uintptr_t kThresholds = 0x0074D6D8;   // float[4] 100, 400, 950, 1001

const volatile uint32_t* g_renbu_mode = nullptr;  // set once the Renbu signatures matched
bool g_rage_hooked = false;
void* g_decay_fn = reinterpret_cast<void*>(kDecayFn);
void* g_drop_fn = reinterpret_cast<void*>(kDropFn);
void* g_loss_fn = reinterpret_cast<void*>(kLossFn);
void* g_set_gauge_fn = reinterpret_cast<void*>(kSetGaugeFn);
void* g_open_slot_fn = reinterpret_cast<void*>(kOpenSlotFn);
float g_one = 1.0f;  // read by Thunk_Decay

// Hook counters for the diagnostic line (game thread only; the thunks use a plain inc).
volatile uint32_t g_n_decay = 0;  // Thunk_Decay filled a player (mode 1)
volatile uint32_t g_n_drop = 0;   // Thunk_Drop skipped a player's level drop
volatile uint32_t g_n_loss = 0;   // Thunk_Loss skipped a player's gauge loss
volatile uint32_t g_n_fill = 0;   // PlayerFrame raised a player's gauge
volatile uint32_t g_n_open = 0;   // PlayerFrame opened an enraged-aura slot

template <typename T>
T At(const uint8_t* p, uint32_t off) {
  return *reinterpret_cast<const T*>(p + off);
}

const uint8_t* PlayerActor(uint32_t idx) {
  auto base = *reinterpret_cast<uint8_t* const*>(kPlayerBase1);
  if (!base) base = *reinterpret_cast<uint8_t* const*>(kPlayerBase2);
  if (!base) return nullptr;
  auto block = *reinterpret_cast<uint8_t* const*>(base + 8);
  return block ? block + 0xE30 + idx * 0x2F0 : nullptr;
}

// Human player index 0/1 by address (the actors FUN_0057da80 walks), else -1.
// Not by +0xE8 & 3, so a player whose flag differed would still be found.
int PlayerIndex(const uint8_t* actor) {
  for (uint32_t i = 0; i < 2; ++i)
    if (actor && actor == PlayerActor(i)) return static_cast<int>(i);
  return -1;
}

bool IsPlayer(const uint8_t* actor) { return (At<uint8_t>(actor, 0xE8) & 3) != 0 || PlayerIndex(actor) >= 0; }

// The enraged-aura slot type wanted for this actor now, or 0. Called for every
// actor by RageType, so the player test is needed here.
int TomeRageType(const uint8_t* actor) {
  if (EvolvedAuraWanted(actor)) return 12;  // the evolved outfit's own aura comes first (evolved_aura.cpp)
  const uint32_t mode = config::Get().tome_aura;
  if (mode == 0 || mode > 4 || !actor || At<uint32_t>(actor, 0x34) == 0 || !IsPlayer(actor)) return 0;
  if (mode <= 2 && !(At<float>(actor, 0xE0) > 0.0f)) return 0;  // 3/4: always, Tome or not
  return (mode == 1 || mode == 3) ? 12 : 11;  // rage level 3 (effect 171) or 2 (effect 170)
}

// Replaces the three calls to FUN_00576d80 in the rage slot updates. Same ABI
// (stdcall, one argument); the callers use only eax afterwards (cmp eax, type;
// sete al; ret 4), so the extra ecx/edx clobbers of a C++ function are fine.
int __stdcall RageType(const uint8_t* actor) {
  if (const int t = TomeRageType(actor)) return t;
  return reinterpret_cast<int(__stdcall*)(const uint8_t*)>(kRageTypeFn)(actor);
}

// The same for type 12, which has two looks: a slot with the wrong one closes, and PlayerFrame opens the right one.
int __stdcall RageType12(const uint8_t* actor) { return EvolvedAuraFits(actor) ? RageType(actor) : 0; }

// FUN_00574310: edi = slot type, stack (manager, actor), ret 8, al = opened.
// It saves ebx/ebp/esi itself; edi is saved here. Offsets after push edi:
// [esp+4] ret, [esp+8] manager, [esp+12] actor, [esp+16] type. The first
// push takes the actor (esp+12); the manager is then at esp+12 again.
__declspec(naked) bool __stdcall OpenSlot(uint8_t* /*manager*/, uint8_t* /*actor*/, uint32_t /*type*/) {
  __asm {
    push edi
    mov edi, dword ptr [esp + 16]
    push dword ptr [esp + 12]
    push dword ptr [esp + 12]
    call dword ptr [g_open_slot_fn]
    pop edi
    ret 12
  }
}

// FUN_004f5310: esi = gauge (actor+0x118), xmm1 = value; clobbers eax, ecx,
// edx, xmm0-xmm3 (all volatile in MSVC's x86 ABI). esi is saved here.
__declspec(naked) void __stdcall SetGauge(uint8_t* /*gauge*/, float /*value*/) {
  __asm {
    push esi
    mov esi, dword ptr [esp + 8]
    movss xmm1, dword ptr [esp + 12]
    call dword ptr [g_set_gauge_fn]
    pop esi
    ret 8
  }
}

float RenbuCap(const uint8_t* actor) {
  int mx = At<int8_t>(actor, 0x11C);
  if (mx < 0) mx = 0;
  if (mx > 3) mx = 3;
  return reinterpret_cast<const float*>(kThresholds)[mx] - 1.0f;
}

// actor = a human player (PlayerFrame's caller walks them by address).
void HoldRenbu(uint8_t* actor) {
  if (!g_renbu_mode || *g_renbu_mode != 1) return;
  if (At<float>(actor, 0xD8) > 0.0f) return;                                       // Renbu item: level 3 forced
  if (At<float>(actor, 0xE0) > 0.0f && At<uint32_t>(actor, 0x150) == 1) return;  // Swift Attack: same
  const float cap = RenbuCap(actor);
  if (At<float>(actor, 0x118) < cap) {
    SetGauge(actor + 0x118, cap);
    ++g_n_fill;
  }
}

bool Skill(const uint8_t* actor, uint32_t id) {
  const auto bits = At<const uint8_t*>(actor, 0x14C);
  return bits && ((bits[id >> 3] >> (id & 7)) & 1) != 0;
}

struct DiagState {
  uint32_t model = 0;
  ULONGLONG next = 0;
  ULONGLONG last = 0;  // last call; a gap of over 2 s (loading) counts as a new battle
};
DiagState g_diag[2];

// Once when a player's model appears (a new battle or a respawned actor) or
// after a gap of over 2 s, then every 10 s. Read before this frame's fill, so
// a drain since the last frame shows.
void Diag(const uint8_t* actor) {
  if ((!g_renbu_mode || *g_renbu_mode == 0) && config::Get().tome_aura == 0) return;
  const uint32_t flags = At<uint32_t>(actor, 0xE8);
  int idx = PlayerIndex(actor);
  if (idx < 0) idx = (flags & 1) ? 0 : 1;
  DiagState& d = g_diag[idx];
  const uint32_t model = At<uint32_t>(actor, 0x34);
  const ULONGLONG now = GetTickCount64();
  const bool spawn = model != d.model || now - d.last > 2000;
  d.last = now;
  if (!spawn && now < d.next) return;
  d.model = model;
  d.next = now + 10000;
  const auto chars = *reinterpret_cast<const uint8_t* const*>(kPlayerChars);
  const auto desc = *reinterpret_cast<const uint8_t* const*>(kBattleDesc);
  const int chr = chars ? At<int>(chars, 0x8C + idx * 0xF8) : -1;
  const int map = desc ? At<int>(desc, 0x10) : -1;
  LOG("renbu diag%s p%d: char %d map %d slot %d max %d lvl %d gauge %.1f flags %08X skills 16/17/40/47 %d%d%d%d "
      "musou %.1f tome %.1f type %u rage %u | mode %u aura %u | fills frame %u decay %u, skipped drop %u loss %u, "
      "aura opens %u",
      spawn ? " (spawn)" : "", idx + 1, chr, map, At<int16_t>(actor, 0x38), At<int8_t>(actor, 0x11C),
      At<int8_t>(actor, 0x11D), At<float>(actor, 0x118), flags, Skill(actor, 0x16), Skill(actor, 0x17),
      Skill(actor, 0x40), Skill(actor, 0x47), At<float>(actor, 0xD8), At<float>(actor, 0xE0),
      At<uint32_t>(actor, 0x150), At<uint8_t>(actor, 0xFC), g_renbu_mode ? *g_renbu_mode : 99u,
      config::Get().tome_aura, g_n_fill, g_n_decay, g_n_drop, g_n_loss, g_n_open);
}

// Called by the patch at 0x57DE74 with the actor (edx there; model checked at
// 0x57DE6E) and the effect manager (FUN_0057da80's stack argument).
bool __cdecl PlayerFrame(uint8_t* actor, uint8_t* manager) {
  Diag(actor);
  HoldRenbu(actor);
  EvolvedAuraFrame();
  if (g_rage_hooked && manager) {
    if (const int t = TomeRageType(actor)) {
      if (OpenSlot(manager, actor, static_cast<uint32_t>(t))) ++g_n_open;
    }
  }
  const float cur = At<float>(actor, 0x110);
  const float max = At<float>(actor, 0x10C);
  return cur == max && config::Get().musou_glow != 0;
}

// eax = actor+0x100, [esp+4] = byte (chains skill), ret 4. Mode 1: fill instead of decaying.
// The inc after the player test changes only flags no later instruction reads.
__declspec(naked) void Thunk_Decay() {
  __asm {
    mov ecx, g_renbu_mode
    cmp dword ptr [ecx], 1
    jne pass
    test byte ptr [eax + 0xE8 - 0x100], 3
    jz pass
    inc dword ptr [g_n_decay]
    push esi
    lea esi, [eax + 0x18]
    movzx ecx, byte ptr [esi + 4]
    cmp ecx, 3
    jbe level_ok
    mov ecx, 3
  level_ok:
    mov edx, 0x74D6D8  // kThresholds
    movss xmm1, dword ptr [edx + ecx * 4]
    subss xmm1, dword ptr [g_one]
    call dword ptr [g_set_gauge_fn]
    pop esi
    ret 4
  pass:
    jmp dword ptr [g_decay_fn]
  }
}

// esi = actor+0x118, ret. Mode 1: no level drop for players.
__declspec(naked) void Thunk_Drop() {
  __asm {
    mov eax, g_renbu_mode
    cmp dword ptr [eax], 1
    jne pass
    test byte ptr [esi + 0xE8 - 0x118], 3
    jz pass
    inc dword ptr [g_n_drop]
    ret
  pass:
    jmp dword ptr [g_drop_fn]
  }
}

// ecx = actor, [esp+4] = float, ret 4. Mode 1: no gauge loss for players.
__declspec(naked) void Thunk_Loss() {
  __asm {
    mov eax, g_renbu_mode
    cmp dword ptr [eax], 1
    jne pass
    test byte ptr [ecx + 0xE8], 3
    jz pass
    inc dword ptr [g_n_loss]
    ret 4
  pass:
    jmp dword ptr [g_loss_fn]
  }
}

bool CallMatches(uintptr_t at, uintptr_t target) {
  if (*reinterpret_cast<const uint8_t*>(at) != 0xE8) return false;
  return at + 5 + *reinterpret_cast<const int32_t*>(at + 1) == target;
}

bool Retarget(uintptr_t at, const void* thunk) {
  const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(thunk) - (at + 5));
  return hooks::WriteValue<int32_t>(at + 1, rel);
}

// The three rage slot updates call RageType. Checked: the call sites, the
// FUN_00576d80 and FUN_00574310 prologues, and the init table entries of
// types 11 and 12 in FUN_00574310 (index base [esp+4*type+0xC] at 0x574597).
void InstallRageType() {
  static const uint8_t sig_rage[] = {0x83, 0xEC, 0x14, 0xB8, 0x0A, 0x00, 0x00, 0x00};  // sub esp,0x14; mov eax,10
  static const uint8_t sig_open[] = {0x81, 0xEC, 0xE0, 0x00, 0x00, 0x00, 0x83, 0xFF, 0x37};  // sub esp,0xe0; cmp edi,0x37
  static const uint8_t sig_init11[] = {0xC7, 0x44, 0x24, 0x38, 0x50, 0x97, 0x57, 0x00};
  static const uint8_t sig_init12[] = {0xC7, 0x44, 0x24, 0x3C, 0xB0, 0x97, 0x57, 0x00};
  if (!CallMatches(kRageCall10, kRageTypeFn) || !CallMatches(kRageCall11, kRageTypeFn) ||
      !CallMatches(kRageCall12, kRageTypeFn) || !hooks::Matches(kRageTypeFn, sig_rage, sizeof(sig_rage)) ||
      !hooks::Matches(kOpenSlotFn, sig_open, sizeof(sig_open)) ||
      !hooks::Matches(kInitTable11, sig_init11, sizeof(sig_init11)) ||
      !hooks::Matches(kInitTable12, sig_init12, sizeof(sig_init12))) {
    LOG("tome aura: signature mismatch, tome_aura has no effect");
    return;
  }
  g_rage_hooked = Retarget(kRageCall10, &RageType) && Retarget(kRageCall11, &RageType) &&
                  Retarget(kRageCall12, &RageType12);
  LOG("tome aura: %s (tome_aura=%u: 0 off, 1 enraged level 3, 2 enraged level 2)",
      g_rage_hooked ? "hooked" : "patch failed", config::Get().tome_aura);
}

void InstallPlayerFrame() {
  static const uint8_t sig_full[45] = {
      0xF3, 0x0F, 0x10, 0x82, 0x10, 0x01, 0x00, 0x00,  // movss xmm0, [edx+0x110]
      0xF3, 0x0F, 0x10, 0x92, 0x0C, 0x01, 0x00, 0x00,  // movss xmm2, [edx+0x10c]
      0x83, 0xC0, 0x30,                                // add eax, 0x30
      0x0F, 0x5A, 0xC0, 0x0F, 0x5A, 0xD2,              // cvtps2pd xmm0 / xmm2
      0x66, 0x0F, 0x2E, 0xC2,                          // ucomisd xmm0, xmm2
      0x89, 0x44, 0x24, 0x28,                          // mov [esp+0x28], eax
      0x9F, 0xF6, 0xC4, 0x44, 0x7A, 0x04,              // lahf; test ah, 0x44; jp
      0xB1, 0x01, 0xEB, 0x02, 0x32, 0xC9};             // mov cl, 1; jmp; xor cl, cl
  static const uint8_t sig_after[] = {0x66, 0x81, 0x7F, 0x04, 0x23, 0x01};  // cmp word ptr [edi+4], 0x123
  static const uint8_t sig_mgr[] = {0x8B, 0x8C, 0x24, 0xBC, 0x01, 0x00, 0x00};  // 0x57DE20 mov ecx, [esp+0x1bc]
  if (!hooks::Matches(kFullTest, sig_full, sizeof(sig_full)) ||
      !hooks::Matches(kFullTestEnd, sig_after, sizeof(sig_after)) ||
      !hooks::Matches(0x0057DE20, sig_mgr, sizeof(sig_mgr))) {
    LOG("musou glow: signature mismatch, musou_glow and tome_aura have no effect; Renbu fill only on decay");
    return;
  }
  // The manager: FUN_0057da80's stack argument, [esp+0x1BC] from 0x57DE20 to
  // here (no push/pop in between; 0x1A8 locals + 4 saved registers + return).
  // Registers after the patch (0x57DEA1..0x57E077): cl = full, edx = actor,
  // xmm1 = 1.0 (read at 0x57DFAB before any write); no other xmm register is
  // read before written there, so PlayerFrame may clobber xmm0/xmm2-xmm7.
  uint8_t code[45];
  size_t n = 0;
  auto put = [&](std::initializer_list<uint8_t> b) {
    for (uint8_t x : b) code[n++] = x;
  };
  put({0x83, 0xC0, 0x30});        // add eax, 0x30
  put({0x89, 0x44, 0x24, 0x28});  // mov [esp+0x28], eax (the attach target, as stock)
  put({0xFF, 0xB4, 0x24, 0xBC, 0x01, 0x00, 0x00});  // push dword ptr [esp+0x1BC] (manager)
  put({0x52});                    // push edx (actor)
  const uintptr_t call_at = kFullTest + n;
  const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&PlayerFrame) - (call_at + 5));
  put({0xE8});
  for (int i = 0; i < 4; ++i) code[n++] = static_cast<uint8_t>(static_cast<uint32_t>(rel) >> (8 * i));
  put({0x83, 0xC4, 0x08});        // add esp, 8
  put({0x8B, 0x54, 0x24, 0x1C});  // mov edx, [esp+0x1c]: the actor again (stored at 0x57DE6A; read at 0x57DFA1)
  put({0x8A, 0xC8});              // mov cl, al
  put({0xF3, 0x0F, 0x10, 0x0D});  // movss xmm1, [0x715A3C]: the caller keeps 1.0 there
  for (int i = 0; i < 4; ++i) code[n++] = static_cast<uint8_t>(kOneF >> (8 * i));
  const auto skip = static_cast<uint8_t>(kFullTestEnd - (kFullTest + n + 2));
  put({0xEB, skip});
  while (n < sizeof(code)) code[n++] = 0x90;
  const bool ok = hooks::WriteMemory(reinterpret_cast<void*>(kFullTest), code, sizeof(code));
  LOG("musou glow: %s (musou_glow=%u; per-player frame hook for the Renbu hold and the Tome aura)",
      ok ? "hooked" : "patch failed", config::Get().musou_glow);
}

void InstallRenbuHold() {
  if (!CallMatches(kDecayCall, kDecayFn) || !CallMatches(kDropCall, kDropFn) || !CallMatches(kLossCall, kLossFn)) {
    LOG("renbu hold: signature mismatch, renbu_mode has no effect");
    return;
  }
  static const uint8_t sig_set[] = {0x0F, 0x57, 0xC0, 0x0F, 0x2F, 0xC1};  // FUN_004f5310: xorps xmm0, xmm0; comiss
  static const uint8_t sig_thr[] = {0x00, 0x00, 0xC8, 0x42, 0x00, 0x00, 0xC8, 0x43,
                                    0x00, 0x80, 0x6D, 0x44, 0x00, 0x40, 0x7A, 0x44};  // 100, 400, 950, 1001
  if (!hooks::Matches(kSetGaugeFn, sig_set, sizeof(sig_set)) ||
      !hooks::Matches(kThresholds, sig_thr, sizeof(sig_thr))) {
    LOG("renbu hold: signature mismatch (setter/thresholds), renbu_mode has no effect");
    return;
  }
  g_renbu_mode = &config::Get().renbu_mode;  // before the retargets: the thunks read it
  const bool ok = Retarget(kDecayCall, &Thunk_Decay) && Retarget(kDropCall, &Thunk_Drop) &&
                  Retarget(kLossCall, &Thunk_Loss);
  LOG("renbu hold: %s (renbu_mode=%u: 0 stock, 1 held at the unlocked maximum; filled every frame and on decay)",
      ok ? "hooked" : "patch failed", config::Get().renbu_mode);
}

}  // namespace

void InstallRenbuMusou() {
  InstallRenbuHold();
  InstallRageType();
  InstallPlayerFrame();
}

}  // namespace dw6::game
