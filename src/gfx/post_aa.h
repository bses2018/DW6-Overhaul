#pragma once
#include <d3d9.h>

// Post-process anti-aliasing on the finished 3D frame, before the HUD.
namespace dw6::gfx::post_aa {

void HookDevice(IDirect3DDevice9* dev);
void OnBeforeReset();  // releases D3DPOOL_DEFAULT resources
void OnPresent();      // frame boundary

}  // namespace dw6::gfx::post_aa
