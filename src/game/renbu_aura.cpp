// Renbu aura ([Quality] renbu_aura: 0 off, 1 stock, 2 enhanced; docs/re/texture_upscale.md section 9).
//
// The glow around a player whose Renbu (combo) level, actor +0x11D, is 1-3 is
// one of the effect manager's attached-effect slots (150 slots of 0x30 bytes).
// FUN_00576c50 runs every frame for each unit and walks the table at 0x756CE4,
// {u32 slot type, predicate}[6]; a true predicate opens a slot of that type
// (FUN_00574310, one per type and actor). The first two rows are the aura:
//   type 4, FUN_005794b0: a player and Renbu level 1 or 2
//   type 5, FUN_00579540: a player and Renbu level 3
// FUN_00576920 updates every open slot through a per-type table it builds on
// the stack (0x576950 / 0x576958 hold types 4 and 5): FUN_00579440 and
// FUN_005794e0 keep effects 139 + 4 x 140 (level 1-2) or 135 + 4 x 136
// (level 3) on the actor's frames 1, 0x1F, 0x20, 0xB and 0xC, and return the
// same level test. When an update returns false the game closes the slot
// itself (FUN_00574140 stops its effect instances), as when the level drops.
//
// Off: the two predicates and the two update callbacks are routed through
// wrappers that return false while renbu_aura is 0. No aura slot opens, and an
// aura already on screen is closed by the game's own path on the next frame,
// so the setting is live. The Renbu gauge (HUD), the level-change bursts
// (slot types 0x23/0x24, effects 133/134) and the level-3 weapon glow
// (FUN_0058cce0) are separate and stay. Stock and enhanced draw the same
// effects; enhanced swaps texture 64 in texture_replace.cpp.
#include <windows.h>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

constexpr uintptr_t kSlotTable = 0x00756CE4;  // {type, predicate}[6], read only by FUN_00576c50
constexpr uintptr_t kPredLow = 0x005794B0;    // type 4: Renbu level 1-2
constexpr uintptr_t kPredMax = 0x00579540;    // type 5: Renbu level 3
constexpr uintptr_t kUpdateCode = 0x00576950;  // mov [esp+0x1C], FUN_00579440; mov [esp+0x20], FUN_005794e0
constexpr uintptr_t kUpdateLow = 0x00579440;
constexpr uintptr_t kUpdateMax = 0x005794E0;

// The game's callbacks are __thiscall (ecx = effect manager, unused) with one
// stack argument (the actor for predicates, the slot for updates) and ret 4;
// __fastcall with a dummy edx has the same layout and also pops the argument.
using Callback = bool(__fastcall*)(void* ecx, void* edx, void* arg);

bool AuraOn() { return config::Get().renbu_aura != 0; }

bool __fastcall PredLow(void* ecx, void* edx, void* actor) {
  return AuraOn() && reinterpret_cast<Callback>(kPredLow)(ecx, edx, actor);
}
bool __fastcall PredMax(void* ecx, void* edx, void* actor) {
  return AuraOn() && reinterpret_cast<Callback>(kPredMax)(ecx, edx, actor);
}
bool __fastcall UpdateLow(void* ecx, void* edx, void* slot) {
  return AuraOn() && reinterpret_cast<Callback>(kUpdateLow)(ecx, edx, slot);
}
bool __fastcall UpdateMax(void* ecx, void* edx, void* slot) {
  return AuraOn() && reinterpret_cast<Callback>(kUpdateMax)(ecx, edx, slot);
}

uint32_t Addr(Callback f) { return static_cast<uint32_t>(reinterpret_cast<uintptr_t>(f)); }

}  // namespace

void InstallRenbuAura() {
  static const uint8_t sig_table[] = {0x04, 0x00, 0x00, 0x00, 0xB0, 0x94, 0x57, 0x00,
                                      0x05, 0x00, 0x00, 0x00, 0x40, 0x95, 0x57, 0x00};
  static const uint8_t sig_update[] = {0xC7, 0x44, 0x24, 0x1C, 0x40, 0x94, 0x57, 0x00,
                                       0xC7, 0x44, 0x24, 0x20, 0xE0, 0x94, 0x57, 0x00};
  // Prologues of the wrapped callbacks (FUN_005794b0 and FUN_00579540 begin alike).
  static const uint8_t sig_pred[] = {0x8B, 0x44, 0x24, 0x04, 0x83, 0x78, 0x34, 0x00};
  static const uint8_t sig_low[] = {0x83, 0xEC, 0x14, 0xB8, 0x8C, 0x00, 0x00, 0x00};
  static const uint8_t sig_max[] = {0x83, 0xEC, 0x14, 0xB8, 0x88, 0x00, 0x00, 0x00};
  if (!hooks::Matches(kSlotTable, sig_table, sizeof(sig_table)) ||
      !hooks::Matches(kUpdateCode, sig_update, sizeof(sig_update)) ||
      !hooks::Matches(kPredLow, sig_pred, sizeof(sig_pred)) || !hooks::Matches(kPredMax, sig_pred, sizeof(sig_pred)) ||
      !hooks::Matches(kUpdateLow, sig_low, sizeof(sig_low)) || !hooks::Matches(kUpdateMax, sig_max, sizeof(sig_max))) {
    LOG("renbu aura: signature mismatch, the aura setting has no effect");
    return;
  }
  const bool ok = hooks::WriteValue<uint32_t>(kSlotTable + 4, Addr(&PredLow)) &&
                  hooks::WriteValue<uint32_t>(kSlotTable + 12, Addr(&PredMax)) &&
                  hooks::WriteValue<uint32_t>(kUpdateCode + 4, Addr(&UpdateLow)) &&
                  hooks::WriteValue<uint32_t>(kUpdateCode + 12, Addr(&UpdateMax));
  LOG("renbu aura: %s (renbu_aura=%u: 0 off, 1 stock, 2 enhanced)", ok ? "hooked" : "patch failed",
      config::Get().renbu_aura);
}

}  // namespace dw6::game
