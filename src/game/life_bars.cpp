// Names and life bars above the units ([Display] keep_life_bars, live; docs/re/ui.md "The game's NAME/LIFE switch").
//
// One button of the game (action 13: Back/View on an Xbox pad) hides the names and life bars until the next battle, and
// nothing on the screen says so. Pressed by accident it looks as if the enemies had lost their bars. With the setting
// on, the button does nothing and the bars stay; off, it works as in the original game. Every switch is logged.
#include <windows.h>

#include <cstdint>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

// FUN_00562000, once per frame and player: esi = the player's bars, eax = the buttons pressed in this frame. From here
// to kAfter: `if (eax & 0x200) shown = !shown`. The code after it reloads eax, ecx and edx.
constexpr uintptr_t kSwitch = 0x00562022, kAfter = 0x0056203C;
constexpr uint32_t kButton = 0x200, kShown = 0x7A4C;

void __cdecl Switch(uint32_t pressed, uint8_t* bars) {
  uint8_t& shown = bars[kShown];
  if (config::Get().keep_life_bars) {
    if (pressed & kButton) LOG("life_bars: button of player %u ignored, names and life bars stay", *bars + 1u);
    shown = 1;
  } else if (pressed & kButton) {
    shown = !shown;
    LOG("life_bars: player %u switched names and life bars %s", *bars + 1u, shown ? "on" : "off");
  }
}

__declspec(naked) void SwitchHook() {
  __asm {
    push esi
    push eax
    call Switch
    add esp, 8
    push kAfter
    ret
  }
}

}  // namespace

void InstallLifeBars() {
  static const uint8_t stock[] = {0x25, 0x00, 0x02, 0x00, 0x00, 0x33, 0xC9, 0x0B, 0xC1, 0x74, 0x0F, 0x38, 0x8E,
                                  0x4C, 0x7A, 0x00, 0x00, 0x0F, 0x94, 0xC0, 0x88, 0x86, 0x4C, 0x7A, 0x00, 0x00};
  static_assert(sizeof stock == kAfter - kSwitch);
  if (!hooks::Matches(kSwitch, stock, sizeof stock)) {
    LOG("life_bars: signature mismatch, the game's button stays as it is");
    return;
  }
  uint8_t jump[5] = {0xE9};
  *reinterpret_cast<int32_t*>(jump + 1) =
      static_cast<int32_t>(reinterpret_cast<uintptr_t>(&SwitchHook) - (kSwitch + sizeof jump));
  const bool ok = hooks::WriteMemory(reinterpret_cast<void*>(kSwitch), jump, sizeof jump);
  LOG("life_bars: %s (keep_life_bars=%u)", ok ? "ready" : "patch failed", config::Get().keep_life_bars);
}

}  // namespace dw6::game
