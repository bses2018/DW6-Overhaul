// Shows SDL pads (DualShock, DualSense, Switch Pro...) to XInput readers in
// the game process as an Xbox pad. The game itself reads DirectInput (served
// by virtual_pad.cpp); the reader this exists for is ReShade, whose menu
// (which holds the overhaul's settings page) navigates with XInput slot 0 only.
// ReShade imports XInputGetState from xinput9_1_0.dll, so that export is
// detoured. A real XInput pad in a slot always wins.
#include "input/xinput_bridge.h"

#include <windows.h>
#include <Xinput.h>

#include <algorithm>
#include <cmath>
#include <cstring>

#include "core/hooks.h"
#include "core/log.h"
#include "input/gamepad.h"

namespace dw6::xinput_bridge {
namespace {

using GetStateFn = DWORD(WINAPI*)(DWORD, XINPUT_STATE*);
GetStateFn g_orig_get_state = nullptr;

SHORT Axis(float v) {
  return static_cast<SHORT>(std::lround(std::clamp(v, -1.f, 1.f) * 32767.f));
}

BYTE Trigger(float v) { return static_cast<BYTE>(std::lround(std::clamp(v, 0.f, 1.f) * 255.f)); }

WORD Buttons(uint32_t b) {
  struct Map {
    uint32_t from;
    WORD to;
  };
  static constexpr Map kMap[] = {
      {gamepad::kA, XINPUT_GAMEPAD_A},
      {gamepad::kB, XINPUT_GAMEPAD_B},
      {gamepad::kX, XINPUT_GAMEPAD_X},
      {gamepad::kY, XINPUT_GAMEPAD_Y},
      {gamepad::kLB, XINPUT_GAMEPAD_LEFT_SHOULDER},
      {gamepad::kRB, XINPUT_GAMEPAD_RIGHT_SHOULDER},
      {gamepad::kBack, XINPUT_GAMEPAD_BACK},
      {gamepad::kStart, XINPUT_GAMEPAD_START},
      {gamepad::kLS, XINPUT_GAMEPAD_LEFT_THUMB},
      {gamepad::kRS, XINPUT_GAMEPAD_RIGHT_THUMB},
      {gamepad::kUp, XINPUT_GAMEPAD_DPAD_UP},
      {gamepad::kDown, XINPUT_GAMEPAD_DPAD_DOWN},
      {gamepad::kLeft, XINPUT_GAMEPAD_DPAD_LEFT},
      {gamepad::kRight, XINPUT_GAMEPAD_DPAD_RIGHT},
  };
  WORD out = 0;
  for (const Map& m : kMap)
    if (b & m.from) out |= m.to;
  return out;
}

DWORD WINAPI Hook_XInputGetState(DWORD user, XINPUT_STATE* state) {
  const DWORD real = g_orig_get_state(user, state);
  if (real == ERROR_SUCCESS || state == nullptr || user >= XUSER_MAX_COUNT) return real;
  gamepad::State s;
  gamepad::Get(static_cast<int>(user), &s);
  if (!s.connected) return real;

  XINPUT_GAMEPAD pad = {};
  pad.wButtons = Buttons(s.buttons);
  pad.bLeftTrigger = Trigger(s.lt);
  pad.bRightTrigger = Trigger(s.rt);
  pad.sThumbLX = Axis(s.lx);
  pad.sThumbLY = Axis(-s.ly);  // gamepad::State is +down, XInput is +up
  pad.sThumbRX = Axis(s.rx);
  pad.sThumbRY = Axis(-s.ry);

  // Readers use dwPacketNumber to skip unchanged states.
  static XINPUT_GAMEPAD last[XUSER_MAX_COUNT] = {};
  static DWORD packet[XUSER_MAX_COUNT] = {};
  if (std::memcmp(&pad, &last[user], sizeof(pad)) != 0) {
    last[user] = pad;
    ++packet[user];
  }
  state->dwPacketNumber = packet[user];
  state->Gamepad = pad;
  return ERROR_SUCCESS;
}

}  // namespace

void Install() {
  HMODULE xinput = LoadLibraryW(L"xinput9_1_0.dll");
  void* target = xinput ? reinterpret_cast<void*>(GetProcAddress(xinput, "XInputGetState")) : nullptr;
  if (target == nullptr) {
    LOG("xinput bridge: xinput9_1_0.dll!XInputGetState not found");
    return;
  }
  if (hooks::Detour(target, reinterpret_cast<void*>(&Hook_XInputGetState),
                    reinterpret_cast<void**>(&g_orig_get_state), "XInputGetState"))
    LOG("xinput bridge: SDL pads visible to XInput readers (ReShade menu)");
}

}  // namespace dw6::xinput_bridge
