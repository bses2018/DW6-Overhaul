// Console button layout.
//
// DW6 PC ships KOEI's Japanese pad layout. With the Xbox 360 profile
// (FUN_00611c00, profile 10) button 0 (A/Cross) is Musou and button 1
// (B/Circle) is Jump, and menus confirm with whatever is bound to Musou and
// cancel with Jump: the pad poll FUN_00616a50 turns bound actions into menu
// bits through a switch (case 6 Jump -> bit 2, case 7 Musou -> bit 3) and the
// menus test bit 3 to confirm and bit 2 to cancel (e.g. FUN_005c38b0). Battle
// reads separate per-action bits (table 0x7582D0), so it is not affected.
//
// The console layout (PS2 / Xbox 360) jumps with Cross/A and uses Circle/B
// for Musou, and confirms with Cross/A. virtual_pad.cpp swaps A and B, so A
// now drives the Jump binding; swapping the two menu bits here keeps A as
// confirm and B as cancel. Bindings and the save file are left untouched.
//
// Right stick. The pad poll writes a second stick per player (0x75BF08 X,
// 0x75BF10 Y, 0..254, 127 = centre, player stride 0x140), and the pause map
// (FUN_005FA0F0) rotates with its X and zooms with its Y, as the keyboard does
// with Delete/PgDn and Home/End. Profile 10 leaves that stick unbound, so it
// always reads 127. After each poll the pad's right stick is written there
// while the game left it centred.
//
// Game state (InLiveBattle / PauseMapActive, docs/re/ui.md "Game state for
// input and prompts"). The scene manager [0x75C408] keeps the current scene at
// +0x30 (factory FUN_00406b30). The battle scene has vtable 0x7175A4; its
// update FUN_0040cd60 switches on +0x10: 0 = battle (FUN_0040bbe0, the only
// path to the sim tick FUN_0040b9b0), 1 = camp/pause menu (FUN_0040c440 ->
// FUN_005f9150([0x75C5EC])), 2 = menu or another screen, 3-5 = other screens.
// The transitions come from the battle flags (FUN_0040ac00 / FUN_0040aca0).
// The menu's page is +0x18 (jump table 0x5F94A0); page 1 is FUN_005fab20,
// the top page with the map and its "Rotate Map" prompts.
#include <windows.h>

#include <cmath>
#include <cstdint>

#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "gfx/overlay.h"
#include "input/gamepad.h"

