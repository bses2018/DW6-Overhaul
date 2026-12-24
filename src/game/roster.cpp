// PS2 starting roster.
//
// The PS2 version starts a new save with 15 playable characters: the PC's nine
// (Xiahou Dun 0, Dian Wei 1, Sima Yi 2, Zhou Yu 5, Lu Xun 6, Sun Shang Xiang 7,
// Zhao Yun 10, Guan Yu 11, Zhang Fei 12) plus Zhang He 20, Cao Pi 22,
// Taishi Ci 23, Ling Tong 27, Ma Chao 30 and Yue Ying 40 (PS2 ELF 0x291210
// copies the 15-int list at 0x377BE0; docs/research/ps2_differences.md).
//
// A character is unlocked when save+0xBFC+id*0xA8 is 1 (FUN_0060e5d0 writes it
// for the PC nine). The save object is save.dat byte for byte (0x33D18 bytes).
// Two places get the six:
//   - new saves: a post-hook on FUN_0060e5d0 (new-save defaults, ESI = save
//     object, no stack arguments, plain ret);
//   - existing saves: the two calls that copy a loaded save into the live object
//     (0x5BE8FB and 0x5D0FB8, both `call memcpy` = 0x6AE490, cdecl) go through
//     a memcpy with the same signature that sets the flags afterwards.
// The flags only ever go 0 -> 1, so applying them on every load is harmless,
// and the game writes them to save.dat at its next save. Their Musou Modes are
// not unlocked here: rows 18-23 need the engine extension (ps2content.cpp).
//
// Setting: [Content] ps2_roster=1 in dw6overhaul.ini (0 = PC roster).
//
// These three sites are also where ps2content.cpp keeps its side save in step
// with save.dat, so this file owns them and always installs them; the roster
// itself is what the setting switches.

#include <windows.h>

#include <cstdint>
#include <cstring>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "game/ps2content.h"
#include "game/slot42.h"

namespace dw6::game {
namespace {

constexpr uintptr_t kLiveSave = 0x007B2A88;  // FUN_0060e550
constexpr uint32_t kCharUnlocked = 0xBFC;
constexpr uint32_t kCharStride = 0xA8;
constexpr uint8_t kPs2Chars[] = {20, 22, 23, 27, 30, 40};

constexpr uintptr_t kNewSave = 0x0060E5D0;
constexpr uint8_t kNewSaveBytes[] = {0x83, 0xEC, 0x24, 0x53, 0x55};
constexpr uintptr_t kMemcpy = 0x006AE490;
constexpr uintptr_t kLoadCalls[] = {0x005BE8FB, 0x005D0FB8};

void* g_orig_newsave = nullptr;
bool g_roster = false;
bool g_hooks = false;

void Unlock(uint8_t* save, const char* why) {
  if (!g_roster) return;
  int added = 0;
  for (uint8_t ch : kPs2Chars) {
    uint8_t& flag = save[kCharUnlocked + ch * kCharStride];
    if (!flag) {
      flag = 1;
      ++added;
    }
  }
  if (added) LOG("roster: %s: unlocked %d PS2 character(s)", why, added);
}

void __cdecl OnNewSave(uint8_t* save) {
  Unlock(save, "new save");
  Ps2OnNewSave(save);
  Slot42OnNewSave(save);
}

// FUN_0060e5d0 reads the save object from ESI and takes no stack arguments.
__declspec(naked) void Hook_NewSave() {
  __asm {
    push esi
    call dword ptr [g_orig_newsave]
    pop esi
    pushad
    pushfd
    push esi
    call OnNewSave
    add esp, 4
    popfd
    popad
    ret
  }
}

void* __cdecl LoadCopy(void* dst, const void* src, size_t n) {
  auto* r = reinterpret_cast<void*(__cdecl*)(void*, const void*, size_t)>(kMemcpy)(dst, src, n);
  if (reinterpret_cast<uintptr_t>(dst) == kLiveSave) {
    Unlock(static_cast<uint8_t*>(dst), "save loaded");
    Ps2OnSaveLoaded(static_cast<uint8_t*>(dst));
    Slot42OnSaveLoaded(static_cast<uint8_t*>(dst));
  }
  return r;
}

bool CallTargets(uintptr_t site, uintptr_t target) {
  const auto* p = reinterpret_cast<const uint8_t*>(site);
  if (p[0] != 0xE8) return false;
  int32_t rel;
  std::memcpy(&rel, p + 1, 4);
  return site + 5 + rel == target;
}

}  // namespace

bool SaveHooksInstalled() { return g_hooks; }

void InstallPs2Roster() {
  // The PS2 starting roster is part of the PS2 content: without it (ps2_content below 3, e.g. no PS2 disc)
  // the six keep their PC unlock conditions. Nothing is ever re-locked: the flags only go 0 -> 1, so a
  // save that already unlocked them keeps them.
  g_roster = config::Get().ps2_roster != 0 && config::Get().ps2_content >= 3;
  for (uintptr_t site : kLoadCalls) {
    if (!CallTargets(site, kMemcpy)) {
      LOG("roster: load call at %08X does not match - not installed", static_cast<unsigned>(site));
      return;
    }
  }
  if (!hooks::Matches(kNewSave, kNewSaveBytes, sizeof(kNewSaveBytes))) {
    LOG("roster: new-save routine does not match - not installed");
    return;
  }
  if (!hooks::Detour(reinterpret_cast<void*>(kNewSave), reinterpret_cast<void*>(&Hook_NewSave), &g_orig_newsave,
                     "new-save defaults")) {
    return;
  }
  for (uintptr_t site : kLoadCalls) {
    const int32_t rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&LoadCopy) - (site + 5));
    hooks::WriteValue(site + 1, rel);
  }
  g_hooks = true;
  LOG("roster: save hooks installed; PS2 starting roster %s", g_roster ? "on" : "off (ps2_roster=0 or no PS2 content)");
}

}  // namespace dw6::game
