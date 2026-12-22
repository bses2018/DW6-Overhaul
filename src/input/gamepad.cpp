#include "input/gamepad.h"

#include <SDL3/SDL.h>
#include <windows.h>
#include <timeapi.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstring>
#include <mutex>
#include <thread>

#include "core/config.h"
#include "core/log.h"
#include "input/script_input.h"

namespace dw6::gamepad {
namespace {

struct Slot {
  SDL_Gamepad* pad = nullptr;
  SDL_JoystickID id = 0;
  State state;
};

std::mutex g_mutex;               // guards g_slots[*].state and rumble requests
Slot g_slots[kMaxPads];
std::thread g_thread;
std::atomic<bool> g_running{false};
std::atomic<bool> g_ready{false};
std::atomic<Family> g_last_family{Family::None};
std::atomic<uint32_t> g_last_input_tick{0};

struct RumbleReq {
  bool pending = false;
  uint16_t low = 0, high = 0;
  uint32_t ms = 0;
} g_rumble[kMaxPads];

Family FamilyOf(SDL_Gamepad* pad) {
  switch (SDL_GetGamepadType(pad)) {
    case SDL_GAMEPAD_TYPE_XBOX360:
    case SDL_GAMEPAD_TYPE_XBOXONE:
      return Family::Xbox;
    case SDL_GAMEPAD_TYPE_PS3:
    case SDL_GAMEPAD_TYPE_PS4:
    case SDL_GAMEPAD_TYPE_PS5:
      return Family::PlayStation;
    case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_PRO:
    case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_JOYCON_LEFT:
    case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_JOYCON_RIGHT:
    case SDL_GAMEPAD_TYPE_NINTENDO_SWITCH_JOYCON_PAIR:
      return Family::Nintendo;
    default:
      return Family::Generic;
  }
}

float Axis(SDL_Gamepad* pad, SDL_GamepadAxis a) { return SDL_GetGamepadAxis(pad, a) / 32767.0f; }

// Scaled radial deadzone: removes stick drift without a "notch" at the edge.
void Deadzone(float& x, float& y, float dz) {
  float m = std::sqrt(x * x + y * y);
  if (m <= dz) {
    x = y = 0;
    return;
  }
  float scaled = std::min(1.0f, (m - dz) / (1.0f - dz));
  x = x / m * scaled;
  y = y / m * scaled;
}

void OpenPad(SDL_JoystickID id) {
  for (Slot& s : g_slots)
    if (s.pad && s.id == id) return;
  for (int i = 0; i < kMaxPads; ++i) {
    Slot& s = g_slots[i];
    if (s.pad) continue;
    s.pad = SDL_OpenGamepad(id);
    if (!s.pad) {
      LOG("gamepad: SDL_OpenGamepad failed: %s", SDL_GetError());
      return;
    }
    s.id = id;
    std::lock_guard lock(g_mutex);
    s.state = State{};
    s.state.connected = true;
    s.state.family = FamilyOf(s.pad);
    const char* name = SDL_GetGamepadName(s.pad);
    std::strncpy(s.state.name, name ? name : "Gamepad", sizeof(s.state.name) - 1);
    LOG("gamepad: slot %d <- '%s' (type %d)", i, s.state.name, SDL_GetGamepadType(s.pad));
    return;
  }
}

void ClosePad(SDL_JoystickID id) {
  for (int i = 0; i < kMaxPads; ++i) {
    Slot& s = g_slots[i];
    if (s.pad && s.id == id) {
      SDL_CloseGamepad(s.pad);
      s.pad = nullptr;
      std::lock_guard lock(g_mutex);
      s.state = State{};
      LOG("gamepad: slot %d disconnected", i);
    }
  }
}

void Poll() {
  const float dz = config::Get().stick_deadzone;
  for (int i = 0; i < kMaxPads; ++i) {
    Slot& s = g_slots[i];
    if (!s.pad) continue;
    State st = s.state;
    uint32_t b = 0;
    auto btn = [&](SDL_GamepadButton sb, uint32_t bit) {
      if (SDL_GetGamepadButton(s.pad, sb)) b |= bit;
    };
    btn(SDL_GAMEPAD_BUTTON_SOUTH, kA);
    btn(SDL_GAMEPAD_BUTTON_EAST, kB);
    btn(SDL_GAMEPAD_BUTTON_WEST, kX);
    btn(SDL_GAMEPAD_BUTTON_NORTH, kY);
    btn(SDL_GAMEPAD_BUTTON_LEFT_SHOULDER, kLB);
    btn(SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER, kRB);
    btn(SDL_GAMEPAD_BUTTON_BACK, kBack);
    btn(SDL_GAMEPAD_BUTTON_START, kStart);
    btn(SDL_GAMEPAD_BUTTON_LEFT_STICK, kLS);
    btn(SDL_GAMEPAD_BUTTON_RIGHT_STICK, kRS);
    btn(SDL_GAMEPAD_BUTTON_DPAD_UP, kUp);
    btn(SDL_GAMEPAD_BUTTON_DPAD_DOWN, kDown);
    btn(SDL_GAMEPAD_BUTTON_DPAD_LEFT, kLeft);
    btn(SDL_GAMEPAD_BUTTON_DPAD_RIGHT, kRight);
    btn(SDL_GAMEPAD_BUTTON_GUIDE, kGuide);
    btn(SDL_GAMEPAD_BUTTON_TOUCHPAD, kTouchpad);
    st.buttons = b;
    st.lx = Axis(s.pad, SDL_GAMEPAD_AXIS_LEFTX);
    st.ly = Axis(s.pad, SDL_GAMEPAD_AXIS_LEFTY);
    st.rx = Axis(s.pad, SDL_GAMEPAD_AXIS_RIGHTX);
    st.ry = Axis(s.pad, SDL_GAMEPAD_AXIS_RIGHTY);
    Deadzone(st.lx, st.ly, dz);
    Deadzone(st.rx, st.ry, dz);
    st.lt = std::max(0.0f, Axis(s.pad, SDL_GAMEPAD_AXIS_LEFT_TRIGGER));
    st.rt = std::max(0.0f, Axis(s.pad, SDL_GAMEPAD_AXIS_RIGHT_TRIGGER));
    const bool active = b || st.lt > 0.3f || st.rt > 0.3f || std::fabs(st.lx) > 0.5f || std::fabs(st.ly) > 0.5f ||
                        std::fabs(st.rx) > 0.5f || std::fabs(st.ry) > 0.5f;
    if (active) {
      g_last_family = st.family;
      g_last_input_tick = GetTickCount() | 1;
    }

    RumbleReq rr;
    {
      std::lock_guard lock(g_mutex);
      s.state = st;
      rr = g_rumble[i];
      g_rumble[i].pending = false;
    }
    if (rr.pending) SDL_RumbleGamepad(s.pad, rr.low, rr.high, rr.ms);
  }
}

void ThreadMain() {
  // SDL lives entirely on this thread, so it never pumps the game's window
  // messages and the game never waits on SDL.
  SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");
  SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_PS3, "1");
  SDL_SetHint(SDL_HINT_JOYSTICK_ENHANCED_REPORTS, "1");
  if (!SDL_Init(SDL_INIT_GAMEPAD)) {
    LOG("gamepad: SDL_Init failed: %s", SDL_GetError());
    g_ready = true;
    return;
  }
  LOG("gamepad: SDL %d.%d.%d ready", SDL_MAJOR_VERSION, SDL_MINOR_VERSION, SDL_MICRO_VERSION);
  int n = 0;
  if (SDL_JoystickID* ids = SDL_GetGamepads(&n)) {
    for (int i = 0; i < n; ++i) OpenPad(ids[i]);
    SDL_free(ids);
  }
  g_ready = true;
  timeBeginPeriod(1);
  while (g_running) {
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
      if (e.type == SDL_EVENT_GAMEPAD_ADDED) OpenPad(e.gdevice.which);
      else if (e.type == SDL_EVENT_GAMEPAD_REMOVED) ClosePad(e.gdevice.which);
    }
    Poll();
    Sleep(1);  // ~1000 Hz sampling; the game polls at its frame rate
  }
  timeEndPeriod(1);
  for (Slot& s : g_slots)
    if (s.pad) SDL_CloseGamepad(s.pad);
  SDL_Quit();
}

}  // namespace

