#pragma once
#include <d3d9.h>

// The overhaul's in-game menu ("DW6 Overhaul"), drawn inside the game with
// Dear ImGui (with or without ReShade / the RenoDX add-on) and fully usable
// with a controller. Opened and closed with L3+R3 (both sticks clicked) or F10;
// Start, or B/Circle at the top level, also closes it. Battle pauses while open.
namespace dw6::overlay {

void OnPresent(IDirect3DDevice9* dev, HWND hwnd);  // before the real Present
void OnBeforeReset();
void OnAfterReset(IDirect3DDevice9* dev);

bool IsOpen();
void SetOpen(bool open);
// True while the overlay owns input; the game sees neutral pads/keyboard.
bool BlocksInput();

// Shows a short message in the corner (e.g. startup hint, controller connected).
void Toast(const char* fmt, ...);

}  // namespace dw6::overlay
