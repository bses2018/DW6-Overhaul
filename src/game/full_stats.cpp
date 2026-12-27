// Stats of 1,000 as a reward, for the officers of the players only.
//
// FUN_0060de10 works out an officer's seven values from the saved record: base, level and skill tree. Everybody who shows
// or uses the stats of a player's officer asks it (0x43136D, 0x52D2B2 in battle; five places in the menus), so the officer
// page and the battle agree. Values 0-3 are life, Musou, attack and defence, which the game itself cuts at 1,000; Lu Bu at
// level 50 has all four. Values 4-6 stay as they are. They have a limit of 500 of their own.
// The record is not changed, so the save keeps the real level and skills, and without the reward the real stats are back.
// The function is wrapped as a whole: at its way out the record is gone, its place on the stack holds the skill table.
// mythic_weapons.cpp, which checks these bytes and so comes first, takes the attack from the same function: a mythic weapon
// makes 1,500 of it.
#include "game/full_stats.h"

#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cstdint>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"

namespace dw6::game {
namespace {

constexpr uintptr_t kOfficerStats = 0x0060DE10;  // esi = uint32_t[7], stdcall(record); eax = esi
constexpr uint32_t kRecordOfficer = 0x88, kFull = 1000, kPlaces = 64;

std::atomic<bool> g_has[kPlaces];  // by officer

void __stdcall Raise(uint32_t* values, const uint8_t* record) {
  const uint32_t officer = *reinterpret_cast<const uint32_t*>(record + kRecordOfficer);
  if (officer < kPlaces && (config::Get().test_full_stats || g_has[officer])) std::fill(values, values + 4, kFull);
}

void* g_stats = nullptr;
__declspec(naked) void Hook_OfficerStats() {
  __asm {
    push dword ptr [esp + 4]
    call dword ptr [g_stats]
    pushad
    push dword ptr [esp + 0x24]
    push esi
    call Raise
    popad
    ret 4
  }
}

}  // namespace

void SetFullStats(int officer, bool has) {
  if (officer >= 0 && officer < static_cast<int>(kPlaces)) g_has[officer] = has;
}

void InstallFullStats() {
  constexpr uint8_t kStock[] = {0x83, 0xEC, 0x1C, 0x53, 0x8B, 0x5C, 0x24, 0x24, 0x8B, 0x83, 0x88, 0x00, 0x00, 0x00};
  if (!hooks::Matches(kOfficerStats, kStock, sizeof kStock)) {
    LOG("full stats: unexpected code at 0x%08X - not installed", static_cast<unsigned>(kOfficerStats));
    return;
  }
  if (hooks::Detour(reinterpret_cast<void*>(kOfficerStats), &Hook_OfficerStats, &g_stats, "officer stats")) LOG("full stats: installed");
}

}  // namespace dw6::game
