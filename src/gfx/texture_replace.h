#pragma once
#include <d3d9.h>

// D3D9 texture replacement ([Quality] texture_replace, texture_upscale.md 3.2):
// game textures are hashed when the game fills level 0, and a DDS from
// mods\textures\<key>.dds is bound in their place by SetTexture. Files in
// mods\renbu_aura\ are served when [Quality] renbu_aura is 2, whatever
// texture_replace says.
namespace dw6::gfx::texreplace {

// Builds the index (first call) and hooks the texture vtable. No-op when
// neither setting wants it or no usable file is installed. OnPresent calls it
// again when a setting turns it on later.
void HookDevice(IDirect3DDevice9* dev);
// The texture to pass to the device for `tex` (the replacement, or `tex`).
IDirect3DBaseTexture9* OnSetTexture(IDirect3DDevice9* dev, IDirect3DBaseTexture9* tex);
void OnPresent(IDirect3DDevice9* dev);  // render thread, frame boundary
void OnBeforeReset();                   // releases the D3DPOOL_DEFAULT replacements

}  // namespace dw6::gfx::texreplace