void Start(uint32_t wait_ms) {
  bool expected = false;
  if (g_running.compare_exchange_strong(expected, true)) g_thread = std::thread(ThreadMain);
  script_input::Start();
  for (uint32_t t = 0; !g_ready && t < wait_ms; t += 5) Sleep(5);
}

void Stop() {
  if (!g_running.exchange(false)) return;
  if (g_thread.joinable()) g_thread.join();
}

// Process exit: Windows has already ended the thread, and joining under the
// loader lock would hang. A std::thread still joinable when the CRT destroys
// it calls std::terminate (abort, 0xC0000409 at every game exit), so let go.
void Abandon() {
  g_running = false;
  if (g_thread.joinable()) g_thread.detach();
}

int ConnectedCount() {
  std::lock_guard lock(g_mutex);
  int n = 0;
  for (const Slot& s : g_slots) n += s.state.connected;
  return n;
}

void Get(int slot, State* out) {
  std::lock_guard lock(g_mutex);
  *out = (slot >= 0 && slot < kMaxPads) ? g_slots[slot].state : State{};
  if (slot == 0) script_input::Merge(out);
}

void Rumble(int slot, float low, float high, uint32_t duration_ms) {
  if (slot < 0 || slot >= kMaxPads) return;
  std::lock_guard lock(g_mutex);
  g_rumble[slot] = {true, static_cast<uint16_t>(std::clamp(low, 0.f, 1.f) * 65535),
                    static_cast<uint16_t>(std::clamp(high, 0.f, 1.f) * 65535), duration_ms};
}

Family LastUsedFamily() { return g_last_family; }
uint32_t LastInputTick() { return g_last_input_tick; }

}  // namespace dw6::gamepad