namespace dw6::game {
namespace {

// mov edi, imm32 at the two switch cases.
constexpr uintptr_t kMusouCaseImm = 0x617263;  // case 7: mov edi, 3
constexpr uintptr_t kJumpCaseImm = 0x61726A;   // case 6: mov edi, 2
int g_state = -1;  // -1 unknown, 0 stock, 1 console

constexpr uintptr_t kStick2X = 0x0075BF08, kStick2Y = 0x0075BF10;
constexpr uintptr_t kPlayerStride = 0x140;

constexpr uintptr_t kSceneMgr = 0x0075C408;    // FUN_00407820's singleton
constexpr uint32_t kMgrScene = 0x30;           // current scene
constexpr uint32_t kBattleSceneVtbl = 0x007175A4;
constexpr uint32_t kSceneSubState = 0x10;      // 0 battle, 1 camp/pause menu, 2-5 other screens
constexpr uintptr_t kCampMenu = 0x0075C5EC;    // camp/pause menu object
constexpr uint32_t kMenuPage = 0x18;           // 1 = top page with the map (FUN_005fab20)
constexpr uint32_t kMenuMode = 0x0C;           // FUN_005f8e30: 0 preparation, 1/2 pause
constexpr uintptr_t kBattleFlags = 0x0075C4DC; // FUN_00528700's object; dword 0 = flags

template <typename T>
T Rd(uintptr_t a) {
  return *reinterpret_cast<const volatile T*>(a);
}

// Battle scene sub-state, or -1 outside the battle scene.
int BattleSubState() {
  if (!IsSupportedBuild()) return -1;
  const uintptr_t mgr = Rd<uintptr_t>(kSceneMgr);
  if (!mgr) return -1;
  const uintptr_t scene = Rd<uintptr_t>(mgr + kMgrScene);
  if (!scene || Rd<uint32_t>(scene) != kBattleSceneVtbl) return -1;
  return Rd<int>(scene + kSceneSubState);
}

uint32_t ToGameAxis(float v) {
  // The game's own conversion: 10% dead zone, rescaled to 0..254.
  const float a = std::fabs(v) <= 0.1f ? 0.f : (v - std::copysign(0.1f, v)) / 0.9f;
  return static_cast<uint32_t>(std::lround(a * 127.f + 127.f)) & 0xFF;
}

}  // namespace

bool InLiveBattle() { return BattleSubState() == 0; }

bool PauseMapActive() {
  const int sub = BattleSubState();
  if (sub != 1 && sub != 2) return false;
  // Sub-state 2 runs the menu only while flag bit 14 is clear (FUN_0040c610).
  if (sub == 2) {
    const uintptr_t flags = Rd<uintptr_t>(kBattleFlags);
    if (!flags || (Rd<uint32_t>(flags) & 0x4000)) return false;
  }
  const uintptr_t menu = Rd<uintptr_t>(kCampMenu);
  return menu && Rd<int>(menu + kMenuPage) == 1;
}

int BattleScreenState(int* menu_mode) {
  const int sub = BattleSubState();
  int mode = -1;
  if (sub == 1 || sub == 2) {
    const uintptr_t menu = Rd<uintptr_t>(kCampMenu);
    if (menu) mode = Rd<int>(menu + kMenuMode);
  }
  if (menu_mode) *menu_mode = mode;
  return sub;
}

void AfterPadPoll() {
  if (!IsSupportedBuild() || overlay::BlocksInput()) return;
  for (int player = 0; player < 2; ++player) {
    gamepad::State s;
    gamepad::Get(player, &s);
    if (!s.connected) continue;
    auto* x = reinterpret_cast<volatile uint32_t*>(kStick2X + player * kPlayerStride);
    auto* y = reinterpret_cast<volatile uint32_t*>(kStick2Y + player * kPlayerStride);
    if (*x != 127 || *y != 127) continue;  // the game bound it itself
    uint32_t gx = ToGameAxis(s.rx), gy = ToGameAxis(s.ry);
    const int dx = static_cast<int>(gx) - 127, dy = static_cast<int>(gy) - 127;
    if (dx * dx + dy * dy < 0x1000) continue;  // the game's radial dead zone
    *x = gx;
    *y = gy;
  }
}

void ApplyConsoleLayout(bool enable) {
  const int want = enable ? 1 : 0;
  if (g_state == want || g_state == -2) return;
  if (!IsSupportedBuild()) {
    g_state = -2;
    return;
  }
  const uint8_t musou = enable ? 2 : 3, jump = enable ? 3 : 2;
  const uint8_t stock_musou = 3, stock_jump = 2, console_musou = 2, console_jump = 3;
  const uint8_t cur_m = *reinterpret_cast<volatile uint8_t*>(kMusouCaseImm);
  const uint8_t cur_j = *reinterpret_cast<volatile uint8_t*>(kJumpCaseImm);
  const bool known = (cur_m == stock_musou && cur_j == stock_jump) || (cur_m == console_musou && cur_j == console_jump);
  if (!known || *reinterpret_cast<const uint8_t*>(kMusouCaseImm - 1) != 0xBF ||
      *reinterpret_cast<const uint8_t*>(kJumpCaseImm - 1) != 0xBF) {
    LOG("controls: menu switch bytes unexpected (%02X/%02X), console layout menus left stock", cur_m, cur_j);
    g_state = -2;
    return;
  }
  hooks::WriteValue<uint8_t>(kMusouCaseImm, musou);
  hooks::WriteValue<uint8_t>(kJumpCaseImm, jump);
  g_state = want;
  LOG("controls: %s layout (A/Cross = %s, menus confirm with A/Cross)", enable ? "console" : "PC original",
      enable ? "Jump" : "Musou");
}

}  // namespace dw6::game
