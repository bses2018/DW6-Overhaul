#pragma once
#include <cstdint>

// Any aspect ratio (aspect.cpp, docs/re/aspect_ratio.md): the 3D view fills
// the back buffer at any shape, and the HUD, menus and movies keep a centred
// 16:9 frame. Everything follows the back-buffer size of the last
// CreateDevice / Reset, so it changes live with the in-game resolution.
namespace dw6::game::aspect {

// Verifies and installs every site. Call once, before the resolution list is
// built. True when the full-view mode is available: then the resolution list
// reports view height = back-buffer height (no letterbox) and offers modes
// wider than 16:9. False keeps the legacy 16:9 letterbox.
bool Install();
bool Active();

// The back buffer the game draws into; d3d9_hooks calls this after every
// successful CreateDevice and Reset. Logs the ratio, fit and active hooks.
void OnBackBuffer(uint32_t width, uint32_t height);

// Movies: scale about the centre that keeps the 16:9 picture whole (1, 1 when
// the back buffer is 16:9 or the full-view mode is off). Movies are always
// fitted, whatever the HUD setting.
void MovieFit(float* fx, float* fy);
// Back-buffer size in pixels (0 before the device exists).
void ScreenSize(float* w, float* h);

}  // namespace dw6::game::aspect
