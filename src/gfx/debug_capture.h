#pragma once
#include <d3d9.h>

// Development aids: render-target creation log and on-demand back buffer
// capture (see debug_capture.cpp).
namespace dw6::gfx::debug {

void HookDevice(IDirect3DDevice9* dev);
// Call before the overlay draws, so captures show the game's own frame.
void OnPresent(IDirect3DDevice9* dev);
// Called from the shared SetTexture detour (texture dump trigger).
void OnSetTexture(DWORD stage, IDirect3DBaseTexture9* tex);

}  // namespace dw6::gfx::debug
