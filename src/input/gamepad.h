#pragma once
#include <cstdint>

// SDL3-backed controller service running on its own thread. Supports anything
// SDL3 recognises: Xbox 360/One/Series, DualShock 3/4, DualSense (incl. Edge),
// Switch Pro, and generic HID pads with SDL mappings.
namespace dw6::gamepad {

constexpr int kMaxPads = 4;

enum class Family : uint8_t { None, Xbox, PlayStation, Nintendo, Generic };

enum Button : uint32_t {
  kA = 1u << 0,  // south  (Cross)
  kB = 1u << 1,  // east   (Circle)
  kX = 1u << 2,  // west   (Square)
  kY = 1u << 3,  // north  (Triangle)
  kLB = 1u << 4,
  kRB = 1u << 5,
  kBack = 1u << 6,  // View / Share / Select
  kStart = 1u << 7, // Menu / Options
  kLS = 1u << 8,
  kRS = 1u << 9,
  kUp = 1u << 10,
  kDown = 1u << 11,
  kLeft = 1u << 12,
  kRight = 1u << 13,
  kGuide = 1u << 14,
  kTouchpad = 1u << 15,
};

struct State {
  bool connected = false;
  Family family = Family::None;
  uint32_t buttons = 0;
  float lx = 0, ly = 0, rx = 0, ry = 0;  // -1..1, +y = down (DirectInput convention)
  float lt = 0, rt = 0;                  // 0..1
  char name[64] = {};
};

// Starts the SDL thread (idempotent). Waits up to `wait_ms` for initial device
// discovery so the game's first enumeration sees connected pads.
void Start(uint32_t wait_ms = 750);
void Stop();
void Abandon();  // process exit only: detach instead of join

int ConnectedCount();
void Get(int slot, State* out);
// strength 0..1 for each motor; duration in ms (0 stops).
void Rumble(int slot, float low, float high, uint32_t duration_ms);
// Family of the controller that most recently produced input (for prompts).
Family LastUsedFamily();
// GetTickCount() of the last pad input (0 = none yet).
uint32_t LastInputTick();

}  // namespace dw6::gamepad
