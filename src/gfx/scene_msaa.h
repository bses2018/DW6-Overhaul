#pragma once
#include <d3d9.h>

#include <cstddef>

// Multisample anti-aliasing of the 3D battle view (scene_msaa setting: 0 off, 2, 4, 8).
// docs/re/antialiasing.md section 7.
namespace dw6::gfx::scene_msaa {

void OnPresent(IDirect3DDevice9* dev);  // frame boundary; installs the hooks the first time the setting is on
void OnBeforeReset();                   // releases D3DPOOL_DEFAULT resources

extern bool g_active;  // a multisampled pass is running (render thread)
void OnSetTextureSlow(IDirect3DDevice9* dev, IDirect3DBaseTexture9* tex);
inline void OnSetTexture(IDirect3DDevice9* dev, IDirect3DBaseTexture9* tex) {
  if (g_active) OnSetTextureSlow(dev, tex);
}

// The engine's device, and everything the engine has queued sent to it. False while it cannot draw. Both functions of the
// game that this uses are checked once.
IDirect3DDevice9* EngineDevice();
bool SyncEngine();
bool EngineIsKnown();

// One line for the settings menu, or an empty string while the setting is off.
void Status(char* out, size_t size);

}  // namespace dw6::gfx::scene_msaa
